"""Retry boundaries prevent unchanged and unbounded failure loops."""

import pytest

from codex_orchestrator.core.errors import CoreError
from codex_orchestrator.core.recovery import fingerprint, retry_decision, route


def test_fingerprint_is_stable_without_colliding_structured_fields() -> None:
    assert fingerprint(" Local ", "IO  ERROR", "input\n contract") == fingerprint(
        "local", "io error", "INPUT contract"
    )
    assert fingerprint("local", "a b", "c") != fingerprint("local", "a", "b c")
    assert fingerprint("local", "x", "a") != fingerprint("local", "x", "b")
    with pytest.raises(CoreError, match="FAILURE_IDENTITY_REQUIRED"):
        fingerprint("local", " ", "assumption")


def test_routing_is_explicit_and_smallest_scope() -> None:
    for category in ["local", "tool", "environment"]:
        assert route(category) == "execution"
    for category in ["interface", "integration"]:
        assert route(category) == "integration"
    for category in ["contract", "architecture"]:
        assert route(category) == "plan"
    for category in ["ambiguous", "security", "safety"]:
        assert route(category) == "waiting_for_human"
    with pytest.raises(CoreError, match="FAILURE_CATEGORY_INVALID"):
        route("probably local")


def test_retry_requires_change_and_independent_analysis_at_threshold() -> None:
    retry_decision(1, 1, "low", True, False)
    retry_decision(2, 1, "medium", True, False)
    with pytest.raises(CoreError, match="RETRY_UNCHANGED"):
        retry_decision(1, 1, "low", False, True)
    with pytest.raises(CoreError, match="FAILURE_ANALYSIS_REQUIRED"):
        retry_decision(2, 2, "medium", True, False)
    retry_decision(2, 2, "medium", True, True)


def test_analyst_cannot_override_exhausted_assumption_budget() -> None:
    with pytest.raises(CoreError, match="RETRY_REPLAN_REQUIRED"):
        retry_decision(3, 1, "low", True, True)
    for risk in ("high", "critical"):
        retry_decision(1, 1, risk, True, False)
        with pytest.raises(CoreError, match="RETRY_HUMAN_REQUIRED"):
            retry_decision(2, 1, risk, True, True)


@pytest.mark.parametrize("failures,similar", [(0, 0), (-1, 0), (1, 2), (1, -1), (True, 0)])
def test_invalid_counters_cannot_authorize_retry(failures: int, similar: int) -> None:
    with pytest.raises(CoreError, match="RETRY_INVALID"):
        retry_decision(failures, similar, "low", True, False)
