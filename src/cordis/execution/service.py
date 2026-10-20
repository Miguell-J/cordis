"""Bounded local execution, durable attempts and explicit recovery commands."""

import os
import subprocess
import sys
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from threading import Lock
from typing import cast
from uuid import uuid4

from ..application import Runtime, command
from ..core.contracts import canonical_json, read_json
from ..core.errors import CoreError
from ..core.evidence import require_evidence, require_orchestrator
from ..core.execution import (
    Attempt,
    Execution,
    ExecutionSpec,
    Failure,
    check_repair,
    require_settled,
)
from ..core.isolation import conflicts, normalize_scope
from ..core.recovery import fingerprint, retry_decision, route
from ..core.state import Actor, AgentResult, RunState, record_event
from .worktrees import Worktrees


def execution(run: RunState) -> Execution:
    result = run.get("execution")
    if result is None:
        raise CoreError("EXECUTION_NOT_CONFIGURED", "Configure execution first")
    return result


class Executor:
    def __init__(self, runtime: Runtime) -> None:
        self.runtime = runtime
        self.store = runtime.store
        self._lease_context: ContextVar[int | None] = ContextVar("execution_lease", default=None)
        self._launch_lock = Lock()

    @property
    def _lease_fd(self) -> int | None:
        return self._lease_context.get()

    @contextmanager
    def lease(self, run_id: str) -> Iterator[int]:
        if os.name != "posix":
            raise CoreError("PLATFORM_UNSUPPORTED", "Managed execution requires POSIX leases")
        import fcntl

        path = self.store.path(run_id, ".dispatch-lock")
        fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise CoreError(
                    "EXECUTION_BUSY", "A dispatcher or worker still holds ownership"
                ) from error
            token = self._lease_context.set(fd)
            try:
                yield fd
            finally:
                self._lease_context.reset(token)
        finally:
            # Do not LOCK_UN: children share the open file description until their effects end.
            os.close(fd)

    def configure(self, run_id: str, repository: Path, actor: Actor, reason: str) -> RunState:
        git = Worktrees(repository)
        with self.lease(run_id), self.store.edit(run_id) as run:
            command(run, actor, reason)
            require_orchestrator(run, actor)
            if run["schema_version"] != "0.3":
                raise CoreError("MIGRATION_REQUIRED", "Migrate the v0.2 snapshot explicitly")
            if run.get("execution") or any(s != "pending" for s in run["task_status"].values()):
                raise CoreError("EXECUTION_CONFIGURED", "Configure once before tasks start")
            for task in run["plan"]["tasks"]:
                for scope in task["write_scope"]:
                    normalize_scope(scope)
            run["execution"] = Execution(
                repository=str(git.repository),
                base=git.head(),
                attempts={},
                latest={},
                failures={},
                integrations={},
            )
            record_event(run, "execution_configured", actor, reason, [run["plan_ref"]])
        return run

    def _spec(self, run: RunState, document: object) -> ExecutionSpec:
        self.store.contracts.validate("execution-spec", document)
        spec = cast(ExecutionSpec, document)
        if set(spec["commands"]) != set(run["task_status"]):
            raise CoreError("EXECUTION_SPEC_INVALID", "Commands must cover exactly the plan tasks")
        if any("\x00" in arg for value in spec["commands"].values() for arg in value["argv"]):
            raise CoreError("EXECUTION_SPEC_INVALID", "argv cannot contain NUL")
        return spec

    def _workspace(self, run_id: str, identifier: str) -> Path:
        root = self.store.path(run_id, "workspaces")
        root.mkdir(exist_ok=True)
        return self.store.path(run_id, f"workspaces/{identifier}")

    def _reserve(self, run_id: str, task_id: str, spec: ExecutionSpec, actor: Actor) -> Attempt:
        run = self.store.load(run_id)
        state = execution(run)
        git = Worktrees(Path(state["repository"]), lease_fd=self._lease_fd)
        task = next(t for t in run["plan"]["tasks"] if t["id"] == task_id)
        identifier = uuid4().hex
        base = state["base"]
        attempt = Attempt(
            id=identifier,
            task_id=task_id,
            plan_revision=run["plan_revision"],
            work_revision=run["work_revision"],
            command=spec["commands"][task_id],
            base=base,
            workspace=str(self._workspace(run_id, identifier)),
            branch=f"orchestrator/{run_id}/{identifier}",
            phase="reserved",
            commit=None,
            outcome_ref=None,
            failure=None,
        )
        with self.store.edit(run_id) as current:
            require_orchestrator(current, actor)
            command(current, actor, "Reserve bounded execution")
            state = execution(current)
            check_repair(current, [task_id], "execution")
            if (
                current["plan_revision"] != run["plan_revision"]
                or current["work_revision"] != run["work_revision"]
            ):
                raise CoreError("REPORT_STALE", "Run changed while preparing dependency workspace")
            self.runtime._start_task(
                current,
                task_id,
                Actor(id=f"worker-{identifier}", role=task["owner_role"]),
                "Reserve isolated task",
            )
            state["attempts"][identifier] = attempt
            state["latest"][task_id] = identifier
            ref = self.store.put(current, canonical_json(attempt), kind="execution-intent")
            record_event(current, "attempt_reserved", actor, "Persist intent before launch", [ref])
        # A persisted reservation fences mutations before dependency Git side effects.
        if task["dependencies"]:
            state = execution(self.store.load(run_id))
            commits = [
                state["attempts"][state["latest"][d]]["commit"] for d in task["dependencies"]
            ]
            try:
                base = git.combine(
                    self._workspace(run_id, f"base-{identifier}"),
                    f"orchestrator/{run_id}/base-{identifier}",
                    base,
                    [c for c in commits if c],
                )
            except CoreError as error:
                folder = self.store.path(run_id, "outcomes")
                folder.mkdir(exist_ok=True)
                self.store._atomic(
                    self.store.path(run_id, f"outcomes/{identifier}.json"),
                    canonical_json(
                        {"exit_code": -1, "code": "DEPENDENCY_CONFLICT", "output": error.message}
                    ),
                )
            else:
                with self.store.edit(run_id) as current:
                    execution(current)["attempts"][identifier]["base"] = base
                    record_event(
                        current,
                        "dependency_base_prepared",
                        actor,
                        "Record actual ancestor tree before task launch",
                        details={"attempt": identifier, "base": base},
                    )
                attempt["base"] = base
        return attempt

    def _launch(self, run_id: str, attempt: Attempt, fd: int, repository: str) -> None:
        receipt = self.store.path(run_id, f"outcomes/{attempt['id']}.json")
        if receipt.exists():
            return
        # RunStore's writer lease is nonblocking; serialize concurrent dispatch reads
        # because load also rebuilds projections while holding that writer lease.
        with self._launch_lock:
            run = self.store.load(run_id)
        state = execution(run)
        task_id = attempt["task_id"]
        actor = run["task_actors"].get(task_id)
        task = next((task for task in run["plan"]["tasks"] if task["id"] == task_id), None)
        if (
            state["attempts"].get(attempt["id"]) != attempt
            or state["latest"].get(task_id) != attempt["id"]
            or attempt["phase"] != "reserved"
            or run["state"] != "execution"
            or run["task_status"].get(task_id) != "running"
            or run["plan_revision"] != attempt["plan_revision"]
            or run["work_revision"] != attempt["work_revision"]
            or repository != state["repository"]
            or task is None
            or actor is None
            or actor != Actor(id=f"worker-{attempt['id']}", role=task["owner_role"])
        ):
            raise CoreError("EXECUTION_CONTEXT_INVALID", "Attempt is not the current reservation")
        folder = self.store.path(run_id, "outcomes")
        folder.mkdir(exist_ok=True)
        context_path = self.store.path(run_id, f"outcomes/{attempt['id']}.context.json")
        context = {
            "schema_version": "1",
            "run_id": run["run_id"],
            "task_id": task_id,
            "attempt_id": attempt["id"],
            "actor": dict(actor),
            "plan_ref": run["plan_ref"],
            "plan_revision": attempt["plan_revision"],
            "work_revision": attempt["work_revision"],
            "base": attempt["base"],
            "workspace": str(Path(attempt["workspace"]).absolute()),
            "task": task,
        }
        # An existing context fences a second launch, including after a partial launch failure.
        with context_path.open("xb") as destination:
            destination.write(canonical_json(context))
            destination.flush()
            os.fsync(destination.fileno())
        git = Worktrees(Path(repository), lease_fd=fd)
        git.create(Path(attempt["workspace"]), attempt["branch"], attempt["base"])
        spec_path = self.store.path(run_id, f"outcomes/{attempt['id']}.spec.json")
        self.store._atomic(spec_path, canonical_json(attempt["command"]))
        receipt = self.store.path(run_id, f"outcomes/{attempt['id']}.json")
        # This method runs once for a newly reserved attempt; recovery never calls it.
        subprocess.run(
            [
                sys.executable,
                "-m",
                "cordis.execution.process",
                str(spec_path),
                attempt["workspace"],
                str(receipt),
                str(fd),
                str(context_path),
            ],
            pass_fds=(fd,),
            stdin=subprocess.DEVNULL,
            check=True,
        )

    def _failure(self, run: RunState, task_id: str | None, code: str, ref: str) -> str:
        state = execution(run)
        identifier = uuid4().hex
        category = "integration" if task_id is None else "local"
        if task_id is not None and code in {
            "CALL_TIMEOUT",
            "PROCESS_START_FAILED",
            "INTERRUPTED",
            "GIT_FAILED",
            "OUTCOME_INVALID",
        }:
            category = "environment"
        if code in {"WRITE_SCOPE_VIOLATION", "OUTPUT_UNSAFE", "SCOPE_INVALID"}:
            category = "security"
        if code == "DEPENDENCY_CONFLICT":
            category = "contract"
        assumption = f"{run['plan_ref']}:{task_id or 'integration'}"
        state["failures"][identifier] = Failure(
            id=identifier,
            task_id=task_id,
            category=category,
            code=code,
            assumption=assumption,
            fingerprint=fingerprint(category, code, assumption),
            evidence=[ref],
            route=route(category),
            analyst=None,
            retry_authorized=False,
            change=None,
            plan_revision=run["plan_revision"],
        )
        if category == "security":
            run["extra_human_gates"] = sorted(
                set(run["extra_human_gates"]) | {f"human:failure:f{identifier}"}
            )
        return identifier

    def _finish(self, run_id: str, identifier: str) -> None:
        run = self.store.load(run_id)
        state = execution(run)
        attempt = state["attempts"][identifier]
        if attempt["phase"] not in {"reserved", "running"}:
            return
        receipt = self.store.path(run_id, f"outcomes/{identifier}.json")
        outcome: dict[str, object]
        if receipt.exists():
            try:
                raw = read_json(receipt)
                if (
                    not isinstance(raw, dict)
                    or type(raw.get("exit_code")) is not int
                    or not isinstance(raw.get("code"), str)
                    or not raw["code"]
                    or not isinstance(raw.get("output"), str)
                ):
                    raise CoreError("OUTCOME_INVALID", "Malformed durable command receipt")
                outcome = cast(dict[str, object], raw)
            except CoreError as error:
                outcome = {"exit_code": -1, "code": "OUTCOME_INVALID", "output": error.message}
        else:
            outcome = {
                "exit_code": -1,
                "code": "INTERRUPTED",
                "output": "No durable outcome; inspect effects before retry",
            }
        successful = outcome.get("exit_code") == 0 and outcome.get("code") == "PROCESS_EXIT"
        commit = None
        changed: list[str] = []
        delivery_receipt: dict[str, object] | None = None
        if successful:
            try:
                from cordis.providers.delivery import validate_attempt_delivery

                delivery_receipt = validate_attempt_delivery(run, attempt, outcome)
                git = Worktrees(Path(state["repository"]), lease_fd=self._lease_fd)
                task = next(t for t in run["plan"]["tasks"] if t["id"] == attempt["task_id"])
                changed = git.changed(Path(attempt["workspace"]), attempt["base"])
                commit = git.commit(
                    Path(attempt["workspace"]),
                    attempt["base"],
                    task["write_scope"],
                    f"Task {attempt['task_id']} attempt {identifier}",
                )
            except CoreError as error:
                successful = False
                outcome["code"], outcome["error"] = error.code, error.message
        with self.store.edit(run_id) as current:
            state = execution(current)
            attempt = state["attempts"][identifier]
            if attempt["phase"] not in {"reserved", "running"}:
                return
            ref = self.store.put(current, canonical_json(outcome), kind="process-outcome")
            artifact = self.store.put(
                current,
                canonical_json(
                    {
                        "attempt": identifier,
                        "base": attempt["base"],
                        "commit": commit,
                        "changed": changed,
                    }
                ),
                kind="git-output",
                folder="artifacts",
            )
            actor = current["task_actors"][attempt["task_id"]]
            delivery_ref = (
                self.store.put(
                    current,
                    canonical_json(delivery_receipt),
                    kind="agent-delivery",
                    folder="artifacts",
                )
                if successful and delivery_receipt is not None
                else None
            )
            result = AgentResult(
                schema_version="0.1",
                run_id=run_id,
                task_id=attempt["task_id"],
                agent_role=actor["role"],
                status="success" if successful else "failed",
                summary="Local execution completed" if successful else str(outcome["code"]),
                evidence=[ref],
                artifacts=[artifact],
                assumptions=[],
                unresolved=[] if successful else [str(outcome["code"])],
                recommended_next_action="Integrate and validate"
                if successful
                else "Inspect and classify failure",
                changed_resources=changed,
                metadata={
                    "plan_revision": attempt["plan_revision"],
                    "work_revision": attempt["work_revision"],
                    "attempt_id": identifier,
                    **({"delivery_ref": delivery_ref} if delivery_ref is not None else {}),
                },
            )
            self.runtime._record_task(current, result, actor, "Ingest durable execution outcome")
            attempt["phase"] = (
                "success"
                if successful
                else "interrupted"
                if outcome["code"] == "INTERRUPTED"
                else "failed"
            )
            attempt["commit"], attempt["outcome_ref"] = commit, ref
            if not successful:
                attempt["failure"] = self._failure(
                    current, attempt["task_id"], str(outcome["code"]), ref
                )
            record_event(
                current,
                "attempt_finalized",
                actor,
                "Outcome and task result accepted atomically",
                [ref, artifact],
            )

    def _triage(self, run_id: str, actor: Actor) -> None:
        run = self.store.load(run_id)
        if run["state"] == "execution" and any(s == "failed" for s in run["task_status"].values()):
            refs = [a["outcome_ref"] for a in execution(run)["attempts"].values() if a["failure"]]
            self.runtime.transition(
                run_id,
                "failure_triage",
                actor,
                "Drain complete; inspect failed tasks",
                [r for r in refs if r],
            )

    def run(self, run_id: str, document: object, actor: Actor, reason: str) -> RunState:
        with self.lease(run_id) as fd:
            run = self.store.load(run_id)
            command(run, actor, reason)
            require_orchestrator(run, actor)
            require_settled(run)
            execution(run)
            spec = self._spec(run, document)
            if run["state"] != "execution":
                raise CoreError("TASK_BLOCKED", "Dispatch requires execution stage")
            while True:
                status = self.runtime.inspect(run_id)
                ready = cast(list[str], status["startable"])[: spec["max_workers"]]
                if not ready:
                    break
                attempts: list[Attempt] = []
                try:
                    for task_id in ready:
                        attempts.append(self._reserve(run_id, task_id, spec, actor))
                    # Workers do not access RunStore; only the coordinator mutates run state.
                    with ThreadPoolExecutor(max_workers=spec["max_workers"]) as pool:
                        futures = [
                            pool.submit(self._launch, run_id, a, fd, execution(run)["repository"])
                            for a in attempts
                        ]
                        for attempt, future in zip(attempts, futures, strict=True):
                            try:
                                future.result()
                            except (CoreError, OSError, subprocess.SubprocessError) as error:
                                receipt = self.store.path(run_id, f"outcomes/{attempt['id']}.json")
                                if not receipt.exists():
                                    receipt.parent.mkdir(exist_ok=True)
                                    code = (
                                        error.code
                                        if isinstance(error, CoreError)
                                        else "PROCESS_START_FAILED"
                                    )
                                    self.store._atomic(
                                        receipt,
                                        canonical_json(
                                            {
                                                "exit_code": -1,
                                                "code": code,
                                                "output": str(error),
                                            }
                                        ),
                                    )
                finally:
                    for attempt in attempts:
                        self._finish(run_id, attempt["id"])
                self._triage(run_id, actor)
                if self.store.load(run_id)["state"] != "execution":
                    break
        return self.store.load(run_id)

    def recover(self, run_id: str, actor: Actor, reason: str) -> RunState:
        with self.lease(run_id):
            run = self.store.load(run_id)
            command(run, actor, reason)
            require_orchestrator(run, actor)
            for identifier in execution(run)["attempts"]:
                self._finish(run_id, identifier)
            self._triage(run_id, actor)
            with self.store.edit(run_id) as current:
                record_event(current, "execution_recovered", actor, reason)
        return self.store.load(run_id)

    def classify(
        self,
        run_id: str,
        failure_id: str,
        category: str,
        actor: Actor,
        reason: str,
        evidence: list[str],
    ) -> RunState:
        category = category.casefold().strip()
        with self.lease(run_id), self.store.edit(run_id) as run:
            command(run, actor, reason, evidence)
            require_settled(run)
            if (
                actor["role"] != "failure-analyst"
                or actor["id"] == run["orchestrator_id"]
                or actor["id"] in run["contributors"]
            ):
                raise CoreError(
                    "AUTHORITY_DENIED", "Classification requires a distinct failure analyst"
                )
            failure = execution(run)["failures"].get(failure_id)
            if failure is None:
                raise CoreError("FAILURE_NOT_FOUND", failure_id)
            require_evidence(run, evidence)
            if run["state"] != "failure_triage" or failure["retry_authorized"]:
                raise CoreError(
                    "FAILURE_CLASSIFICATION_INVALID", "Classify pending failures during triage"
                )
            failure["category"], failure["route"], failure["analyst"] = (
                category,
                route(category),
                actor["id"],
            )
            # Original fingerprint is immutable: reclassification cannot erase repeated failures.
            failure["evidence"] = sorted(set(failure["evidence"] + evidence))
            if category in {"ambiguous", "security", "safety"}:
                run["extra_human_gates"] = sorted(
                    set(run["extra_human_gates"]) | {f"human:failure:f{failure_id}"}
                )
            record_event(
                run,
                "failure_classified",
                actor,
                reason,
                evidence,
                details={"failure": failure_id, "category": category},
            )
        return run

    def retry(
        self,
        run_id: str,
        failure_id: str,
        change: str,
        actor: Actor,
        reason: str,
        evidence: list[str],
    ) -> RunState:
        with self.lease(run_id), self.store.edit(run_id) as run:
            command(run, actor, reason, evidence)
            require_orchestrator(run, actor)
            require_settled(run)
            require_evidence(run, evidence)
            if run["state"] != "failure_triage":
                raise CoreError("TRANSITION_INVALID", "Retry authorization requires failure triage")
            state = execution(run)
            failure = state["failures"].get(failure_id)
            if failure is None:
                raise CoreError("FAILURE_NOT_FOUND", failure_id)
            if failure["retry_authorized"]:
                raise CoreError(
                    "RETRY_ALREADY_AUTHORIZED", "This failure already has a retry receipt"
                )
            if failure["route"] not in {"execution", "integration"}:
                raise CoreError("RETRY_ROUTE_BLOCKED", f"Failure requires {failure['route']}")
            related = [
                f for f in state["failures"].values() if f["assumption"] == failure["assumption"]
            ]
            retry_decision(
                len(related),
                sum(f["fingerprint"] == failure["fingerprint"] for f in related),
                run["risk"],
                bool(change.strip()) and bool(set(evidence) - set(failure["evidence"])),
                failure["analyst"] is not None,
            )
            failure["retry_authorized"], failure["change"] = True, change
            run["retry_counters"][failure["assumption"]] = (
                run["retry_counters"].get(failure["assumption"], 0) + 1
            )
            record_event(
                run,
                "retry_authorized",
                actor,
                reason,
                evidence,
                details={"failure": failure_id, "change": change, "route": failure["route"]},
            )
        return run

    def overlaps(self, run_id: str) -> list[list[str]]:
        tasks = self.store.load(run_id)["plan"]["tasks"]
        return [
            [a["id"], b["id"]]
            for i, a in enumerate(tasks)
            for b in tasks[i + 1 :]
            if conflicts(a["write_scope"], b["write_scope"])
        ]
