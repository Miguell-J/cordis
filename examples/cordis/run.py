"""Portable discovery example; does not execute a model or mutate run gates."""

import asyncio
from pathlib import Path

from mcp import Client

from cordis.capabilities.config import Manifest
from cordis.core.contracts import canonical_json, read_json
from cordis.mcp.server import create_server


async def main() -> None:
    root = Path(__file__).resolve().parents[2]
    async with Client(create_server(Manifest(), root / ".runs"), cache=None) as client:
        outputs = []
        for name, arguments in (
            ("cordis_discover", {"query": "code-search"}),
            ("cordis_profiles", {"names": ["software-engineering"]}),
            ("cordis_plan_check", {"document": read_json(root / "examples/software/plan.json")}),
        ):
            result = await client.call_tool(name, arguments)
            assert not result.is_error
            outputs.append(result.model_dump(mode="json", by_alias=True, exclude_none=True))
        print(canonical_json({"results": outputs, "completion_claimed": False}).decode(), end="")


if __name__ == "__main__":
    asyncio.run(main())
