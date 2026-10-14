"""Select before execution; failures never trigger a second provider automatically."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from dataclasses import asdict

from cordis.core.errors import CoreError
from cordis.providers.base import (
    AgentExecution,
    AgentProvider,
    AgentResult,
    Cancellation,
    stream,
    validate_request,
)
from cordis.providers.claude import ClaudeProvider
from cordis.providers.codex import CodexProvider


class Providers:
    def __init__(
        self, providers: Sequence[AgentProvider] | None = None, *, max_concurrency: int = 1
    ) -> None:
        if not 1 <= max_concurrency <= 8:
            raise CoreError("AGENT_LIMIT", "Concurrency must be between 1 and 8")
        self.providers = {
            provider.name: provider
            for provider in (
                providers if providers is not None else (CodexProvider(), ClaudeProvider())
            )
        }
        self.semaphore = asyncio.Semaphore(max_concurrency)

    def describe(self) -> list[dict[str, object]]:
        return [
            {
                "name": provider.name,
                "available": provider.available(),
                "capabilities": asdict(provider.capabilities),
            }
            for provider in self.providers.values()
        ]

    def select(
        self,
        request: AgentExecution,
        *,
        preferred: str | None = None,
        required: Sequence[str] = (),
        permitted: Sequence[str] | None = None,
    ) -> AgentProvider:
        candidates = [preferred] if preferred else list(self.providers)
        for name in candidates:
            provider = self.providers.get(name or "")
            if (
                not provider
                or permitted is not None
                and provider.name not in permitted
                or not provider.available()
            ):
                continue
            if any(
                not getattr(provider.capabilities, capability, False) for capability in required
            ):
                continue
            try:
                validate_request(provider, request)
            except CoreError:
                if preferred:
                    raise
                continue
            return provider
        raise CoreError("AGENT_UNAVAILABLE", "No permitted compatible provider available")

    async def run(
        self,
        request: AgentExecution,
        *,
        preferred: str | None = None,
        cancellation: Cancellation | None = None,
    ) -> AgentResult:
        provider = self.select(request, preferred=preferred)
        async with self.semaphore:
            events = [event async for event in stream(provider, request, cancellation)]
        return provider.result(events)
