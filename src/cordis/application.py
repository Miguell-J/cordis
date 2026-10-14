"""Small command service around the provider-neutral kernel and local store."""

from dataclasses import asdict
from pathlib import Path
from typing import cast

from .core.contracts import canonical_json
from .core.dag import TaskDAG
from .core.errors import CoreError
from .core.evidence import add_contributor, require_evidence, require_orchestrator, validate_actor
from .core.execution import require_settled
from .core.gates import (
    evaluate,
    execution_gates,
    invalidate_work,
    require_passed,
    validate_gate_name,
)
from .core.packages import binding
from .core.reports import inspect_report, receipt, require_coverage, require_revision, same_run
from .core.state import (
    Actor,
    AgentResult,
    RunState,
    State,
    TaskStatus,
    effective_risk,
    record_event,
)
from .core.transitions import active, transition
from .storage import RunStore, checked_plan


def command(run: RunState, actor: Actor, reason: str, evidence: list[str] | None = None) -> None:
    active(run)
    validate_actor(actor)
    if not reason.strip():
        raise CoreError("REASON_REQUIRED", "A nonempty audit reason is required")
    require_evidence(run, evidence or [], nonempty=False)


class Runtime:
    def __init__(self, store: RunStore) -> None:
        self.store = store

    def inspect(self, run_id: str) -> dict[str, object]:
        run = self.store.load(run_id)
        dag = TaskDAG(run["plan"]["tasks"])
        evaluation = evaluate(run)
        gate_view = {
            key: list(value) if isinstance(value, tuple) else value
            for key, value in asdict(evaluation).items()
        }
        ready = dag.ready(run["task_status"])
        blocked = dag.blocked(run["task_status"])
        routable = [
            task_id
            for task_id in ready
            if run["state"] == "execution"
            and all(g in run["completed_gates"] for g in execution_gates(run, task_id))
            and not run["blocking_reports"]
        ]
        return {
            "run_id": run_id,
            "goal": run["goal"],
            "profile": run["profile"],
            "state": run["state"],
            "status": run["status"],
            "risk": run["risk"],
            "plan_revision": run["plan_revision"],
            "work_revision": run["work_revision"],
            "ready": ready,
            "startable": routable,
            "blocked": blocked,
            "task_status": run["task_status"],
            "execution": run.get("execution"),
            "gates": gate_view,
            "completion_eligible": evaluation.completion_eligible,
            "evidence": sorted(run["evidence"]),
            "plan_ref": run["plan_ref"],
            "task_results": run["task_results"],
            "gate_receipts": run["gates"],
            "transition_history": [e for e in run["history"] if e["kind"] == "transition"],
            "event_count": len(run["history"]),
            "created_at": run["created_at"],
            "updated_at": run["updated_at"],
        }

    def transition(
        self,
        run_id: str,
        target: State,
        actor: Actor,
        reason: str,
        evidence: list[str],
        *,
        resume: State | None = None,
        wait_gates: list[str] | None = None,
        repair_tasks: list[str] | None = None,
    ) -> RunState:
        with self.store.edit(run_id) as run:
            command(run, actor, reason, evidence)
            transition(
                run,
                target,
                actor,
                reason,
                evidence,
                resume=resume,
                wait_gates=wait_gates,
                repair_tasks=repair_tasks,
            )
        return run

    def import_evidence(
        self,
        run_id: str,
        source: Path,
        actor: Actor,
        reason: str,
        kind: str = "evidence",
    ) -> str:
        with self.store.edit(run_id) as run:
            command(run, actor, reason)
            if kind not in {"evidence", "artifact"}:
                raise CoreError("ARTIFACT_INVALID", "Import kind must be evidence or artifact")
            reference = self.store.import_file(run, source, kind=kind)
            record_event(run, "evidence_imported", actor, reason, [reference])
        return reference

    def start_task(self, run_id: str, task_id: str, actor: Actor, reason: str) -> RunState:
        with self.store.edit(run_id) as run:
            if run.get("execution"):
                raise CoreError("MANAGED_EXECUTION", "Use the execution adapter for managed tasks")
            self._start_task(run, task_id, actor, reason)
        return run

    def _start_task(self, run: RunState, task_id: str, actor: Actor, reason: str) -> None:
        command(run, actor, reason)
        task = next((t for t in run["plan"]["tasks"] if t["id"] == task_id), None)
        if task is None:
            raise CoreError("TASK_NOT_FOUND", f"Unknown task: {task_id}")
        if run["state"] != "execution" or run["blocking_reports"]:
            raise CoreError("TASK_BLOCKED", "Tasks can start only during unblocked execution")
        require_passed(run, execution_gates(run, task_id))
        if task_id not in TaskDAG(run["plan"]["tasks"]).ready(run["task_status"]):
            raise CoreError("TASK_BLOCKED", "Task is not pending/ready with satisfied dependencies")
        if actor["role"] != task["owner_role"]:
            raise CoreError("AUTHORITY_DENIED", "Actor role must match task owner_role")
        add_contributor(run, actor)
        run["task_status"][task_id] = "running"
        run["task_actors"][task_id] = actor.copy()
        record_event(run, "task_started", actor, reason, details={"task_id": task_id})

    def record_task(self, run_id: str, document: object, actor: Actor, reason: str) -> RunState:
        self.store.contracts.validate("agent-result", document)
        with self.store.edit(run_id) as run:
            if run.get("execution"):
                raise CoreError(
                    "MANAGED_EXECUTION", "Use the execution adapter for managed results"
                )
            self._record_task(run, document, actor, reason)
        return run

    def _record_task(self, run: RunState, document: object, actor: Actor, reason: str) -> None:
        self.store.contracts.validate("agent-result", document)
        result = cast(AgentResult, document)
        command(run, actor, reason)
        same_run(run, result["run_id"])
        require_revision(run, result.get("metadata", {}))
        task_id = result["task_id"]
        if run["state"] != "execution" or run["task_status"].get(task_id) != "running":
            raise CoreError("TASK_BLOCKED", "Result requires a running task during execution")
        if run["task_actors"].get(task_id) != actor or result["agent_role"] != actor["role"]:
            raise CoreError(
                "AUTHORITY_DENIED", "Result actor must match the actor who started the task"
            )
        require_passed(run, execution_gates(run, task_id))
        require_evidence(run, result["evidence"])
        require_evidence(run, result["artifacts"], nonempty=result["status"] == "success")
        if result["status"] == "success" and result["unresolved"]:
            raise CoreError("TASK_UNRESOLVED", "Success cannot contain unresolved task issues")
        reference = self.store.put(
            run, canonical_json(document), kind="agent-result", folder="tasks"
        )
        run["task_results"][task_id] = reference
        statuses: dict[str, TaskStatus] = {
            "success": "success",
            "blocked": "blocked",
            "failed": "failed",
            "needs-human": "blocked",
        }
        run["task_status"][task_id] = statuses[result["status"]]
        if result["status"] == "needs-human":
            run["extra_human_gates"] = sorted(
                set(run["extra_human_gates"]) | {f"human:task:{task_id}"}
            )
        record_event(
            run,
            "task_result",
            actor,
            reason,
            [reference, *result["evidence"]],
            details={"task_id": task_id, "status": result["status"]},
        )

    def record_report(
        self,
        run_id: str,
        kind: str,
        document: object,
        actor: Actor,
        reason: str,
    ) -> RunState:
        with self.store.edit(run_id) as run:
            command(run, actor, reason)
            names, verdict, references = inspect_report(
                self.store.contracts, run, kind, document, actor
            )
            if kind == "validation":
                from .profiles.service import report_package

                report_package(self.store, run, document)
            folder = "audit" if kind in {"plan_audit", "global_audit"} else "validation"
            ref = self.store.put(run, canonical_json(document), kind=kind, folder=folder)
            if verdict != "pass":
                run["blocking_reports"] = sorted(set(run["blocking_reports"]) | {ref})
                run["gates"].pop("global_audit", None)
            if verdict == "needs-human":
                human_gate = f"human:report:r{run['evidence'][ref]['sha256'][:16]}"
                run["extra_human_gates"] = sorted(set(run["extra_human_gates"]) | {human_gate})
            for name in names:
                receipt(run, name, actor, verdict, references, ref)
            record_event(
                run,
                "gate_report",
                actor,
                reason,
                [ref, *references],
                details={"gates": list(names), "verdict": verdict},
            )
        return run

    def human_decision(
        self,
        run_id: str,
        gate: str,
        actor: Actor,
        reason: str,
        evidence: list[str],
        *,
        approved: bool = True,
    ) -> RunState:
        with self.store.edit(run_id) as run:
            command(run, actor, reason, evidence)
            require_settled(run)
            if (
                actor["role"] != "human"
                or actor["id"] == run["orchestrator_id"]
                or actor["id"] in run["contributors"]
            ):
                raise CoreError(
                    "AUTHORITY_DENIED", "Human approval requires a distinct human identity"
                )
            if gate not in run["required_gates"] or not gate.startswith("human:"):
                raise CoreError("GATE_INVALID", "Decision must name a required human gate")
            require_evidence(run, evidence)
            bound = binding(run["plan"])
            if bound and gate in bound["definition"]["human_gates"]:
                require_coverage(evidence, [run["plan_ref"]])
            payload = {
                "gate": gate,
                "approved": approved,
                "actor": actor,
                "reason": reason,
                "evidence": evidence,
                "plan_revision": run["plan_revision"],
                "plan_ref": run["plan_ref"],
            }
            ref = self.store.put(
                run, canonical_json(payload), kind="human-decision", folder="audit"
            )
            receipt(run, gate, actor, "pass" if approved else "fail", evidence, ref)
            record_event(
                run,
                "human_decision",
                actor,
                reason,
                [ref, *evidence],
                details={"gate": gate, "approved": approved},
            )
        return run

    def require_human(
        self,
        run_id: str,
        gate: str,
        actor: Actor,
        reason: str,
        evidence: list[str],
    ) -> RunState:
        validate_gate_name(gate)
        with self.store.edit(run_id) as run:
            command(run, actor, reason, evidence)
            require_orchestrator(run, actor)
            require_evidence(run, evidence)
            require_settled(run)
            if not gate.startswith("human:") or gate in run["required_gates"]:
                raise CoreError("GATE_INVALID", "Require a new human:<identifier> gate")
            run["extra_human_gates"].append(gate)
            run["extra_human_gates"].sort()
            run["gates"].pop("global_audit", None)
            record_event(
                run, "human_gate_required", actor, reason, evidence, details={"gate": gate}
            )
        return run

    def install_plan(
        self,
        run_id: str,
        document: object,
        actor: Actor,
        reason: str,
        evidence: list[str],
    ) -> RunState:
        plan = checked_plan(self.store.contracts, document)
        with self.store.edit(run_id) as run:
            command(run, actor, reason, evidence)
            require_orchestrator(run, actor)
            require_evidence(run, evidence)
            same_run(run, plan["run_id"])
            if run["state"] != "plan" or plan["goal"] != run["goal"]:
                raise CoreError(
                    "PLAN_INVALID",
                    "Replacement requires PLAN and the original goal; new goals need a new run",
                )
            require_settled(run)
            previous_profile = binding(run["plan"])
            replacement_profile = binding(plan)
            if previous_profile and (
                replacement_profile is None
                or replacement_profile["definition"] != previous_profile["definition"]
            ):
                raise CoreError(
                    "PROFILE_DOWNGRADE", "Replanning cannot remove or weaken the bound profile"
                )
            run["plan"] = plan
            run["plan_revision"] += 1
            run["risk"] = effective_risk(plan)
            run["plan_ref"] = self.store.put(
                run, canonical_json(plan), kind="plan", folder="artifacts"
            )
            run["task_status"] = {t["id"]: "pending" for t in plan["tasks"]}
            run["task_results"], run["task_actors"], run["gates"] = {}, {}, {}
            managed = run.get("execution")
            if managed is not None:
                managed["latest"] = {}
            invalidate_work(run)
            record_event(
                run,
                "plan_installed",
                actor,
                reason,
                [run["plan_ref"], *evidence],
                details={"plan_revision": run["plan_revision"]},
            )
        return run
