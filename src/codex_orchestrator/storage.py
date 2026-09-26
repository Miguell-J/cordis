"""Local single-writer store. run.json is authoritative; projections are replaceable."""

import hashlib
import json
import os
import re
import stat
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path, PurePosixPath
from typing import cast

from .core.contracts import MAX_JSON_BYTES, Contracts, canonical_json, read_json
from .core.dag import TaskDAG
from .core.errors import CoreError
from .core.evidence import require_evidence, validate_actor
from .core.execution import verify_execution
from .core.gates import evaluate, required_gates, synchronize
from .core.state import (
    Actor,
    AgentResult,
    Plan,
    Profile,
    RunState,
    new_run,
    record_event,
    status_for,
)
from .locking import ProcessIdentity, exclusive_lock, process_alive, process_identity

MAX_ARTIFACT_BYTES = 16 * 1024 * 1024
RUN_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
FOLDERS = ("tasks", "evidence", "artifacts", "validation", "audit")


def safe_run_id(run_id: str) -> None:
    if not RUN_ID.fullmatch(run_id):
        raise CoreError(
            "RUN_ID_INVALID", "Run ID must be 1–128 safe letters/digits/dots/underscores/hyphens"
        )


def checked_plan(contracts: Contracts, document: object) -> Plan:
    contracts.validate("plan", document)
    plan = cast(Plan, document)
    safe_run_id(plan["run_id"])
    TaskDAG(plan["tasks"])
    required_gates(plan, "software")
    return deepcopy(plan)


class RunStore:
    def __init__(self, root: Path, contracts: Contracts | None = None) -> None:
        if root.is_symlink():
            raise CoreError("PATH_UNSAFE", "Run root cannot be a symlink")
        self.root = root.absolute()
        self.contracts = contracts or Contracts()

    def directory(self, run_id: str) -> Path:
        safe_run_id(run_id)
        directory = self.root / run_id
        if directory.is_symlink():
            raise CoreError("PATH_UNSAFE", "Run directory cannot be a symlink")
        return directory

    def path(self, run_id: str, reference: str) -> Path:
        relative = PurePosixPath(reference)
        if (
            not reference
            or relative.is_absolute()
            or "\\" in reference
            or any(p in {".", ".."} for p in reference.split("/"))
        ):
            raise CoreError("PATH_UNSAFE", f"Unsafe artifact path: {reference!r}")
        path = self.directory(run_id)
        for part in relative.parts:
            path /= part
            if path.is_symlink():
                raise CoreError("PATH_UNSAFE", "Artifact paths cannot traverse symlinks")
        return path

    @contextmanager
    def locked(self, run_id: str) -> Iterator[None]:
        directory = self.directory(run_id)
        if not directory.is_dir():
            raise CoreError("RUN_NOT_FOUND", f"Run does not exist: {run_id}")
        lock = self.path(run_id, ".lock")
        with exclusive_lock(self.path(run_id, ".writer-lock")):
            if lock.exists() and not self._dead_marker(lock):
                raise CoreError(
                    "RUN_BUSY", "Lock owner is live, unknown, or legacy; inspect recovery"
                )
            self._atomic(lock, canonical_json(process_identity()))
            try:
                yield
            finally:
                lock.unlink()

    def _dead_marker(self, path: Path) -> bool:
        try:
            raw = json.loads(self._read_bytes(path))
            if not isinstance(raw, dict) or set(raw) != {"pid", "host", "boot_id", "start"}:
                return False
            if type(raw["pid"]) is not int or raw["pid"] <= 0:
                return False
            if not all(isinstance(raw[key], str) for key in ("host", "boot_id", "start")):
                return False
            return process_alive(cast(ProcessIdentity, raw)) is False
        except (ValueError, CoreError):
            return False

    def recover_lock(self, run_id: str, actor: Actor, reason: str) -> RunState:
        """Explicitly clear an absent legacy PID, retaining an auditable recovery event."""
        from .core.evidence import require_orchestrator

        with exclusive_lock(self.path(run_id, ".writer-lock")):
            run = self._load(run_id)
            require_orchestrator(run, actor)
            if not reason.strip():
                raise CoreError("REASON_REQUIRED", "Recovery requires a reason")
            marker = self.path(run_id, ".lock")
            if not marker.exists():
                raise CoreError("LOCK_NOT_STALE", "No diagnostic marker requires recovery")
            raw = self._read_bytes(marker)
            legacy = re.fullmatch(rb"pid=([1-9][0-9]*)\n?", raw)
            dead = self._dead_marker(marker)
            if legacy and Path("/proc/self/stat").exists():
                try:
                    os.kill(int(legacy[1]), 0)
                except ProcessLookupError:
                    dead = True
                except (PermissionError, OverflowError):
                    pass
            if not dead:
                raise CoreError("RUN_BUSY", "Cannot prove the diagnostic lock owner is absent")
            record_event(run, "lock_recovered", actor, reason, details={"legacy": bool(legacy)})
            self.verify(run)
            self._commit(run)
            marker.unlink()
        return run

    def migrate(self, run_id: str, actor: Actor, reason: str) -> RunState:
        """Preserve validated v0.2 evidence and initialize v0.3 execution bookkeeping."""
        from .core.evidence import require_orchestrator

        with self.locked(run_id):
            run = self._load(run_id)
            require_orchestrator(run, actor)
            if not reason.strip():
                raise CoreError("REASON_REQUIRED", "Migration requires a reason")
            if run["schema_version"] != "0.2":
                raise CoreError("MIGRATION_INVALID", "Migration requires a v0.2 snapshot")
            run["schema_version"] = "0.3"
            run["execution"] = None
            record_event(run, "migrated", actor, reason, details={"from": "0.2", "to": "0.3"})
            self.verify(run)
            self._commit(run)
        return run

    @staticmethod
    def _atomic(path: Path, data: bytes) -> None:
        descriptor, temporary = tempfile.mkstemp(prefix=".write-", dir=path.parent)
        try:
            with os.fdopen(descriptor, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, path)
            # Persist the rename on filesystems that support directory fsync (Linux/macOS).
            directory_fd = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    def put(
        self, run: RunState, data: bytes, *, kind: str = "evidence", folder: str = "evidence"
    ) -> str:
        if folder not in FOLDERS or not data or len(data) > MAX_ARTIFACT_BYTES:
            raise CoreError(
                "ARTIFACT_INVALID", "Artifact must be nonempty, at most 16 MiB, in a managed folder"
            )
        digest = hashlib.sha256(data).hexdigest()
        reference = f"{folder}/{digest}.blob"
        path = self.path(run["run_id"], reference)
        if path.exists():
            if not path.is_file() or self._read_bytes(path) != data:
                raise CoreError(
                    "EVIDENCE_CORRUPT", "Existing immutable artifact differs from its digest"
                )
        else:
            self._atomic(path, data)
        run["evidence"][reference] = {
            "path": reference,
            "sha256": digest,
            "size": len(data),
            "kind": kind,
        }
        return reference

    @staticmethod
    def _read_bytes(path: Path) -> bytes:
        if not path.is_file() or path.is_symlink():
            raise CoreError("ARTIFACT_INVALID", f"Expected a regular non-symlink file: {path}")
        with path.open("rb") as handle:
            if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
                raise CoreError("ARTIFACT_INVALID", "Evidence must be a regular file")
            data = handle.read(MAX_ARTIFACT_BYTES + 1)
        if len(data) > MAX_ARTIFACT_BYTES:
            raise CoreError("ARTIFACT_TOO_LARGE", "Artifact exceeds 16 MiB")
        return data

    def import_file(self, run: RunState, source: Path, *, kind: str = "evidence") -> str:
        return self.put(
            run,
            self._read_bytes(source),
            kind=kind,
            folder="artifacts" if kind == "artifact" else "evidence",
        )

    def verify(self, run: RunState) -> None:
        self.contracts.validate("run-state", run)
        plan = checked_plan(self.contracts, run["plan"])
        from .core.packages import binding

        bound = binding(plan)
        if bound and bound["definition"]["id"] != run["profile"]:
            raise CoreError("PROFILE_MISMATCH", "Pinned profile differs from run profile")
        if plan["run_id"] != run["run_id"] or plan["goal"] != run["goal"]:
            raise CoreError("STATE_CORRUPT", "Run and accepted plan identities differ")
        TaskDAG(plan["tasks"]).ready(run["task_status"])
        if run["status"] != status_for(run["state"]):
            raise CoreError("STATE_CORRUPT", "Status disagrees with state")
        expected = deepcopy(run)
        synchronize(expected)
        if any(expected[k] != run[k] for k in ("required_gates", "completed_gates")):
            raise CoreError("STATE_CORRUPT", "Persisted gate evaluation is inconsistent")
        for reference, evidence in run["evidence"].items():
            path = self.path(run["run_id"], reference)
            data = self._read_bytes(path)
            if (
                evidence["path"] != reference
                or len(data) != evidence["size"]
                or hashlib.sha256(data).hexdigest() != evidence["sha256"]
            ):
                raise CoreError("EVIDENCE_CORRUPT", f"Evidence digest/size mismatch: {reference}")
        require_evidence(
            run, [run["plan_ref"], *run["task_results"].values(), *run["blocking_reports"]]
        )
        self._verify_tasks(run)
        verify_execution(run)
        if self._read_bytes(self.path(run["run_id"], run["plan_ref"])) != canonical_json(plan):
            raise CoreError("STATE_CORRUPT", "Accepted plan differs from immutable plan artifact")
        last_state = "start"
        last_time = run["created_at"]
        for index, event in enumerate(run["history"], 1):
            validate_actor(event["actor"])
            if (
                event["sequence"] != index
                or event["from_state"] != last_state
                or event["timestamp"] < last_time
            ):
                raise CoreError("STATE_CORRUPT", "Event sequence/state/time is inconsistent")
            if event["kind"] != "transition" and event["from_state"] != event["to_state"]:
                raise CoreError("STATE_CORRUPT", "Only transition events may change state")
            require_evidence(run, event["evidence"], nonempty=False)
            last_state, last_time = event["to_state"], event["timestamp"]
        if last_state != run["state"] or last_time != run["updated_at"]:
            raise CoreError("STATE_CORRUPT", "History disagrees with run state")
        for name, receipt in run["gates"].items():
            if name != receipt["gate"] or name not in run["required_gates"]:
                raise CoreError("STATE_CORRUPT", "Unexpected gate receipt")
            require_evidence(run, [receipt["report"], *receipt["evidence"]])
        if run["state"] == "done" and not evaluate(run).completion_eligible:
            raise CoreError("STATE_CORRUPT", "DONE snapshot does not satisfy completion")

    def _verify_tasks(self, run: RunState) -> None:
        tasks = {task["id"]: task for task in run["plan"]["tasks"]}
        if (set(run["task_actors"]) | set(run["task_results"])) - tasks.keys():
            raise CoreError("STATE_CORRUPT", "Task actors/results reference unknown tasks")
        for task_id, status in run["task_status"].items():
            actor = run["task_actors"].get(task_id)
            result_ref = run["task_results"].get(task_id)
            if status in {"pending", "ready"}:
                if actor or result_ref:
                    raise CoreError("STATE_CORRUPT", "Pending tasks cannot have execution receipts")
                continue
            if not actor or actor["role"] != tasks[task_id]["owner_role"]:
                raise CoreError("STATE_CORRUPT", "Active/finished task requires its owner actor")
            if actor["id"] not in run["contributors"]:
                raise CoreError("STATE_CORRUPT", "Task actor missing from contributor identities")
            if status == "running":
                if result_ref:
                    raise CoreError("STATE_CORRUPT", "Running task cannot have an accepted result")
                continue
            if not result_ref:
                raise CoreError("STATE_CORRUPT", "Finished task requires an AgentResult")
            document = read_json(self.path(run["run_id"], result_ref))
            self.contracts.validate("agent-result", document)
            result = cast(AgentResult, document)
            if (
                result["run_id"] != run["run_id"]
                or result["task_id"] != task_id
                or result["agent_role"] != actor["role"]
            ):
                raise CoreError("STATE_CORRUPT", "Task result identity does not match execution")
            expected = "blocked" if result["status"] == "needs-human" else result["status"]
            if status != expected or (status == "success" and result["unresolved"]):
                raise CoreError("STATE_CORRUPT", "Task status differs from accepted result")
            require_evidence(run, result["evidence"])
            require_evidence(run, result["artifacts"], nonempty=status == "success")

    def _projections(self, run: RunState) -> None:
        self._atomic(self.path(run["run_id"], "plan.json"), canonical_json(run["plan"]))
        events = b"".join(canonical_json(event) for event in run["history"])
        self._atomic(self.path(run["run_id"], "events.jsonl"), events)

    def _commit(self, run: RunState) -> None:
        data = canonical_json(run)
        if len(data) > MAX_JSON_BYTES:
            raise CoreError("RUN_TOO_LARGE", "Snapshot exceeds 16 MiB; previous state is preserved")
        self._atomic(self.path(run["run_id"], "run.json"), data)
        self._projections(run)

    def _load(self, run_id: str) -> RunState:
        raw = read_json(self.path(run_id, "run.json"))
        self.contracts.validate("run-state", raw)
        run = cast(RunState, raw)
        if run["run_id"] != run_id:
            raise CoreError("STATE_CORRUPT", "Run ID differs from directory name")
        self.verify(run)
        return run

    def load(self, run_id: str) -> RunState:
        with self.locked(run_id):
            run = self._load(run_id)
            self._projections(run)
            return run

    @contextmanager
    def edit(self, run_id: str) -> Iterator[RunState]:
        with self.locked(run_id):
            run = self._load(run_id)
            yield run
            synchronize(run)
            self.verify(run)
            self._commit(run)

    def create(self, document: object, profile: Profile, orchestrator_id: str) -> RunState:
        plan = checked_plan(self.contracts, document)
        if profile not in {"software", "science"}:
            raise CoreError("PROFILE_INVALID", "Profile must be software or science")
        from .core.packages import binding

        bound = binding(plan)
        if bound and bound["definition"]["id"] != profile:
            raise CoreError("PROFILE_MISMATCH", "Pinned profile differs from run profile")
        actor = Actor(id=orchestrator_id, role="orchestrator")
        validate_actor(actor)
        run = new_run(plan, profile, orchestrator_id)
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        directory = self.directory(plan["run_id"])
        try:
            directory.mkdir(mode=0o700)
        except FileExistsError as exc:
            raise CoreError("RUN_EXISTS", f"Run already exists: {plan['run_id']}") from exc
        with self.locked(plan["run_id"]):
            for folder in FOLDERS:
                (directory / folder).mkdir(mode=0o700)
            run["plan_ref"] = self.put(run, canonical_json(plan), kind="plan", folder="artifacts")
            synchronize(run)
            record_event(run, "initialized", actor, "Run initialized", [run["plan_ref"]])
            self.verify(run)
            self._commit(run)
        return run
