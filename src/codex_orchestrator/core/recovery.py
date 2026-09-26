"""Deterministic failure classification and bounded retry authorization."""

import hashlib
import json

from codex_orchestrator.core.errors import CoreError
from codex_orchestrator.core.state import Risk, State

_ROUTES: dict[str, State] = {
    "local": "execution",
    "tool": "execution",
    "environment": "execution",
    "integration": "integration",
    "interface": "integration",
    "architecture": "plan",
    "contract": "plan",
    "ambiguous": "waiting_for_human",
    "security": "waiting_for_human",
    "safety": "waiting_for_human",
}


def _normalized(value: str) -> str:
    return " ".join(value.casefold().split())


def route(category: str) -> State:
    """Route explicit classifications; never infer a diagnosis from prose.

    local/tool/environment -> execution; integration/interface -> integration;
    architecture/contract -> plan; ambiguous/security/safety -> human decision.
    """
    result = _ROUTES.get(_normalized(category))
    if result is None:
        raise CoreError("FAILURE_CATEGORY_INVALID", f"Unknown failure category: {category!r}")
    return result


def fingerprint(category: str, code: str, assumption: str) -> str:
    """Hash stable structured identity, excluding volatile diagnostic wording."""
    route(category)
    values = [_normalized(value) for value in (category, code, assumption)]
    if not all(values):
        raise CoreError("FAILURE_IDENTITY_REQUIRED", "Category, code and assumption are required")
    return hashlib.sha256(json.dumps(values, ensure_ascii=True).encode("utf-8")).hexdigest()


def retry_decision(
    failures: int,
    similar_failures: int,
    risk: Risk,
    changed: bool,
    analyst_reviewed: bool,
) -> None:
    """Authorize the next attempt after prior failures on one assumption.

    Two direct retries means attempts two and three. At two similar failures an
    independent analyst must first review. Three failures require a new plan;
    high/critical work allows only one retry before a human decision. Callers
    retain counters and evidence across process restarts and route rejections.
    """
    if (
        isinstance(failures, bool)
        or isinstance(similar_failures, bool)
        or not isinstance(failures, int)
        or not isinstance(similar_failures, int)
        or failures < 1
        or not 0 <= similar_failures <= failures
        or risk not in {"low", "medium", "high", "critical"}
    ):
        raise CoreError("RETRY_INVALID", "Provide valid risk and prior failure counts")
    if not changed:
        raise CoreError("RETRY_UNCHANGED", "Record changed information before another attempt")
    if risk in {"high", "critical"} and failures >= 2:
        raise CoreError("RETRY_HUMAN_REQUIRED", "High-impact retry budget exhausted; obtain review")
    if failures >= 3:
        raise CoreError("RETRY_REPLAN_REQUIRED", "Three assumption failures require replanning")
    if similar_failures >= 2 and not analyst_reviewed:
        raise CoreError(
            "FAILURE_ANALYSIS_REQUIRED", "Two similar failures require a failure-analyst review"
        )
