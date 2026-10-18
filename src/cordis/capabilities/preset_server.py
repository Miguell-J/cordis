"""One explicitly selected STDIO integration exposed as authenticated local MCP HTTP."""

from __future__ import annotations

import asyncio
import os
import re
import shutil
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, cast

import uvicorn
from mcp import Client, MCPError
from mcp.client.stdio import StdioServerParameters, stdio_client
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
from starlette.types import ASGIApp

from cordis.core.contracts import canonical_json
from cordis.core.errors import CoreError
from cordis.mcp.client import GatewayClient

from .broker import MAX_BYTES, MAX_CALLS, Authentication, valid_instance
from .presets import IntegrationPresets

CALL_SECONDS = 30
SAFE_ENV = frozenset(
    {
        "HOME",
        "USER",
        "LOGNAME",
        "SHELL",
        "PATH",
        "TERM",
        "LANG",
        "LC_ALL",
        "LC_CTYPE",
        "TMPDIR",
        "TMP",
        "TEMP",
        "SYSTEMROOT",
        "WINDIR",
        "USERPROFILE",
        "APPDATA",
        "LOCALAPPDATA",
        "PATHEXT",
        "SSL_CERT_FILE",
        "SSL_CERT_DIR",
        "XDG_CACHE_HOME",
        "UV_CACHE_DIR",
        "NPM_CONFIG_CACHE",
    }
)


def preset_parameters(name: str, project_dir: Path | None) -> StdioServerParameters:
    """Resolve reviewed argv and only the selected service's environment references."""
    presets = IntegrationPresets()
    preset = presets.detail(name)
    if preset["transport"] != "stdio":
        raise CoreError("INTEGRATION_TRANSPORT", "Only STDIO presets need a local adapter")
    project = presets._project(project_dir)
    if preset.get("project_required") and project is None:
        raise CoreError("INTEGRATION_PROJECT", "Selected integration requires a project directory")
    if any(not shutil.which(command) for command in cast(list[str], preset.get("executables", []))):
        raise CoreError("INTEGRATION_PREREQUISITE", "Selected launcher is unavailable")
    command = str(preset["command"])
    if not shutil.which(command):
        raise CoreError("INTEGRATION_PREREQUISITE", "Selected launcher is unavailable")
    if any(not os.environ.get(key) for key in cast(list[str], preset.get("required_env", []))):
        raise CoreError("INTEGRATION_CREDENTIAL", "Selected service environment is unavailable")
    environment = {key: value for key, value in os.environ.items() if key in SAFE_ENV}
    environment.update(
        {
            key: presets._render(value, project)
            for key, value in cast(dict[str, str], preset.get("env", {})).items()
        }
    )
    environment.update(
        {
            key: os.environ[key]
            for key in cast(list[str], preset.get("env_vars", []))
            if key in os.environ
        }
    )
    return StdioServerParameters(
        command=command,
        args=[presets._render(value, project) for value in cast(list[str], preset["args"])],
        env=environment,
        cwd=project,
    )


class PresetServer:
    """Protocol conversion for one trusted server; no routing or retry policy."""

    def __init__(self, parameters: StdioServerParameters, allow_tools: list[str]) -> None:
        if (
            not allow_tools
            or len(allow_tools) > MAX_CALLS
            or len(allow_tools) != len(set(allow_tools))
            or any(not re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]{0,127}", name) for name in allow_tools)
        ):
            raise CoreError("INTEGRATION_GRANT", "Select exact concrete tools explicitly")
        self.parameters = parameters
        self.allowed = frozenset(allow_tools)
        self.client: Client | None = None
        self.tools: dict[str, Tool] = {}
        self.calls = 0
        self._admission = asyncio.Lock()

    async def _catalog(self) -> dict[str, Tool]:
        if self.client is None:
            raise CoreError("INTEGRATION_UNAVAILABLE", "Selected service is unavailable")
        tools: dict[str, Tool] = {}
        cursor = None
        seen: set[str] = set()
        async with asyncio.timeout(CALL_SECONDS):
            for _ in range(32):
                page = await self.client.list_tools(cursor=cursor)
                for tool in page.tools:
                    if tool.name in tools:
                        raise CoreError("INTEGRATION_CATALOG", "Duplicate service tool")
                    tools[tool.name] = tool
                if (
                    len(tools) > 1024
                    or len(
                        canonical_json(
                            [tool.model_dump(mode="json", by_alias=True) for tool in tools.values()]
                        )
                    )
                    > MAX_BYTES
                ):
                    raise CoreError("INTEGRATION_CATALOG", "Service catalog exceeds bound")
                cursor = page.next_cursor
                if cursor is None:
                    break
                if cursor in seen:
                    raise CoreError("INTEGRATION_CATALOG", "Repeated service cursor")
                seen.add(cursor)
            else:
                raise CoreError("INTEGRATION_CATALOG", "Service pagination exceeds bound")
        if not self.allowed <= tools.keys():
            raise CoreError("INTEGRATION_GRANT", "Selected tools are absent from actual service")
        granted = {name: tools[name] for name in sorted(self.allowed)}
        for tool in granted.values():
            GatewayClient.schema_guard(tool.model_dump(mode="json", by_alias=True))
        return granted

    @asynccontextmanager
    async def lifespan(self, server: Server[Any]) -> AsyncIterator[None]:
        # The SDK owns STDIO framing and process-tree cleanup; service stderr is
        # discarded because upstream exceptions may include service credentials.
        with open(os.devnull, "w") as errors:
            try:
                async with Client(
                    stdio_client(self.parameters, errlog=errors),
                    cache=None,
                    read_timeout_seconds=CALL_SECONDS,
                ) as client:
                    self.client = client
                    self.tools = await self._catalog()
                    yield
            finally:
                self.client = None
                self.tools = {}

    async def listing(
        self, ctx: ServerRequestContext[Any, Any], params: PaginatedRequestParams | None
    ) -> ListToolsResult:
        if params and params.cursor:
            raise MCPError(-32602, "INVALID_CURSOR")
        if self.client is None:
            raise MCPError(-32000, "INTEGRATION_UNAVAILABLE")
        return ListToolsResult(tools=list(self.tools.values()), ttl_ms=0, cache_scope="private")

    async def call(
        self, ctx: ServerRequestContext[Any, Any], params: CallToolRequestParams
    ) -> CallToolResult:
        try:
            if (
                params.name not in self.allowed
                or params.request_state is not None
                or params.input_responses is not None
                or params.task is not None
                or self.calls >= MAX_CALLS
                or self._admission.locked()
            ):
                raise CoreError(
                    "INTEGRATION_DENIED", "Request is outside the selected service grant"
                )
            self.calls += 1
            async with self._admission, asyncio.timeout(CALL_SECONDS):
                original = self.tools.get(params.name)
                if (
                    self.client is None
                    or original is None
                    or len(canonical_json(params.arguments or {})) > MAX_BYTES
                    or not valid_instance(original.input_schema, params.arguments or {})
                ):
                    raise CoreError("INTEGRATION_INPUT", "Invalid selected service input")
                current = await self._catalog()
                if current != self.tools:
                    raise CoreError("INTEGRATION_CATALOG", "Selected service catalog changed")
                result = await self.client.session.send_request(
                    CallToolRequest(params=params),
                    CallToolResult,
                    request_read_timeout_seconds=CALL_SECONDS,
                )
                if (
                    result.result_type != "complete"
                    or len(canonical_json(result.model_dump(mode="json", by_alias=True)))
                    > MAX_BYTES
                    or (
                        not result.is_error
                        and original.output_schema is not None
                        and not valid_instance(original.output_schema, result.structured_content)
                    )
                ):
                    raise CoreError("INTEGRATION_PROTOCOL", "Invalid selected service result")
                return result
        except Exception:
            raise MCPError(-32000, "INTEGRATION_CALL_UNAVAILABLE") from None


def create_preset_app(
    name: str,
    project_dir: Path | None,
    allow_tools: list[str],
    token_env: str = "CORDIS_INTEGRATION_TOKEN",
) -> ASGIApp:
    token = os.environ.get(token_env, "")
    if (
        not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", token_env)
        or not 32 <= len(token) <= 256
        or any(ord(character) < 33 or ord(character) > 126 for character in token)
    ):
        raise CoreError("INTEGRATION_AUTH", "Require an explicit adapter bearer credential")
    parameters = preset_parameters(name, project_dir)
    # Never forward the adapter's own bearer, even if an operator chose a service
    # credential variable as its name. Such an overlap is a configuration error.
    if parameters.env is not None and token_env in parameters.env:
        raise CoreError("INTEGRATION_AUTH", "Adapter and service credentials must be separate")
    service = PresetServer(parameters, allow_tools)
    server: Server[Any] = Server(
        "cordis-integration-" + name,
        lifespan=service.lifespan,
        on_list_tools=service.listing,
        on_call_tool=service.call,
    )
    return Authentication(
        server.streamable_http_app(
            stateless_http=True,
            json_response=True,
            max_request_body_size=MAX_BYTES,
            transport_security=TransportSecuritySettings(
                allowed_hosts=["localhost", "localhost:*", "127.0.0.1", "127.0.0.1:*"],
                allowed_origins=[],
            ),
        ),
        token,
    )


async def serve_preset(
    name: str,
    project_dir: Path | None,
    allow_tools: list[str],
    token_env: str = "CORDIS_INTEGRATION_TOKEN",
    port: int = 8790,
) -> None:
    if type(port) is not int or not 1024 <= port <= 65535:
        raise CoreError("INTEGRATION_PORT", "Use an explicit unprivileged listener port")
    app = create_preset_app(name, project_dir, allow_tools, token_env)
    server = uvicorn.Server(
        uvicorn.Config(
            app,
            host="127.0.0.1",
            port=port,
            access_log=False,
            log_level="critical",
            limit_concurrency=8,
            timeout_keep_alive=2,
            timeout_graceful_shutdown=5,
        )
    )
    await server.serve()
    if not server.started:
        raise CoreError("INTEGRATION_START_FAILED", "Selected adapter could not start")
