"""Runtime retry budgets and command failure limits, exercised through real processes."""

import json
import sys
from pathlib import Path

import pytest

from codex_orchestrator.core.errors import CoreError
from codex_orchestrator.core.state import Actor
from codex_orchestrator.execution.service import execution
from tests.helpers import ORCHESTRATOR
from tests.integration.test_execution_v03 import setup_run, specification, write_command


def test_similar_failures_require_analyst_then_replan_without_resetting_identical_plan(
    tmp_path: Path,
) -> None:
    harness, executor, _ = setup_run(tmp_path)
    spec = specification({name: write_command(name) for name in ("T001", "T002", "T003")})
    spec["commands"]["T001"]["argv"] = [sys.executable, "-c", "raise RuntimeError('failure one')"]
    accepted = harness.run["plan"]
    previous_fingerprint = None
    for attempt_number in (1, 2, 3):
        failed = executor.run(harness.run_id, spec, ORCHESTRATOR, "Exercise bounded attempts")
        latest = execution(failed)["attempts"][execution(failed)["latest"]["T001"]]
        failure_id = latest["failure"]
        failure = execution(failed)["failures"][failure_id]
        if previous_fingerprint is not None:
            assert previous_fingerprint == failure["fingerprint"]
        previous_fingerprint = failure["fingerprint"]
        changed = harness.evidence(f"Attempt {attempt_number}: inspect output and alter command")
        if attempt_number == 2:
            with pytest.raises(CoreError, match="FAILURE_ANALYSIS_REQUIRED"):
                executor.retry(
                    harness.run_id,
                    failure_id,
                    "Change command",
                    ORCHESTRATOR,
                    "Try without independent review",
                    [changed],
                )
            executor.classify(
                harness.run_id,
                failure_id,
                "local",
                Actor(id="actual-test-analyst", role="failure-analyst"),
                "Review repeated failure evidence",
                failure["evidence"],
            )
        if attempt_number == 3:
            with pytest.raises(CoreError, match="RETRY_REPLAN_REQUIRED"):
                executor.retry(
                    harness.run_id,
                    failure_id,
                    "Try again",
                    ORCHESTRATOR,
                    "Exhausted architecture assumption",
                    [changed],
                )
            break
        executor.retry(
            harness.run_id,
            failure_id,
            "Alter command implementation",
            ORCHESTRATOR,
            "Authorize bounded changed attempt",
            [changed],
        )
        harness.runtime.transition(
            harness.run_id,
            "execution",
            ORCHESTRATOR,
            "Repair affected task",
            [changed],
            repair_tasks=["T001"],
        )
        spec["commands"]["T001"]["argv"][-1] = f"raise RuntimeError('wording {attempt_number}')"
    assert len(execution(harness.run)["attempts"]) == 5
    harness.move("plan")
    harness.runtime.install_plan(
        harness.run_id,
        accepted,
        ORCHESTRATOR,
        "Try reinstalling identical plan",
        [harness.run["plan_ref"]],
    )
    harness.move("plan_audit")
    harness.approve_plan()
    harness.move("execution")
    with pytest.raises(CoreError, match="RETRY_NOT_AUTHORIZED"):
        executor.run(harness.run_id, spec, ORCHESTRATOR, "Identical plan must not reset budget")
    assert len(execution(harness.run)["attempts"]) == 5


@pytest.mark.parametrize("code", ["CALL_TIMEOUT", "OUTPUT_LIMIT"])
def test_command_limits_produce_infrastructure_evidence(tmp_path: Path, code: str) -> None:
    harness, executor, _ = setup_run(tmp_path)
    spec = specification({name: write_command(name) for name in ("T001", "T002", "T003")})
    if code == "CALL_TIMEOUT":
        spec["commands"]["T001"]["argv"][-1] = "import time; time.sleep(10)"
        spec["commands"]["T001"]["timeout_seconds"] = 0.15
    else:
        spec["commands"]["T001"]["argv"][-1] = "import sys; sys.stdout.write('x' * 2097152)"
    result = executor.run(
        harness.run_id, spec, ORCHESTRATOR, "Bound unsafe command lifetime/output"
    )
    attempt = execution(result)["attempts"][execution(result)["latest"]["T001"]]
    outcome = json.loads(harness.store.path(harness.run_id, attempt["outcome_ref"]).read_text())
    assert outcome["code"] == code
    assert result["state"] == "failure_triage"
    assert result["task_status"]["T002"] == "success"
    assert len(outcome["output"].encode()) <= 1024 * 1024
    log = harness.store.path(harness.run_id, f"outcomes/{attempt['id']}.log")
    assert log.stat().st_size <= 1024 * 1024


def test_corrupt_command_receipt_is_failed_explicitly_without_execution(tmp_path: Path) -> None:
    harness, executor, _ = setup_run(tmp_path)
    spec = specification({name: write_command(name) for name in ("T001", "T002", "T003")})
    with executor.lease(harness.run_id):
        attempt = executor._reserve(harness.run_id, "T001", spec, ORCHESTRATOR)
    receipt = harness.store.path(harness.run_id, f"outcomes/{attempt['id']}.json")
    receipt.parent.mkdir(exist_ok=True)
    receipt.write_text(json.dumps({"exit_code": True, "code": "PROCESS_EXIT", "output": "forged"}))
    result = executor.recover(harness.run_id, ORCHESTRATOR, "Reject malformed persisted outcome")
    failure = execution(result)["failures"][execution(result)["attempts"][attempt["id"]]["failure"]]
    assert failure["code"] == "OUTCOME_INVALID"
    assert result["task_status"]["T001"] == "failed"
    assert not Path(attempt["workspace"]).exists()


@pytest.mark.parametrize("category", [" Safety ", " SECURITY ", " Ambiguous "])
def test_normalized_human_classification_creates_required_gate(
    tmp_path: Path, category: str
) -> None:
    harness, executor, _ = setup_run(tmp_path)
    spec = specification({name: write_command(name) for name in ("T001", "T002", "T003")})
    spec["commands"]["T001"]["argv"][-1] = "raise RuntimeError('classify uncertain impact')"
    failed = executor.run(harness.run_id, spec, ORCHESTRATOR, "Produce classification evidence")
    failure_id = next(iter(execution(failed)["failures"]))
    failure = execution(failed)["failures"][failure_id]
    classified = executor.classify(
        harness.run_id,
        failure_id,
        category,
        Actor(id="independent-reviewer", role="failure-analyst"),
        "Require external decision on failure",
        failure["evidence"],
    )
    gate = f"human:failure:f{failure_id}"
    assert execution(classified)["failures"][failure_id]["category"] == category.strip().casefold()
    assert gate in classified["required_gates"]
    assert gate not in classified["completed_gates"]
    harness.runtime.transition(
        harness.run_id,
        "waiting_for_human",
        ORCHESTRATOR,
        "Wait at actual human gate",
        failure["evidence"],
        wait_gates=[gate],
    )
    assert harness.run["status"] == "waiting"


def test_numeric_failure_id_has_a_valid_automatic_human_gate(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from uuid import UUID

    harness, executor, _ = setup_run(tmp_path)
    spec = specification({name: write_command(name) for name in ("T001", "T002", "T003")})
    with executor.lease(harness.run_id):
        attempt = executor._reserve(harness.run_id, "T001", spec, ORCHESTRATOR)
    receipt = harness.store.path(harness.run_id, f"outcomes/{attempt['id']}.json")
    receipt.parent.mkdir(exist_ok=True)
    receipt.write_text(
        json.dumps({"exit_code": -1, "code": "WRITE_SCOPE_VIOLATION", "output": "test"})
    )
    numeric = UUID("00000000000000000000000000000001")
    with monkeypatch.context() as patch:
        patch.setattr("codex_orchestrator.execution.service.uuid4", lambda: numeric)
        result = executor.recover(
            harness.run_id, ORCHESTRATOR, "Inspect deterministic unsafe output"
        )
    assert f"human:failure:f{numeric.hex}" in result["required_gates"]
    assert execution(result)["failures"][numeric.hex]["route"] == "waiting_for_human"
