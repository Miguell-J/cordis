"""Repair commands must fence failures throughout the affected dependency closure."""

from pathlib import Path

import pytest

from codex_orchestrator.core.errors import CoreError
from codex_orchestrator.execution.service import execution
from tests.helpers import ORCHESTRATOR
from tests.integration.test_execution_v03 import setup_run, specification, write_command


def test_manual_ancestor_repair_cannot_bypass_managed_failed_descendant(tmp_path: Path) -> None:
    harness, executor, _ = setup_run(tmp_path, dependencies=True)
    spec = specification(
        {
            "T001": write_command("T001"),
            "T002": write_command("T002"),
            "T003": "raise RuntimeError('Dependent implementation is broken')",
        }
    )
    failed = executor.run(harness.run_id, spec, ORCHESTRATOR, "Fail actual dependent worker")
    assert failed["state"] == "failure_triage"
    assert failed["task_status"] == {"T001": "success", "T002": "success", "T003": "failed"}
    failure_id = execution(failed)["attempts"][execution(failed)["latest"]["T003"]]["failure"]
    with pytest.raises(CoreError, match="RETRY_NOT_AUTHORIZED"):
        harness.runtime.transition(
            harness.run_id,
            "execution",
            ORCHESTRATOR,
            "Try resetting successful ancestor to erase descendant failure",
            [failed["plan_ref"]],
            repair_tasks=["T001"],
        )
    unchanged = harness.run
    assert unchanged["state"] == "failure_triage"
    assert unchanged["work_revision"] == failed["work_revision"]
    assert unchanged["task_results"] == failed["task_results"]
    assert unchanged["task_status"] == failed["task_status"]
    assert not execution(unchanged)["failures"][failure_id]["retry_authorized"]
    changed = harness.evidence("Fix the dependent command while retaining parent contract")
    executor.retry(
        harness.run_id,
        failure_id,
        "Replace dependent command",
        ORCHESTRATOR,
        "Authorize failed descendant repair",
        [changed],
    )
    repaired = harness.runtime.transition(
        harness.run_id,
        "execution",
        ORCHESTRATOR,
        "Repair ancestor and affected descendant",
        [changed],
        repair_tasks=["T001"],
    )
    assert repaired["task_status"] == {"T001": "pending", "T002": "success", "T003": "pending"}
    assert repaired["task_results"]["T002"] == failed["task_results"]["T002"]
