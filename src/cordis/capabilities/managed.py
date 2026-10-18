"""Lease-bound authority and durable call receipts for actual managed attempts."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import stat
from pathlib import Path
from typing import cast
from uuid import uuid4

from cordis.application import Runtime
from cordis.core.contracts import canonical_json
from cordis.core.errors import CoreError
from cordis.core.state import Actor, Json, RunState
from cordis.storage import RunStore

from .broker import MAX_BYTES, MAX_CALLS, Broker
from .policy import Policy


class ManagedBroker(Broker):
    """A supervisor-bound task facade; never a model-supplied authorization."""

    def __init__(
        self,
        runtime: Runtime,
        context: dict[str, object],
        lease_fd: int,
        policy: Policy,
        capabilities: list[str],
        audit_path: Path,
    ) -> None:
        self.context = cast(dict[str, object], json.loads(canonical_json(context)))
        self.lease_fd = lease_fd
        self.capabilities = tuple(capabilities)
        self.audit_path = audit_path
        self._pending: dict[asyncio.Task[object], str] = {}
        self._receipts: list[dict[str, Json]] = []
        self._command: bytes | None = None
        if (
            not capabilities
            or len(capabilities) > MAX_CALLS
            or len(set(capabilities)) != len(capabilities)
            or any(
                name.startswith("agent:") or name not in policy.bindings for name in capabilities
            )
        ):
            raise CoreError("CAPABILITY_DENIED", "Require explicit bound capability names")
        try:
            run_id = cast(str, context["run_id"])
            task_id = cast(str, context["task_id"])
            actor = cast(Actor, context["actor"])
            if not isinstance(run_id, str) or not isinstance(task_id, str):
                raise ValueError
            super().__init__(runtime, run_id, task_id, actor, policy)
        except (KeyError, TypeError, ValueError, AttributeError):
            raise CoreError("AGENT_MANAGED_CONTEXT", "Invalid actual attempt context") from None
        self._persist()

    def _check_mode(self, run: RunState) -> None:
        if run.get("execution") is None:
            raise CoreError("CAPABILITY_MODE_INVALID", "Managed facade requires actual execution")

    def _grant_names(self, allowed_tools: list[str]) -> set[str]:
        names = set(self.capabilities)
        if not names <= set(allowed_tools):
            raise CoreError("CAPABILITY_DENIED", "Capabilities exceed actual task grants")
        return names

    def _check(self, run: RunState, capability: str | None = None) -> None:
        super()._check(run, capability)
        context = self.context
        managed = run.get("execution")
        attempt_id = context.get("attempt_id")
        if managed is None or not isinstance(attempt_id, str):
            raise CoreError("AGENT_MANAGED_CONTEXT", "Actual managed attempt is absent")
        attempt = managed["attempts"].get(attempt_id)
        task = next(t for t in run["plan"]["tasks"] if t["id"] == self.task_id)
        if (
            attempt is None
            or managed["latest"].get(self.task_id) != attempt_id
            or attempt["phase"] not in {"reserved", "running"}
            or attempt["task_id"] != self.task_id
            or context.get("run_id") != self.run_id
            or context.get("task_id") != self.task_id
            or context.get("schema_version") != "1"
            or context.get("plan_ref") != run["plan_ref"]
            or context.get("task") != task
            or context.get("actor") != self.actor
            or self.actor != Actor(id=f"worker-{attempt_id}", role=task["owner_role"])
            or any(
                context.get(key) != attempt[key] or attempt[key] != run[key]
                for key in ("plan_revision", "work_revision")
            )
            or context.get("base") != attempt["base"]
            or context.get("workspace") != str(Path(attempt["workspace"]).absolute())
        ):
            raise CoreError("GRANT_STALE", "Facade is not bound to the current actual attempt")
        command = canonical_json(attempt["command"])
        if self._command is None:
            self._command = command
        elif self._command != command:
            raise CoreError("GRANT_STALE", "Actual attempt command changed")
        context_path = self.runtime.store.path(self.run_id, f"outcomes/{attempt_id}.context.json")
        try:
            import fcntl

            if type(self.lease_fd) is not int or self.lease_fd < 0:
                raise ValueError
            observed = os.fstat(self.lease_fd)
            expected = self.runtime.store.path(self.run_id, ".dispatch-lock").lstat()
            if (
                not stat.S_ISREG(observed.st_mode)
                or not stat.S_ISREG(expected.st_mode)
                or (observed.st_dev, observed.st_ino) != (expected.st_dev, expected.st_ino)
            ):
                raise ValueError
            # A mere open descriptor to the inode is not a live dispatcher lease.
            # Probe through an independent open description without touching the
            # inherited flock, whose ownership must outlive this facade.
            probe = os.open(
                self.runtime.store.path(self.run_id, ".dispatch-lock"),
                os.O_RDONLY | os.O_NOFOLLOW,
            )
            try:
                try:
                    fcntl.flock(probe, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    pass
                else:
                    raise ValueError
            finally:
                os.close(probe)
            fd = os.open(context_path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, "rb") as source:
                if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
                    raise ValueError
                if source.read(MAX_BYTES + 1) != canonical_json(context):
                    raise ValueError
        except (OSError, ValueError):
            raise CoreError(
                "AGENT_MANAGED_CONTEXT", "Actual context or lease is unavailable"
            ) from None

    def audit_document(self) -> dict[str, object]:
        binding = {
            key: self.context[key]
            for key in (
                "run_id",
                "task_id",
                "attempt_id",
                "actor",
                "plan_ref",
                "plan_revision",
                "work_revision",
                "base",
                "workspace",
            )
        }
        return {
            "schema_version": "1",
            "binding": {
                **binding,
                "context_sha256": hashlib.sha256(canonical_json(self.context)).hexdigest(),
                "task_sha256": hashlib.sha256(canonical_json(self.context["task"])).hexdigest(),
                "policy_sha256": self.policy.digest,
            },
            "session": self.session_id,
            "capabilities": list(self.capabilities),
            "events": [dict(event) for event in self._receipts],
        }

    def _persist(self) -> None:
        try:
            self.audit_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            RunStore._atomic(self.audit_path, canonical_json(self.audit_document()))
        except OSError:
            self.revoke()
            raise CoreError("CAPABILITY_AUDIT_FAILED", "Durable audit is unavailable") from None

    def _before_dispatch(self, capability: str) -> None:
        current = asyncio.current_task()
        assert current is not None
        admission = uuid4().hex
        self._pending[current] = admission
        self._receipts.append(
            {"admission": admission, "capability": capability, "outcome": "admitted"}
        )
        self._persist()

    def _event(self, capability: str | None, outcome: str, elapsed: float) -> None:
        super()._event(capability, outcome, elapsed)
        current = asyncio.current_task()
        admission = self._pending.pop(current, None) if current is not None else None
        self._receipts.append({**self.audit[-1], "admission": admission})
        self._persist()

    def save_audit(self, destination: Path | None = None) -> str:
        self._persist()
        path = destination or self.audit_path
        if path != self.audit_path:
            RunStore._atomic(path, canonical_json(self.audit_document()))
        return self.runtime.import_evidence(
            self.run_id, path, self.actor, "Managed task capability boundary audit"
        )

    @staticmethod
    def inspect_audit(path: Path) -> dict[str, object]:
        """Inspect receipts; calls without a confirmed result are never replayable."""
        raw = RunStore._read_bytes(path)
        try:
            document = json.loads(raw)
        except ValueError:
            raise CoreError(
                "CAPABILITY_AUDIT_INVALID", "Invalid managed capability audit"
            ) from None
        if (
            not isinstance(document, dict)
            or document.get("schema_version") != "1"
            or not isinstance(document.get("events"), list)
            or raw != canonical_json(document)
        ):
            raise CoreError("CAPABILITY_AUDIT_INVALID", "Invalid managed capability audit")
        admitted: set[str] = set()
        finished: set[str] = set()
        for event in document["events"]:
            if not isinstance(event, dict) or not isinstance(event.get("outcome"), str):
                raise CoreError("CAPABILITY_AUDIT_INVALID", "Invalid call receipt")
            identifier = event.get("admission")
            if identifier is not None and not isinstance(identifier, str):
                raise CoreError("CAPABILITY_AUDIT_INVALID", "Invalid admission identity")
            if identifier:
                if event["outcome"] == "admitted":
                    admitted.add(identifier)
                elif event["outcome"] in {"success", "domain_error"}:
                    finished.add(identifier)
        return {
            "document": document,
            "uncertain_admissions": sorted(admitted - finished),
            "replay_allowed": False,
        }
