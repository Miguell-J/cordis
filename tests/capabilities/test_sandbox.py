import json
import os
from pathlib import Path

import pytest

pytest.importorskip("mcp", reason="Install optional mcp extra")

from codex_orchestrator.capabilities.sandbox import Sandbox

pytestmark = [
    pytest.mark.capabilities,
    pytest.mark.sandbox,
    pytest.mark.skipif(
        not os.getenv("CAPABILITY_TEST_IMAGE"), reason="Explicit local image for Docker tests"
    ),
]


async def test_actual_docker_boundary_and_artifact_evidence(bound, monkeypatch):
    broker, harness, state, parent = bound
    monkeypatch.setenv("SIBLING_SECRET", "fixture-host-secret")
    program = Path(__file__).resolve().parents[2] / "examples/capabilities/worker.py"
    outcome = await Sandbox(os.environ["CAPABILITY_TEST_IMAGE"], 30).run(broker, program, parent)
    assert outcome.code == "success" and outcome.exit_code == 0
    assert len(outcome.artifact_refs) == 1 and outcome.audit_ref in harness.run["evidence"]
    recorded = json.loads(harness.store.path(harness.run_id, outcome.outcome_ref).read_text())
    assert recorded["container_name"].startswith("capability-")
    assert recorded["artifacts"][0]["path"] == "artifacts/proof.json"
    assert state["calls"] == ["demo.echo"]
    # Proof is untrusted until verified by this independent acceptance assertion.
    reference = outcome.artifact_refs[0]
    result = json.loads(harness.store.path(harness.run_id, reference).read_text())
    assert result == {
        "allowed": True,
        "denied": True,
        "direct_gateway_blocked": True,
        "host_credentials_absent": True,
        "non_root": True,
    }
    assert harness.run["task_status"]["T001"] == "running"
    assert harness.run["state"] == "execution"


@pytest.mark.parametrize(
    "code",
    [
        "import os; os.symlink('/etc/passwd','leak')",
        "import os; os.mkfifo('pipe')",
        "from pathlib import Path; Path('huge').write_bytes(b'x'*2097152)",
    ],
)
async def test_worker_special_files_and_unbounded_outputs_do_not_reach_host(bound, code):
    broker, harness, state, parent = bound
    program = parent / "invalid.py"
    program.write_text(code)
    outcome = await Sandbox(os.environ["CAPABILITY_TEST_IMAGE"], 10).run(broker, program, parent)
    assert outcome.code == "SANDBOX_PROCESS_FAILED" and not outcome.artifact_refs
    assert state["calls"] == []
    assert broker.revoked


async def test_unconfirmed_cleanup_cannot_report_success(bound, monkeypatch):
    broker, harness, state, parent = bound
    sandbox = Sandbox(os.environ["CAPABILITY_TEST_IMAGE"], 30)

    async def unconfirmed(name):
        return False

    monkeypatch.setattr(sandbox, "_remove", unconfirmed)
    program = Path(__file__).resolve().parents[2] / "examples/capabilities/worker.py"
    outcome = await sandbox.run(broker, program, parent)
    assert outcome.code == "SANDBOX_CLEANUP_FAILED"
    assert not outcome.artifact_refs and broker.revoked and broker._http is None
