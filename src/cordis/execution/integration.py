"""Journaled Git integration; conflict resolution and retry approval remain explicit."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING
from uuid import uuid4

from ..application import command
from ..core.contracts import canonical_json
from ..core.dag import TaskDAG
from ..core.errors import CoreError
from ..core.evidence import add_contributor
from ..core.execution import Integration
from ..core.state import Actor, AgentResult, RunState, record_event
from .worktrees import Worktrees

if TYPE_CHECKING:
    from .service import Executor


def integrate(executor: Executor, run_id: str, actor: Actor, reason: str) -> RunState:
    """Merge successful attempts and record the integration gate, never validation/audit.

    Git conflicts retain their worktree. The caller records triage and changed evidence,
    authorizes a retry, and resolves/commits the conflict before retrying integration.
    A new input commit set receives a fresh workspace rather than reusing stale merges.
    """
    from .service import execution

    with executor.lease(run_id):
        with executor.store.edit(run_id) as run:
            command(run, actor, reason)
            if actor["role"] != "integrator" or run["state"] != "integration":
                raise CoreError(
                    "REPORT_STAGE", "Git integration requires integration stage and role"
                )
            if not TaskDAG(run["plan"]["tasks"]).complete(run["task_status"]):
                raise CoreError("TASKS_INCOMPLETE", "Integration requires successful tasks")
            add_contributor(run, actor)
            state = execution(run)
            commits: list[str] = []
            for task_id in sorted(run["task_status"]):
                attempt = state["attempts"].get(state["latest"].get(task_id, ""))
                if not attempt or attempt["phase"] != "success" or not attempt["commit"]:
                    raise CoreError(
                        "INTEGRATION_INPUT_MISSING", f"No successful Git output: {task_id}"
                    )
                if attempt["plan_revision"] != run["plan_revision"]:
                    raise CoreError("REPORT_STALE", "Task output belongs to an older plan")
                commits.append(attempt["commit"])
            matching = [
                item
                for item in state["integrations"].values()
                if item["plan_revision"] == run["plan_revision"]
                and item["base"] == state["base"]
                and item["commits"] == commits
            ]
            previous = max(matching, key=lambda i: i["sequence"]) if matching else None
            if previous and previous["phase"] == "failed":
                failure = state["failures"].get(previous["failure"] or "")
                if not failure or not failure["retry_authorized"]:
                    raise CoreError(
                        "RETRY_NOT_AUTHORIZED", "Integration failure requires explicit retry"
                    )
            same_revision = previous and previous["work_revision"] == run["work_revision"]
            if same_revision and previous and previous["phase"] != "failed":
                operation = previous
            else:
                identifier = uuid4().hex
                workspace = str(executor._workspace(run_id, f"integration-{identifier}"))
                branch = f"orchestrator/{run_id}/integration-{identifier}"
                if previous and previous["phase"] in {"failed", "success"}:
                    workspace, branch = previous["workspace"], previous["branch"]
                operation = Integration(
                    sequence=len(run["history"]) + 1,
                    id=identifier,
                    base=state["base"],
                    commits=commits,
                    workspace=workspace,
                    branch=branch,
                    phase="reserved",
                    commit=None,
                    evidence=None,
                    failure=None,
                    plan_revision=run["plan_revision"],
                    work_revision=run["work_revision"],
                )
                state["integrations"][identifier] = operation
                ref = executor.store.put(run, canonical_json(operation), kind="integration-intent")
                record_event(run, "integration_reserved", actor, reason, [ref])
        if operation["phase"] != "success":
            try:
                git = Worktrees(Path(state["repository"]), lease_fd=executor._lease_fd)
                commit = git.combine(
                    Path(operation["workspace"]),
                    operation["branch"],
                    operation["base"],
                    operation["commits"],
                )
            except CoreError as error:
                with executor.store.edit(run_id) as current:
                    item = execution(current)["integrations"][operation["id"]]
                    ref = executor.store.put(
                        current,
                        canonical_json(
                            {
                                "operation": item["id"],
                                "code": error.code,
                                "error": error.message,
                                "workspace": item["workspace"],
                                "commits": item["commits"],
                            }
                        ),
                        kind="integration-failure",
                    )
                    item["phase"], item["evidence"] = "failed", ref
                    item["failure"] = executor._failure(current, None, error.code, ref)
                    record_event(current, "integration_failed", actor, reason, [ref])
                return executor.store.load(run_id)
            with executor.store.edit(run_id) as current:
                item = execution(current)["integrations"][operation["id"]]
                if (item["plan_revision"], item["work_revision"]) != (
                    current["plan_revision"],
                    current["work_revision"],
                ):
                    raise CoreError("REPORT_STALE", "Run changed during Git integration")
                artifact = executor.store.put(
                    current,
                    canonical_json(
                        {
                            "operation": item["id"],
                            "base": item["base"],
                            "commits": item["commits"],
                            "commit": commit,
                            "workspace": item["workspace"],
                        }
                    ),
                    kind="git-integration",
                    folder="artifacts",
                )
                item["phase"], item["commit"], item["evidence"] = "success", commit, artifact
                record_event(current, "integration_finalized", actor, reason, [artifact])
        run = executor.store.load(run_id)
        operation = execution(run)["integrations"][operation["id"]]
        artifact_ref = operation["evidence"]
        if artifact_ref is None:
            raise CoreError("STATE_CORRUPT", "Successful integration lacks its artifact")
        receipt = run["gates"].get("integration")
        if (
            receipt
            and receipt["status"] == "pass"
            and artifact_ref in receipt["evidence"]
            and receipt["plan_revision"] == run["plan_revision"]
            and receipt["work_revision"] == run["work_revision"]
        ):
            return run
        result = AgentResult(
            schema_version="0.1",
            run_id=run_id,
            task_id="integration",
            agent_role="integrator",
            status="success",
            summary="Merged current task commits in an isolated Git worktree",
            evidence=sorted(run["task_results"].values()),
            artifacts=[artifact_ref],
            assumptions=[],
            unresolved=[],
            recommended_next_action="Independently validate integration",
            metadata={
                "plan_revision": run["plan_revision"],
                "work_revision": run["work_revision"],
                "integration_id": operation["id"],
            },
        )
        return executor.runtime.record_report(run_id, "integration", result, actor, reason)
