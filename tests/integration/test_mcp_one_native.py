"""Opt-in integration with an unmodified sibling MCP One, not a gateway mock."""

import asyncio
import json
import os
import socket
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

pytest.importorskip("mcp")
from mcp.server import MCPServer

from cordis.capabilities.config import Manifest
from cordis.mcp.client import GatewayClient
from tests.integration.test_cordis_mcp import http_server


def test_unmodified_mcp_one_routes_a_real_native_downstream(tmp_path: Path) -> None:
    executable = os.environ.get("CORDIS_MCP_ONE_PYTHON")
    if not executable:
        pytest.skip("Set CORDIS_MCP_ONE_PYTHON to the installed sibling gateway interpreter")
    downstream = MCPServer("controlled-downstream")

    @downstream.tool(name="echo")
    def echo(message: str) -> dict[str, str]:
        return {"message": message}

    with http_server(downstream) as downstream_url:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        config = tmp_path / "mcp-one.json"
        config.write_text(
            json.dumps(
                {
                    "version": 1,
                    "hub": {"host": "127.0.0.1", "port": port},
                    "servers": [
                        {
                            "id": "demo",
                            "namespace": "demo",
                            "transport": {"type": "streamable_http", "url": downstream_url},
                        }
                    ],
                }
            )
        )
        env = dict(os.environ)
        env["OTEL_SDK_DISABLED"] = "true"
        log = tmp_path / "gateway.log"
        with log.open("wb") as output:
            child = subprocess.Popen(
                [executable, "-m", "mcp_one.server", "--config", str(config)],
                stdout=output,
                stderr=output,
                env=env,
            )
            try:
                deadline = time.monotonic() + 20
                while True:
                    assert child.poll() is None, "MCP One failed to start; inspect gateway.log"
                    try:
                        with urllib.request.urlopen(f"http://127.0.0.1:{port}/ready", timeout=1):
                            break
                    except (urllib.error.URLError, TimeoutError, OSError):
                        assert time.monotonic() < deadline, "MCP One readiness deadline"
                        time.sleep(0.05)
                manifest = tmp_path / "cordis.json"
                manifest.write_text(
                    json.dumps(
                        {
                            "version": 1,
                            "servers": {
                                "gateway": {
                                    "url": f"http://127.0.0.1:{port}/mcp",
                                    "enabled": True,
                                    "allow_tools": ["demo.echo"],
                                    "read_only_tools": ["demo.echo"],
                                    "timeout_seconds": 5,
                                }
                            },
                        }
                    )
                )
                result = asyncio.run(
                    GatewayClient(Manifest([manifest])).call(
                        "gateway",
                        "demo.echo",
                        {"message": "cordis-through-mcp-one"},
                    )
                )
                assert result["result"]["structuredContent"] == {
                    "message": "cordis-through-mcp-one",
                }
                assert result["result"].get("isError", False) is False
                assert result["evidence"]["retry_attempts"] == 0
            finally:
                child.terminate()
                try:
                    child.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait(timeout=5)
