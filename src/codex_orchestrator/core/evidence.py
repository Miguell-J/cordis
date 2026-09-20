"""Evidence references and authority checks, without storage or provider dependencies."""

import re

from .errors import CoreError
from .state import Actor, RunState


def validate_actor(actor: Actor) -> None:
    for key in ("id", "role"):
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.@-]{0,127}", actor[key]):
            raise CoreError("ACTOR_INVALID", "Actor ID/role must be nonempty bounded identifiers")


def require_evidence(run: RunState, references: list[str], *, nonempty: bool = True) -> None:
    if nonempty and not references:
        raise CoreError("EVIDENCE_REQUIRED", "Provide at least one registered evidence reference")
    missing = sorted(set(references) - run["evidence"].keys())
    if missing:
        raise CoreError("EVIDENCE_MISSING", f"Unregistered references: {', '.join(missing)}")


def require_orchestrator(run: RunState, actor: Actor) -> None:
    if actor != {"id": run["orchestrator_id"], "role": "orchestrator"}:
        raise CoreError("AUTHORITY_DENIED", "Action requires this run's orchestrator")


def require_independent(run: RunState, actor: Actor) -> None:
    if actor["id"] == run["orchestrator_id"] or actor["id"] in run["contributors"]:
        raise CoreError(
            "AUDIT_NOT_INDEPENDENT", "Reviewer must differ from orchestrator and contributors"
        )


def add_contributor(run: RunState, actor: Actor) -> None:
    if actor["id"] == run["orchestrator_id"] or actor["role"] in {
        "auditor",
        "orchestrator",
        "human",
    }:
        raise CoreError(
            "AUTHORITY_DENIED", "Execution and orchestration/review identities must remain separate"
        )
    if any(
        receipt["actor"]["id"] == actor["id"]
        for receipt in run["gates"].values()
        if receipt["gate"] in {"plan_audit", "global_audit", "validation"}
    ):
        raise CoreError("AUDIT_NOT_INDEPENDENT", "An accepted reviewer cannot become a contributor")
    run["contributors"] = sorted(set(run["contributors"]) | {actor["id"]})
