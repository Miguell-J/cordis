"""Controlled native MCP calls to enrolled MCP One/Stack or standalone endpoints."""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Any, cast

from cordis.capabilities.config import Manifest
from cordis.core.contracts import canonical_json
from cordis.core.errors import CoreError

if TYPE_CHECKING:
    from mcp import Client


class GatewayClient:
    """No routing, circuit breaking or retries: these remain the gateway's job."""

    def __init__(self, manifest: Manifest) -> None:
        self.manifest = manifest

    @asynccontextmanager
    async def connect(self, name: str) -> AsyncIterator[Client]:
        import httpx2
        from mcp import Client
        from mcp.client.streamable_http import streamable_http_client

        from cordis.mcp.http import BoundedTransport

        server = self.manifest.enabled_server(name)
        timeout = float(str(server.get("timeout_seconds", 30)))
        async with asyncio.timeout(timeout):
            async with httpx2.AsyncClient(
                transport=BoundedTransport(),
                headers=self.manifest.headers(server),
                timeout=timeout,
                follow_redirects=False,
                trust_env=False,
            ) as http:
                async with Client(
                    streamable_http_client(str(server["url"]), http_client=http),
                    cache=None,
                    read_timeout_seconds=timeout,
                ) as client:
                    yield client

    @staticmethod
    def bounded(value: dict[str, Any]) -> dict[str, Any]:
        if len(canonical_json(value)) > 1024 * 1024:
            raise CoreError("MCP_RESULT_LIMIT", "MCP result/catalog exceeds 1 MiB")
        return value

    @staticmethod
    def schema_guard(tool: dict[str, Any]) -> None:
        pending = [tool.get("inputSchema", {}), tool.get("outputSchema", {})]
        count = 0
        while pending:
            value = pending.pop()
            count += 1
            if count > 10000:
                raise CoreError("MCP_SCHEMA_LIMIT", "Tool schema exceeds node limit")
            if isinstance(value, dict):
                for key in ("$ref", "$dynamicRef"):
                    if key in value and (
                        not isinstance(value[key], str) or not value[key].startswith("#")
                    ):
                        raise CoreError(
                            "MCP_SCHEMA_REFERENCE", "Only local schema references allowed"
                        )
                pending.extend(value.values())
            elif isinstance(value, list):
                pending.extend(value)

    async def tools(
        self, name: str, *, offset: int = 0, limit: int = 10, schema: str | None = None
    ) -> dict[str, object]:
        if offset < 0 or not 1 <= limit <= 50:
            raise CoreError("CATALOG_QUERY", "Invalid tool page")
        server = self.manifest.enabled_server(name)
        granted = set(cast(list[str], server.get("allow_tools", [])))
        async with self.connect(name) as client:
            tools = await self._catalog(client, granted)
        tools.sort(key=lambda tool: str(tool["name"]))
        if schema:
            for tool in tools:
                if tool["name"] == schema:
                    return self.bounded(tool)
            raise CoreError("MCP_TOOL_UNKNOWN", "Tool not available in the permitted catalog")
        return {
            "tools": [
                {"name": tool["name"], "description": str(tool.get("description", ""))[:512]}
                for tool in tools[offset : offset + limit]
            ],
            "total": len(tools),
            "next_offset": offset + limit if offset + limit < len(tools) else None,
            "schemas_loaded": False,
            "execution_authorized": False,
        }

    async def _catalog(self, client: Client, granted: set[str]) -> list[dict[str, Any]]:
        tools: list[dict[str, Any]] = []
        cursors: set[str] = set()
        names: set[str] = set()
        cursor = None
        for _ in range(16):
            page = await client.list_tools(cursor=cursor)
            self.bounded(page.model_dump(mode="json", by_alias=True, exclude_none=True))
            for tool in page.tools:
                if tool.name not in granted:
                    continue
                if tool.name in names:
                    raise CoreError("MCP_CATALOG_DUPLICATE", "Duplicate permitted tool name")
                names.add(tool.name)
                document = tool.model_dump(mode="json", by_alias=True, exclude_none=True)
                self.schema_guard(document)
                tools.append(document)
            if len(tools) > 256:
                raise CoreError("MCP_CATALOG_LIMIT", "Permitted tool catalog exceeds 256 tools")
            cursor = page.next_cursor
            if not cursor:
                return tools
            if cursor in cursors:
                raise CoreError("MCP_CATALOG_CURSOR", "Downstream repeated a cursor")
            cursors.add(cursor)
        raise CoreError("MCP_CATALOG_LIMIT", "Downstream catalog exceeds 16 pages")

    async def call(
        self, name: str, tool: str, arguments: dict[str, Any], *, approve_destructive: bool = False
    ) -> dict[str, Any]:
        # Authorization is checked before connecting or reading a downstream schema.
        self.manifest.authorize(name, tool, approve_destructive=approve_destructive)
        if len(canonical_json(arguments)) > 256 * 1024:
            raise CoreError("MCP_ARGUMENT_LIMIT", "Arguments exceed 256 KiB")
        started = time.monotonic()
        async with self.connect(name) as client:
            current = await self._catalog(client, {tool})
            if not current:
                raise CoreError("MCP_TOOL_UNKNOWN", "Granted tool is absent from current catalog")
            result = await client.call_tool(tool, arguments)
            payload = self.bounded(result.model_dump(mode="json", by_alias=True, exclude_none=True))
        # Preserve native content/structuredContent/isError/_meta; audit only names/status/timing.
        return {
            "result": payload,
            "evidence": {
                "server": name,
                "tool": tool,
                "elapsed_seconds": time.monotonic() - started,
                "is_error": payload.get("isError", False),
                "retry_attempts": 0,
                "trusted": False,
            },
        }

    async def doctor(self) -> list[dict[str, object]]:
        results: list[dict[str, object]] = []
        for name, server in self.manifest.servers.items():
            if server.get("enabled") is not True:
                results.append({"id": name, "status": "disabled"})
                continue
            try:
                listing = await self.tools(name)
                results.append(
                    {"id": name, "status": "connected", "permitted_tools": listing["total"]}
                )
            except Exception:
                # SDK exception messages can contain credentials or response bodies.
                results.append({"id": name, "status": "unavailable"})
        return results
