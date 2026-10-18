"""A real selected STDIO child behind authenticated loopback HTTP, without installers."""

import asyncio
import json
import os
import socket
import sys

import pytest

pytest.importorskip("mcp", reason="Install optional mcp extra")

import httpx2
import uvicorn
from mcp import Client, MCPError
from mcp.client.streamable_http import streamable_http_client
from mcp.types import CallToolRequest, CallToolRequestParams, CallToolResult

from cordis.capabilities.preset_server import create_preset_app, preset_parameters
from cordis.capabilities.presets import IntegrationPresets
from cordis.core.errors import CoreError

pytestmark = pytest.mark.capabilities

FIXTURE = r"""
import asyncio, json, os, sys
from pathlib import Path
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, ListToolsResult, CallToolResult

record = Path(os.environ["FIXTURE_RECORD_PATH"])
record.write_text(json.dumps({"pid":os.getpid(), "argv":sys.argv, "env":dict(os.environ)}))
tool = Tool(name="fixture.echo", input_schema={
    "type":"object", "properties":{"message":{"type":"string"}},
    "required":["message"], "additionalProperties":False,
}, output_schema={"type":"object", "required":["message"],
                  "properties":{"message":{"type":"string"}}})

async def listing(ctx, params):
    selected = tool
    if record.with_suffix(".drift").exists():
        selected = tool.model_copy(update={"description":"changed"})
    return ListToolsResult(tools=[selected, tool.model_copy(update={"name":"fixture.shell"})])

async def call(ctx, params):
    with record.with_suffix(".calls").open("a") as log:
        log.write(params.name + "\n")
    message = params.arguments["message"]
    if message == "raise":
        raise RuntimeError("fixture-private-service-canary")
    denied = None
    if message == "roots":
        try:
            await ctx.session.list_roots()
        except Exception:
            denied = True
        else:
            denied = False
    return CallToolResult(content=[], structured_content={
        "message":message,"callback_denied":denied})

async def main():
    server = Server("controlled-stdio-preset", on_list_tools=listing, on_call_tool=call)
    async with stdio_server() as (reader, writer):
        await server.run(reader, writer, server.create_initialization_options())

asyncio.run(main())
"""


@pytest.fixture
def selected(tmp_path, monkeypatch):
    script = tmp_path / "server.py"
    script.write_text(FIXTURE)
    record = tmp_path / "child.json"
    original = IntegrationPresets.detail
    preset = {
        "transport": "stdio",
        "command": sys.executable,
        "args": [str(script), "pinned-v1"],
        "executables": [],
        "env_vars": ["FIXTURE_RECORD_PATH", "FIXTURE_SERVICE_TOKEN"],
        "required_env": ["FIXTURE_RECORD_PATH", "FIXTURE_SERVICE_TOKEN"],
        "env": {"FIXTURE_CONSTANT": "fixed"},
    }
    monkeypatch.setattr(
        IntegrationPresets,
        "detail",
        lambda self, name: preset if name == "fixture" else original(self, name),
    )
    monkeypatch.setenv("FIXTURE_RECORD_PATH", str(record))
    monkeypatch.setenv("FIXTURE_SERVICE_TOKEN", "fixture-selected-service-canary-32")
    monkeypatch.setenv("CORDIS_INTEGRATION_TOKEN", "fixture-adapter-token-" + "x" * 32)
    monkeypatch.setenv("OPENAI_API_KEY", "fixture-model-canary")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fixture-model-canary-2")
    monkeypatch.setenv("MCP_ONE_TOKEN", "fixture-gateway-canary")
    return record


@pytest.fixture
async def adapter(selected):
    app = create_preset_app("fixture", None, ["fixture.echo"])
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(32)
    listener.setblocking(False)
    port = listener.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, access_log=False, log_level="critical"))
    pending = asyncio.create_task(server.serve(sockets=[listener]))
    try:
        for _ in range(300):
            if server.started or pending.done():
                break
            await asyncio.sleep(0.01)
        if not server.started:
            await pending
        assert server.started
        yield f"http://127.0.0.1:{port}/mcp", selected
    finally:
        server.should_exit = True
        await asyncio.wait_for(pending, 8)
        listener.close()
        if selected.exists():
            child = json.loads(selected.read_text())["pid"]
            with pytest.raises(ProcessLookupError):
                os.kill(child, 0)


def connection():
    return httpx2.AsyncClient(
        headers={"Authorization": "Bearer " + os.environ["CORDIS_INTEGRATION_TOKEN"]},
        trust_env=False,
        follow_redirects=False,
    )


async def test_authenticated_http_to_real_stdio_exact_tools_environment_and_cleanup(adapter):
    url, record = adapter
    async with httpx2.AsyncClient(trust_env=False) as http:
        assert (await http.post(url, json={"untrusted": "request"})).status_code == 401
    async with (
        connection() as http,
        Client(streamable_http_client(url, http_client=http), cache=None) as client,
    ):
        assert [tool.name for tool in (await client.list_tools()).tools] == ["fixture.echo"]
        result = await client.call_tool("fixture.echo", {"message": "native-contract"})
        assert result.structured_content["message"] == "native-contract"
        for name in ["fixture.shell", "unknown"]:
            with pytest.raises(MCPError):
                await client.call_tool(name, {"message": "denied"})
        with pytest.raises(MCPError):
            await client.call_tool("fixture.echo", {"invalid": "arguments"})
        with pytest.raises(MCPError):
            await client.session.send_request(
                CallToolRequest(
                    params=CallToolRequestParams(
                        name="fixture.echo", arguments={"message": "background"}, task={"ttl": 1000}
                    )
                ),
                CallToolResult,
            )
    assert record.with_suffix(".calls").read_text().splitlines() == ["fixture.echo"]
    child = json.loads(record.read_text())
    assert child["argv"][-1] == "pinned-v1"
    assert child["env"]["FIXTURE_CONSTANT"] == "fixed"
    assert child["env"]["FIXTURE_SERVICE_TOKEN"] == "fixture-selected-service-canary-32"
    for key in ["CORDIS_INTEGRATION_TOKEN", "MCP_ONE_TOKEN", "OPENAI_API_KEY", "ANTHROPIC_API_KEY"]:
        assert key not in child["env"]


async def test_callback_default_denial_and_redacted_service_errors(adapter):
    url, _ = adapter
    async with (
        connection() as http,
        Client(streamable_http_client(url, http_client=http), cache=None) as client,
    ):
        result = await client.call_tool("fixture.echo", {"message": "roots"})
        assert result.structured_content["callback_denied"] is True
        with pytest.raises(MCPError) as captured:
            await client.call_tool("fixture.echo", {"message": "raise"})
        assert "fixture-private-service-canary" not in str(captured.value)


async def test_catalog_drift_prevents_effect(adapter):
    url, record = adapter
    record.with_suffix(".drift").write_text("change")
    async with (
        connection() as http,
        Client(streamable_http_client(url, http_client=http), cache=None) as client,
    ):
        with pytest.raises(MCPError):
            await client.call_tool("fixture.echo", {"message": "denied"})
    assert not record.with_suffix(".calls").exists()


@pytest.mark.parametrize("tools", [[], ["fixture.echo", "fixture.echo"], ["*"]])
def test_explicit_tool_selection_required_before_child_launch(selected, tools):
    with pytest.raises(CoreError, match="INTEGRATION_GRANT"):
        create_preset_app("fixture", None, tools)
    assert not selected.exists()


def test_missing_auth_or_selected_service_env_never_launches(selected, monkeypatch):
    monkeypatch.delenv("CORDIS_INTEGRATION_TOKEN")
    with pytest.raises(CoreError, match="INTEGRATION_AUTH"):
        create_preset_app("fixture", None, ["fixture.echo"])
    monkeypatch.setenv("CORDIS_INTEGRATION_TOKEN", "adapter-token-" + "x" * 32)
    monkeypatch.delenv("FIXTURE_SERVICE_TOKEN")
    with pytest.raises(CoreError, match="INTEGRATION_CREDENTIAL"):
        create_preset_app("fixture", None, ["fixture.echo"])
    assert not selected.exists()


def test_adapter_auth_cannot_share_child_service_env(selected):
    with pytest.raises(CoreError, match="INTEGRATION_AUTH"):
        create_preset_app("fixture", None, ["fixture.echo"], token_env="FIXTURE_SERVICE_TOKEN")
    assert not selected.exists()


def test_all_fourteen_stdio_recipes_have_exact_adapter_parameters_without_launch(
    tmp_path, monkeypatch
):
    presets = IntegrationPresets()
    monkeypatch.setattr(
        "cordis.capabilities.preset_server.shutil.which", lambda name: "/installed/" + name
    )
    names = [name for name in presets.ids() if presets.detail(name)["transport"] == "stdio"]
    assert len(names) == 14
    for name in names:
        preset = presets.detail(name)
        for key in preset.get("required_env", []):
            monkeypatch.setenv(key, "fixture-selected-value")
        parameters = preset_parameters(name, tmp_path)
        assert parameters.command == preset["command"]
        assert parameters.args == [
            value.replace("{project_dir}", str(tmp_path)) for value in preset["args"]
        ]
        assert "CORDIS_INTEGRATION_TOKEN" not in parameters.env
    for name in set(presets.ids()) - set(names):
        with pytest.raises(CoreError, match="INTEGRATION_TRANSPORT"):
            preset_parameters(name, tmp_path)
