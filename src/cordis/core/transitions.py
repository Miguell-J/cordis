"""Legal stage transitions and their guards; failure routing is explicit/manual."""

from .dag import TaskDAG
from .errors import CoreError
from .execution import check_repair, require_settled
from .gates import evaluate, execution_gates, invalidate_work, require_passed, synchronize
from .state import Actor, RunState, State, record_event, status_for

NEXT: dict[State, frozenset[State]] = {
    "start": frozenset({"intake"}),
    "intake": frozenset({"discovery"}),
    "discovery": frozenset({"requirements"}),
    "requirements": frozenset({"options"}),
    "options": frozenset({"plan"}),
    "plan": frozenset({"plan_audit"}),
    "plan_audit": frozenset({"execution", "plan", "failure_triage"}),
    "execution": frozenset({"integration", "failure_triage"}),
    "integration": frozenset({"validation", "failure_triage"}),
    "validation": frozenset({"global_audit", "failure_triage"}),
    "global_audit": frozenset({"done", "failure_triage"}),
    "failure_triage": frozenset({"execution", "integration", "plan"}),
    "waiting_for_human": frozenset(),
    "blocked": frozenset(),
    "done": frozenset(),
    "failed": frozenset(),
}


def active(run: RunState) -> None:
    if run["state"] in {"done", "failed"}:
        raise CoreError("RUN_TERMINAL", f"Run is terminal: {run['state']}")


def transition(
    run: RunState,
    target: State,
    actor: Actor,
    reason: str,
    evidence: list[str],
    *,
    resume: State | None = None,
    wait_gates: list[str] | None = None,
    repair_tasks: list[str] | None = None,
) -> None:
    active(run)
    require_settled(run)
    source = run["state"]
    if actor != {"id": run["orchestrator_id"], "role": "orchestrator"}:
        raise CoreError("AUTHORITY_DENIED", "Only the recorded orchestrator may transition the run")
    if target not in NEXT or target == source:
        raise CoreError("TRANSITION_INVALID", f"Illegal transition: {source} -> {target}")
    if target in {"waiting_for_human", "blocked"}:
        if source in {"waiting_for_human", "blocked"}:
            raise CoreError("TRANSITION_INVALID", "Nested suspension is not supported")
        destination = resume or source
        if destination != source and destination not in NEXT[source] - {"done", "failure_triage"}:
            raise CoreError(
                "TRANSITION_INVALID", "Resume state must be this stage or its legal successor"
            )
        if target == "blocked" and destination != source:
            raise CoreError("TRANSITION_INVALID", "Blocked runs resume at the suspended stage")
        if source in {"failure_triage", "plan_audit"} and destination != source:
            raise CoreError(
                "TRANSITION_INVALID",
                "Resume review/triage first, then explicitly select the repair transition",
            )
        selected = sorted(set(wait_gates or []))
        if target == "waiting_for_human" and (
            not selected
            or any(g not in run["required_gates"] or not g.startswith("human:") for g in selected)
        ):
            raise CoreError("GATE_INVALID", "Human wait requires explicit required human gates")
        run["resume_state"], run["resume_gates"] = destination, selected
    elif target == "failed":
        if not evidence:
            raise CoreError("EVIDENCE_REQUIRED", "Failure transition requires evidence")
        run["resume_state"], run["resume_gates"] = None, []
    else:
        suspended = source in {"waiting_for_human", "blocked"}
        if suspended:
            if target != run["resume_state"]:
                raise CoreError("TRANSITION_INVALID", f"Must resume at {run['resume_state']}")
            require_passed(run, run["resume_gates"])
        elif target not in NEXT[source]:
            raise CoreError("TRANSITION_INVALID", f"Illegal transition: {source} -> {target}")
        if target == "execution":
            require_passed(run, execution_gates(run))
            if run["blocking_reports"] and source != "failure_triage":
                raise CoreError("GATES_BLOCKED", "Negative reports require failure triage")
        dag = TaskDAG(run["plan"]["tasks"])
        if target in {"integration", "validation", "global_audit", "done"} and not dag.complete(
            run["task_status"]
        ):
            raise CoreError("TASKS_INCOMPLETE", "Every task must succeed before integration")
        if target == "validation":
            require_passed(run, ["integration"])
        if target == "global_audit":
            require_passed(run, [g for g in run["required_gates"] if g != "global_audit"])
            if run["blocking_reports"]:
                raise CoreError(
                    "GATES_BLOCKED", "Negative reports require a repair/revalidation cycle"
                )
        if target == "done" and not evaluate(run).completion_eligible:
            raise CoreError("COMPLETION_BLOCKED", "; ".join(evaluate(run).blockers))
        if (target == "failure_triage" or source == "failure_triage") and not evidence:
            raise CoreError("EVIDENCE_REQUIRED", "Failure and repair transitions require evidence")
        if source == "failure_triage" and target in {"execution", "integration"}:
            affected = sorted(dag.descendants(repair_tasks or [])) if target == "execution" else []
            check_repair(run, affected, target)
            if target == "execution":
                if not repair_tasks:
                    raise CoreError(
                        "REPAIR_SCOPE_REQUIRED",
                        "Name the tasks to repair; descendants are invalidated",
                    )
                for task_id in dag.descendants(repair_tasks):
                    run["task_status"][task_id] = "pending"
                    run["task_results"].pop(task_id, None)
                    run["task_actors"].pop(task_id, None)
            invalidate_work(run)
        if target == "plan" and source in {"failure_triage", "plan_audit"}:
            run["gates"] = {}
            run["blocking_reports"] = []
            # Replacement is explicit; an unchanged plan still needs a fresh review.
            invalidate_work(run)
        if suspended:
            run["resume_state"], run["resume_gates"] = None, []
    run["state"] = target
    run["status"] = status_for(target)
    synchronize(run)
    record_event(
        run,
        "transition",
        actor,
        reason,
        evidence,
        previous=source,
        details={"repair_tasks": list(repair_tasks or []), "resume_state": run["resume_state"]},
    )
