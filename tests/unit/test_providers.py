"""Exercise both structured protocols with actual child processes, without model billing."""

import asyncio
import json
import sys
from pathlib import Path

import pytest

from cordis.core.errors import CoreError
from cordis.providers.base import (
    AgentEvent,
    AgentExecution,
    AgentSession,
    Cancellation,
    stream,
    validate_request,
)
from cordis.providers.claude import ClaudeProvider
from cordis.providers.codex import CodexProvider
from cordis.providers.service import Providers


def fixture_provider(tmp_path: Path, provider: str, content: str) -> CodexProvider | ClaudeProvider:
    script = tmp_path / "fake_cli.py"
    script.write_text(content, encoding="utf-8")
    adapter = CodexProvider if provider == "codex" else ClaudeProvider
    return adapter((sys.executable, str(script)))


@pytest.mark.parametrize("name", ["codex", "claude"])
def test_actual_process_normalizes_sessions_results_usage_and_unknown_events(
    tmp_path: Path, name: str
) -> None:
    session_id = "00000000-0000-4000-8000-000000000001"
    events = (
        [
            {"type": "thread.started", "thread_id": session_id},
            {"type": "new_optional_event", "value": 7},
            {"type": "item.completed", "item": {"type": "agent_message", "text": "inspected"}},
            {"type": "turn.completed", "usage": {"input_tokens": 10, "output_tokens": 2}},
        ]
        if name == "codex"
        else [
            {"type": "system", "session_id": session_id},
            {
                "type": "result",
                "session_id": session_id,
                "subtype": "success",
                "is_error": False,
                "result": "inspected",
                "total_cost_usd": 0.01,
                "usage": {"input_tokens": 10, "output_tokens": 2},
            },
        ]
    )
    script = "import sys\nassert sys.stdin.read() == 'inspect only'\n"
    script += (
        "import json\nfor event in " + repr(events) + ": print(json.dumps(event), flush=True)\n"
    )
    provider = fixture_provider(tmp_path, name, script)
    result = asyncio.run(
        Providers([provider]).run(
            AgentExecution("inspect only", tmp_path, delegated=True),
            preferred=name,
        )
    )
    assert result.output == "inspected"
    assert result.session_id == session_id
    assert result.usage["input_tokens"] == 10
    assert result.validated is False
    assert result.cost_usd == (0.01 if name == "claude" else None)


def test_provider_commands_have_distinct_permission_and_resume_models(tmp_path: Path) -> None:
    schema = tmp_path / "schema.json"
    schema.write_text('{"type":"object"}')
    session_id = "00000000-0000-4000-8000-000000000001"
    codex = CodexProvider().command(
        AgentExecution(
            "inspect",
            tmp_path,
            AgentSession("codex", session_id),
            output_schema=schema,
        )
    )
    assert codex[codex.index("--sandbox") + 1] == "read-only"
    assert codex[-3:] == ["resume", session_id, "-"]
    assert "inspect" not in codex
    claude = ClaudeProvider().command(AgentExecution("inspect", tmp_path, max_budget_usd=0.5))
    assert "--strict-mcp-config" in claude
    assert claude[claude.index("--tools") + 1] == "Read,Grep,Glob"
    assert claude[claude.index("--permission-mode") + 1] == "dontAsk"
    assert "--max-budget-usd" in claude
    assert "bypassPermissions" not in claude


def test_recursion_and_budget_fail_closed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORDIS_CURRENT_PROVIDER", "codex")
    with pytest.raises(CoreError, match="AGENT_RECURSION"):
        validate_request(CodexProvider(), AgentExecution("inspect", tmp_path))
    validate_request(CodexProvider(), AgentExecution("inspect", tmp_path, delegated=True))
    monkeypatch.setenv("CORDIS_AGENT_DEPTH", "1")
    with pytest.raises(CoreError, match="AGENT_RECURSION"):
        validate_request(ClaudeProvider(), AgentExecution("inspect", tmp_path, delegated=True))
    monkeypatch.setenv("CORDIS_AGENT_DEPTH", "0")
    with pytest.raises(CoreError, match="AGENT_CAPABILITY"):
        validate_request(
            CodexProvider(), AgentExecution("inspect", tmp_path, delegated=True, max_budget_usd=1)
        )


@pytest.mark.parametrize(
    "script,code",
    [
        ("import sys\nsys.stdin.read()\nprint('not-json')", "AGENT_PROTOCOL"),
        ("import sys\nsys.stdin.read()\nsys.exit(3)", "AGENT_FAILED"),
        ('import sys\nsys.stdin.read()\nprint(\'{"type":"unknown"}\')', "AGENT_INCOMPLETE"),
    ],
)
def test_failed_or_uncertain_outcomes_are_not_retried(
    tmp_path: Path, script: str, code: str
) -> None:
    provider = fixture_provider(tmp_path, "codex", script)
    with pytest.raises(CoreError, match=code):
        asyncio.run(
            Providers([provider]).run(
                AgentExecution("inspect", tmp_path, delegated=True),
                preferred="codex",
            )
        )


def test_timeout_and_cancellation_terminate_actual_children(tmp_path: Path) -> None:
    provider = fixture_provider(tmp_path, "codex", "import time\ntime.sleep(30)")
    with pytest.raises(CoreError, match="AGENT_TIMEOUT"):
        asyncio.run(
            Providers([provider]).run(
                AgentExecution("inspect", tmp_path, timeout_seconds=0.1, delegated=True),
                preferred="codex",
            )
        )

    async def cancel_run() -> None:
        token = Cancellation()
        asyncio.get_running_loop().call_later(0.1, token.cancel)
        with pytest.raises(CoreError, match="AGENT_CANCELLED"):
            async for _ in stream(
                provider, AgentExecution("inspect", tmp_path, delegated=True), token
            ):
                pass

    asyncio.run(cancel_run())


def test_output_limit_is_enforced(tmp_path: Path) -> None:
    event = json.dumps({"type": "optional", "value": "x" * 2048})
    provider = fixture_provider(tmp_path, "codex", "print(" + repr(event) + ")")
    with pytest.raises(CoreError, match="AGENT_OUTPUT_LIMIT"):
        asyncio.run(
            Providers([provider]).run(
                AgentExecution("inspect", tmp_path, max_output_bytes=1024, delegated=True),
                preferred="codex",
            )
        )


def test_codex_does_not_inherit_mcp_side_effects(tmp_path: Path) -> None:
    config = tmp_path / ".codex" / "config.toml"
    config.parent.mkdir()
    config.write_text('[mcp_servers.mutable]\ncommand = "never-start-this"\n')
    command = CodexProvider().command(AgentExecution("inspect", tmp_path))
    assert "--ignore-user-config" in command
    assert "features.plugins=false" in command
    assert "mcp_servers.mutable.enabled=false" in command
    assert "never-start-this" not in command


@pytest.mark.parametrize("cost", [10**1000, float("inf"), float("nan"), -1, True, "0.1"])
def test_invalid_provider_cost_is_a_stable_protocol_error(cost):
    event = AgentEvent(
        "claude",
        "result",
        {"subtype": "success", "is_error": False, "result": "proposal", "total_cost_usd": cost},
    )
    with pytest.raises(CoreError, match="AGENT_PROTOCOL"):
        ClaudeProvider().result([event])


def test_model_nul_is_rejected_before_process_launch(tmp_path):
    with pytest.raises(CoreError, match="AGENT_REQUEST_INVALID"):
        validate_request(CodexProvider(), AgentExecution("inspect", tmp_path, model="bad\x00model"))
