"""Bound native HTTP streams before SDK decoding; never implement MCP framing."""

from collections.abc import AsyncIterator

import httpx2

from cordis.core.errors import CoreError

MAX_RESPONSE = 1024 * 1024


class BoundedStream(httpx2.AsyncByteStream):
    def __init__(self, stream: httpx2.AsyncByteStream) -> None:
        self.stream = stream

    async def __aiter__(self) -> AsyncIterator[bytes]:
        total = 0
        async for chunk in self.stream:
            total += len(chunk)
            if total > MAX_RESPONSE:
                raise CoreError("MCP_RESULT_LIMIT", "HTTP response exceeds 1 MiB")
            yield chunk

    async def aclose(self) -> None:
        await self.stream.aclose()


class BoundedTransport(httpx2.AsyncBaseTransport):
    def __init__(self, inner: httpx2.AsyncBaseTransport | None = None) -> None:
        self.inner = inner or httpx2.AsyncHTTPTransport()

    async def handle_async_request(self, request: httpx2.Request) -> httpx2.Response:
        response = await self.inner.handle_async_request(request)
        if 300 <= response.status_code < 400:
            await response.aclose()
            raise CoreError("MCP_REDIRECT", "Endpoint redirects require explicit re-enrollment")
        assert isinstance(response.stream, httpx2.AsyncByteStream)
        response.stream = BoundedStream(response.stream)
        return response

    async def aclose(self) -> None:
        await self.inner.aclose()
