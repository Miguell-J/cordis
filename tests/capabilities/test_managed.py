"""Real leases, persisted attempts and native STDIO/UDS without paid providers."""

import asyncio
import json
import os
import sys
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

import pytest

pytest.importorskip("mcp", reason="Install optional mcp extra")

from mcp import Client, MCPError
from mcp.client.stdio import StdioServerParameters, stdio_client
from mcp.types import CallToolRequestParams

from cordis.capabilities.broker import Broker
from cordis.capabilities.managed import ManagedBroker
from cordis.capabilities.policy import Policy
from cordis.core.contracts import canonical_json
from cordis.core.errors import CoreError
from cordis.core.execution import CommandSpec, ExecutionSpec
from cordis.execution.service import Executor
from tests.helpers import ORCHESTRATOR, RunHarness, plan, task
from tests.integration.test_execution_v03 import setup_run

pytestmark = [
    pytest.mark.capabilities,
    pytest.mark.skipif(os.name != "posix", reason="POSIX lease"),
]


@pytest.fixture
async def managed(tmp_path, upstream):
    # Reuse a committed disposable repository, while keeping the test plan explicit.
    repository_root = tmp_path / "repository-fixture"
    repository_root.mkdir()
    _, _, repository = setup_run(repository_root)
    contract = task("T001")
    contract["allowed_tools"] = ["agent:codex", "echo.read", "unused.read"]
    harness = RunHarness(tmp_path / "managed", plan(tasks=[contract]))
    executor = Executor(harness.runtime)
    executor.configure(harness.run_id, repository, ORCHESTRATOR, "Actual fixture repository")
    harness.to_execution()
    spec = ExecutionSpec(
        schema_version="0.3",
        max_workers=1,
        commands={"T001": CommandSpec(argv=[sys.executable, "-c", "pass"], timeout_seconds=2)},
    )
    with executor.lease(harness.run_id) as lease:
        attempt = executor._reserve(harness.run_id, "T001", spec, ORCHESTRATOR)
        context = {
            "schema_version": "1",
            "run_id": harness.run_id,
            "task_id": "T001",
            "attempt_id": attempt["id"],
            "actor": harness.run["task_actors"]["T001"],
            "plan_ref": harness.run["plan_ref"],
            "plan_revision": attempt["plan_revision"],
            "work_revision": attempt["work_revision"],
            "base": attempt["base"],
            "workspace": str(Path(attempt["workspace"]).absolute()),
            "task": contract,
        }
        context_path = harness.store.path(harness.run_id, f"outcomes/{attempt['id']}.context.json")
        context_path.parent.mkdir(exist_ok=True)
        context_path.write_bytes(canonical_json(context))
        policy_path = tmp_path / "policy.json"
        policy_path.write_bytes(
            canonical_json(
                {
                    "schema_version": "1",
                    "gateway_url": upstream[0],
                    "call_seconds": 2,
                    "capabilities": {"echo.read": {"tool": "demo.echo"}},
                }
            )
        )
        policy = Policy.load(policy_path)
        broker = ManagedBroker(
            harness.runtime, context, lease, policy, ["echo.read"], tmp_path / "audit.json"
        )
        try:
            yield broker, harness, upstream[1], context, context_path, lease, tmp_path
        finally:
            await broker.close()


async def test_actual_attempt_grant_and_durable_admission_before_effect(managed):
    broker, harness, state, context, _, _, parent = managed
    with pytest.raises(CoreError, match="CAPABILITY_MODE_INVALID"):
        Broker(harness.runtime, harness.run_id, "T001", broker.actor, broker.policy)
    await broker.prepare()
    assert set(broker.tools) == {"echo.read"}
    state["mode"] = "blocked"
    pending = asyncio.create_task(
        broker.call(
            None, CallToolRequestParams(name="echo.read", arguments={"message": "secret-input"})
        )
    )
    try:
        await asyncio.wait_for(state["entered"].wait(), 3)
        inspected = ManagedBroker.inspect_audit(parent / "audit.json")
        assert len(inspected["uncertain_admissions"]) == 1
        assert inspected["replay_allowed"] is False
        state["release"].set()
        result = await pending
        assert result.structured_content == {"message": "secret-input"}
    finally:
        state["release"].set()
        await asyncio.gather(pending, return_exceptions=True)
    document = broker.audit_document()
    assert document["binding"]["attempt_id"] == context["attempt_id"]
    assert ManagedBroker.inspect_audit(parent / "audit.json")["uncertain_admissions"] == []
    assert "secret-input" not in json.dumps(document)
    assert broker.token not in json.dumps(document)
    assert broker.save_audit() in harness.run["evidence"]


@pytest.mark.parametrize(
    "field",
    [
        "attempt_id",
        "actor",
        "plan_revision",
        "work_revision",
        "plan_ref",
        "base",
        "workspace",
        "task",
    ],
)
async def test_forged_context_never_discovers_or_dispatches(managed, field):
    broker, harness, state, context, _, lease, parent = managed
    forged = deepcopy(context)
    forged[field] = {"id": "wrong", "role": "worker"} if field == "actor" else "wrong"
    with pytest.raises(CoreError):
        ManagedBroker(
            harness.runtime, forged, lease, broker.policy, ["echo.read"], parent / "forged.json"
        )
    assert state["calls"] == []


@pytest.mark.parametrize(
    "capabilities", [["agent:codex"], ["unknown"], ["echo.read", "echo.read"], []]
)
async def test_explicit_capability_selection_cannot_widen_task(managed, capabilities):
    broker, harness, state, context, _, lease, parent = managed
    with pytest.raises(CoreError, match="CAPABILITY_DENIED"):
        ManagedBroker(
            harness.runtime, context, lease, broker.policy, capabilities, parent / "bad.json"
        )
    assert state["calls"] == []


async def test_changed_context_and_closed_lease_rejected_per_call(managed):
    broker, _, state, context, path, lease, _ = managed
    await broker.prepare()
    path.write_bytes(canonical_json({**context, "base": "changed"}))
    with pytest.raises(MCPError, match="AGENT_MANAGED_CONTEXT"):
        await broker.call(None, CallToolRequestParams(name="echo.read", arguments={"message": "x"}))
    path.write_bytes(canonical_json(context))
    duplicate = os.dup(lease)
    broker.lease_fd = duplicate
    os.close(duplicate)
    with pytest.raises(MCPError, match="AGENT_MANAGED_CONTEXT"):
        await broker.call(None, CallToolRequestParams(name="echo.read", arguments={"message": "x"}))
    assert state["calls"] == []


async def test_async_task_protocol_does_not_grant_background_effects(managed):
    broker, _, state, _, _, _, _ = managed
    await broker.prepare()
    with pytest.raises(MCPError, match="CAPABILITY_DENIED"):
        await broker.call(
            None,
            CallToolRequestParams(
                name="echo.read", arguments={"message": "denied"}, task={"ttl": 1000}
            ),
        )
    assert state["calls"] == []


@pytest.mark.parametrize(
    "defect", ["latest", "phase", "actor", "revision", "plan_ref", "base", "workspace", "command"]
)
async def test_current_authority_is_rechecked_without_trusting_old_context(managed, defect):
    broker, harness, _, context, _, _, _ = managed
    current = deepcopy(harness.run)
    attempt = current["execution"]["attempts"][context["attempt_id"]]
    if defect == "latest":
        current["execution"]["latest"]["T001"] = "another-attempt"
    elif defect == "phase":
        attempt["phase"] = "failed"
    elif defect == "actor":
        current["task_actors"]["T001"]["id"] = "another-actor"
    elif defect == "revision":
        current["work_revision"] += 1
    elif defect == "plan_ref":
        current["plan_ref"] = "changed-plan"
    elif defect == "command":
        attempt["command"]["argv"] = ["different-command"]
    else:
        attempt[defect] = "changed"
    with pytest.raises(CoreError):
        broker._check(current)


async def test_unlocked_descriptor_is_not_a_live_dispatch_lease(managed):
    import fcntl

    broker, harness, state, _, _, lease, _ = managed
    fcntl.flock(lease, fcntl.LOCK_UN)
    try:
        with pytest.raises(CoreError, match="AGENT_MANAGED_CONTEXT"):
            broker._check(harness.run)
    finally:
        fcntl.flock(lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
    assert state["calls"] == []


async def test_audit_admission_failure_prevents_downstream_effect(managed, monkeypatch):
    broker, _, state, _, _, _, _ = managed
    await broker.prepare()
    atomic = broker.runtime.store._atomic

    def failed(path, content):
        if path == broker.audit_path:
            raise OSError("private-sensitive-reason")
        atomic(path, content)

    monkeypatch.setattr("cordis.capabilities.managed.RunStore._atomic", staticmethod(failed))
    with pytest.raises((CoreError, MCPError), match="CAPABILITY_AUDIT_FAILED"):
        await broker.call(None, CallToolRequestParams(name="echo.read", arguments={"message": "x"}))
    assert state["calls"] == []
    assert broker.revoked
    assert not broker._active


async def test_audit_terminal_failure_keeps_effect_uncertain(managed, monkeypatch):
    broker, _, state, _, _, _, parent = managed
    await broker.prepare()
    atomic = broker.runtime.store._atomic
    writes = 0

    def fail_terminal(path, content):
        nonlocal writes
        if path == broker.audit_path:
            writes += 1
            if writes == 2:
                raise OSError("private-sensitive-reason")
        atomic(path, content)

    monkeypatch.setattr("cordis.capabilities.managed.RunStore._atomic", staticmethod(fail_terminal))
    with pytest.raises(CoreError, match="CAPABILITY_AUDIT_FAILED"):
        await broker.call(None, CallToolRequestParams(name="echo.read", arguments={"message": "x"}))
    assert state["calls"] == ["demo.echo"]
    assert len(ManagedBroker.inspect_audit(parent / "audit.json")["uncertain_admissions"]) == 1
    assert broker.revoked and not broker._active


async def test_timeout_keeps_effect_uncertain_without_replay(managed):
    broker, _, state, _, _, _, parent = managed
    await broker.prepare()
    broker.policy = replace(broker.policy, call_seconds=0.1)
    state["mode"] = "blocked"
    try:
        with pytest.raises(MCPError, match="CAPABILITY_TIMEOUT"):
            await broker.call(
                None, CallToolRequestParams(name="echo.read", arguments={"message": "timeout"})
            )
        inspection = ManagedBroker.inspect_audit(parent / "audit.json")
        assert len(inspection["uncertain_admissions"]) == 1
        assert inspection["replay_allowed"] is False
        assert state["calls"] == ["demo.echo"]
    finally:
        state["release"].set()


async def test_cancel_retains_uncertain_effect_without_replay(managed):
    broker, _, state, _, _, _, parent = managed
    await broker.prepare()
    state["mode"] = "blocked"
    pending = asyncio.create_task(
        broker.call(None, CallToolRequestParams(name="echo.read", arguments={"message": "cancel"}))
    )
    try:
        await asyncio.wait_for(state["entered"].wait(), 3)
        await broker.close()
        with pytest.raises(asyncio.CancelledError):
            await pending
        audit = ManagedBroker.inspect_audit(parent / "audit.json")
        assert audit["replay_allowed"] is False
        assert audit["document"]["events"][-1]["outcome"] == "cancelled"
        assert len(audit["uncertain_admissions"]) == 1
        assert state["calls"] == ["demo.echo"]
    finally:
        state["release"].set()
        await asyncio.gather(pending, return_exceptions=True)


async def test_actual_stdio_child_forwards_only_task_facade_and_tears_down(managed):
    broker, _, state, _, _, _, parent = managed
    async with broker.serve(parent) as (socket, token):
        server = StdioServerParameters(
            command=sys.executable,
            args=[
                "-m",
                "cordis.capabilities.bridge",
                "--socket",
                str(socket),
                "--token-path",
                str(token),
            ],
        )
        async with Client(stdio_client(server), cache=None) as client:
            assert [tool.name for tool in (await client.list_tools()).tools] == ["echo.read"]
            result = await client.call_tool("echo.read", {"message": "through-stdio"})
            assert result.structured_content == {"message": "through-stdio"}
            for name in ["demo.echo", "unused.read", "shell"]:
                with pytest.raises(MCPError):
                    await client.call_tool(name, {"message": "denied"})
        assert state["calls"] == ["demo.echo"]
    assert not socket.exists() and not token.exists()
