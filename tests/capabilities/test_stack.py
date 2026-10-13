import os
from pathlib import Path

import pytest

pytest.importorskip("mcp", reason="Install optional mcp extra")

from codex_orchestrator.capabilities.broker import Broker
from codex_orchestrator.capabilities.policy import Policy
from codex_orchestrator.capabilities.sandbox import Sandbox

pytestmark = [
    pytest.mark.capabilities,
    pytest.mark.sandbox,
    pytest.mark.skipif(
        not (os.getenv("CAPABILITY_TEST_IMAGE") and os.getenv("CAPABILITY_STACK_ENDPOINT")),
        reason="Explicit running Stack endpoint and local image",
    ),
]


async def test_actual_mcp_one_scientific_stack_through_isolated_worker(bound):
    broker, harness, state, parent = bound
    source = parent / "real-stack-policy.json"
    import json

    source.write_text(
        json.dumps(
            {
                "schema_version": "1",
                "gateway_url": os.environ["CAPABILITY_STACK_ENDPOINT"],
                "capabilities": {"echo.read": {"tool": "demo.echo"}},
            }
        )
    )
    actual = Broker(harness.runtime, harness.run_id, "T001", broker.actor, Policy.load(source))
    program = Path(__file__).resolve().parents[2] / "examples/capabilities/worker.py"
    outcome = await Sandbox(os.environ["CAPABILITY_TEST_IMAGE"], 30).run(actual, program, parent)
    assert outcome.code == "success" and len(outcome.artifact_refs) == 1
    assert [event["outcome"] for event in actual.audit] == ["success", "CAPABILITY_DENIED"]
    assert state["calls"] == []
