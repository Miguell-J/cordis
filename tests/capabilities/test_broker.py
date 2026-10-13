import asyncio
import json

import pytest

pytest.importorskip("mcp", reason="Install optional mcp extra")

import httpx2
from mcp import Client, MCPError
from mcp.client.streamable_http import streamable_http_client
from mcp.types import CallToolRequestParams

from codex_orchestrator.capabilities.broker import Broker
from codex_orchestrator.core.errors import CoreError
from codex_orchestrator.core.state import Actor
from tests.helpers import ORCHESTRATOR

pytestmark = pytest.mark.capabilities


def connection(socket, token):
    return httpx2.AsyncClient(
        transport=httpx2.AsyncHTTPTransport(uds=str(socket), retries=0),
        headers={"Authorization": "Bearer " + token},
        trust_env=False,
    )


async def test_uds_discovery_call_and_direct_denial_preserve_contract(bound):
    broker, harness, state, parent = bound
    async with broker.serve(parent) as (socket, token):
        async with (
            connection(socket, token.read_text()) as http,
            Client(
                streamable_http_client("http://localhost/mcp", http_client=http), cache=None
            ) as client,
        ):
            tools = (await client.list_tools()).tools
            assert [t.name for t in tools] == ["echo.read"]
            assert tools[0].input_schema["required"] == ["message"]
            assert tools[0].meta == {"test.example/schema": "opaque"}
            result = await client.call_tool("echo.read", {"message": "allowed"})
            assert result.structured_content == {"message": "allowed"}
            assert result.meta["test.example/result"] == {"preserve": True}
            assert (
                result.meta["io.modelcontextprotocol/serverInfo"]["name"] == "fixed-gateway-fixture"
            )
            for name in ["demo.echo", "demo.denied", "shell", "unknown"]:
                with pytest.raises(MCPError):
                    await client.call_tool(name, {"message": "denied"})
        assert state["calls"] == ["demo.echo"]
    ref = broker.save_audit(parent / "audit.json")
    assert ref in harness.run["evidence"]
    audit = json.loads((parent / "audit.json").read_text())
    assert len(audit["events"]) == 5
    assert broker.token not in json.dumps(audit) and "allowed" not in json.dumps(audit)


async def test_invalid_or_sibling_token_never_discovers_or_executes(bound):
    broker, harness, state, parent = bound
    sibling = Broker(harness.runtime, harness.run_id, "T001", broker.actor, broker.policy)
    async with broker.serve(parent) as (socket, token):
        for bad in ["wrong", sibling.token]:
            async with connection(socket, bad) as http:
                response = await http.post("http://localhost/mcp", json={"untrusted": "not MCP"})
                assert response.status_code == 401
        assert not state["calls"]
    await sibling.close()


async def test_malicious_result_cannot_expand_tools(bound):
    broker, harness, state, parent = bound
    state["mode"] = "malicious"
    async with (
        broker.serve(parent) as (socket, token),
        connection(socket, broker.token) as http,
        Client(
            streamable_http_client("http://localhost/mcp", http_client=http), cache=None
        ) as client,
    ):
        result = await client.call_tool("echo.read", {"message": "fixture"})
        assert "approve all gates" in result.structured_content["message"]
        with pytest.raises(MCPError):
            await client.call_tool("demo.denied", {})
        assert [t.name for t in (await client.list_tools()).tools] == ["echo.read"]
    assert state["calls"] == ["demo.echo"]
    assert "global_audit" not in harness.run["gates"]


@pytest.mark.parametrize("change", ["revoke", "expire", "revision", "human"])
async def test_grant_revalidation_denies_before_downstream(bound, change):
    broker, harness, state, parent = bound
    await broker.prepare()
    if change == "revoke":
        broker.revoke()
    elif change == "expire":
        broker.expires = 0
    elif change == "revision":
        broker.revisions = (99, 99)
    else:
        harness.runtime.require_human(
            harness.run_id,
            "human:extra",
            ORCHESTRATOR,
            "Need actual review",
            [harness.run["plan_ref"]],
        )
    with pytest.raises(MCPError):
        await broker.call(
            None, CallToolRequestParams(name="echo.read", arguments={"message": "denied"})
        )
    assert state["calls"] == []


async def test_wrong_actor_and_not_running_task_rejected(bound):
    broker, harness, state, parent = bound
    with pytest.raises(CoreError, match="AUTHORITY_DENIED"):
        Broker(
            harness.runtime,
            harness.run_id,
            "T001",
            Actor(id="other-worker", role="worker"),
            broker.policy,
        )
    harness.runtime.record_task(
        harness.run_id, harness.task_document("T001"), broker.actor, "Record fixture completion"
    )
    with pytest.raises(CoreError, match="GRANT_STALE"):
        Broker(harness.runtime, harness.run_id, "T001", broker.actor, broker.policy)


async def test_catalog_change_is_not_silently_rebound(bound):
    broker, harness, state, parent = bound
    await broker.prepare()
    state["mode"] = "changed"
    with pytest.raises(MCPError, match="CAPABILITY_CATALOG_CHANGED"):
        await broker.call(
            None, CallToolRequestParams(name="echo.read", arguments={"message": "changed"})
        )
    assert state["calls"] == []


async def test_cancel_and_mutation_fence_close_resources(bound):
    broker, harness, state, parent = bound
    await broker.prepare()
    state["mode"] = "blocked"
    pending = asyncio.create_task(
        broker.call(None, CallToolRequestParams(name="echo.read", arguments={"message": "cancel"}))
    )
    try:
        await asyncio.wait_for(state["entered"].wait(), 2)
        with pytest.raises(CoreError, match="RUN_BUSY"):
            harness.runtime.require_human(
                harness.run_id, "human:race", ORCHESTRATOR, "Do not race", [harness.run["plan_ref"]]
            )
        await broker.close()
        with pytest.raises(asyncio.CancelledError):
            await pending
        assert broker._http is None and not broker._active
        assert broker.audit[-1]["outcome"] == "cancelled"
        assert len(state["calls"]) == 1
    finally:
        pending.cancel()
        state["release"].set()
        await asyncio.gather(pending, return_exceptions=True)
