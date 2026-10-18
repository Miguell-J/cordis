"""Claude print stream-json with read tools and an optional trusted task facade."""

from __future__ import annotations

import math
from typing import cast

from cordis.core.contracts import canonical_json, read_json
from cordis.core.errors import CoreError
from cordis.providers.base import (
    AgentCapabilities,
    AgentEvent,
    AgentExecution,
    AgentResult,
    cli_prefix,
    executable_available,
)


class ClaudeProvider:
    name = "claude"
    capabilities = AgentCapabilities(cost_limit=True)

    def __init__(self, prefix: tuple[str, ...] | None = None) -> None:
        self.prefix = prefix if prefix is not None else cli_prefix("claude")

    def available(self) -> bool:
        return executable_available(self.prefix)

    def command(self, request: AgentExecution) -> list[str]:
        servers: dict[str, object] = {}
        if request.task_mcp is not None:
            executable, arguments = request.task_mcp.command()
            servers["cordis_task"] = {"type": "stdio", "command": executable, "args": arguments}
        command = [
            *self.prefix,
            "--print",
            "--verbose",
            "--output-format",
            "stream-json",
            "--permission-mode",
            "dontAsk",
            "--setting-sources",
            "",
            "--tools",
            "Read,Grep,Glob",
            "--strict-mcp-config",
            "--mcp-config",
            canonical_json({"mcpServers": servers}).decode().strip(),
        ]
        if request.task_mcp is not None:
            command += [
                "--allowedTools",
                ",".join(f"mcp__cordis_task__{tool}" for tool in request.task_mcp.tools),
            ]
        if request.model:
            command += ["--model", request.model]
        if request.max_budget_usd is not None:
            command += ["--max-budget-usd", str(request.max_budget_usd)]
        if request.session and request.session.session_id:
            command += ["--resume", request.session.session_id]
        if request.output_schema:
            command += ["--json-schema", canonical_json(read_json(request.output_schema)).decode()]
        return command

    def normalize(self, event: dict[str, object]) -> AgentEvent:
        return AgentEvent(self.name, str(event["type"]), event)

    def result(self, events: list[AgentEvent]) -> AgentResult:
        results = [event for event in events if event.kind == "result"]
        if not results:
            raise CoreError("AGENT_INCOMPLETE", "No Claude result event; no automatic retry")
        data = results[-1].data
        if data.get("is_error") is True or data.get("subtype") != "success":
            raise CoreError("AGENT_FAILED", "Claude reported a failed result")
        usage = data.get("usage")
        cost = data.get("total_cost_usd")
        measured_cost: float | None = None
        if cost is not None:
            if isinstance(cost, bool) or not isinstance(cost, (float, int)):
                raise CoreError("AGENT_PROTOCOL", "Invalid provider cost measurement")
            try:
                measured_cost = float(cost)
            except (ValueError, OverflowError) as error:
                raise CoreError("AGENT_PROTOCOL", "Invalid provider cost measurement") from error
            if not math.isfinite(measured_cost) or measured_cost < 0:
                raise CoreError("AGENT_PROTOCOL", "Invalid provider cost measurement")
        output = data.get("structured_output", data.get("result", ""))
        return AgentResult(
            self.name,
            str(data["session_id"]) if "session_id" in data else None,
            "completed",
            canonical_json(output).decode() if isinstance(output, dict) else str(output),
            cast(dict[str, object], usage) if isinstance(usage, dict) else {},
            measured_cost,
        )
