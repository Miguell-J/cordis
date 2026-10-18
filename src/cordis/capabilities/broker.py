"""Task authorization facade. MCP One remains the only routing/control gateway."""

import asyncio
import hmac
import os
import secrets
import socket
import tempfile
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from time import monotonic
from typing import Any
from uuid import uuid4

import httpx2
import uvicorn
from jsonschema import Draft202012Validator
from mcp import Client, MCPError
from mcp.client.streamable_http import streamable_http_client
from mcp.server import Server, ServerRequestContext
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import (
    CallToolRequest,
    CallToolRequestParams,
    CallToolResult,
    ListToolsResult,
    PaginatedRequestParams,
    Tool,
)
from referencing import Registry
from starlette.types import ASGIApp, Receive, Scope, Send

from ..application import Runtime
from ..core.contracts import canonical_json
from ..core.errors import CoreError
from ..core.gates import execution_gates, passed
from ..core.state import Actor, Json, RunState
from .policy import Policy

MAX_BYTES = 1024 * 1024
MAX_CALLS = 128


def valid_instance(schema: dict[str, Any], value: object) -> bool:
    # Fail closed on external references: the adapter must never fetch schema URLs.
    return Draft202012Validator(schema, registry=Registry()).is_valid(value)


def failure_code(error: BaseException) -> str:
    if isinstance(error, CoreError):
        return error.code
    if isinstance(error, TimeoutError):
        return "CAPABILITY_TIMEOUT"
    if isinstance(error, BaseExceptionGroup):
        for child in error.exceptions:
            code = failure_code(child)
            if code != "CAPABILITY_DOWNSTREAM_ERROR":
                return code
    return "CAPABILITY_DOWNSTREAM_ERROR"


class Authentication:
    def __init__(self, app: ASGIApp, token: str):
        self.app, self.token = app, token.encode()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = [v for k, v in scope["headers"] if k.lower() == b"authorization"]
        if len(headers) != 1 or not hmac.compare_digest(headers[0], b"Bearer " + self.token):
            await send({"type": "http.response.start", "status": 401, "headers": []})
            await send({"type": "http.response.body", "body": b"Authentication required"})
            return
        await self.app(scope, receive, send)


class Broker:
    def __init__(self, runtime: Runtime, run_id: str, task_id: str, actor: Actor, policy: Policy):
        self.runtime, self.run_id, self.task_id, self.actor, self.policy = (
            runtime,
            run_id,
            task_id,
            actor.copy(),
            policy,
        )
        run = runtime.store.load(run_id)
        self._check_mode(run)
        self.revisions = (run["plan_revision"], run["work_revision"])
        self.session_id = uuid4().hex
        self.expires = monotonic() + policy.session_seconds
        self.revoked = False
        self._check(run)
        task = next(task for task in run["plan"]["tasks"] if task["id"] == task_id)
        names = self._grant_names(task["allowed_tools"])
        if not names <= set(policy.bindings):
            raise CoreError(
                "CAPABILITY_UNBOUND", "Every permitted capability needs a trusted binding"
            )
        self.allowed = frozenset(names)
        self.tools: dict[str, Tool] = {}
        self.audit: list[dict[str, Json]] = []
        self.requests = 0
        self.token = secrets.token_urlsafe(32)
        self._http: httpx2.AsyncClient | None = None
        self._active: set[asyncio.Task[Any]] = set()
        self._admission = asyncio.Lock()

    def _check_mode(self, run: RunState) -> None:
        if run.get("execution") is not None:
            raise CoreError(
                "CAPABILITY_MODE_INVALID", "Managed attempts need a separate lease adapter"
            )

    def _grant_names(self, allowed_tools: list[str]) -> set[str]:
        return set(allowed_tools)

    def _before_dispatch(self, capability: str) -> None:
        """Trusted adapters may persist admission before any downstream effect."""

    def _check(self, run: RunState, capability: str | None = None) -> None:
        if self.revoked or monotonic() >= self.expires:
            raise CoreError("GRANT_REVOKED", "Grant revoked or expired")
        if (
            (run["plan_revision"], run["work_revision"]) != self.revisions
            or run["state"] != "execution"
            or run["task_status"].get(self.task_id) != "running"
            or run["blocking_reports"]
        ):
            raise CoreError("GRANT_STALE", "Task or revision is no longer authorized")
        task = next(t for t in run["plan"]["tasks"] if t["id"] == self.task_id)
        if (
            task["owner_role"] != self.actor["role"]
            or run["task_actors"].get(self.task_id) != self.actor
        ):
            raise CoreError("AUTHORITY_DENIED", "Actor does not own the running task")
        if not all(passed(run, gate) for gate in execution_gates(run, self.task_id)):
            raise CoreError("GATES_BLOCKED", "Current execution gates are missing")
        if capability is not None:
            if capability not in self.allowed:
                raise CoreError("CAPABILITY_DENIED", "Capability not granted")
            human = self.policy.bindings[capability].human_gate
            if human and not passed(run, human):
                raise CoreError("GATES_BLOCKED", "Capability requires an actual human receipt")

    def _event(self, capability: str | None, outcome: str, elapsed: float) -> None:
        self.audit.append(
            {
                "session": self.session_id,
                "run_id": self.run_id,
                "task_id": self.task_id,
                "actor_id": self.actor["id"],
                "plan_revision": self.revisions[0],
                "work_revision": self.revisions[1],
                "policy_sha256": self.policy.digest,
                "capability": capability if capability in self.allowed else "unknown",
                "outcome": outcome,
                "duration_ms": round(elapsed * 1000, 3),
            }
        )

    @asynccontextmanager
    async def _client(self) -> AsyncIterator[Client]:
        assert self._http is not None
        async with asyncio.timeout(self.policy.call_seconds):
            async with Client(
                streamable_http_client(self.policy.gateway_url, http_client=self._http),
                cache=None,
                read_timeout_seconds=self.policy.call_seconds,
            ) as client:
                yield client

    async def _catalog(self, client: Client) -> dict[str, Tool]:
        tools: dict[str, Tool] = {}
        cursor = None
        seen = set()
        for _ in range(32):
            page = await client.list_tools(cursor=cursor)
            for tool in page.tools:
                if tool.name in tools:
                    raise CoreError("CAPABILITY_CATALOG_INVALID", "Duplicate concrete tool")
                tools[tool.name] = tool
            if (
                len(tools) > 1024
                or len(
                    canonical_json(
                        [t.model_dump(mode="json", by_alias=True) for t in tools.values()]
                    )
                )
                > MAX_BYTES
            ):
                raise CoreError("CAPABILITY_CATALOG_INVALID", "Catalog limit exceeded")
            cursor = page.next_cursor
            if cursor is None:
                return tools
            if cursor in seen:
                break
            seen.add(cursor)
        raise CoreError("CAPABILITY_CATALOG_INVALID", "Pagination limit exceeded")

    async def prepare(self) -> None:
        self._check(self.runtime.store.load(self.run_id))
        if self._http is not None:
            return
        token = os.getenv(self.policy.token_env) if self.policy.token_env else None
        if self.policy.token_env and not token:
            raise CoreError("CAPABILITY_CREDENTIAL_MISSING", "Gateway binding is unavailable")
        self._http = httpx2.AsyncClient(
            headers={"Authorization": f"Bearer {token}"} if token else {},
            transport=httpx2.AsyncHTTPTransport(retries=0),
            trust_env=False,
            follow_redirects=False,
            timeout=self.policy.call_seconds,
        )
        try:
            async with self._client() as client:
                catalog = await self._catalog(client)
            for name in self.allowed:
                tool = catalog.get(self.policy.bindings[name].tool)
                if tool is None:
                    raise CoreError(
                        "CAPABILITY_UNAVAILABLE", "An authorized concrete tool is absent"
                    )
                self.tools[name] = tool.model_copy(deep=True)
        except BaseException as error:
            await self._http.aclose()
            self._http = None
            if isinstance(error, (CoreError, asyncio.CancelledError)):
                raise
            raise CoreError("CAPABILITY_PREPARE_FAILED", "Gateway discovery failed") from None

    async def listing(
        self, ctx: ServerRequestContext[Any, Any], params: PaginatedRequestParams | None
    ) -> ListToolsResult:
        try:
            self._check(self.runtime.store.load(self.run_id))
        except CoreError:
            raise MCPError(-32000, "GRANT_UNAVAILABLE") from None
        if params and params.cursor:
            raise MCPError(-32602, "INVALID_CURSOR")
        return ListToolsResult(
            tools=[
                self.tools[name].model_copy(update={"name": name}, deep=True)
                for name in sorted(self.tools)
            ],
            ttl_ms=0,
            cache_scope="private",
        )

    async def call(
        self, ctx: ServerRequestContext[Any, Any], params: CallToolRequestParams
    ) -> CallToolResult:
        started = monotonic()
        outcome = "BROKER_INTERNAL_ERROR"
        current = asyncio.current_task()
        assert current is not None
        self._active.add(current)
        try:
            if self.requests >= MAX_CALLS:
                raise CoreError("CAPABILITY_LIMIT", "Session request limit reached")
            self.requests += 1
            async with self._admission:
                # Fence run mutations through dispatch; replan/repair cannot race admission.
                with self.runtime.store.edit(self.run_id) as run:
                    self._check(run, params.name)
                    if (
                        params.request_state is not None
                        or params.input_responses is not None
                        or params.task is not None
                    ):
                        raise CoreError(
                            "CAPABILITY_DENIED", "Continuations are outside this boundary"
                        )
                    if len(canonical_json(params.arguments or {})) > MAX_BYTES:
                        raise CoreError("CAPABILITY_INPUT_INVALID", "Request exceeds bound")
                    original = self.tools[params.name]
                    if not valid_instance(original.input_schema, params.arguments or {}):
                        raise CoreError(
                            "CAPABILITY_INPUT_INVALID", "Arguments violate bound schema"
                        )
                    async with self._client() as client:
                        catalog = await self._catalog(client)
                        observed = catalog.get(original.name)
                        if observed != original:
                            raise CoreError(
                                "CAPABILITY_CATALOG_CHANGED", "Rebind changed catalog explicitly"
                            )
                        self._before_dispatch(params.name)
                        result = await client.session.send_request(
                            CallToolRequest(
                                params=params.model_copy(update={"name": original.name})
                            ),
                            CallToolResult,
                            request_read_timeout_seconds=self.policy.call_seconds,
                        )
                    if (
                        result.result_type != "complete"
                        or len(canonical_json(result.model_dump(mode="json", by_alias=True)))
                        > MAX_BYTES
                    ):
                        raise CoreError(
                            "CAPABILITY_PROTOCOL_ERROR", "Result exceeds supported contract"
                        )
                    if (
                        not result.is_error
                        and original.output_schema is not None
                        and not valid_instance(original.output_schema, result.structured_content)
                    ):
                        raise CoreError("CAPABILITY_PROTOCOL_ERROR", "Result violates bound schema")
                    outcome = "domain_error" if result.is_error else "success"
                    return result
        except CoreError as error:
            outcome = error.code
            raise MCPError(-32000, outcome) from None
        except asyncio.CancelledError:
            outcome = "cancelled"
            raise
        except TimeoutError:
            outcome = "CAPABILITY_TIMEOUT"
            raise MCPError(-32000, outcome) from None
        except Exception as error:
            outcome = failure_code(error)
            raise MCPError(-32000, outcome) from None
        finally:
            try:
                if len(self.audit) < MAX_CALLS:
                    self._event(params.name, outcome, monotonic() - started)
            finally:
                self._active.discard(current)

    def revoke(self) -> None:
        self.revoked = True

    async def close(self) -> None:
        self.revoke()
        tasks = tuple(t for t in self._active if t is not asyncio.current_task())
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        if self._http is not None:
            await self._http.aclose()
            self._http = None

    def save_audit(self, destination: Path) -> str:
        destination.write_bytes(canonical_json({"schema_version": "1", "events": self.audit}))
        return self.runtime.import_evidence(
            self.run_id,
            destination,
            self.actor,
            "Task capability boundary audit",
        )

    @asynccontextmanager
    async def serve(self, parent: Path) -> AsyncIterator[tuple[Path, Path]]:
        await self.prepare()
        directory = Path(tempfile.mkdtemp(prefix="cap-", dir=parent))
        token_path = directory / "token"
        token_path.write_text(self.token)
        token_path.chmod(0o444)
        socket_path = directory / "mcp.sock"
        listener = socket.socket(socket.AF_UNIX)
        server = None
        task = None
        try:
            listener.bind(str(socket_path))
            # File mounts expose only these leaves; private host parent remains mode 0700.
            socket_path.chmod(0o666)
            listener.listen(32)
            listener.setblocking(False)
            mcp: Server[Any] = Server(
                "task-capabilities", on_list_tools=self.listing, on_call_tool=self.call
            )
            app = Authentication(
                mcp.streamable_http_app(
                    stateless_http=True,
                    json_response=True,
                    max_request_body_size=MAX_BYTES,
                    transport_security=TransportSecuritySettings(
                        allowed_hosts=["localhost", "localhost:*"], allowed_origins=[]
                    ),
                ),
                self.token,
            )
            server = uvicorn.Server(
                uvicorn.Config(
                    app,
                    access_log=False,
                    log_level="critical",
                    limit_concurrency=8,
                    backlog=32,
                    timeout_keep_alive=2,
                )
            )
            task = asyncio.create_task(server.serve(sockets=[listener]))
            for _ in range(200):
                if server.started:
                    break
                if task.done():
                    await task
                    raise CoreError("CAPABILITY_START_FAILED", "Facade could not start")
                await asyncio.sleep(0.01)
            else:
                raise CoreError("CAPABILITY_START_FAILED", "Facade startup timed out")
            yield socket_path, token_path
        finally:
            await self.close()
            if server:
                server.should_exit = True
            if task:
                try:
                    await asyncio.wait_for(task, 5)
                except TimeoutError:
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)
            listener.close()
            socket_path.unlink(missing_ok=True)
            token_path.unlink(missing_ok=True)
            directory.rmdir()
