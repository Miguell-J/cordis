"""Deterministic task dependency evaluation; no scheduling side effects."""

from __future__ import annotations

import heapq
from collections.abc import Mapping, Sequence

from codex_orchestrator.core.errors import CoreError

TASK_STATUSES = frozenset(
    {"pending", "ready", "running", "success", "blocked", "failed", "cancelled"}
)


class TaskDAG:
    """An immutable dependency graph constructed from schema-validated tasks."""

    def __init__(self, tasks: Sequence[Mapping[str, object]]) -> None:
        dependencies: dict[str, tuple[str, ...]] = {}
        for task in tasks:
            task_id = task.get("id")
            parents = task.get("dependencies")
            if not isinstance(task_id, str) or not task_id:
                raise CoreError("DAG_INVALID", "Every task needs a nonempty string id")
            if task_id in dependencies:
                raise CoreError("DAG_DUPLICATE_TASK", f"Duplicate task id: {task_id}")
            if not isinstance(parents, (list, tuple)) or any(
                not isinstance(parent, str) for parent in parents
            ):
                raise CoreError(
                    "DAG_INVALID", f"{task_id}: dependencies must be a list of task ids"
                )
            parent_ids = tuple(str(parent) for parent in parents)
            if len(parent_ids) != len(set(parent_ids)):
                raise CoreError("DAG_INVALID", f"{task_id}: duplicate dependencies")
            dependencies[task_id] = tuple(sorted(parent_ids))
        if not dependencies:
            raise CoreError("DAG_INVALID", "A plan needs at least one task")
        self._task_ids = tuple(sorted(dependencies))
        children: dict[str, list[str]] = {task_id: [] for task_id in self.task_ids}
        for task_id in self.task_ids:
            for parent in dependencies[task_id]:
                if parent not in dependencies:
                    raise CoreError(
                        "DAG_MISSING_DEPENDENCY", f"{task_id} depends on unknown {parent}"
                    )
                children[parent].append(task_id)
        indegrees = {task_id: len(parents) for task_id, parents in dependencies.items()}
        pending = [task_id for task_id, degree in indegrees.items() if degree == 0]
        heapq.heapify(pending)
        visited = 0
        while pending:
            task_id = heapq.heappop(pending)
            visited += 1
            for child in children[task_id]:
                indegrees[child] -= 1
                if indegrees[child] == 0:
                    heapq.heappush(pending, child)
        if visited != len(dependencies):
            remaining = sorted(task_id for task_id, degree in indegrees.items() if degree)
            raise CoreError("DAG_CYCLE", f"Dependency cycle blocks tasks: {', '.join(remaining)}")
        self._dependencies = dependencies
        self._children = {task_id: tuple(descendants) for task_id, descendants in children.items()}

    @property
    def task_ids(self) -> tuple[str, ...]:
        return self._task_ids

    def _validate_statuses(self, statuses: Mapping[str, str]) -> None:
        if set(statuses) != set(self.task_ids):
            missing = sorted(set(self.task_ids) - set(statuses))
            unknown = sorted(set(statuses) - set(self.task_ids))
            raise CoreError(
                "TASK_STATUS_INVALID",
                f"Status task ids differ: missing={missing}, unknown={unknown}",
            )
        for task_id in self.task_ids:
            if statuses[task_id] not in TASK_STATUSES:
                raise CoreError(
                    "TASK_STATUS_INVALID", f"{task_id}: unknown status {statuses[task_id]!r}"
                )

    def ready(self, statuses: Mapping[str, str]) -> list[str]:
        self._validate_statuses(statuses)
        return [
            task_id
            for task_id in self.task_ids
            if statuses[task_id] in {"pending", "ready"}
            and all(statuses[parent] == "success" for parent in self._dependencies[task_id])
        ]

    def blocked(self, statuses: Mapping[str, str]) -> dict[str, list[str]]:
        self._validate_statuses(statuses)
        result: dict[str, list[str]] = {}
        for task_id in self.task_ids:
            if statuses[task_id] not in {"pending", "ready", "blocked"}:
                continue
            unmet = [
                parent for parent in self._dependencies[task_id] if statuses[parent] != "success"
            ]
            if unmet or statuses[task_id] == "blocked":
                result[task_id] = unmet
        return result

    def complete(self, statuses: Mapping[str, str]) -> bool:
        self._validate_statuses(statuses)
        return all(statuses[task_id] == "success" for task_id in self.task_ids)

    def descendants(self, task_ids: Sequence[str]) -> set[str]:
        unknown = set(task_ids) - set(self.task_ids)
        if unknown:
            raise CoreError("TASK_UNKNOWN", f"Unknown tasks: {', '.join(sorted(unknown))}")
        affected = set(task_ids)
        pending = list(task_ids)
        while pending:
            for child in self._children[pending.pop()]:
                if child not in affected:
                    affected.add(child)
                    pending.append(child)
        return affected
