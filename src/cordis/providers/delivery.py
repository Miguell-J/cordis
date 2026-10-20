"""Trusted bounded text applier and verification; providers retain read-only access."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import stat
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from pathlib import Path
from time import monotonic
from typing import cast
from uuid import uuid4

from cordis.core.contracts import Contracts, canonical_json
from cordis.core.errors import CoreError
from cordis.core.execution import Attempt
from cordis.core.isolation import check_paths
from cordis.core.state import RunState, Task
from cordis.execution.worktrees import Worktrees

MAX_RECEIPT = 2 * 1024 * 1024


class VerificationError(CoreError):
    """Run-local failed-check evidence, never a passing delivery receipt."""

    def __init__(self, result: dict[str, object]) -> None:
        self.verification = result
        super().__init__("AGENT_VERIFICATION_FAILED", "Frozen verification command failed")


def sha(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def relative_path(name: str) -> list[str]:
    parts = name.split("/")
    if (
        not name
        or len(name) > 1024
        or "\\" in name
        or any(ord(c) < 32 or ord(c) == 127 for c in name)
        or any(part in {"", ".", "..", ".git"} for part in parts)
    ):
        raise CoreError("AGENT_PATCH_PATH", "Expected a normalized relative non-Git path")
    return parts


@contextmanager
def parent_fd(root: Path, name: str, *, create: bool = False) -> Iterator[tuple[int, str]]:
    parts = relative_path(name)
    directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for part in parts[:-1]:
            if create:
                with suppress(FileExistsError):
                    os.mkdir(part, mode=0o700, dir_fd=directory)
            nested = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory)
            os.close(directory)
            directory = nested
        yield directory, parts[-1]
    finally:
        os.close(directory)


def read_regular(root: Path, name: str, limit: int = MAX_RECEIPT) -> bytes | None:
    """Read a single-link non-executable regular file without following any link."""
    try:
        with parent_fd(root, name) as (directory, leaf):
            descriptor = os.open(
                leaf, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory
            )
            with os.fdopen(descriptor, "rb") as source:
                info = os.fstat(source.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_mode & 0o111:
                    raise CoreError(
                        "AGENT_PATCH_UNSAFE", "Expected single-link non-executable file"
                    )
                content = source.read(limit + 1)
                if len(content) > limit:
                    raise CoreError("AGENT_PATCH_LIMIT", "File exceeds delivery byte limit")
                return content
    except FileNotFoundError:
        return None
    except OSError as error:
        raise CoreError("AGENT_PATCH_UNSAFE", "Unsafe or unreadable delivery path") from error


def parse_document(content: bytes) -> dict[str, object]:
    def pairs(values: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in values:
            if key in result:
                raise ValueError("Duplicate property")
            result[key] = value
        return result

    try:
        value = json.loads(content, object_pairs_hook=pairs)
        if not isinstance(value, dict):
            raise ValueError("Expected object")
        canonical_json(value)  # Reject non-finite values and unsupported JSON.
        return cast(dict[str, object], value)
    except (ValueError, UnicodeError, RecursionError) as error:
        raise CoreError("AGENT_PATCH_JSON", "Invalid bounded JSON patch document") from error


def prepare_patch(
    cwd: Path, task: Task, output: str, delivery: dict[str, object], text: str
) -> tuple[dict[str, object], list[dict[str, object]]]:
    content = text.encode("utf-8")
    if len(content) > cast(int, delivery["max_patch_bytes"]):
        raise CoreError("AGENT_PATCH_LIMIT", "Provider patch exceeds frozen byte bound")
    patch = parse_document(content)
    Contracts().validate("agent-patch", patch)
    changes = cast(list[dict[str, object]], patch["changes"])
    if len(changes) > cast(int, delivery["max_files"]):
        raise CoreError("AGENT_PATCH_LIMIT", "Provider patch exceeds frozen file bound")
    names = [cast(str, change["path"]) for change in changes]
    if (
        len(set(names)) != len(names)
        or output in names
        or any(a != b and b.startswith(a + "/") for a in names + [output] for b in names + [output])
    ):
        raise CoreError("AGENT_PATCH_PATH", "Duplicate patch path or delivery receipt collision")
    check_paths(names, task["write_scope"])
    prepared: list[dict[str, object]] = []
    for change in changes:
        name = cast(str, change["path"])
        relative_path(name)
        before = read_regular(cwd, name, cast(int, delivery["max_patch_bytes"]))
        expected = change["before_sha256"]
        if (sha(before) if before is not None else None) != expected:
            raise CoreError("AGENT_PATCH_STALE", "Patch does not match current file digest")
        after = cast(str | None, change["content"])
        if before is not None:
            try:
                before.decode("utf-8")
            except UnicodeError as error:
                raise CoreError(
                    "AGENT_PATCH_UNSAFE", "Only UTF-8 text edits are supported"
                ) from error
        encoded = after.encode("utf-8") if after is not None else None
        if (before is not None and b"\x00" in before) or (
            encoded is not None and b"\x00" in encoded
        ):
            raise CoreError("AGENT_PATCH_UNSAFE", "Binary NUL bytes are unsupported")
        if (before is None and encoded is None) or before == encoded:
            raise CoreError("AGENT_PATCH_EMPTY", "Each patch change must change an actual file")
        prepared.append(
            {
                "path": name,
                "before_sha256": expected,
                "after_sha256": sha(encoded) if encoded is not None else None,
            }
        )
    return patch, prepared


def apply_patch(cwd: Path, patch: dict[str, object]) -> None:
    for change in cast(list[dict[str, object]], patch["changes"]):
        name = cast(str, change["path"])
        # Recheck immediately before mutation after the complete preflight.
        current = read_regular(cwd, name)
        if (sha(current) if current is not None else None) != change["before_sha256"]:
            raise CoreError("AGENT_PATCH_STALE", "File changed since patch preflight")
        with parent_fd(cwd, name, create=change["content"] is not None) as (directory, leaf):
            if change["content"] is None:
                os.unlink(leaf, dir_fd=directory)
            else:
                temporary = f".cordis-patch-{uuid4().hex}"
                mode = (
                    0o600
                    if current is None
                    else stat.S_IMODE(
                        os.stat(leaf, dir_fd=directory, follow_symlinks=False).st_mode
                    )
                    & 0o666
                )
                descriptor = os.open(
                    temporary,
                    os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                    mode,
                    dir_fd=directory,
                )
                try:
                    with os.fdopen(descriptor, "wb") as target:
                        os.fchmod(target.fileno(), mode)
                        target.write(cast(str, change["content"]).encode("utf-8"))
                        target.flush()
                        os.fsync(target.fileno())
                    if current is None:
                        os.link(temporary, leaf, src_dir_fd=directory, dst_dir_fd=directory)
                    else:
                        os.replace(temporary, leaf, src_dir_fd=directory, dst_dir_fd=directory)
                finally:
                    with suppress(FileNotFoundError):
                        os.unlink(temporary, dir_fd=directory)
            os.fsync(directory)
        if change["content"] is None:
            # Git cannot preserve empty directories. Remove only newly emptied
            # ancestors through descriptor-relative trusted-directory traversal.
            parts = relative_path(name)
            for length in range(len(parts) - 1, 0, -1):
                ancestor = "/".join(parts[:length])
                with parent_fd(cwd, ancestor) as (parent, leaf):
                    try:
                        os.rmdir(leaf, dir_fd=parent)
                    except OSError:
                        break


async def verify(cwd: Path, checks: list[dict[str, object]]) -> list[dict[str, object]]:
    results: list[dict[str, object]] = []
    for check in checks:
        argv = cast(list[str], check["argv"])
        started = monotonic()
        # Child stays in the managed supervisor's process group. The supervisor
        # kills the whole group after this worker exits, including failed checks.
        child = await asyncio.create_subprocess_exec(
            *argv,
            cwd=cwd,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        content = bytearray()
        status = "exit"
        try:
            async with asyncio.timeout(cast(float, check["timeout_seconds"])):
                assert child.stdout is not None
                while data := await child.stdout.read(8192):
                    permitted = min(len(data), 65536 - len(content))
                    content.extend(data[:permitted])
                    if len(data) > permitted:
                        status = "output_limit"
                        break
                if status == "exit":
                    await child.wait()
        except TimeoutError:
            status = "timeout"
        if status != "exit":
            with suppress(ProcessLookupError):
                child.kill()
            # The managed outer supervisor also kills all remaining descendants.
            await child.wait()
        output = bytes(content).decode("utf-8", errors="replace")
        result: dict[str, object] = {
            "argv_sha256": sha(canonical_json(argv)),
            "exit_code": child.returncode,
            "duration_ms": (monotonic() - started) * 1000,
            "output": output,
            "output_sha256": sha(output.encode("utf-8")),
        }
        if status != "exit" or child.returncode != 0:
            raise VerificationError({**result, "status": status})
        results.append(result)
    return results


def verify_changes(cwd: Path, changes: list[dict[str, object]]) -> None:
    for change in changes:
        content = read_regular(cwd, cast(str, change["path"]))
        if (sha(content) if content is not None else None) != change["after_sha256"]:
            raise CoreError("AGENT_DELIVERY_CHANGED", "Verification changed proposed file bytes")


def validate_attempt_delivery(
    run: RunState, attempt: Attempt, outcome: dict[str, object]
) -> dict[str, object] | None:
    """Ingest only a canonical successful receipt bound to the supervisor's attempt."""
    argv = attempt["command"]["argv"]
    if len(argv) < 3 or argv[1:3] != ["-m", "cordis.providers.task_worker"]:
        return None
    if len(argv) != 6 or argv[4] != "--sha256":
        raise CoreError("AGENT_DELIVERY_BINDING", "Invalid managed provider command")
    if (attempt["plan_revision"], attempt["work_revision"]) != (
        run["plan_revision"],
        run["work_revision"],
    ):
        raise CoreError("AGENT_DELIVERY_BINDING", "Delivery attempt belongs to an older revision")
    workspace = Path(attempt["workspace"])
    job_path = Path(argv[3])
    expected_outcomes = workspace.parent.parent / "outcomes"
    if job_path.parent != expected_outcomes / "agent-jobs" or job_path.name != argv[5] + ".json":
        raise CoreError("AGENT_DELIVERY_BINDING", "Frozen job must belong to this run")
    raw = read_regular(job_path.parent, job_path.name)
    if raw is None or sha(raw) != argv[5]:
        raise CoreError("AGENT_DELIVERY_BINDING", "Frozen preparation digest changed")
    job = parse_document(raw)
    options = cast(dict[str, object], job["invocation"])
    if "delivery" not in options:
        return None
    context_raw = read_regular(expected_outcomes, f"{attempt['id']}.context.json")
    if context_raw is None:
        raise CoreError("AGENT_DELIVERY_BINDING", "Actual attempt context missing")
    context = parse_document(context_raw)
    output = cast(str, options["output"])
    raw_receipt = read_regular(workspace, output)
    if raw_receipt is None:
        raise CoreError("AGENT_DELIVERY_BINDING", "Canonical delivery receipt missing")
    receipt = parse_document(raw_receipt)
    Contracts().validate("agent-delivery", receipt)
    if canonical_json(receipt) != raw_receipt:
        raise CoreError("AGENT_DELIVERY_BINDING", "Delivery receipt must retain canonical bytes")
    task = next(task for task in run["plan"]["tasks"] if task["id"] == attempt["task_id"])
    expected = {
        "run_id": run["run_id"],
        "task_id": attempt["task_id"],
        "attempt_id": attempt["id"],
        "actor": run["task_actors"][attempt["task_id"]],
        "plan_ref": run["plan_ref"],
        "plan_revision": attempt["plan_revision"],
        "work_revision": attempt["work_revision"],
        "base": attempt["base"],
        "task_sha256": sha(canonical_json(task)),
        "preparation_sha256": argv[5],
        "context_sha256": sha(context_raw),
    }
    if (
        receipt["binding"] != expected
        or any(
            context.get(k) != expected[k]
            for k in (
                "run_id",
                "task_id",
                "attempt_id",
                "actor",
                "plan_ref",
                "plan_revision",
                "work_revision",
                "base",
            )
        )
        or context.get("task") != task
        or context.get("workspace") != str(workspace)
    ):
        raise CoreError("AGENT_DELIVERY_BINDING", "Delivery receipt belongs to another attempt")
    if (
        any(
            job.get(k) != expected[k]
            for k in ("run_id", "plan_ref", "plan_revision", "work_revision", "task_sha256")
        )
        or job.get("task") != task
        or canonical_json(job) != raw
    ):
        raise CoreError("AGENT_DELIVERY_BINDING", "Frozen job no longer matches accepted task")
    if receipt["provider"] != options["provider"]:
        raise CoreError("AGENT_DELIVERY_BINDING", "Receipt provider differs from frozen selection")
    delivery = cast(dict[str, object], options["delivery"])
    checks = cast(list[dict[str, object]], delivery["verification"])
    results = cast(list[dict[str, object]], receipt["verification"])
    if receipt["verification_sha256"] != sha(canonical_json(checks)) or len(results) != len(checks):
        raise CoreError(
            "AGENT_DELIVERY_BINDING", "Verification does not match frozen specification"
        )
    for check, result in zip(checks, results, strict=True):
        if result["argv_sha256"] != sha(canonical_json(check["argv"])) or result[
            "output_sha256"
        ] != sha(cast(str, result["output"]).encode("utf-8")):
            raise CoreError("AGENT_DELIVERY_BINDING", "Verification receipt digest mismatch")
    marker = parse_document(cast(str, outcome["output"]).encode("utf-8"))
    if (
        marker.get("sha256") != sha(raw_receipt)
        or marker.get("attempt_id") != attempt["id"]
        or (marker.get("status") != "delivery-tested" or marker.get("output") != output)
    ):
        raise CoreError("AGENT_DELIVERY_BINDING", "Outer outcome does not bind receipt bytes")
    proposed = cast(str, receipt["provider_output"]).encode("utf-8")
    if len(proposed) > cast(int, delivery["max_patch_bytes"]):
        raise CoreError("AGENT_PATCH_LIMIT", "Preserved patch exceeds frozen byte limit")
    patch = parse_document(proposed)
    Contracts().validate("agent-patch", patch)
    if sha(canonical_json(patch)) != receipt["patch_sha256"]:
        raise CoreError("AGENT_DELIVERY_BINDING", "Preserved provider patch digest mismatch")
    changes = cast(list[dict[str, object]], receipt["changes"])
    patch_changes = cast(list[dict[str, object]], patch["changes"])
    expected_changes = [
        {
            "path": change["path"],
            "before_sha256": change["before_sha256"],
            "after_sha256": sha(cast(str, change["content"]).encode("utf-8"))
            if change["content"] is not None
            else None,
        }
        for change in patch_changes
    ]
    if changes != expected_changes:
        raise CoreError("AGENT_DELIVERY_BINDING", "Changed digests differ from preserved patch")
    names = [cast(str, change["path"]) for change in changes]
    if (
        len(names) != len(set(names))
        or output in names
        or len(names) > cast(int, delivery["max_files"])
    ):
        raise CoreError("AGENT_DELIVERY_BINDING", "Invalid delivery changed path set")
    for name in names:
        relative_path(name)
    check_paths(names + [output], task["write_scope"])
    verify_changes(workspace, changes)
    managed = run["execution"]
    assert managed is not None
    actual = Worktrees(Path(managed["repository"])).changed(workspace, attempt["base"])
    if set(actual) != set(names + [output]):
        raise CoreError("AGENT_DELIVERY_CHANGED", "Actual worktree changes differ from receipt")

    return receipt
