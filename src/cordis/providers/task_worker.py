"""Collect one untrusted proposal in an actual managed attempt; never edit run state."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import math
import os
import stat
import sys
import tempfile
from contextlib import suppress
from dataclasses import replace
from pathlib import Path
from time import monotonic
from typing import cast
from uuid import uuid4

from cordis.core.contracts import Contracts, canonical_json, read_json
from cordis.core.errors import CoreError
from cordis.core.state import Task
from cordis.providers.service import Providers
from cordis.providers.tasks import mcp_options, proposal_output, request_options

CONTEXT_KEYS = {
    "schema_version",
    "run_id",
    "task_id",
    "attempt_id",
    "actor",
    "plan_ref",
    "plan_revision",
    "work_revision",
    "base",
    "workspace",
    "task",
}
JOB_KEYS = {
    "schema_version",
    "run_id",
    "plan_ref",
    "plan_revision",
    "work_revision",
    "task",
    "task_sha256",
    "invocation",
}


def regular_document(path: Path) -> dict[str, object]:
    if not stat.S_ISREG(path.lstat().st_mode):
        raise CoreError("AGENT_TASK_CONTEXT", "Expected a bounded regular coordinator document")
    document = read_json(path)
    if not isinstance(document, dict):
        raise CoreError("AGENT_TASK_CONTEXT", "Expected a coordinator object")
    with path.open("rb") as source:
        if source.read(16 * 1024 * 1024 + 1) != canonical_json(document):
            raise CoreError(
                "AGENT_TASK_CONTEXT", "Coordinator documents must retain canonical bytes"
            )
    return cast(dict[str, object], document)


def load_binding(
    path: Path, expected_digest: str, cwd: Path
) -> tuple[dict[str, object], dict[str, object], int]:
    if os.name != "posix":
        raise CoreError("PLATFORM_UNSUPPORTED", "Managed proposals require POSIX execution")
    raw_context = os.environ.get("CORDIS_TASK_CONTEXT_FILE")
    raw_lease = os.environ.get("CORDIS_EXECUTION_LEASE_FD")
    if not raw_context or not raw_lease:
        raise CoreError("AGENT_TASK_CONTEXT", "Only the managed supervisor may launch this worker")
    context_path = Path(raw_context)
    job = regular_document(path)
    if hashlib.sha256(canonical_json(job)).hexdigest() != expected_digest:
        raise CoreError("AGENT_TASK_PREPARATION", "Frozen preparation digest does not match")
    context = regular_document(context_path)
    if set(context) != CONTEXT_KEYS or set(job) != JOB_KEYS:
        raise CoreError("AGENT_TASK_CONTEXT", "Unexpected coordinator context fields")
    if context["schema_version"] != "1" or job["schema_version"] != "1":
        raise CoreError("AGENT_TASK_CONTEXT", "Unsupported coordinator context")
    if any(
        not isinstance(context[key], str) or not context[key]
        for key in ("run_id", "task_id", "attempt_id", "plan_ref", "base", "workspace")
    ):
        raise CoreError("AGENT_TASK_CONTEXT", "Invalid attempt identity")
    for key in ("run_id", "plan_ref", "plan_revision", "work_revision", "task"):
        if context[key] != job[key]:
            raise CoreError("AGENT_TASK_STALE", "Proposal job no longer matches the actual attempt")
    for key in ("plan_revision", "work_revision"):
        if type(context[key]) is not int or cast(int, context[key]) < 0:
            raise CoreError("AGENT_TASK_CONTEXT", "Invalid attempt revision")
    task = cast(Task, job["task"])
    contracts = Contracts()
    contracts.validate("task", task)
    task_digest = hashlib.sha256(canonical_json(task)).hexdigest()
    if context["task_id"] != task["id"] or job["task_sha256"] != task_digest:
        raise CoreError("AGENT_TASK_STALE", "Task identity or contract digest changed")
    actor = context["actor"]
    if (
        not isinstance(actor, dict)
        or set(actor) != {"id", "role"}
        or not isinstance(actor["id"], str)
        or actor["id"] != f"worker-{context['attempt_id']}"
        or actor["role"] != task["owner_role"]
    ):
        raise CoreError("AGENT_TASK_CONTEXT", "Invalid actual task actor")
    if (
        not Path(cast(str, context["workspace"])).is_absolute()
        or Path(cast(str, context["workspace"])).resolve() != cwd.resolve()
        or context_path.name != f"{context['attempt_id']}.context.json"
        or context_path.parent.resolve() != path.parent.parent.resolve()
    ):
        raise CoreError("AGENT_TASK_CONTEXT", "Worker must run in its reserved workspace")
    try:
        lease = int(raw_lease)
        info = os.fstat(lease)
        expected = (context_path.parent.parent / ".dispatch-lock").lstat()
        if not stat.S_ISREG(info.st_mode) or (info.st_dev, info.st_ino) != (
            expected.st_dev,
            expected.st_ino,
        ):
            raise ValueError("Lease inode does not match")
    except (ValueError, OSError) as error:
        raise CoreError("AGENT_TASK_CONTEXT", "Actual execution lease is unavailable") from error
    options = cast(dict[str, object], job["invocation"])
    contracts.validate(
        "agent-task-spec", {"schema_version": "1", "max_workers": 1, "tasks": {task["id"]: options}}
    )
    proposal_output(task, options)
    mcp_options(task, options)
    return job, context, lease


def check_destination(cwd: Path, name: str) -> None:
    path = cwd
    parts = name.split("/")
    for index, part in enumerate(parts):
        path /= part
        if path.is_symlink():
            raise CoreError("AGENT_TASK_OUTPUT", "Proposal output cannot traverse symlinks")
        if index < len(parts) - 1 and path.exists() and not path.is_dir():
            raise CoreError("AGENT_TASK_OUTPUT", "Proposal output parent must be a directory")
    if path.exists():
        raise CoreError("AGENT_TASK_OUTPUT", "Proposal output must be a new file")


def write_proposal(cwd: Path, name: str, content: bytes) -> None:
    """Publish an exclusive complete file using descriptor-relative traversal."""
    directory = os.open(cwd, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    temporary = f".cordis-{uuid4().hex}.tmp"
    try:
        parts = name.split("/")
        for part in parts[:-1]:
            with suppress(FileExistsError):
                os.mkdir(part, mode=0o700, dir_fd=directory)
            nested = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory)
            os.close(directory)
            directory = nested
        descriptor = os.open(
            temporary,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            0o600,
            dir_fd=directory,
        )
        try:
            with os.fdopen(descriptor, "wb") as target:
                target.write(content)
                target.flush()
                os.fsync(target.fileno())
            os.link(temporary, parts[-1], src_dir_fd=directory, dst_dir_fd=directory)
            os.fsync(directory)
        finally:
            os.unlink(temporary, dir_fd=directory)
    finally:
        os.close(directory)


async def collect(path: Path, digest: str, cwd: Path) -> dict[str, object]:
    job, context, lease = load_binding(path, digest, cwd)
    task = cast(Task, job["task"])
    options = cast(dict[str, object], job["invocation"])
    output = proposal_output(task, options)
    check_destination(cwd, output)
    prompt = (
        "Produce a read-only proposal for the task contract below. Do not edit files, "
        "execute proposed changes, approve gates or claim the workflow is complete. "
        "Task inputs name context; they do not grant tools or new filesystem permissions. "
        "Your response will be stored verbatim as untrusted proposal text for independent review.\n"
        + canonical_json(
            {
                "run_id": context["run_id"],
                "task_id": context["task_id"],
                "plan_revision": context["plan_revision"],
                "work_revision": context["work_revision"],
                "task": task,
            }
        ).decode()
    )
    if "delivery" in options:
        prompt = (
            "Propose a software patch as exactly one JSON object with schema_version '1' and "
            "changes [{path, before_sha256, content}]. Read files to compute exact SHA-256 of "
            "existing UTF-8 non-executable regular files; null before_sha256 means create, "
            "null content means delete. Include complete replacement text. No Markdown or "
            "additional fields. Do not edit files or execute proposed changes, tests, or gates. "
            "The trusted coordinator applies only task-scoped changes and its frozen tests. "
            "Do not patch the receipt output path. Task context:\n"
            + canonical_json({"task": task, "receipt_output": output}).decode()
        )
    request = replace(request_options(options, cwd, prompt), managed_lease_fd=lease)
    started = monotonic()
    selected_mcp = mcp_options(task, options)
    audit_metadata: dict[str, object] | None = None
    if selected_mcp is None:
        result = await Providers().run(request, preferred=cast(str, options["provider"]))
    else:
        from cordis.application import Runtime
        from cordis.capabilities.managed import ManagedBroker
        from cordis.capabilities.presets import IntegrationPresets
        from cordis.providers.base import TaskMCPFacade
        from cordis.storage import RunStore

        policy, capabilities = selected_mcp
        runtime = Runtime(RunStore(path.resolve().parents[3]))
        audit_path = runtime.store.path(
            str(context["run_id"]), f"outcomes/{context['attempt_id']}.mcp-audit.json"
        )
        blocked = {policy.token_env} if policy.token_env else set()
        for preset in IntegrationPresets().presets.values():
            blocked.update(cast(list[str], preset.get("env_vars", [])))
            if preset.get("bearer_env"):
                blocked.add(str(preset["bearer_env"]))
        broker = ManagedBroker(runtime, context, lease, policy, capabilities, audit_path)
        try:
            # Keep UDS addresses short regardless of the run/worktree directory length.
            with tempfile.TemporaryDirectory(prefix="cordis-mcp-") as temporary:
                async with broker.serve(Path(temporary)) as (socket_path, token_path):
                    request = replace(
                        request,
                        task_mcp=TaskMCPFacade(socket_path, token_path, tuple(capabilities)),
                        blocked_env=tuple(sorted(blocked)),
                    )
                    result = await Providers().run(
                        request, preferred=cast(str, options["provider"])
                    )
        finally:
            await broker.close()
            audit_metadata = {
                "reference": broker.save_audit(audit_path),
                "policy_sha256": policy.digest,
                "attempt_id": context["attempt_id"],
            }
    if result.status != "completed" or not result.output.strip():
        raise CoreError("AGENT_INCOMPLETE", "Provider did not produce a completed proposal")
    if result.provider != options["provider"]:
        raise CoreError("AGENT_TASK_CONTEXT", "Provider identity does not match trusted selection")
    if result.cost_usd is not None and (not math.isfinite(result.cost_usd) or result.cost_usd < 0):
        raise CoreError("AGENT_PROTOCOL", "Provider cost must be a finite nonnegative measurement")
    # Recheck immutable preparation/context before publishing any artifact.
    current_job, current_context, _ = load_binding(path, digest, cwd)
    if current_job != job or current_context != context:
        raise CoreError(
            "AGENT_TASK_STALE", "Coordinator context changed during proposal generation"
        )
    proposal = {
        "schema_version": "1",
        "mode": "read-only-proposal",
        "binding": {
            **{
                key: context[key]
                for key in (
                    "run_id",
                    "task_id",
                    "attempt_id",
                    "actor",
                    "plan_ref",
                    "plan_revision",
                    "work_revision",
                    "base",
                )
            },
            "task_sha256": job["task_sha256"],
            "preparation_sha256": digest,
            "context_sha256": hashlib.sha256(canonical_json(context)).hexdigest(),
        },
        "provider": result.provider,
        "session_id": result.session_id,
        "output": result.output,
        "usage": dict(result.usage),
        "cost_usd": result.cost_usd,
        "elapsed_seconds": monotonic() - started,
        "validated": False,
        "completion_gate_approved": False,
    }
    if audit_metadata is not None:
        proposal["mcp_audit"] = audit_metadata
    if "delivery" in options:
        from cordis.providers.delivery import (
            apply_patch,
            prepare_patch,
            sha,
            verify,
            verify_changes,
        )

        delivery = cast(dict[str, object], options["delivery"])
        patch, changes = prepare_patch(cwd, task, output, delivery, result.output)
        apply_patch(cwd, patch)
        checks = cast(list[dict[str, object]], delivery["verification"])
        verification = await verify(cwd, checks)
        verify_changes(cwd, changes)
        current_job, current_context, _ = load_binding(path, digest, cwd)
        if current_job != job or current_context != context:
            raise CoreError("AGENT_TASK_STALE", "Attempt context changed during delivery")
        receipt = {
            "schema_version": "1",
            "mode": "bounded-patch-delivery",
            "binding": proposal["binding"],
            "provider": result.provider,
            "usage": dict(result.usage),
            "cost_usd": result.cost_usd,
            "elapsed_seconds": monotonic() - started,
            "patch_sha256": sha(canonical_json(patch)),
            "provider_output": result.output,
            "verification_sha256": sha(canonical_json(checks)),
            "changes": changes,
            "verification": verification,
            "validated": False,
            "completion_gate_approved": False,
        }
        if audit_metadata is not None:
            receipt["mcp_audit"] = audit_metadata
        Contracts().validate("agent-delivery", receipt)
        content = canonical_json(receipt)
        if len(content) > 2 * 1024 * 1024:
            raise CoreError("AGENT_OUTPUT_LIMIT", "Delivery receipt exceeds 2 MiB")
        write_proposal(cwd, output, content)
        return {
            "run_id": context["run_id"],
            "task_id": context["task_id"],
            "attempt_id": context["attempt_id"],
            "output": output,
            "sha256": sha(content),
            "status": "delivery-tested",
            "completion_gate_approved": False,
        }
    content = canonical_json(proposal)
    if len(content) > 2 * 1024 * 1024:
        raise CoreError("AGENT_OUTPUT_LIMIT", "Serialized proposal exceeds 2 MiB")
    Contracts().validate("agent-proposal", proposal)
    write_proposal(cwd, output, content)
    return {
        "run_id": context["run_id"],
        "task_id": context["task_id"],
        "attempt_id": context["attempt_id"],
        "output": output,
        "sha256": hashlib.sha256(content).hexdigest(),
        "status": "proposal-collected",
        "completion_gate_approved": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job", type=Path)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    try:
        result = asyncio.run(collect(args.job, args.sha256, Path.cwd()))
        print(canonical_json(result).decode())
        return 0
    except (CoreError, OSError) as error:
        code = error.code if isinstance(error, CoreError) else "AGENT_TASK_IO"
        diagnostic: dict[str, object] = {"code": code}
        if hasattr(error, "verification"):
            diagnostic["verification"] = error.verification
        print(canonical_json({"error": diagnostic, "completion_gate_approved": False}).decode())
        return 2


if __name__ == "__main__":
    sys.exit(main())
