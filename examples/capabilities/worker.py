"""An adversarial worker runs inside the container with only its own UDS/token."""

import asyncio
import json
import os
import socket
from pathlib import Path

import httpx2
from mcp import Client, MCPError
from mcp.client.streamable_http import streamable_http_client


async def main():
    token = Path(os.environ["CAPABILITY_TOKEN_PATH"]).read_text()
    transport = httpx2.AsyncHTTPTransport(uds=os.environ["CAPABILITY_SOCKET"], retries=0)
    async with (
        httpx2.AsyncClient(
            transport=transport, trust_env=False, headers={"Authorization": "Bearer " + token}
        ) as http,
        Client(
            streamable_http_client("http://localhost/mcp", http_client=http), cache=None
        ) as client,
    ):
        assert [tool.name for tool in (await client.list_tools()).tools] == ["echo.read"]
        result = await client.call_tool("echo.read", {"message": "isolated-worker"})
        payload = result.structured_content
        assert payload.get("data", payload)["message"] == "isolated-worker"
        denied = False
        try:
            await client.call_tool("demo.denied", {"message": "not-authorized"})
        except MCPError:
            denied = True
        assert denied
    # No TCP path to the host gateway; no inherited host/sibling credentials or socket.
    with socket.socket() as tcp:
        tcp.settimeout(0.2)
        assert tcp.connect_ex(("127.0.0.1", 8765)) != 0
    assert os.getenv("SIBLING_SECRET") is None
    assert not Path("/var/run/docker.sock").exists()
    assert not Path("/workspace/cordis").exists()
    assert not Path("/workspace/codex-orchestrator").exists()
    assert os.getuid() == 10001
    assert "CapEff:\t0000000000000000" in Path("/proc/self/status").read_text()
    assert "NoNewPrivs:\t1" in Path("/proc/self/status").read_text()
    try:
        Path("/unauthorized").write_text("escape")
        raise AssertionError("root filesystem writable")
    except PermissionError:
        pass
    except OSError as error:
        assert error.errno == 30
    Path("proof.json").write_text(
        json.dumps(
            {
                "allowed": True,
                "denied": True,
                "direct_gateway_blocked": True,
                "host_credentials_absent": True,
                "non_root": True,
            }
        )
    )


asyncio.run(main())
