"""Codex exec JSONL adapter; Codex owns sandbox and tool permission enforcement."""

from __future__ import annotations

import json
import re
import tomllib
from typing import cast

from cordis.core.errors import CoreError
from cordis.providers.base import (
    AgentCapabilities,
    AgentEvent,
    AgentExecution,
    AgentResult,
    cli_prefix,
    executable_available,
)


class CodexProvider:
    name = "codex"
    capabilities = AgentCapabilities()

    def __init__(self, prefix: tuple[str, ...] | None = None) -> None:
        self.prefix = prefix if prefix is not None else cli_prefix("codex")

    def available(self) -> bool:
        return executable_available(self.prefix)

    def command(self, request: AgentExecution) -> list[str]:
        command = [
            *self.prefix,
            "exec",
            "--json",
            "--sandbox",
            "read-only",
            "--ignore-user-config",
            "-c",
            "features.plugins=false",
        ]
        # A read-only filesystem sandbox does not constrain external MCP side effects.
        for directory in (request.cwd.resolve(), *request.cwd.resolve().parents):
            config = directory / ".codex" / "config.toml"
            if not config.is_file():
                continue
            if config.stat().st_size > 1024 * 1024:
                raise CoreError("AGENT_CONFIG", "Project configuration exceeds 1 MiB")
            try:
                document = tomllib.loads(config.read_text(encoding="utf-8"))
            except (ValueError, UnicodeError) as error:
                raise CoreError("AGENT_CONFIG", "Project configuration is invalid") from error
            servers = document.get("mcp_servers", {})
            if not isinstance(servers, dict):
                raise CoreError("AGENT_CONFIG", "Invalid project MCP configuration")
            for name in servers:
                if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", name):
                    raise CoreError("AGENT_CONFIG", "Project MCP key needs manual isolation")
                command += ["-c", f"mcp_servers.{name}.enabled=false"]
        if request.task_mcp is not None:
            executable, arguments = request.task_mcp.command()
            # Replace the entire project MCP map, including inherited server env/settings.
            facade = (
                "mcp_servers={cordis_task={command="
                + json.dumps(executable, ensure_ascii=False)
                + ",args="
                + json.dumps(arguments, ensure_ascii=False)
                + ",enabled=true,enabled_tools="
                + json.dumps(request.task_mcp.tools)
                + ",startup_timeout_sec=30,tool_timeout_sec=300,"
                + 'default_tools_approval_mode="auto"}}'
            )
            command += ["-c", facade]
        if request.model:
            command += ["--model", request.model]
        if request.output_schema:
            command += ["--output-schema", str(request.output_schema.resolve())]
        if request.session and request.session.session_id:
            command += ["resume", request.session.session_id, "-"]
        else:
            command += ["-"]
        return command

    def normalize(self, event: dict[str, object]) -> AgentEvent:
        return AgentEvent(self.name, str(event["type"]), event)

    def result(self, events: list[AgentEvent]) -> AgentResult:
        session_id: str | None = None
        messages: list[str] = []
        usage: dict[str, object] = {}
        completed = False
        for event in events:
            if event.kind in {"turn.failed", "error"}:
                raise CoreError("AGENT_FAILED", "Codex reported a failed turn")
            if event.kind == "thread.started":
                session_id = str(event.data.get("thread_id"))
            if event.kind == "item.completed":
                item = event.data.get("item")
                if isinstance(item, dict) and item.get("type") == "agent_message":
                    messages.append(str(item.get("text", "")))
            if event.kind == "turn.completed":
                completed = True
                raw_usage = event.data.get("usage")
                if isinstance(raw_usage, dict):
                    usage = cast(dict[str, object], raw_usage)
        if not completed:
            raise CoreError("AGENT_INCOMPLETE", "No Codex completion event; no automatic retry")
        return AgentResult(self.name, session_id, "completed", "\n".join(messages), usage, None)
