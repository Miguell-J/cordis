"""Dependency semantics independent of task execution/provider adapters."""

from __future__ import annotations

import pytest

from codex_orchestrator.core.dag import TaskDAG
from codex_orchestrator.core.errors import CoreError


def task(task_id: str, *dependencies: str) -> dict[str, object]:
    return {"id": task_id, "dependencies": list(dependencies)}


def test_simple_dag_advances_only_after_success() -> None:
    dag = TaskDAG([task("T001"), task("T002", "T001")])
    statuses = {"T001": "pending", "T002": "pending"}
    assert dag.ready(statuses) == ["T001"]
    assert dag.blocked(statuses) == {"T002": ["T001"]}
    assert not dag.complete(statuses)
    statuses["T001"] = "running"
    assert dag.ready(statuses) == []
    statuses["T001"] = "success"
    assert dag.ready(statuses) == ["T002"]
    statuses["T002"] = "success"
    assert dag.complete(statuses)


def test_branched_dag_waits_for_every_parent() -> None:
    dag = TaskDAG(
        [task("T001"), task("T002", "T001"), task("T003", "T001"), task("T004", "T002", "T003")]
    )
    statuses = {"T001": "success", "T002": "success", "T003": "running", "T004": "pending"}
    assert dag.ready(statuses) == []
    assert dag.blocked(statuses) == {"T004": ["T003"]}
    statuses["T003"] = "success"
    assert dag.ready(statuses) == ["T004"]


def test_independent_tasks_are_ready_deterministically() -> None:
    tasks = [task("T003"), task("T001"), task("T002")]
    statuses = {"T003": "pending", "T001": "ready", "T002": "pending"}
    expected = ["T001", "T002", "T003"]
    assert TaskDAG(tasks).ready(statuses) == expected
    assert TaskDAG(list(reversed(tasks))).ready(dict(reversed(list(statuses.items())))) == expected


@pytest.mark.parametrize("status", ["running", "blocked", "failed", "cancelled"])
def test_unsuccessful_dependency_never_unblocks_child(status: str) -> None:
    dag = TaskDAG([task("T001"), task("T002", "T001")])
    statuses = {"T001": status, "T002": "ready"}
    assert dag.ready(statuses) == []
    assert dag.blocked(statuses)["T002"] == ["T001"]
    assert not dag.complete(statuses)


def test_explicitly_blocked_task_stays_blocked_with_satisfied_dependencies() -> None:
    dag = TaskDAG([task("T001")])
    assert dag.ready({"T001": "blocked"}) == []
    assert dag.blocked({"T001": "blocked"}) == {"T001": []}


@pytest.mark.parametrize(
    "tasks,code",
    [
        ([], "DAG_INVALID"),
        ([task("T001"), task("T001")], "DAG_DUPLICATE_TASK"),
        ([task("T001", "T999")], "DAG_MISSING_DEPENDENCY"),
        ([task("T001", "T001")], "DAG_CYCLE"),
        ([task("T001", "T002"), task("T002", "T001")], "DAG_CYCLE"),
        ([task("T001", "T002"), task("T002", "T003"), task("T003", "T001")], "DAG_CYCLE"),
        ([task("T001"), task("T002", "T001", "T001")], "DAG_INVALID"),
        ([{"id": "T001", "dependencies": "T002"}], "DAG_INVALID"),
        ([{"id": "T001", "dependencies": [123]}], "DAG_INVALID"),
        ([{"id": 123, "dependencies": []}], "DAG_INVALID"),
    ],
)
def test_invalid_graphs_are_rejected(tasks: list[dict[str, object]], code: str) -> None:
    with pytest.raises(CoreError, match=code):
        TaskDAG(tasks)


@pytest.mark.parametrize("method", ["ready", "blocked", "complete"])
@pytest.mark.parametrize(
    "statuses", [{}, {"T001": "unknown"}, {"T001": "success", "T999": "success"}]
)
def test_corrupt_statuses_fail_closed(method: str, statuses: dict[str, str]) -> None:
    dag = TaskDAG([task("T001")])
    with pytest.raises(CoreError, match="TASK_STATUS_INVALID"):
        getattr(dag, method)(statuses)


def test_descendants_include_requested_tasks_but_not_unrelated_branches() -> None:
    dag = TaskDAG(
        [task("T001"), task("T002", "T001"), task("T003", "T001"), task("T004", "T002", "T003")]
    )
    assert dag.descendants(["T002"]) == {"T002", "T004"}
    assert dag.descendants(["T001"]) == {"T001", "T002", "T003", "T004"}
    assert dag.descendants([]) == set()
    with pytest.raises(CoreError, match="TASK_UNKNOWN"):
        dag.descendants(["T999"])


def test_loaded_graph_is_not_affected_by_mutated_input() -> None:
    tasks = [task("T001"), task("T002", "T001")]
    dag = TaskDAG(tasks)
    tasks[1]["dependencies"] = []
    assert dag.ready({"T001": "pending", "T002": "pending"}) == ["T001"]
