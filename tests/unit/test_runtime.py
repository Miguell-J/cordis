"""Application guards exercised through real, revisioned filesystem state."""

from copy import deepcopy
from pathlib import Path

import pytest

from codex_orchestrator.application import Runtime
from codex_orchestrator.core.errors import CoreError
from codex_orchestrator.core.gates import evaluate
from codex_orchestrator.core.state import Actor
from codex_orchestrator.storage import RunStore
from tests.helpers import AUDITOR, HUMAN, ORCHESTRATOR, VALIDATOR, RunHarness, plan, task


def test_legal_transition_is_auditable_and_survives_reload(harness: RunHarness) -> None:
    before = harness.run
    harness.move("intake")
    reloaded = RunStore(harness.store.root).load(harness.run_id)
    event = reloaded["history"][-1]
    assert event["from_state"] == "start"
    assert event["to_state"] == "intake"
    assert event["reason"] == "Recorded stage event: intake"
    assert event["actor"] == ORCHESTRATOR
    assert event["evidence"] == [before["plan_ref"]]
    assert before["updated_at"] <= event["timestamp"] == reloaded["updated_at"]


@pytest.mark.parametrize("target", ["done", "execution", "global_audit", "start"])
def test_illegal_transition_leaves_persisted_state_unchanged(
    harness: RunHarness,
    target: str,
) -> None:
    before = harness.run
    with pytest.raises(CoreError, match="TRANSITION_INVALID"):
        harness.move(target)
    assert harness.run == before


def test_orchestrator_identity_and_nonempty_reason_are_enforced(harness: RunHarness) -> None:
    with pytest.raises(CoreError, match="AUTHORITY_DENIED"):
        harness.runtime.transition(
            harness.run_id,
            "intake",
            Actor(id="other", role="orchestrator"),
            "advance",
            [],
        )
    with pytest.raises(CoreError, match="REASON_REQUIRED"):
        harness.runtime.transition(harness.run_id, "intake", ORCHESTRATOR, "  ", [])
    assert harness.run["state"] == "start"


def test_absent_plan_gate_blocks_execution(harness: RunHarness) -> None:
    harness.to_plan_audit()
    with pytest.raises(CoreError, match="GATES_BLOCKED.*plan_audit"):
        harness.move("execution")
    evaluation = evaluate(harness.run)
    assert "plan_audit" in evaluation.missing
    assert not evaluation.completion_eligible


def test_done_requires_final_audit_even_after_validated_work(harness: RunHarness) -> None:
    harness.to_global_audit()
    before = harness.run
    with pytest.raises(CoreError, match="COMPLETION_BLOCKED.*global_audit"):
        harness.move("done")
    assert harness.run == before
    harness.final_audit()
    assert evaluate(harness.run).completion_eligible
    harness.move("done")
    assert harness.run["status"] == "completed"


def test_dependency_and_owner_guards_block_task_start(tmp_path: Path) -> None:
    h = RunHarness(tmp_path, plan(tasks=[task("T001"), task("T002", "T001")]))
    h.to_execution()
    actor = Actor(id="worker-T002", role="worker")
    with pytest.raises(CoreError, match="TASK_BLOCKED"):
        h.runtime.start_task(h.run_id, "T002", actor, "Dependencies not yet done")
    with pytest.raises(CoreError, match="AUTHORITY_DENIED"):
        h.runtime.start_task(h.run_id, "T001", VALIDATOR, "Wrong owner role")
    assert h.runtime.inspect(h.run_id)["startable"] == ["T001"]
    h.complete_task("T001")
    assert h.runtime.inspect(h.run_id)["startable"] == ["T002"]


def test_claimed_success_requires_registered_evidence_and_artifacts(harness: RunHarness) -> None:
    harness.to_execution()
    actor = Actor(id="worker-T001", role="worker")
    harness.runtime.start_task(harness.run_id, "T001", actor, "Start task")
    document = harness.task_document("T001")
    document["evidence"] = ["evidence/not-imported.txt"]
    with pytest.raises(CoreError, match="EVIDENCE_MISSING"):
        harness.runtime.record_task(harness.run_id, document, actor, "Unsupported claim")
    document["evidence"] = document["artifacts"]
    document["artifacts"] = []
    with pytest.raises(CoreError, match="EVIDENCE_REQUIRED"):
        harness.runtime.record_task(harness.run_id, document, actor, "Missing deliverable")
    document["artifacts"] = document["evidence"]
    document["unresolved"] = ["The reference value does not match"]
    with pytest.raises(CoreError, match="TASK_UNRESOLVED"):
        harness.runtime.record_task(harness.run_id, document, actor, "Contradictory success")
    assert harness.run["task_status"]["T001"] == "running"


def test_result_cannot_be_submitted_by_another_worker(harness: RunHarness) -> None:
    harness.to_execution()
    actor = Actor(id="worker-T001", role="worker")
    harness.runtime.start_task(harness.run_id, "T001", actor, "Start task")
    with pytest.raises(CoreError, match="AUTHORITY_DENIED"):
        harness.runtime.record_task(
            harness.run_id,
            harness.task_document("T001"),
            Actor(id="impostor", role="worker"),
            "Attempt to claim another worker's task",
        )


def test_orchestrator_cannot_change_role_to_audit_own_plan(harness: RunHarness) -> None:
    harness.to_plan_audit()
    with pytest.raises(CoreError, match="AUDIT_NOT_INDEPENDENT"):
        harness.runtime.record_report(
            harness.run_id,
            "plan_audit",
            harness.audit_document(),
            Actor(id=ORCHESTRATOR["id"], role="auditor"),
            "Self audit",
        )


def test_plan_reviewer_cannot_later_become_execution_worker(harness: RunHarness) -> None:
    harness.to_execution()
    with pytest.raises(CoreError, match="AUDIT_NOT_INDEPENDENT"):
        harness.runtime.start_task(
            harness.run_id,
            "T001",
            Actor(id=AUDITOR["id"], role="worker"),
            "Reviewer executes",
        )


def test_contributor_cannot_change_role_to_validate_own_work(harness: RunHarness) -> None:
    harness.to_execution()
    harness.finish_tasks()
    harness.integrate()
    harness.move("validation")
    with pytest.raises(CoreError, match="AUDIT_NOT_INDEPENDENT"):
        harness.runtime.record_report(
            harness.run_id,
            "validation",
            harness.validation_document(),
            Actor(id="worker-T001", role="tester"),
            "Worker validates own output",
        )


@pytest.mark.parametrize(
    "finding", [{"severity": "high"}, {"severity": "critical"}, {"blocking": True}]
)
def test_positive_report_with_blocking_finding_is_a_failed_gate(
    harness: RunHarness,
    finding: dict[str, object],
) -> None:
    harness.to_execution()
    harness.finish_tasks()
    harness.integrate()
    harness.move("validation")
    report = harness.validation_document()
    report["findings"] = [finding]
    harness.runtime.record_report(
        harness.run_id, "validation", report, VALIDATOR, "Found a blocker"
    )
    assert harness.run["gates"]["validation"]["status"] == "fail"
    assert harness.run["blocking_reports"]
    with pytest.raises(CoreError, match="GATES_BLOCKED"):
        harness.move("global_audit")


def test_rejected_plan_requires_repair_loop_before_approval_can_progress(
    harness: RunHarness,
) -> None:
    harness.to_plan_audit()
    report = harness.audit_document()
    report["disposition"] = "reject"
    harness.runtime.record_report(
        harness.run_id, "plan_audit", report, AUDITOR, "Plan omits criterion"
    )
    harness.approve_plan()
    with pytest.raises(CoreError, match="GATES_BLOCKED"):
        harness.move("execution")
    harness.move("plan")
    harness.move("plan_audit")
    harness.approve_plan()
    harness.move("execution")
    assert not harness.run["blocking_reports"]


def test_validation_check_gates_cannot_be_implicitly_satisfied(harness: RunHarness) -> None:
    harness.to_execution()
    harness.finish_tasks()
    harness.integrate()
    harness.move("validation")
    report = harness.validation_document()
    report["checks"] = ["unrelated-check"]
    harness.runtime.record_report(harness.run_id, "validation", report, VALIDATOR, "Partial review")
    assert "unit" in evaluate(harness.run).missing
    with pytest.raises(CoreError, match="GATES_BLOCKED.*unit"):
        harness.move("global_audit")


@pytest.mark.parametrize("blocking", [False, True])
def test_needs_human_cannot_be_erased_by_repair(harness: RunHarness, blocking: bool) -> None:
    harness.to_plan_audit()
    report = harness.audit_document()
    report["disposition"] = "needs-human"
    if blocking:
        report["blocking_issues"] = ["Ambiguous owner decision"]
        report["findings"] = [{"severity": "high"}]
    harness.runtime.record_report(
        harness.run_id, "plan_audit", report, AUDITOR, "Owner decision needed"
    )
    human_gates = evaluate(harness.run).human
    assert len(human_gates) == 1
    harness.move("plan")
    harness.move("plan_audit")
    harness.approve_plan()
    with pytest.raises(CoreError, match="GATES_BLOCKED.*human:report"):
        harness.move("execution")
    decision = harness.evidence("FIXTURE human authorizes this plan after reviewing the concern")
    harness.runtime.human_decision(
        harness.run_id, human_gates[0], HUMAN, "Record fixture decision", [decision]
    )
    harness.move("execution")


def test_validation_human_request_survives_blocking_findings(harness: RunHarness) -> None:
    harness.to_execution()
    harness.finish_tasks()
    harness.integrate()
    harness.move("validation")
    report = harness.validation_document()
    report["status"] = "needs-human"
    report["blocking_issues"] = ["Human must clarify acceptance criteria"]
    report["findings"] = [{"severity": "critical"}]
    harness.runtime.record_report(harness.run_id, "validation", report, VALIDATOR, "Ask owner")
    human_gate = evaluate(harness.run).human[0]
    harness.move("failure_triage")
    harness.integrate()
    harness.validate()
    with pytest.raises(CoreError, match="GATES_BLOCKED.*human:report"):
        harness.move("global_audit")
    assert human_gate in evaluate(harness.run).missing


def test_reports_must_reference_current_stage_artifacts(harness: RunHarness) -> None:
    harness.to_plan_audit()
    audit = harness.audit_document()
    audit["evidence_reviewed"] = [harness.evidence("Unrelated review document")]
    with pytest.raises(CoreError, match="EVIDENCE_SCOPE"):
        harness.runtime.record_report(
            harness.run_id, "plan_audit", audit, AUDITOR, "Wrong evidence"
        )
    harness.approve_plan()
    harness.move("execution")
    harness.finish_tasks()
    harness.integrate()
    harness.move("validation")
    validation = harness.validation_document()
    validation["evidence"] = [harness.run["plan_ref"]]
    with pytest.raises(CoreError, match="EVIDENCE_SCOPE"):
        harness.runtime.record_report(
            harness.run_id, "validation", validation, VALIDATOR, "Old scope"
        )


def test_repair_invalidates_descendants_and_work_receipts_only(tmp_path: Path) -> None:
    document = plan(tasks=[task("T001"), task("T002", "T001"), task("T003"), task("T004", "T002")])
    h = RunHarness(tmp_path, document)
    h.to_global_audit()
    h.final_audit()
    before = h.run
    old_document = h.task_document("T001")
    h.move("failure_triage")
    h.runtime.transition(
        h.run_id,
        "execution",
        ORCHESTRATOR,
        "Fix arithmetic in T001 and dependent outputs",
        [h.run["plan_ref"]],
        repair_tasks=["T001"],
    )
    repaired = h.run
    assert repaired["work_revision"] == before["work_revision"] + 1
    assert repaired["task_status"] == {
        "T001": "pending",
        "T002": "pending",
        "T003": "success",
        "T004": "pending",
    }
    assert repaired["task_results"] == {"T003": before["task_results"]["T003"]}
    assert set(repaired["gates"]) == {"plan_audit"}
    assert all(reference in repaired["evidence"] for reference in before["task_results"].values())
    actor = Actor(id="worker-T001", role="worker")
    h.runtime.start_task(h.run_id, "T001", actor, "Rerun corrected task")
    with pytest.raises(CoreError, match="REPORT_STALE"):
        h.runtime.record_task(h.run_id, old_document, actor, "Replay pre-repair report")
    h.runtime.record_task(h.run_id, h.task_document("T001"), actor, "Record corrected output")
    h.finish_tasks()
    h.integrate()
    h.validate()
    h.move("global_audit")
    h.final_audit()
    h.move("done")


def test_repair_requires_explicit_scope_and_records_no_failed_mutation(harness: RunHarness) -> None:
    harness.to_execution()
    harness.move("failure_triage")
    before = harness.run
    with pytest.raises(CoreError, match="REPAIR_SCOPE_REQUIRED"):
        harness.move("execution")
    assert harness.run == before


def test_integration_repair_keeps_task_results_but_invalidates_validation(
    harness: RunHarness,
) -> None:
    harness.to_global_audit()
    before = harness.run
    harness.move("failure_triage")
    harness.move("integration")
    after = harness.run
    assert after["task_results"] == before["task_results"]
    assert after["task_status"] == before["task_status"]
    assert set(after["gates"]) == {"plan_audit"}
    assert after["work_revision"] == before["work_revision"] + 1


@pytest.mark.parametrize("source", ["plan_audit", "failure_triage"])
def test_human_wait_cannot_bypass_repair_stage_guards(harness: RunHarness, source: str) -> None:
    harness.to_plan_audit()
    harness.approve_plan()
    if source == "failure_triage":
        harness.move("execution")
        harness.move("failure_triage")
    harness.runtime.require_human(
        harness.run_id,
        "human:review",
        ORCHESTRATOR,
        "Review a specific unresolved boundary",
        [harness.run["plan_ref"]],
    )
    before = harness.run
    with pytest.raises(CoreError, match="TRANSITION_INVALID"):
        harness.runtime.transition(
            harness.run_id,
            "waiting_for_human",
            ORCHESTRATOR,
            "Attempt indirect execution bypass",
            [before["plan_ref"]],
            resume="execution",
            wait_gates=["human:review"],
        )
    assert harness.run == before


def test_replan_revisions_reset_execution_and_old_reports_are_rejected(harness: RunHarness) -> None:
    harness.to_execution()
    harness.finish_tasks()
    before = harness.run
    old_audit = harness.audit_document()
    harness.move("failure_triage")
    harness.move("plan")
    replacement = deepcopy(before["plan"])
    replacement["tasks"].append(task("T002", "T001"))
    harness.runtime.install_plan(
        harness.run_id,
        replacement,
        ORCHESTRATOR,
        "Add missing downstream validation artifact",
        [before["plan_ref"]],
    )
    revised = harness.run
    assert revised["plan_revision"] == 2
    assert revised["plan_ref"] != before["plan_ref"]
    assert revised["task_status"] == {"T001": "pending", "T002": "pending"}
    assert not revised["task_results"] and not revised["completed_gates"]
    harness.move("plan_audit")
    with pytest.raises(CoreError, match="REPORT_STALE"):
        harness.runtime.record_report(
            harness.run_id, "plan_audit", old_audit, AUDITOR, "Replay approval"
        )
    harness.approve_plan()
    harness.move("execution")
    assert harness.runtime.inspect(harness.run_id)["ready"] == ["T001"]


@pytest.mark.parametrize("revision", [None, False, -1, "1"])
def test_revision_binding_is_required_even_for_contract_valid_report(
    harness: RunHarness,
    revision: object,
) -> None:
    harness.to_plan_audit()
    report = harness.audit_document()
    report["metadata"]["plan_revision"] = revision
    with pytest.raises(CoreError, match="REPORT_STALE"):
        harness.runtime.record_report(
            harness.run_id, "plan_audit", report, AUDITOR, "Stale or absent revision"
        )


def test_scientific_specification_requires_explicit_human_receipt(tmp_path: Path) -> None:
    h = RunHarness(tmp_path, profile="science")
    h.to_plan_audit()
    h.approve_plan()
    assert "human:specification" in evaluate(h.run).human
    with pytest.raises(CoreError, match="GATES_BLOCKED.*human:specification"):
        h.move("execution")
    h.runtime.transition(
        h.run_id,
        "waiting_for_human",
        ORCHESTRATOR,
        "Owner must approve computational specification",
        [h.run["plan_ref"]],
        resume="plan_audit",
        wait_gates=["human:specification"],
    )
    with pytest.raises(CoreError, match="GATES_BLOCKED"):
        h.move("plan_audit")
    decision = h.evidence(
        "TEST FIXTURE HUMAN INPUT: approve computing 6 * 7 under this plan. "
        "No scientific interpretation or conclusion is delegated.\n",
        actor=HUMAN,
    )
    with pytest.raises(CoreError, match="AUTHORITY_DENIED"):
        h.runtime.human_decision(
            h.run_id, "human:specification", ORCHESTRATOR, "Agent approves", [decision]
        )
    h.runtime.human_decision(
        h.run_id,
        "human:specification",
        HUMAN,
        "Owner approves specified computation",
        [decision],
    )
    reloaded = Runtime(RunStore(h.store.root))
    assert "human:specification" in reloaded.inspect(h.run_id)["gates"]["satisfied"]
    h.move("plan_audit")
    h.move("execution")
    assert h.run["resume_state"] is None
    h.finish_tasks()
    h.integrate()
    h.validate()
    h.move("global_audit")
    h.final_audit()
    h.move("done")


def test_high_task_risk_adds_human_gate_even_when_plan_claims_low(tmp_path: Path) -> None:
    risky = task("T001")
    risky["risk"] = "high"
    h = RunHarness(tmp_path, plan(tasks=[risky]))
    assert h.run["risk"] == "high"
    assert "human:risk" in evaluate(h.run).missing


def test_task_specific_human_gate_blocks_only_affected_task(tmp_path: Path) -> None:
    gated = task("T002")
    gated["human_gate_before"] = True
    h = RunHarness(tmp_path, plan(tasks=[task("T001"), gated]))
    h.to_execution()
    assert h.runtime.inspect(h.run_id)["ready"] == ["T001", "T002"]
    assert h.runtime.inspect(h.run_id)["startable"] == ["T001"]
    with pytest.raises(CoreError, match="GATES_BLOCKED.*human:task:T002"):
        h.runtime.start_task(
            h.run_id, "T002", Actor(id="worker-T002", role="worker"), "Missing approval"
        )


@pytest.mark.parametrize("terminal", ["done", "failed"])
def test_terminal_runs_reject_all_mutations(harness: RunHarness, terminal: str) -> None:
    if terminal == "done":
        harness.complete()
    else:
        harness.move("failed")
    before = harness.run
    source = harness.root / "late-evidence.txt"
    source.write_text("Must not enter a terminal run", encoding="utf-8")
    with pytest.raises(CoreError, match="RUN_TERMINAL"):
        harness.runtime.import_evidence(harness.run_id, source, ORCHESTRATOR, "Late evidence")
    with pytest.raises(CoreError, match="RUN_TERMINAL"):
        harness.move("intake")
    with pytest.raises(CoreError, match="RUN_TERMINAL"):
        harness.runtime.require_human(
            harness.run_id,
            "human:late",
            ORCHESTRATOR,
            "Late new gate",
            [before["plan_ref"]],
        )
    assert harness.run == before
