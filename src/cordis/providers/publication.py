"""Explicit operator publication of an already reviewed isolated integration."""

from __future__ import annotations

from pathlib import Path

from cordis.application import Runtime
from cordis.core.contracts import canonical_json
from cordis.core.errors import CoreError
from cordis.core.evidence import require_orchestrator, validate_actor
from cordis.core.execution import require_settled
from cordis.core.gates import evaluate
from cordis.core.state import Actor, RunState, record_event
from cordis.execution.service import Executor, execution
from cordis.execution.worktrees import Worktrees
from cordis.providers.delivery import parse_document, read_regular


class Delivery:
    """No push, invented reviews, merge conflict resolution or implicit replay."""

    def __init__(self, runtime: Runtime) -> None:
        self.runtime = runtime

    def publish(
        self,
        run_id: str,
        repository: Path,
        expected_head: str,
        actor: Actor,
        reason: str,
        *,
        expected_branch: str,
        recover: bool = False,
    ) -> dict[str, object]:
        validate_actor(actor)
        if not reason.strip():
            raise CoreError("REASON_REQUIRED", "Publication requires an operator audit reason")
        store = self.runtime.store
        with Executor(self.runtime).lease(run_id) as lease_fd:
            run = store.load(run_id)
            require_orchestrator(run, actor)
            require_settled(run)
            if not evaluate(run).completion_eligible:
                raise CoreError(
                    "DELIVERY_GATES", "Publication requires current independent completion gates"
                )
            managed = execution(run)
            if repository.resolve() != Path(managed["repository"]).resolve():
                raise CoreError(
                    "DELIVERY_TARGET", "Publication target differs from configured repository"
                )
            git = Worktrees(repository, lease_fd=lease_fd)
            branch = git._git(repository, "symbolic-ref", "--short", "HEAD").strip()
            if branch != expected_branch:
                raise CoreError(
                    "DELIVERY_TARGET", "Source branch differs from operator-reviewed target"
                )
            head = git.head()
            expected = git._commit_id(expected_head)
            if expected != managed["base"]:
                raise CoreError(
                    "DELIVERY_TARGET", "Expected HEAD must equal configured source base"
                )
            integrations = [
                item
                for item in managed["integrations"].values()
                if (
                    item["phase"] == "success"
                    and item["plan_revision"] == run["plan_revision"]
                    and item["work_revision"] == run["work_revision"]
                    and item["evidence"] in run["gates"]["integration"]["evidence"]
                )
            ]
            if not integrations:
                raise CoreError("DELIVERY_INTEGRATION", "No current reviewed managed integration")
            integration = max(integrations, key=lambda item: item["sequence"])
            latest_commits = []
            for task_id in sorted(run["task_status"]):
                attempt = managed["attempts"].get(managed["latest"].get(task_id, ""))
                if not attempt or attempt["phase"] != "success" or not attempt["commit"]:
                    raise CoreError(
                        "DELIVERY_INTEGRATION", "Current task lacks successful managed output"
                    )
                latest_commits.append(attempt["commit"])
            if integration["commits"] != latest_commits:
                raise CoreError(
                    "DELIVERY_INTEGRATION", "Integration differs from current task outputs"
                )
            commit = integration["commit"]
            assert commit is not None
            git._git(repository, "merge-base", "--is-ancestor", expected, commit)
            binding: dict[str, object] = {
                "schema_version": "1",
                "run_id": run_id,
                "repository": str(repository.resolve()),
                "branch": branch,
                "base": expected,
                "commit": commit,
                "plan_revision": run["plan_revision"],
                "work_revision": run["work_revision"],
                "integration": integration["evidence"],
                "validation": run["gates"]["validation"]["report"],
                "global_audit": run["gates"]["global_audit"]["report"],
            }
            journal = store.path(run_id, "outcomes/delivery-publication.json")
            previous: dict[str, object] | None = None
            if journal.exists():
                if journal.is_symlink() or not journal.is_file():
                    raise CoreError(
                        "DELIVERY_JOURNAL", "Publication journal must be a regular file"
                    )
                content = read_regular(journal.parent, journal.name)
                if content is None:
                    raise CoreError("DELIVERY_JOURNAL", "Publication journal disappeared")
                previous = parse_document(content)
                if canonical_json(previous) != content or previous.get("status") not in {
                    "intent",
                    "not_applied",
                    "published",
                }:
                    raise CoreError("DELIVERY_JOURNAL", "Invalid canonical publication journal")
                if previous.get("binding") != binding:
                    raise CoreError(
                        "DELIVERY_JOURNAL",
                        "Existing publication belongs to another target or revision",
                    )
                if previous.get("status") == "published" and head == commit:
                    return previous
                if previous.get("status") == "intent":
                    if not recover:
                        raise CoreError(
                            "DELIVERY_UNCERTAIN",
                            "Inspect target then explicitly recover publication",
                        )
                    if head not in {expected, commit}:
                        raise CoreError(
                            "DELIVERY_TARGET", "Target moved during uncertain publication"
                        )
                    status = "published" if head == commit else "not_applied"
                    return self._record(run_id, binding, status, head, journal, actor, reason)
            if recover:
                raise CoreError("DELIVERY_JOURNAL", "No uncertain publication to recover")
            if head != expected:
                raise CoreError(
                    "DELIVERY_TARGET", "Source HEAD changed since operator-reviewed base"
                )
            # Persist intent before touching source HEAD. The dispatch lease fences
            # managed changes and run revisions until journal/result registration.
            self._record(run_id, binding, "intent", head, journal, actor, reason)
            git._git(repository, "merge", "--no-overwrite-ignore", "--ff-only", "--no-edit", commit)
            actual = git.head()
            if actual != commit:
                raise CoreError(
                    "DELIVERY_UNCERTAIN", "Inspect actual source HEAD before explicit recovery"
                )
            return self._record(run_id, binding, "published", actual, journal, actor, reason)

    def _record(
        self,
        run_id: str,
        binding: dict[str, object],
        status: str,
        head: str,
        journal: Path,
        actor: Actor,
        reason: str,
    ) -> dict[str, object]:
        receipt: dict[str, object] = {
            "binding": binding,
            "status": status,
            "actual_head": head,
            "actor": dict(actor),
        }
        self.runtime.store._atomic(journal, canonical_json(receipt))
        with self.runtime.store.edit(run_id) as current:
            self._check_current(current, binding)
            reference = self.runtime.store.put(
                current, canonical_json(receipt), kind="delivery-publication"
            )
            record_event(current, "delivery_publication_" + status, actor, reason, [reference])
        return receipt

    @staticmethod
    def _check_current(run: RunState, binding: dict[str, object]) -> None:
        if (run["plan_revision"], run["work_revision"]) != (
            binding["plan_revision"],
            binding["work_revision"],
        ) or not evaluate(run).completion_eligible:
            raise CoreError("DELIVERY_GATES", "Reviewed run changed during publication")
