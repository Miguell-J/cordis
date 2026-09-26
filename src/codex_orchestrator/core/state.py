"""Provider-neutral, schema-checked JSON records. No model executes an agent."""

from datetime import UTC, datetime
from typing import Literal, NotRequired, TypedDict

from .execution import Execution

type Json = None | bool | int | float | str | list[Json] | dict[str, Json]
type Risk = Literal["low", "medium", "high", "critical"]
type Profile = Literal["software", "science"]
type State = Literal[
    "start",
    "intake",
    "discovery",
    "requirements",
    "options",
    "waiting_for_human",
    "plan",
    "plan_audit",
    "execution",
    "integration",
    "validation",
    "failure_triage",
    "global_audit",
    "done",
    "blocked",
    "failed",
]
type TaskStatus = Literal[
    "pending", "ready", "running", "success", "blocked", "failed", "cancelled"
]
type RunStatus = Literal["active", "waiting", "blocked", "completed", "failed"]


class Actor(TypedDict):
    id: str
    role: str


class Task(TypedDict):
    schema_version: str
    id: str
    goal: str
    owner_role: str
    dependencies: list[str]
    inputs: list[str]
    write_scope: list[str]
    allowed_tools: list[str]
    constraints: list[str]
    acceptance_criteria: list[str]
    risk: Risk
    outputs: list[str]
    required_validation: NotRequired[list[str]]
    human_gate_before: NotRequired[bool]
    metadata: NotRequired[dict[str, Json]]


class Plan(TypedDict):
    schema_version: str
    run_id: str
    goal: str
    risk: Risk
    tasks: list[Task]
    required_gates: list[str]
    assumptions: NotRequired[list[str]]
    human_decisions: NotRequired[list[str]]
    metadata: NotRequired[dict[str, Json]]


class Evidence(TypedDict):
    path: str
    sha256: str
    size: int
    kind: str


class AgentResult(TypedDict):
    schema_version: str
    run_id: str
    task_id: str
    agent_role: str
    status: Literal["success", "blocked", "failed", "needs-human"]
    summary: str
    evidence: list[str]
    artifacts: list[str]
    assumptions: list[str]
    unresolved: list[str]
    recommended_next_action: str
    changed_resources: NotRequired[list[str]]
    metadata: NotRequired[dict[str, Json]]


class ValidationReport(TypedDict):
    schema_version: str
    run_id: str
    validator_role: str
    status: Literal["pass", "fail", "needs-human"]
    checks: list[str]
    findings: list[dict[str, Json]]
    evidence: list[str]
    blocking_issues: list[str]
    residual_risks: NotRequired[list[str]]
    metadata: NotRequired[dict[str, Json]]


class AuditReport(TypedDict):
    schema_version: str
    run_id: str
    stage: Literal["plan", "final", "ad-hoc"]
    disposition: Literal["approve", "reject", "needs-human"]
    findings: list[dict[str, Json]]
    evidence_reviewed: list[str]
    blocking_issues: list[str]
    residual_risks: NotRequired[list[str]]
    metadata: NotRequired[dict[str, Json]]


class Receipt(TypedDict):
    gate: str
    status: Literal["pass", "fail", "needs-human"]
    actor: Actor
    timestamp: str
    plan_revision: int
    work_revision: int | None
    evidence: list[str]
    report: str


class Event(TypedDict):
    sequence: int
    timestamp: str
    kind: str
    actor: Actor
    reason: str
    from_state: State
    to_state: State
    evidence: list[str]
    details: dict[str, Json]


class RunState(TypedDict):
    schema_version: str
    run_id: str
    goal: str
    profile: Profile
    state: State
    status: RunStatus
    risk: Risk
    created_at: str
    updated_at: str
    orchestrator_id: str
    current_plan: str
    plan: Plan
    plan_ref: str
    plan_revision: int
    work_revision: int
    task_status: dict[str, TaskStatus]
    task_actors: dict[str, Actor]
    task_results: dict[str, str]
    required_gates: list[str]
    extra_human_gates: list[str]
    completed_gates: list[str]
    gates: dict[str, Receipt]
    evidence: dict[str, Evidence]
    history: list[Event]
    blocking_reports: list[str]
    contributors: list[str]
    resume_state: State | None
    resume_gates: list[str]
    retry_counters: dict[str, int]
    execution: NotRequired[Execution | None]


def timestamp() -> str:
    return datetime.now(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def status_for(state: State) -> RunStatus:
    if state == "done":
        return "completed"
    if state == "failed":
        return "failed"
    if state == "blocked":
        return "blocked"
    if state == "waiting_for_human":
        return "waiting"
    return "active"


def effective_risk(plan: Plan) -> Risk:
    order: tuple[Risk, ...] = ("low", "medium", "high", "critical")
    return max((plan["risk"], *(task["risk"] for task in plan["tasks"])), key=order.index)


def record_event(
    run: RunState,
    kind: str,
    actor: Actor,
    reason: str,
    evidence: list[str] | None = None,
    *,
    previous: State | None = None,
    details: dict[str, Json] | None = None,
) -> None:
    now = timestamp()
    run["updated_at"] = now
    run["history"].append(
        Event(
            sequence=len(run["history"]) + 1,
            timestamp=now,
            kind=kind,
            actor=actor.copy(),
            reason=reason,
            from_state=previous or run["state"],
            to_state=run["state"],
            evidence=sorted(set(evidence or [])),
            details=details or {},
        )
    )


def new_run(plan: Plan, profile: Profile, orchestrator_id: str) -> RunState:
    now = timestamp()
    return RunState(
        schema_version="0.3",
        run_id=plan["run_id"],
        goal=plan["goal"],
        profile=profile,
        state="start",
        status="active",
        risk=effective_risk(plan),
        created_at=now,
        updated_at=now,
        orchestrator_id=orchestrator_id,
        current_plan="plan.json",
        plan=plan,
        plan_ref="",
        plan_revision=1,
        work_revision=0,
        task_status={t["id"]: "pending" for t in plan["tasks"]},
        task_actors={},
        task_results={},
        required_gates=[],
        extra_human_gates=[],
        completed_gates=[],
        gates={},
        evidence={},
        history=[],
        blocking_reports=[],
        contributors=[],
        resume_state=None,
        resume_gates=[],
        retry_counters={},
        execution=None,
    )
