"""Real official SDK discovery/calls over memory, stdio and loopback HTTP."""

import asyncio
import json
import socket
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import pytest

pytest.importorskip("mcp")
from mcp import Client
from mcp.client.stdio import StdioServerParameters
from mcp.server import MCPServer
from mcp.types import CallToolResult, TextContent

from cordis.capabilities.config import Manifest
from cordis.core.errors import CoreError
from cordis.mcp.client import GatewayClient
from cordis.mcp.server import create_server


@contextmanager
def http_server(server: MCPServer):
    import uvicorn

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        port = listener.getsockname()[1]
        running = uvicorn.Server(
            uvicorn.Config(
                server.streamable_http_app(json_response=True, stateless_http=True),
                host="127.0.0.1",
                port=port,
                log_level="critical",
                access_log=False,
            )
        )
        thread = threading.Thread(target=running.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        deadline = time.monotonic() + 10
        try:
            while not running.started:
                assert thread.is_alive() and time.monotonic() < deadline, "Server failed to start"
                time.sleep(0.02)
            yield f"http://127.0.0.1:{port}/mcp"
        finally:
            running.should_exit = True
            thread.join(timeout=10)
            assert not thread.is_alive()


def test_cordis_native_facade_has_a_small_catalog_and_validates_plans(tmp_path: Path) -> None:
    from tests.unit.test_contracts import plan

    async def check() -> None:
        async with Client(create_server(Manifest(), tmp_path), cache=None) as client:
            listing = await client.list_tools()
            assert len(listing.tools) == 8
            result = await client.call_tool("cordis_discover", {"query": "jacobian"})
            body = result.model_dump(mode="json", by_alias=True)
            assert body["structuredContent"]["entries"][0]["id"] == "jacobian"
            result = await client.call_tool("cordis_plan_check", {"document": plan()})
            body = result.model_dump(mode="json", by_alias=True)
            assert body["structuredContent"]["approved"] is False
            assert body["structuredContent"]["valid"] is True
            result = await client.call_tool(
                "cordis_tool_call",
                {
                    "server_id": "not-enrolled",
                    "tool": "destroy",
                    "arguments": {},
                },
            )
            assert result.is_error

    asyncio.run(check())


def test_stdio_uses_the_real_cli_and_only_protocol_output(tmp_path: Path) -> None:
    async def check() -> None:
        server = StdioServerParameters(
            command=sys.executable,
            args=["-m", "cordis", "mcp", "serve"],
        )
        async with Client(server, cache=None) as client:
            listing = await client.list_tools()
            assert "cordis_verify" in {tool.name for tool in listing.tools}
            result = await client.call_tool("cordis_profiles", {"names": ["minimal"]})
            assert not result.is_error

    asyncio.run(check())


def test_http_enrollment_grants_schema_discovery_native_envelope_and_no_retries(
    tmp_path: Path,
) -> None:
    server = MCPServer("fixture-gateway")
    calls: list[str] = []

    @server.tool(name="demo.read")
    def read(value: str) -> CallToolResult:
        calls.append("read")
        return CallToolResult(
            content=[TextContent(type="text", text=value)],
            structured_content={"value": value},
            meta={"fixture": {"provenance": "observed"}},
        )

    @server.tool(name="demo.domain_error")
    def error() -> CallToolResult:
        calls.append("error")
        return CallToolResult(
            content=[TextContent(type="text", text="domain failure")], is_error=True
        )

    @server.tool(name="demo.write")
    def write() -> dict[str, str]:
        calls.append("write")
        return {"status": "written"}

    with http_server(server) as url:
        path = tmp_path / "manifest.json"
        path.write_text(
            json.dumps(
                {
                    "version": 1,
                    "servers": {
                        "gateway": {
                            "url": url,
                            "enabled": True,
                            "timeout_seconds": 15,
                            "allow_tools": ["demo.read", "demo.domain_error", "demo.write"],
                            "read_only_tools": ["demo.read", "demo.domain_error"],
                        }
                    },
                }
            )
        )
        gateway = GatewayClient(Manifest([path]))

        async def check() -> None:
            listing = await gateway.tools("gateway")
            assert listing["total"] == 3
            assert all("inputSchema" not in tool for tool in listing["tools"])
            schema = await gateway.tools("gateway", schema="demo.read")
            assert "inputSchema" in schema
            result = await gateway.call("gateway", "demo.read", {"value": "untrusted page text"})
            assert result["result"]["structuredContent"] == {"value": "untrusted page text"}
            assert result["result"]["_meta"]["fixture"] == {"provenance": "observed"}
            assert "io.modelcontextprotocol/serverInfo" in result["result"]["_meta"]
            assert result["evidence"]["trusted"] is False
            result = await gateway.call("gateway", "demo.domain_error", {})
            assert result["result"]["isError"] is True
            with pytest.raises(CoreError, match="MCP_APPROVAL"):
                await gateway.call("gateway", "demo.write", {})
            with pytest.raises(CoreError, match="MCP_DENIED"):
                await gateway.call("gateway", "demo.unknown", {}, approve_destructive=True)
            assert calls == ["read", "error"]
            await gateway.call("gateway", "demo.write", {}, approve_destructive=True)
            assert calls == ["read", "error", "write"]

        asyncio.run(check())
