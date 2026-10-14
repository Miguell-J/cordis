"""Deterministic policy evaluation; receipts never substitute for evidence."""

import re
from dataclasses import dataclass

from .dag import TaskDAG
from .errors import CoreError
from .packages import binding
from .state import Plan, Receipt, RunState, effective_risk

BASE_GATES = frozenset({"plan_audit", "integration", "validation", "global_audit"})
GATE_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]{0,127}$")


def validate_gate_name(name: str) -> None:
    parts = name.split(":") if name.startswith("human:") else [name]
    if not all(GATE_NAME.fullmatch(part) for part in parts):
        raise CoreError("GATE_INVALID", f"Invalid gate identifier: {name!r}")


def required_gates(plan: Plan, profile: str, extra: list[str] | None = None) -> list[str]:
    gates = set(BASE_GATES) | set(plan["required_gates"]) | set(extra or [])
    bound = binding(plan)
    if bound:
        gates.update(bound["definition"]["checks"])
        gates.update(bound["definition"]["human_gates"])
    for task in plan["tasks"]:
        for name in task.get("required_validation", []):
            if name in BASE_GATES or name.startswith("human:"):
                raise CoreError(
                    "GATE_INVALID", "Task required_validation must contain validation check IDs"
                )
            gates.add(name)
        if task.get("human_gate_before", False):
            gates.add(f"human:task:{task['id']}")
    if effective_risk(plan) in {"high", "critical"}:
        gates.add("human:risk")
    if profile == "science":
        gates.add("human:specification")
    for name in gates:
        validate_gate_name(name)
    return sorted(gates)


def current_receipt(run: RunState, receipt: Receipt) -> bool:
    return receipt["plan_revision"] == run["plan_revision"] and (
        receipt["work_revision"] is None or receipt["work_revision"] == run["work_revision"]
    )


def passed(run: RunState, name: str) -> bool:
    receipt = run["gates"].get(name)
    return bool(receipt and current_receipt(run, receipt) and receipt["status"] == "pass")


def synchronize(run: RunState) -> None:
    run["required_gates"] = required_gates(run["plan"], run["profile"], run["extra_human_gates"])
    run["completed_gates"] = sorted(g for g in run["required_gates"] if passed(run, g))


def require_passed(run: RunState, names: list[str]) -> None:
    missing = sorted(name for name in names if not passed(run, name))
    if missing:
        raise CoreError("GATES_BLOCKED", f"Unsatisfied gates: {', '.join(missing)}")


def execution_gates(run: RunState, task_id: str | None = None) -> list[str]:
    return [
        "plan_audit",
        *(
            g
            for g in run["required_gates"]
            if g.startswith("human:")
            and (not g.startswith("human:task:") or g == f"human:task:{task_id}")
        ),
    ]


@dataclass(frozen=True)
class GateEvaluation:
    required: tuple[str, ...]
    satisfied: tuple[str, ...]
    missing: tuple[str, ...]
    human: tuple[str, ...]
    dag_complete: bool
    completion_eligible: bool
    blockers: tuple[str, ...]


def evaluate(run: RunState) -> GateEvaluation:
    required = required_gates(run["plan"], run["profile"], run["extra_human_gates"])
    missing = [g for g in required if not passed(run, g)]
    dag_complete = TaskDAG(run["plan"]["tasks"]).complete(run["task_status"])
    blockers = [f"gate:{g}" for g in missing]
    if not dag_complete:
        blockers.append("tasks:incomplete")
    blockers.extend(f"report:{ref}" for ref in run["blocking_reports"])
    if run["state"] not in {"global_audit", "done"}:
        blockers.append(f"state:{run['state']}")
    return GateEvaluation(
        tuple(required),
        tuple(g for g in required if g not in missing),
        tuple(missing),
        tuple(g for g in required if g.startswith("human:")),
        dag_complete,
        not blockers,
        tuple(blockers),
    )


def invalidate_work(run: RunState) -> None:
    run["work_revision"] += 1
    run["gates"] = {
        key: receipt for key, receipt in run["gates"].items() if receipt["work_revision"] is None
    }
    run["blocking_reports"] = []
    synchronize(run)
