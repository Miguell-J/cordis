"""Discovery is bounded, reproducible and cannot create execution grants."""

import json
from pathlib import Path

import pytest

from cordis.capabilities.catalog import Catalog
from cordis.capabilities.config import Manifest
from cordis.cli import main
from cordis.core.errors import CoreError


def layer(tmp_path: Path, name: str, document: dict[str, object]) -> Path:
    path = tmp_path / name
    path.write_text(json.dumps({"version": 1, **document}), encoding="utf-8")
    return path


def test_catalog_has_verified_candidates_but_no_automatic_installation() -> None:
    catalog = Catalog()
    names = {entry["id"] for entry in catalog.entries}
    assert {
        "rea",
        "leantoken",
        "jacobian",
        "flameox",
        "smokinggun",
        "gitcontribute",
        "playwright",
        "chrome-devtools",
        "context7",
        "github",
        "reference-servers",
    } <= names
    assert all(entry["sources"] and entry["verified_at"] for entry in catalog.entries)
    assert all(entry["integration_status"] == "catalog-only" for entry in catalog.entries)
    assert catalog.detail("smokinggun")["support"] == "external-tool"
    assert not Manifest().servers


def test_pagination_category_capability_and_compact_metadata() -> None:
    catalog = Catalog()
    first = catalog.search(limit=2)
    second = catalog.search(offset=first["next_offset"], limit=2)
    assert first["entries"] != second["entries"]
    assert not first["execution_authorized"]
    assert len(catalog.search(capability="sat-smt")["entries"]) == 1
    assert len(catalog.search(category="reverse-engineering")["entries"]) == 1
    assert catalog.search("runtime evidence")["entries"][0]["id"] == "flameox"
    assert "installation" not in first["entries"][0]
    with pytest.raises(CoreError, match="CATALOG_QUERY"):
        catalog.search(limit=51)


def test_composition_overrides_and_browser_conflict(tmp_path: Path) -> None:
    user = layer(
        tmp_path,
        "user.json",
        {"active_profiles": ["fullstack-development"], "preferred_browser": "chrome-devtools"},
    )
    session = layer(
        tmp_path,
        "session.json",
        {
            "disabled": ["github"],
            "profiles": {"local": {"extends": ["minimal"], "include": ["git"]}},
        },
    )
    catalog = Catalog(Manifest([user, session]))
    selected = catalog.resolve()["selected"]
    assert "chrome-devtools" in selected and "playwright" not in selected
    assert "github" not in selected
    assert catalog.resolve(["local"])["selected"] == ["context7", "git", "leantoken"]
    assert catalog.manifest.servers == {}


def test_profile_cycles_and_missing_dependencies(tmp_path: Path) -> None:
    path = layer(tmp_path, "cycles.json", {"profiles": {"cycle": {"extends": ["cycle"]}}})
    with pytest.raises(CoreError, match="PROFILE_CYCLE"):
        Catalog(Manifest([path])).resolve(["cycle"])
    path = layer(tmp_path, "missing.json", {"profiles": {"local": {"include": ["missing"]}}})
    with pytest.raises(CoreError, match="PROFILE_DEPENDENCY"):
        Catalog(Manifest([path])).resolve(["local"])


@pytest.mark.parametrize(
    "change",
    [
        {"token": "secret"},
        {"url": "http://example.com/mcp"},
        {"url": "https://user:secret@example.com/mcp"},
        {"url": "https://example.com/mcp?token=secret"},
        {"bearer_env": "secret-value"},
    ],
)
def test_manifest_rejects_plaintext_credentials_and_unsafe_endpoints(
    tmp_path: Path, change: dict[str, object]
) -> None:
    server = {"url": "http://127.0.0.1:8000/mcp", "enabled": False, **change}
    path = layer(tmp_path, "unsafe.json", {"servers": {"gateway": server}})
    with pytest.raises(CoreError):
        Manifest([path])


def test_authorization_precedes_discovery_and_requires_local_approval(tmp_path: Path) -> None:
    path = layer(
        tmp_path,
        "policy.json",
        {
            "servers": {
                "gateway": {
                    "url": "http://127.0.0.1:8000/mcp",
                    "enabled": True,
                    "allow_tools": ["demo.read", "demo.write"],
                    "read_only_tools": ["demo.read"],
                }
            }
        },
    )
    manifest = Manifest([path])
    manifest.authorize("gateway", "demo.read")
    with pytest.raises(CoreError, match="MCP_DENIED"):
        manifest.authorize("gateway", "unknown", approve_destructive=True)
    with pytest.raises(CoreError, match="MCP_APPROVAL"):
        manifest.authorize("gateway", "demo.write")
    manifest.authorize("gateway", "demo.write", approve_destructive=True)
    disabled = layer(
        tmp_path,
        "disable.json",
        {
            "servers": {
                "gateway": {
                    "url": "http://127.0.0.1:8000/mcp",
                    "enabled": False,
                }
            }
        },
    )
    merged = Manifest([path, disabled])
    assert "allow_tools" not in merged.servers["gateway"]
    with pytest.raises(CoreError, match="MCP_DISABLED"):
        merged.authorize("gateway", "demo.read")


def test_legacy_namespace_keeps_exception_identity() -> None:
    from codex_orchestrator.core.errors import CoreError as LegacyError
    from codex_orchestrator.storage import RunStore as LegacyStore

    from cordis.storage import RunStore

    assert LegacyError is CoreError
    assert LegacyStore is RunStore


def test_cli_json_and_client_registration(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["mcp", "search", "jacobian"]) == 0
    assert json.loads(capsys.readouterr().out)["entries"][0]["id"] == "jacobian"
    assert main(["config", "claude"]) == 0
    assert "cordis" in json.loads(capsys.readouterr().out)["mcpServers"]
    assert main(["profiles", "resolve", "minimal"]) == 0
    assert json.loads(capsys.readouterr().out)["execution_authorized"] is False
