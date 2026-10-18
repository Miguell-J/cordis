"""Provider-neutral external execution contracts, without model capability guesses."""

from __future__ import annotations

import asyncio
import json
import math
import os
import re
import shutil
import signal
import stat
import sys
from collections.abc import AsyncIterator, Mapping
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from cordis.core.contracts import canonical_json
from cordis.core.errors import CoreError


@dataclass(frozen=True)
class AgentCapabilities:
    streaming: bool = True
    resume: bool = True
    structured_output: bool = True
    cost_limit: bool = False
    # These describe this conservative adapter, not the model or its full CLI.
    read_only: bool = True
    interactive_approval: bool = False


@dataclass(frozen=True)
class AgentSession:
    provider: str
    session_id: str | None = None


@dataclass(frozen=True)
class TaskMCPFacade:
    """Trusted worker-created, attempt-scoped facade; never a downstream config."""

    socket_path: Path
    token_path: Path
    tools: tuple[str, ...]

    def command(self) -> tuple[str, list[str]]:
        return sys.executable, [
            "-m",
            "cordis.capabilities.bridge",
            "--socket",
            str(self.socket_path),
            "--token-path",
            str(self.token_path),
        ]


@dataclass(frozen=True)
class AgentExecution:
    prompt: str
    cwd: Path
    session: AgentSession | None = None
    model: str | None = None
    timeout_seconds: float = 300
    max_output_bytes: int = 4 * 1024 * 1024
    max_budget_usd: float | None = None
    depth: int = 0
    max_depth: int = 1
    delegated: bool = False
    output_schema: Path | None = None
    # Trusted outer adapters only; standalone provider commands expose no flag for this.
    managed_lease_fd: int | None = None
    task_mcp: TaskMCPFacade | None = None
    # Environment names, not values, supplied only by the trusted managed worker.
    blocked_env: tuple[str, ...] = ()


@dataclass(frozen=True)
class AgentEvent:
    provider: str
    kind: str
    data: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class AgentResult:
    provider: str
    session_id: str | None
    status: str
    output: str
    usage: Mapping[str, object]
    cost_usd: float | None
    # Provider output is untrusted; this never approves a Cordis completion gate.
    validated: bool = False


class AgentProvider(Protocol):
    name: str
    capabilities: AgentCapabilities

    def available(self) -> bool: ...
    def command(self, request: AgentExecution) -> list[str]: ...
    def normalize(self, event: dict[str, object]) -> AgentEvent: ...
    def result(self, events: list[AgentEvent]) -> AgentResult: ...


def validate_request(provider: AgentProvider, request: AgentExecution) -> None:
    if request.task_mcp is not None:
        if request.managed_lease_fd is None or os.name != "posix":
            raise CoreError("AGENT_MCP_BINDING", "A task facade requires an actual managed lease")
        try:
            if not stat.S_ISREG(os.fstat(request.managed_lease_fd).st_mode):
                raise OSError("Invalid managed lease")
            if not stat.S_ISSOCK(request.task_mcp.socket_path.lstat().st_mode):
                raise OSError("Invalid facade socket")
            if not stat.S_ISREG(request.task_mcp.token_path.lstat().st_mode):
                raise OSError("Invalid facade credential file")
        except OSError as error:
            raise CoreError("AGENT_MCP_BINDING", "Managed facade is unavailable") from error
        if not request.task_mcp.tools or any(
            not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,63}", name)
            for name in request.task_mcp.tools
        ):
            raise CoreError("AGENT_MCP_BINDING", "Facade tools require explicit native-safe names")
    if request.model is not None and (not request.model.strip() or "\x00" in request.model):
        raise CoreError(
            "AGENT_REQUEST_INVALID", "Model must be a nonempty CLI argument without NUL"
        )
    if not request.cwd.is_dir() or not request.prompt.strip():
        raise CoreError("AGENT_REQUEST_INVALID", "A working directory and prompt are required")
    if len(request.prompt.encode()) > 1024 * 1024:
        raise CoreError("AGENT_REQUEST_INVALID", "Prompt exceeds 1 MiB")
    if not math.isfinite(request.timeout_seconds) or not 0 < request.timeout_seconds <= 3600:
        raise CoreError("AGENT_REQUEST_INVALID", "Timeout must be in (0, 3600]")
    if not 1024 <= request.max_output_bytes <= 16 * 1024 * 1024:
        raise CoreError("AGENT_REQUEST_INVALID", "Output limit must be 1 KiB to 16 MiB")
    try:
        depth = int(os.environ.get("CORDIS_AGENT_DEPTH", "0"))
    except ValueError as error:
        raise CoreError("AGENT_RECURSION", "Invalid inherited delegation depth") from error
    if not 0 <= request.max_depth <= 8 or min(request.depth, depth) < 0:
        raise CoreError("AGENT_RECURSION", "Invalid depth limit")
    if max(request.depth, depth) >= request.max_depth:
        raise CoreError("AGENT_RECURSION", "Delegation depth exhausted")
    current = os.environ.get("CORDIS_CURRENT_PROVIDER")
    current = current or ("claude" if os.environ.get("CLAUDECODE") else None)
    current = current or ("codex" if os.environ.get("CODEX_THREAD_ID") else None)
    if current == provider.name and not request.delegated:
        raise CoreError("AGENT_RECURSION", "Same-provider launch requires explicit delegation")
    if request.max_budget_usd is not None:
        if not math.isfinite(request.max_budget_usd) or request.max_budget_usd <= 0:
            raise CoreError("AGENT_REQUEST_INVALID", "Cost budget must be positive and finite")
        if not provider.capabilities.cost_limit:
            raise CoreError("AGENT_CAPABILITY", "Provider does not enforce a dollar budget")
    if request.session and request.session.provider != provider.name:
        raise CoreError("AGENT_SESSION", "Sessions cannot cross providers")
    if request.session and request.session.session_id:
        from uuid import UUID

        try:
            UUID(request.session.session_id)
        except ValueError as error:
            raise CoreError("AGENT_SESSION", "Session ID must be a UUID") from error
    if request.output_schema and not request.output_schema.is_file():
        raise CoreError("AGENT_REQUEST_INVALID", "Output schema must be a local file")
    if request.managed_lease_fd is not None:
        context = os.environ.get("CORDIS_TASK_CONTEXT_FILE", "")
        descriptor = request.managed_lease_fd
        if (
            os.name != "posix"
            or type(descriptor) is not int
            or descriptor < 0
            or os.environ.get("CORDIS_EXECUTION_LEASE_FD") != str(descriptor)
            or not context
            or not Path(context).is_absolute()
            or Path(context).is_symlink()
            or not Path(context).is_file()
        ):
            raise CoreError(
                "AGENT_MANAGED_CONTEXT", "Managed execution requires actual context/lease"
            )
        try:
            if not stat.S_ISREG(os.fstat(descriptor).st_mode):
                raise OSError("Lease must be a regular file")
        except OSError as error:
            raise CoreError(
                "AGENT_MANAGED_CONTEXT", "Managed lease descriptor is invalid"
            ) from error


class Cancellation:
    """Cancellation is cooperative at the controller and terminates the process tree."""

    def __init__(self) -> None:
        self.event = asyncio.Event()

    def cancel(self) -> None:
        self.event.set()


def _close_pipes(process: asyncio.subprocess.Process) -> None:
    if process.stdin:
        process.stdin.close()
    # StreamReader has no public close API. Close its subprocess pipe transport so
    # descendants retaining stdout/stderr cannot keep Process.wait() pending forever.
    for reader in (process.stdout, process.stderr):
        transport = getattr(reader, "_transport", None)
        if transport is not None:
            transport.close()


async def terminate(process: asyncio.subprocess.Process, *, managed: bool = False) -> None:
    if os.name == "nt" and process.returncode is None:
        killer = await asyncio.create_subprocess_exec(
            "taskkill",
            "/PID",
            str(process.pid),
            "/T",
            "/F",
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        async with asyncio.timeout(5):
            await killer.wait()
    elif os.name != "nt" and not managed:
        # The standalone child owns a new process group, even after its leader exits.
        with suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
    if process.returncode is None:
        with suppress(ProcessLookupError):
            process.kill()
    # Managed children share the trusted worker's group: never killpg that group.
    # The outer supervisor kills it after the worker returns. Closing pipes here
    # lets that return happen even when a provider grandchild inherited the pipes.
    _close_pipes(process)
    try:
        async with asyncio.timeout(5):
            await process.wait()
    except TimeoutError as error:
        raise CoreError(
            "AGENT_CLEANUP_FAILED", "Agent child did not terminate within cleanup bound"
        ) from error


def child_environment(provider: str, request: AgentExecution) -> dict[str, str]:
    """Preserve legacy invocations; new governed sessions forward only named runtime inputs."""
    if request.task_mcp is None:
        return dict(os.environ)
    platform = {
        "HOME",
        "USER",
        "LOGNAME",
        "PATH",
        "SHELL",
        "TMPDIR",
        "TMP",
        "TEMP",
        "LANG",
        "LC_ALL",
        "LC_CTYPE",
        "SYSTEMROOT",
        "WINDIR",
        "APPDATA",
        "LOCALAPPDATA",
        "PROGRAMDATA",
        "PATHEXT",
        "USERPROFILE",
        "HOMEDRIVE",
        "HOMEPATH",
        "XDG_CONFIG_HOME",
        "XDG_CACHE_HOME",
        "XDG_STATE_HOME",
        "XDG_RUNTIME_DIR",
        "SSL_CERT_FILE",
        "SSL_CERT_DIR",
        "NODE_EXTRA_CA_CERTS",
        "REQUESTS_CA_BUNDLE",
        "HTTPS_PROXY",
        "HTTP_PROXY",
        "ALL_PROXY",
        "NO_PROXY",
        "https_proxy",
        "http_proxy",
        "all_proxy",
        "no_proxy",
        "CORDIS_CURRENT_PROVIDER",
        "CORDIS_AGENT_DEPTH",
    }
    authentication = {
        "codex": {
            "CODEX_HOME",
            "OPENAI_API_KEY",
            "CODEX_API_KEY",
            "OPENAI_BASE_URL",
            "OPENAI_ORG_ID",
            "OPENAI_PROJECT_ID",
        },
        "claude": {
            "CLAUDE_CONFIG_DIR",
            "ANTHROPIC_API_KEY",
            "ANTHROPIC_AUTH_TOKEN",
            "ANTHROPIC_BASE_URL",
            "CLAUDE_CODE_OAUTH_TOKEN",
        },
    }
    allowed = platform | authentication.get(provider, set())
    return {
        name: value
        for name, value in os.environ.items()
        if name in allowed and name not in request.blocked_env
    }


async def stream(
    provider: AgentProvider, request: AgentExecution, cancellation: Cancellation | None = None
) -> AsyncIterator[AgentEvent]:
    validate_request(provider, request)
    if not provider.available():
        raise CoreError("AGENT_UNAVAILABLE", f"{provider.name} executable unavailable")
    environment = child_environment(provider.name, request)
    managed = request.managed_lease_fd is not None
    if not managed:
        environment.pop("CORDIS_TASK_CONTEXT_FILE", None)
        environment.pop("CORDIS_EXECUTION_LEASE_FD", None)
    environment["CORDIS_CURRENT_PROVIDER"] = provider.name
    environment["CORDIS_AGENT_DEPTH"] = str(
        max(request.depth, int(environment.get("CORDIS_AGENT_DEPTH", "0"))) + 1
    )
    process = await asyncio.create_subprocess_exec(
        *provider.command(request),
        cwd=request.cwd,
        env=environment,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        start_new_session=os.name != "nt" and not managed,
        pass_fds=(request.managed_lease_fd,) if request.managed_lease_fd is not None else (),
        limit=1024 * 1024,
    )
    assert process.stdin and process.stdout and process.stderr
    total = 0

    async def discard_stderr() -> None:
        nonlocal total
        assert process.stderr
        while chunk := await process.stderr.read(8192):
            total += len(chunk)
            if total > request.max_output_bytes:
                raise CoreError("AGENT_OUTPUT_LIMIT", "Agent output exceeds configured bound")

    async def write_prompt() -> None:
        assert process.stdin
        try:
            process.stdin.write(request.prompt.encode())
            await process.stdin.drain()
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            process.stdin.close()

    async def watch_cancel() -> None:
        if cancellation:
            await cancellation.event.wait()
            await terminate(process, managed=managed)

    stderr_task = asyncio.create_task(discard_stderr())
    prompt_task = asyncio.create_task(write_prompt())
    cancel_task = asyncio.create_task(watch_cancel())
    try:
        async with asyncio.timeout(request.timeout_seconds):
            while True:
                if stderr_task.done():
                    await stderr_task
                line = await process.stdout.readline()
                if not line:
                    break
                total += len(line)
                if total > request.max_output_bytes:
                    await terminate(process, managed=managed)
                    raise CoreError("AGENT_OUTPUT_LIMIT", "Agent output exceeds configured bound")
                try:
                    event = json.loads(line)
                except (ValueError, UnicodeError) as error:
                    raise CoreError("AGENT_PROTOCOL", "Agent emitted invalid JSONL") from error
                if not isinstance(event, dict) or not isinstance(event.get("type"), str):
                    raise CoreError("AGENT_PROTOCOL", "Expected a typed structured event")
                canonical_json(event)
                yield provider.normalize(event)
            await process.wait()
            await stderr_task
            if cancellation and cancellation.event.is_set():
                raise CoreError("AGENT_CANCELLED", "Agent execution cancelled; no automatic retry")
            if process.returncode != 0:
                raise CoreError("AGENT_FAILED", "Agent exited unsuccessfully; no automatic retry")
    except TimeoutError as error:
        raise CoreError("AGENT_TIMEOUT", "Agent timed out; outcome may be uncertain") from error
    except ValueError as error:
        raise CoreError("AGENT_PROTOCOL", "Agent event exceeded line limit") from error
    finally:
        try:
            await terminate(process, managed=managed)
        finally:
            pending = (stderr_task, prompt_task, cancel_task)
            for task in pending:
                task.cancel()
            _, unfinished = await asyncio.wait(pending, timeout=5)
            if unfinished:
                raise CoreError("AGENT_CLEANUP_FAILED", "Agent stream cleanup exceeded its bound")
            # Retrieve completed task exceptions without leaking stderr or prompts.
            await asyncio.gather(*pending, return_exceptions=True)


def executable_available(prefix: tuple[str, ...]) -> bool:
    resolved = shutil.which(prefix[0]) if prefix else None
    return bool(resolved and Path(resolved).suffix.casefold() not in {".cmd", ".bat", ".ps1"})


def cli_prefix(name: str) -> tuple[str, ...]:
    """Resolve Codex's npm wrapper without invoking a Windows command shell."""
    resolved = shutil.which(name)
    if os.name == "nt" and name == "codex" and resolved:
        script = Path(resolved).parent / "node_modules" / "@openai" / "codex" / "bin" / "codex.js"
        node = shutil.which("node")
        if script.is_file() and node:
            return node, str(script)
    return (name,)
