"""Compile trusted provider jobs into the existing managed execution adapter."""

from __future__ import annotations

import hashlib
import os
import stat
import sys
from pathlib import Path
from typing import cast

from cordis.application import Runtime, command
from cordis.capabilities.policy import Policy
from cordis.core.contracts import canonical_json
from cordis.core.errors import CoreError
from cordis.core.evidence import require_orchestrator
from cordis.core.execution import CommandSpec, ExecutionSpec, require_settled
from cordis.core.isolation import check_paths
from cordis.core.state import Actor, RunState, Task
from cordis.execution.service import Executor, execution
from cordis.providers.base import AgentExecution
from cordis.providers.service import Providers

DEFAULT_OUTPUT_BYTES = 256 * 1024


def mcp_options(task: Task, options: dict[str, object]) -> tuple[Policy, list[str]] | None:
    """An inline policy is frozen with the trusted job; selection never widens task grants."""
    configured = options.get("mcp")
    if configured is None:
        return None
    selection = cast(dict[str, object], configured)
    policy = Policy.from_document(selection["policy"])
    capabilities = cast(list[str], selection["capabilities"])
    if (
        not capabilities
        or len(set(capabilities)) != len(capabilities)
        or any(name.startswith("agent:") for name in capabilities)
        or not set(capabilities) <= set(task["allowed_tools"])
        or not set(capabilities) <= set(policy.bindings)
    ):
        raise CoreError("AGENT_MCP_DENIED", "MCP selection must be explicitly granted and bound")
    return policy, capabilities


def proposal_output(task: Task, options: dict[str, object]) -> str:
    output = cast(str, options["output"])
    check_paths([output], task["write_scope"])
    if output not in task["outputs"]:
        raise CoreError("AGENT_TASK_OUTPUT", "Output must be an exact declared task output")
    if f"agent:{options['provider']}" not in task["allowed_tools"]:
        raise CoreError("AGENT_TASK_DENIED", "Task does not grant the selected read-only provider")
    return output


def request_options(options: dict[str, object], cwd: Path, prompt: str) -> AgentExecution:
    return AgentExecution(
        prompt=prompt,
        cwd=cwd,
        model=cast(str | None, options.get("model")),
        timeout_seconds=cast(float, options["timeout_seconds"]),
        max_output_bytes=cast(int, options.get("max_output_bytes", DEFAULT_OUTPUT_BYTES)),
        max_budget_usd=cast(float | None, options.get("max_budget_usd")),
        delegated=cast(bool, options.get("delegated", False)),
    )


def freeze_job(path: Path, content: bytes) -> None:
    """Create preparation bytes once; existing content must still match exactly."""
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    except FileExistsError:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(descriptor, "rb") as source:
            if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
                raise CoreError(
                    "AGENT_TASK_PREPARATION", "Preparation must be a regular file"
                ) from None
            if source.read(len(content) + 1) != content:
                raise CoreError(
                    "AGENT_TASK_PREPARATION", "Frozen preparation content changed"
                ) from None
    else:
        with os.fdopen(descriptor, "wb") as target:
            target.write(content)
            target.flush()
            os.fsync(target.fileno())


class AgentTasks:
    """Provider reasoning stays outside the kernel and never approves a gate."""

    def __init__(self, runtime: Runtime) -> None:
        self.runtime = runtime

    def compile(self, run_id: str, document: object, actor: Actor, reason: str) -> ExecutionSpec:
        self.runtime.store.contracts.validate("agent-task-spec", document)
        run = self.runtime.store.load(run_id)
        command(run, actor, reason)
        require_orchestrator(run, actor)
        require_settled(run)
        managed = execution(run)
        if run["state"] != "execution" or run["blocking_reports"]:
            raise CoreError("TASK_BLOCKED", "Agent dispatch requires unblocked execution")
        options_by_task = cast(
            dict[str, dict[str, object]], cast(dict[str, object], document)["tasks"]
        )
        if set(options_by_task) != set(run["task_status"]):
            raise CoreError("AGENT_TASK_SPEC", "Provider specification must cover exactly the plan")
        providers = Providers()
        prepared: list[tuple[str, Path, bytes, str, float]] = []
        for task in run["plan"]["tasks"]:
            task_id = task["id"]
            options = options_by_task[task_id]
            proposal_output(task, options)
            mcp_options(task, options)
            if run["task_status"][task_id] in {"pending", "ready"}:
                provider = providers.select(
                    request_options(options, Path(managed["repository"]), "Validate proposal job"),
                    preferred=cast(str, options["provider"]),
                    required=("read_only",),
                )
                if not provider.capabilities.read_only:
                    raise CoreError("AGENT_TASK_DENIED", "Only read-only providers are supported")
            job = {
                "schema_version": "1",
                "run_id": run_id,
                "plan_ref": run["plan_ref"],
                "plan_revision": run["plan_revision"],
                "work_revision": run["work_revision"],
                "task": task,
                "task_sha256": hashlib.sha256(canonical_json(task)).hexdigest(),
                "invocation": options,
            }
            content = canonical_json(job)
            digest = hashlib.sha256(content).hexdigest()
            path = self.runtime.store.path(run_id, f"outcomes/agent-jobs/{digest}.json")
            prepared.append(
                (task_id, path, content, digest, cast(float, options["timeout_seconds"]))
            )
        commands: dict[str, CommandSpec] = {}
        for task_id, path, content, digest, timeout in prepared:
            path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            freeze_job(path, content)
            verification = cast(
                dict[str, object], options_by_task[task_id].get("delivery", {})
            ).get("verification", [])
            verification_seconds = sum(
                cast(float, check["timeout_seconds"])
                for check in cast(list[dict[str, object]], verification)
            )
            total_timeout = timeout + verification_seconds + 5
            commands[task_id] = CommandSpec(
                argv=[
                    sys.executable,
                    "-m",
                    "cordis.providers.task_worker",
                    str(path),
                    "--sha256",
                    digest,
                ],
                timeout_seconds=total_timeout,
            )
        return ExecutionSpec(schema_version="0.3", max_workers=1, commands=commands)

    def run(self, run_id: str, document: object, actor: Actor, reason: str) -> RunState:
        return Executor(self.runtime).run(
            run_id, self.compile(run_id, document, actor, reason), actor, reason
        )
