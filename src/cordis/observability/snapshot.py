"""Bounded metadata export. Never rebuild run projections or expose artifact bodies."""

from __future__ import annotations

import hashlib
import json
import math
import os
import stat
from collections import OrderedDict
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from datetime import UTC, datetime
from itertools import islice
from pathlib import Path
from typing import Any, cast

from cordis.core.contracts import canonical_json
from cordis.core.errors import CoreError
from cordis.core.execution import verify_execution
from cordis.core.gates import current_receipt, evaluate, required_gates
from cordis.core.state import RunState, status_for
from cordis.storage import RUN_ID, RunStore, checked_plan

MAX_BYTES = 2 * 1024 * 1024
CAPS = {
    "tasks": 128,
    "attempts": 64,
    "gates": 128,
    "history": 80,
    "evidence": 100,
    "tool_calls": 64,
    "failures": 64,
}


def _read(path: Path, limit: int = MAX_BYTES) -> tuple[dict[str, Any], bytes]:
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as source:
        if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
            raise CoreError("OBSERVATION_UNSAFE", "Metadata source must be a regular file")
        raw = source.read(limit + 1)
    if len(raw) > limit:
        raise CoreError("OBSERVATION_LIMIT", "Metadata source exceeds observation limit")
    document = json.loads(raw)
    if not isinstance(document, dict) or canonical_json(document) != raw:
        raise CoreError("OBSERVATION_INVALID", "Metadata source must be canonical JSON")
    return document, raw


@contextmanager
def _reading(store: RunStore, run_id: str) -> Iterator[None]:
    """Share an existing lock inode; never create lock markers or projections."""
    path = store.path(run_id, ".writer-lock")
    if os.name != "posix":
        if store.path(run_id, ".lock").exists():
            raise CoreError("RUN_BUSY", "Run writer is active")
        yield
        return
    import fcntl

    descriptor: int | None = None
    try:
        if path.exists():
            descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            if not stat.S_ISREG(os.fstat(descriptor).st_mode):
                raise CoreError("OBSERVATION_UNSAFE", "Invalid run lock")
            try:
                fcntl.flock(descriptor, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError:
                raise CoreError("RUN_BUSY", "Run writer is active") from None
        if store.path(run_id, ".lock").exists():
            raise CoreError("RUN_BUSY", "Run lock requires explicit runtime recovery")
        yield
    finally:
        if descriptor is not None:
            os.close(descriptor)


def _number(value: object, *, integer: bool = False) -> int | float | None:
    if type(value) not in {int, float}:
        return None
    number = cast(int | float, value)
    try:
        if number < 0 or not math.isfinite(number) or (integer and type(number) is not int):
            return None
    except OverflowError:
        return None
    return number


def _time(value: object) -> str | None:
    number = _number(value)
    try:
        return datetime.fromtimestamp(number, UTC).isoformat() if number is not None else None
    except (ValueError, OverflowError, OSError):
        return None


def _unknown(run_id: str, code: str) -> dict[str, Any]:
    return {
        "run_id": run_id,
        "state": None,
        "status": None,
        "plan_revision": None,
        "work_revision": None,
        "profile": None,
        "available": False,
        "error": code,
        **{name: [] for name in CAPS},
        "usage": {
            key: None for key in ("input_tokens", "output_tokens", "cost_usd", "duration_ms")
        },
        "truncated": False,
        "truncated_counts": dict.fromkeys(CAPS, 0),
    }


def _artifact(store: RunStore, run: RunState, reference: str) -> dict[str, Any]:
    info = run["evidence"].get(reference)
    if info is None or info["size"] > MAX_BYTES:
        raise CoreError("OBSERVATION_INVALID", "Unknown or oversized metadata artifact")
    document, raw = _read(store.path(run["run_id"], reference))
    if len(raw) != info["size"] or hashlib.sha256(raw).hexdigest() != info["sha256"]:
        raise CoreError("EVIDENCE_CORRUPT", "Metadata artifact differs from registration")
    return document


def _load(store: RunStore, run_id: str) -> RunState:
    raw, _ = _read(store.path(run_id, "run.json"), 16 * 1024 * 1024)
    store.contracts.validate("run-state", raw)
    run = cast(RunState, raw)
    plan = checked_plan(store.contracts, run["plan"])
    if (
        run["run_id"] != run_id
        or plan["run_id"] != run_id
        or run["status"] != status_for(run["state"])
        or required_gates(plan, run["profile"], run["extra_human_gates"]) != run["required_gates"]
        or sorted(evaluate(run).satisfied) != run["completed_gates"]
        or _artifact(store, run, run["plan_ref"]) != plan
    ):
        raise CoreError("STATE_CORRUPT", "Run metadata is inconsistent")
    verify_execution(run)
    return run


def _receipt_usage(
    store: RunStore, run: RunState, attempts: list[dict[str, Any]]
) -> dict[str, dict[str, Any]]:
    """Only receipts accepted by managed task ingestion, never later registrations."""
    receipts: dict[str, dict[str, Any]] = {}
    tasks = {task["id"]: task for task in run["plan"]["tasks"]}
    for attempt in attempts:
        result_ref = run["task_results"].get(attempt["task_id"])
        if not result_ref or attempt["phase"] != "success":
            continue
        try:
            result = _artifact(store, run, result_ref)
            store.contracts.validate("agent-result", result)
            metadata = result.get("metadata", {})
            if metadata.get("attempt_id") != attempt["id"]:
                continue
            reference = metadata.get("delivery_ref")
            if not isinstance(reference, str):
                continue
            info = run["evidence"].get(reference)
            if not info or info["kind"] != "agent-delivery":
                continue
            document = _artifact(store, run, reference)
            store.contracts.validate("agent-delivery", document)
            binding = document["binding"]
            expected = {
                "run_id": run["run_id"],
                "attempt_id": attempt["id"],
                "task_id": attempt["task_id"],
                "base": attempt["base"],
                "plan_revision": attempt["plan_revision"],
                "work_revision": attempt["work_revision"],
                "task_sha256": hashlib.sha256(
                    canonical_json(tasks[attempt["task_id"]])
                ).hexdigest(),
                "actor": run["task_actors"].get(attempt["task_id"]),
            }
            if all(binding.get(key) == value for key, value in expected.items()):
                receipts[attempt["id"]] = document
        except (CoreError, OSError, ValueError, KeyError):
            continue
    return receipts


def _calls(store: RunStore, run: RunState, attempt: dict[str, Any]) -> list[dict[str, Any]]:
    path = store.path(run["run_id"], f"outcomes/{attempt['id']}.mcp-audit.json")
    if not path.exists():
        return []
    try:
        document, _ = _read(path)
        binding = document["binding"]
        expected = {
            "run_id": run["run_id"],
            "attempt_id": attempt["id"],
            "task_id": attempt["task_id"],
            "plan_revision": attempt["plan_revision"],
            "work_revision": attempt["work_revision"],
        }
        if document.get("schema_version") != "1" or any(
            binding.get(k) != v for k, v in expected.items()
        ):
            return []
        events = document.get("events", [])
        if not isinstance(events, list) or len(events) > 256:
            return []
        grouped: OrderedDict[str, dict[str, Any]] = OrderedDict()
        for index, event in enumerate(events):
            if not isinstance(event, dict):
                continue
            capability, outcome = event.get("capability"), event.get("outcome")
            if not all(
                isinstance(value, str) and 0 < len(value) <= 256 for value in (capability, outcome)
            ):
                continue
            identifier = event.get("admission") or f"denied-{index}"
            if not isinstance(identifier, str) or len(identifier) > 256:
                continue
            grouped[identifier] = {
                "attempt_id": attempt["id"],
                "task_id": attempt["task_id"],
                "capability": capability,
                "outcome": outcome,
                "duration_ms": _number(event.get("duration_ms")),
                "plan_revision": attempt["plan_revision"],
                "work_revision": attempt["work_revision"],
            }
        return list(grouped.values())
    except (CoreError, OSError, ValueError, KeyError, TypeError):
        return []


def project(store: RunStore, run_id: str) -> dict[str, Any]:
    with _reading(store, run_id):
        run = _load(store, run_id)
        result = _unknown(run_id, "")
        result.update(
            {
                key: run[key]
                for key in ("state", "status", "plan_revision", "work_revision", "profile")
            }
        )
        result.update(available=True, error=None)
        result["tasks"] = [
            {
                "id": task["id"],
                "owner_role": task["owner_role"],
                "dependencies": task["dependencies"][:128],
                "status": run["task_status"][task["id"]],
                "write_scope": task["write_scope"][:128],
            }
            for task in run["plan"]["tasks"]
        ]
        result["gates"] = []
        for name in run["required_gates"]:
            gate = run["gates"].get(name)
            result["gates"].append(
                {
                    "name": name,
                    "status": gate["status"] if gate else "missing",
                    "current": current_receipt(run, gate) if gate else False,
                    "actor_id": gate["actor"]["id"] if gate else "",
                    "actor_role": gate["actor"]["role"] if gate else "",
                    "plan_revision": gate["plan_revision"] if gate else run["plan_revision"],
                    "work_revision": gate["work_revision"] if gate else None,
                    "evidence": gate["evidence"][:128] if gate else [],
                }
            )
        result["history"] = [
            {
                "sequence": event["sequence"],
                "at": event["timestamp"],
                "type": event["kind"],
                "actor_id": event["actor"]["id"],
                "actor_role": event["actor"]["role"],
                "evidence": event["evidence"][:128],
            }
            for event in run["history"]
        ]
        usage_values: dict[str, list[int | float]] = {key: [] for key in result["usage"]}
        managed = run.get("execution")
        if managed:
            result["failures"] = [
                {
                    key: failure[key]
                    for key in ("id", "task_id", "code", "category", "route", "retry_authorized")
                }
                for failure in managed["failures"].values()
            ]
            attempts = list(managed["attempts"].values())
            result["truncated_counts"]["attempts"] = max(0, len(attempts) - CAPS["attempts"])
            selected_attempts = attempts[-CAPS["attempts"] :]
            receipts = _receipt_usage(store, run, cast(list[dict[str, Any]], selected_attempts))
            for attempt in selected_attempts:
                outcome: dict[str, Any] = {}
                if attempt["outcome_ref"]:
                    with suppress(CoreError, OSError, ValueError):
                        outcome = _artifact(store, run, attempt["outcome_ref"])
                receipt = receipts.get(attempt["id"])
                start, end = _number(outcome.get("started_at")), _number(outcome.get("finished_at"))
                duration = (
                    (end - start) * 1000
                    if start is not None and end is not None and end >= start
                    else None
                )
                provider = receipt.get("provider") if receipt else None
                result["attempts"].append(
                    {
                        "id": attempt["id"],
                        "task_id": attempt["task_id"],
                        "provider": provider if provider in {"codex", "claude"} else None,
                        "status": attempt["phase"],
                        "plan_revision": attempt["plan_revision"],
                        "work_revision": attempt["work_revision"],
                        "started_at": _time(start),
                        "ended_at": _time(end),
                        "duration_ms": duration,
                    }
                )
                if duration is not None:
                    usage_values["duration_ms"].append(duration)
                if receipt:
                    for key in ("input_tokens", "output_tokens"):
                        value = _number(receipt.get("usage", {}).get(key), integer=True)
                        if value is not None:
                            usage_values[key].append(value)
                    value = _number(receipt.get("cost_usd"))
                    if value is not None:
                        usage_values["cost_usd"].append(value)
                result["tool_calls"].extend(_calls(store, run, cast(dict[str, Any], attempt)))
        for key, values in usage_values.items():
            # Partial totals could be mistaken for complete cost/usage: unknown stays null.
            result["usage"][key] = (
                _number(sum(values))
                if values
                and len(values) == len(result["attempts"])
                and not result["truncated_counts"]["attempts"]
                else None
            )
        result["truncated_counts"]["evidence"] = max(0, len(run["evidence"]) - CAPS["evidence"])
        for reference, info in islice(sorted(run["evidence"].items()), CAPS["evidence"]):
            available = False
            try:
                path = store.path(run_id, reference)
                descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
                try:
                    observed = os.fstat(descriptor)
                    available = stat.S_ISREG(observed.st_mode) and observed.st_size == info["size"]
                finally:
                    os.close(descriptor)
            except (CoreError, OSError):
                pass
            result["evidence"].append(
                {
                    "key": hashlib.sha256(reference.encode()).hexdigest(),
                    "ref": reference,
                    "kind": info["kind"],
                    "sha256": info["sha256"],
                    "bytes": info["size"],
                    "available": available,
                    "verification": "registration_only" if available else "unavailable",
                }
            )
        for name, limit in CAPS.items():
            values = result[name]
            omitted = max(0, len(values) - limit)
            result["truncated_counts"][name] += omitted
            if name in {"history", "attempts", "tool_calls", "failures"}:
                result[name] = values[-limit:]
            else:
                result[name] = values[:limit]
        result["truncated"] = any(result["truncated_counts"].values())
        return result


def snapshot(runs_dir: Path, run_ids: list[str] | None = None, limit: int = 20) -> dict[str, Any]:
    if not 1 <= limit <= 50:
        raise CoreError("OBSERVATION_LIMIT", "Select 1 to 50 runs")
    store = RunStore(runs_dir)
    if run_ids is None:
        entries = list(islice(store.root.iterdir(), 10001)) if store.root.exists() else []
        if len(entries) > 10000:
            raise CoreError("OBSERVATION_LIMIT", "Select explicit run IDs for a large store")
        candidates = []
        for path in entries:
            if not RUN_ID.fullmatch(path.name):
                continue
            try:
                if path.is_symlink():
                    candidates.append((0, path.name))
                elif (path / "run.json").exists():
                    candidates.append(((path / "run.json").lstat().st_mtime_ns, path.name))
            except OSError:
                candidates.append((0, path.name))
        identifiers = [name for _, name in sorted(candidates, reverse=True)]
    else:
        identifiers = list(dict.fromkeys(run_ids))
        if any(not RUN_ID.fullmatch(name) for name in identifiers):
            raise CoreError("INVALID_RUN_ID", "Select valid run IDs")
    document: dict[str, Any] = {
        "schema_version": "1",
        "generated_at": datetime.now(UTC).isoformat(),
        "total_runs": len(identifiers),
        "exported_runs": 0,
        "truncated": len(identifiers) > limit,
        "runs": [],
    }
    for run_id in identifiers[:limit]:
        try:
            projected = project(store, run_id)
            store.contracts.validate("dashboard-snapshot", {**document, "runs": [projected]})
        except CoreError as error:
            projected = _unknown(run_id, error.code)
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            projected = _unknown(run_id, "OBSERVATION_UNAVAILABLE")
        document["runs"].append(projected)
        if len(canonical_json(document)) > MAX_BYTES:
            document["runs"].pop()
            document["truncated"] = True
            break
    document["exported_runs"] = len(document["runs"])
    store.contracts.validate("dashboard-snapshot", document)
    return document


def export(
    runs_dir: Path, output_dir: Path, run_ids: list[str] | None = None, limit: int = 20
) -> dict[str, Any]:
    output = output_dir.absolute()
    source = runs_dir.resolve()
    if (
        output.is_symlink()
        or output.resolve().is_relative_to(source)
        or source.is_relative_to(output.resolve())
    ):
        raise CoreError(
            "OBSERVATION_OUTPUT", "Export into a dedicated directory outside the run store"
        )
    if output.exists() and any(p.name not in {"snapshot.json"} for p in output.iterdir()):
        raise CoreError("OBSERVATION_OUTPUT", "Use a dedicated metadata-only export directory")
    document = snapshot(runs_dir, run_ids, limit)
    output.mkdir(parents=True, exist_ok=True)
    RunStore._atomic(output / "snapshot.json", canonical_json(document))
    return document
