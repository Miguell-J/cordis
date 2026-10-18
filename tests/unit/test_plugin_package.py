"""Installable plugin identity and references survive copying outside the repo."""

import json
import re
import shutil
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("client", ["codex", "claude"])
def test_marketplace_resolves_self_contained_plugin(client: str, tmp_path: Path) -> None:
    catalog_path = (
        ".agents/plugins/marketplace.json"
        if client == "codex"
        else ".claude-plugin/marketplace.json"
    )
    catalog = json.loads((ROOT / catalog_path).read_text())
    entry = next(item for item in catalog["plugins"] if item["name"] == "cordis")
    source = entry["source"]
    relative = source["path"] if isinstance(source, dict) else source
    origin = (ROOT / relative).resolve()
    origin.relative_to(ROOT)
    copied = tmp_path / "cordis"
    shutil.copytree(origin, copied)
    manifest = json.loads((copied / f".{client}-plugin/plugin.json").read_text())
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    assert manifest["name"] == entry["name"] and manifest["version"] == version
    skills = copied / manifest["skills"]
    document = (skills / "cordis/SKILL.md").read_text()
    for reference in re.findall(r"\]\(([^)]+)\)", document):
        target = (skills / "cordis" / reference).resolve()
        target.relative_to(copied)
        assert target.is_file()
    mcp_path = copied / manifest.get("mcpServers", ".mcp.json")
    server = json.loads(mcp_path.read_text())["mcpServers"]["cordis"]
    assert server == {"command": "cordis", "args": ["mcp", "serve"]}
