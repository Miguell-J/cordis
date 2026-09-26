"""Persisted provider-neutral execution records and mutation fences."""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal, TypedDict

from .errors import CoreError

if TYPE_CHECKING:
    from .state import RunState


class CommandSpec(TypedDict):
    argv: list[str]
    timeout_seconds: float


class ExecutionSpec(TypedDict):
    schema_version: str
    commands: dict[str, CommandSpec]
    max_workers: int


class Attempt(TypedDict):
    id: str
    task_id: str
    plan_revision: int
    work_revision: int
    command: CommandSpec
    base: str
    workspace: str
    branch: str
    phase: Literal["reserved", "running", "success", "failed", "interrupted"]
    commit: str | None
    outcome_ref: str | None
    failure: str | None


class Failure(TypedDict):
    id: str
    task_id: str | None
    category: str
    code: str
    assumption: str
    fingerprint: str
    evidence: list[str]
    route: str
    analyst: str | None
    retry_authorized: bool
    change: str | None
    plan_revision: int


class Integration(TypedDict):
    sequence: int
    id: str
    base: str
    commits: list[str]
    workspace: str
    branch: str
    phase: Literal["reserved", "success", "failed"]
    commit: str | None
    evidence: str | None
    failure: str | None
    plan_revision: int
    work_revision: int


class Execution(TypedDict):
    repository: str
    base: str
    attempts: dict[str, Attempt]
    latest: dict[str, str]
    failures: dict[str, Failure]
    integrations: dict[str, Integration]


def has_active_attempts(run: RunState) -> bool:
    execution = run.get("execution")
    return bool(
        execution
        and any(a["phase"] in {"reserved", "running"} for a in execution["attempts"].values())
    )


def require_settled(run: RunState) -> None:
    execution = run.get("execution")
    integrating = execution and any(
        i["phase"] == "reserved" for i in execution["integrations"].values()
    )
    if has_active_attempts(run) or integrating:
        raise CoreError(
            "EXECUTION_ACTIVE", "Drain or recover active attempts before changing stage"
        )


def check_repair(run: RunState, tasks: list[str], target: str) -> None:
    execution = run.get("execution")
    if not execution:
        return
    for failure in execution["failures"].values():
        if not failure["assumption"].startswith(f"{run['plan_ref']}:"):
            continue
        relevant = failure["task_id"] is None or failure["task_id"] in tasks
        if target == "integration":
            relevant = failure["task_id"] is None
        if not relevant:
            continue
        if not failure["retry_authorized"]:
            raise CoreError(
                "RETRY_NOT_AUTHORIZED", "Record classification and changed evidence first"
            )
        if failure["route"] != target:
            raise CoreError("RETRY_ROUTE_BLOCKED", f"Failure is routed to {failure['route']}")


def verify_execution(run: RunState) -> None:
    """Reject inconsistent attempt identities, phases, receipts and revisions on reload."""
    managed = run.get("execution")
    if managed is None:
        return
    identifiers = set(run["task_status"])
    if set(managed["latest"]) - identifiers:
        raise CoreError("STATE_CORRUPT", "Managed latest outputs name unknown tasks")
    for identifier, attempt in managed["attempts"].items():
        if (
            identifier != attempt["id"]
            or attempt["plan_revision"] > run["plan_revision"]
            or attempt["work_revision"] > run["work_revision"]
        ):
            raise CoreError("STATE_CORRUPT", "Attempt identity/revision is inconsistent")
        if attempt["phase"] == "success" and (
            not attempt["commit"] or not attempt["outcome_ref"] or attempt["failure"]
        ):
            raise CoreError("STATE_CORRUPT", "Successful attempt lacks a durable Git outcome")
        if attempt["phase"] in {"failed", "interrupted"} and (
            not attempt["failure"] or not attempt["outcome_ref"]
        ):
            raise CoreError("STATE_CORRUPT", "Failed attempt lacks failure evidence")
        if attempt["failure"] and attempt["failure"] not in managed["failures"]:
            raise CoreError("STATE_CORRUPT", "Attempt refers to an unknown failure")
        if attempt["outcome_ref"] and attempt["outcome_ref"] not in run["evidence"]:
            raise CoreError("STATE_CORRUPT", "Attempt refers to an unknown outcome")
    for task_id, identifier in managed["latest"].items():
        latest_attempt = managed["attempts"].get(identifier)
        if (
            not latest_attempt
            or latest_attempt["task_id"] != task_id
            or latest_attempt["plan_revision"] != run["plan_revision"]
        ):
            raise CoreError("STATE_CORRUPT", "Task latest attempt is inconsistent")
        status = run["task_status"][task_id]
        expected = (
            "running"
            if latest_attempt["phase"] in {"reserved", "running"}
            else "success"
            if latest_attempt["phase"] == "success"
            else "failed"
        )
        # Explicit repairs leave historical latest outputs until a replacement is reserved.
        if status not in {"pending", "ready"} and status != expected:
            raise CoreError("STATE_CORRUPT", "Task status and latest attempt disagree")
        if status == "running" and run["state"] != "execution":
            raise CoreError("STATE_CORRUPT", "Live attempt is outside execution stage")
    for identifier, failure in managed["failures"].items():
        if identifier != failure["id"] or any(
            ref not in run["evidence"] for ref in failure["evidence"]
        ):
            raise CoreError("STATE_CORRUPT", "Failure identity/evidence is inconsistent")
        if failure["retry_authorized"] and not failure["change"]:
            raise CoreError("STATE_CORRUPT", "Retry receipt lacks changed information")
    for identifier, operation in managed["integrations"].items():
        if (
            identifier != operation["id"]
            or operation["plan_revision"] > run["plan_revision"]
            or operation["work_revision"] > run["work_revision"]
        ):
            raise CoreError("STATE_CORRUPT", "Integration identity/revision is inconsistent")
        if operation["phase"] == "reserved" and run["state"] != "integration":
            raise CoreError("STATE_CORRUPT", "Reserved integration is outside its stage")
        if operation["phase"] == "success" and (
            not operation["commit"] or not operation["evidence"]
        ):
            raise CoreError("STATE_CORRUPT", "Successful integration lacks Git evidence")
        if operation["evidence"] and operation["evidence"] not in run["evidence"]:
            raise CoreError("STATE_CORRUPT", "Integration refers to unknown evidence")
        if operation["phase"] == "failed" and operation["failure"] not in managed["failures"]:
            raise CoreError("STATE_CORRUPT", "Failed integration lacks a failure record")
