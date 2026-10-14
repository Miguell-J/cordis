"""Exercise the transport/schema trust boundary without contacting external servers."""

import asyncio

import pytest

pytest.importorskip("httpx2")
import httpx2

from cordis.core.errors import CoreError
from cordis.mcp.client import GatewayClient
from cordis.mcp.http import BoundedStream, BoundedTransport


def test_external_schema_refs_are_rejected() -> None:
    with pytest.raises(CoreError, match="MCP_SCHEMA_REFERENCE"):
        GatewayClient.schema_guard({"inputSchema": {"$ref": "https://untrusted.invalid/schema"}})
    GatewayClient.schema_guard({"inputSchema": {"$ref": "#/$defs/value"}})


def test_transport_blocks_redirects_before_sdk_redirect_handling() -> None:
    async def check() -> None:
        transport = BoundedTransport(
            httpx2.MockTransport(
                lambda request: httpx2.Response(
                    307, headers={"location": "http://127.0.0.1/other"}
                ),
            )
        )
        async with httpx2.AsyncClient(transport=transport) as client:
            with pytest.raises(CoreError, match="MCP_REDIRECT"):
                await client.get("http://127.0.0.1/mcp")

    asyncio.run(check())


def test_response_stream_is_bounded_before_decoding() -> None:
    class Large(httpx2.AsyncByteStream):
        async def __aiter__(self):
            yield b"x" * (1024 * 1024 + 1)

    async def check() -> None:
        with pytest.raises(CoreError, match="MCP_RESULT_LIMIT"):
            async for _ in BoundedStream(Large()):
                pass

    asyncio.run(check())
