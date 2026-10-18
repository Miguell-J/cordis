"""Invocation-local MCP STDIO bridge to one authenticated task UDS facade."""

from __future__ import annotations

import argparse
import asyncio
import os
import stat
from pathlib import Path
from typing import Any

import httpx2
from mcp import Client, MCPError
from mcp.client.streamable_http import streamable_http_client
from mcp.server import Server, ServerRequestContext
from mcp.server.stdio import stdio_server
from mcp.types import (
    CallToolRequest,
    CallToolRequestParams,
    CallToolResult,
    ListToolsResult,
    PaginatedRequestParams,
)

from cordis.core.contracts import canonical_json
from cordis.core.errors import CoreError
from cordis.mcp.client import GatewayClient

from .broker import MAX_BYTES, valid_instance


def read_token(path: Path) -> str:
    """Read only the supervisor-created bounded token leaf, never a config document."""
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as source:
        if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
            raise CoreError("CAPABILITY_BRIDGE_CONFIG", "Expected a regular facade token")
        value = source.read(257)
    if not 32 <= len(value) <= 256 or any(byte < 33 or byte > 126 for byte in value):
        raise CoreError("CAPABILITY_BRIDGE_CONFIG", "Invalid facade token")
    return value.decode("ascii")


def create_server(client: Client) -> Server[Any]:
    async def listing(
        ctx: ServerRequestContext[Any, Any], params: PaginatedRequestParams | None
    ) -> ListToolsResult:
        if params and params.cursor:
            raise MCPError(-32602, "INVALID_CURSOR")
        try:
            result = await client.list_tools()
            if result.next_cursor or len(result.tools) > 128:
                raise CoreError("CAPABILITY_PROTOCOL_ERROR", "Invalid facade catalog")
            if len(canonical_json(result.model_dump(mode="json", by_alias=True))) > MAX_BYTES:
                raise CoreError("CAPABILITY_PROTOCOL_ERROR", "Facade catalog exceeds bound")
            for tool in result.tools:
                GatewayClient.schema_guard(tool.model_dump(mode="json", by_alias=True))
            return result
        except Exception:
            raise MCPError(-32000, "CAPABILITY_FACADE_UNAVAILABLE") from None

    async def call(
        ctx: ServerRequestContext[Any, Any], params: CallToolRequestParams
    ) -> CallToolResult:
        try:
            if (
                params.request_state is not None
                or params.input_responses is not None
                or params.task is not None
            ):
                raise CoreError("CAPABILITY_DENIED", "Continuations are outside this boundary")
            if len(canonical_json(params.arguments or {})) > MAX_BYTES:
                raise CoreError("CAPABILITY_INPUT_INVALID", "Facade input exceeds bound")
            # Discovery here is authorization-bearing, never a cached provider catalog.
            tools = await listing(ctx, None)
            original = next((tool for tool in tools.tools if tool.name == params.name), None)
            if original is None or not valid_instance(
                original.input_schema, params.arguments or {}
            ):
                raise CoreError("CAPABILITY_DENIED", "Capability or input is not granted")
            result = await client.session.send_request(
                CallToolRequest(params=params),
                CallToolResult,
                request_read_timeout_seconds=300,
            )
            if (
                result.result_type != "complete"
                or len(canonical_json(result.model_dump(mode="json", by_alias=True))) > MAX_BYTES
                or (
                    not result.is_error
                    and original.output_schema is not None
                    and not valid_instance(original.output_schema, result.structured_content)
                )
            ):
                raise CoreError("CAPABILITY_PROTOCOL_ERROR", "Invalid facade result")
            return result
        except Exception:
            raise MCPError(-32000, "CAPABILITY_CALL_UNAVAILABLE") from None

    # Unregistered protocol surfaces are denied by the SDK. No server-initiated
    # requests are forwarded to the provider or downstream server.
    return Server("cordis-task-capabilities", on_list_tools=listing, on_call_tool=call)


async def serve(socket_path: Path, token_path: Path) -> None:
    if not stat.S_ISSOCK(socket_path.lstat().st_mode):
        raise CoreError("CAPABILITY_BRIDGE_CONFIG", "Expected a task facade socket")
    token = read_token(token_path)
    async with (
        httpx2.AsyncClient(
            transport=httpx2.AsyncHTTPTransport(uds=str(socket_path), retries=0),
            headers={"Authorization": "Bearer " + token},
            timeout=300,
            follow_redirects=False,
            trust_env=False,
        ) as http,
        Client(
            streamable_http_client("http://localhost/mcp", http_client=http),
            cache=None,
            read_timeout_seconds=300,
        ) as client,
        stdio_server() as (read_stream, write_stream),
    ):
        server = create_server(client)
        await server.run(read_stream, write_stream, server.create_initialization_options())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--socket", type=Path, required=True)
    parser.add_argument("--token-path", type=Path, required=True)
    args = parser.parse_args()
    try:
        asyncio.run(serve(args.socket, args.token_path))
        return 0
    except (Exception, KeyboardInterrupt):
        # Never leak endpoint/token/downstream exception text into CLI stderr.
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
