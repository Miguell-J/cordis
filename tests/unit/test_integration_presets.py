"""Preset exports preserve credentials, transport and explicit execution boundaries."""

import asyncio
import json
import os
import socket
import subprocess
import tomllib

import pytest

from cordis.capabilities.catalog import Catalog
from cordis.capabilities.config import Manifest
from cordis.cli import main
from cordis.core.contracts import Contracts, canonical_json, read_json
from cordis.core.errors import CoreError

APPROVED = {
    "arxiv",
    "lean",
    "semantic-scholar",
    "mcp-science",
    "wolfram",
    "jupyter",
    "hugging-face",
    "drawio",
    "zotero",
    "markitdown",
    "context7",
    "github",
    "serena",
    "playwright",
    "chrome-devtools",
    "semgrep",
    "sonarqube",
    "postgres",
    "sentry",
    "grafana",
}
INTEGRATION_PROFILES = {
    "software-development",
    "web-testing",
    "web-debugging",
    "code-quality",
    "backend-operations",
    "research-literature",
    "science-toolkit",
}
CANARY = "DO-NOT-EXPORT-REAL-SECRET-6f236af8"


@pytest.fixture
def registry():
    from cordis.capabilities.presets import IntegrationPresets

    return IntegrationPresets()


@pytest.fixture
def no_execution_or_network(monkeypatch):
    def denied(*args, **kwargs):
        pytest.fail("Preset metadata/export/doctor attempted process or network execution")

    for name in ("run", "Popen", "call", "check_call", "check_output"):
        monkeypatch.setattr(subprocess, name, denied)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", denied)
    monkeypatch.setattr(asyncio, "create_subprocess_shell", denied)
    monkeypatch.setattr(os, "system", denied)
    monkeypatch.setattr(socket, "socket", denied)
    monkeypatch.setattr(socket, "create_connection", denied)


def test_exact_twenty_presets_sources_and_profiles_have_valid_catalog_references(registry):
    assert set(registry.ids()) == APPROVED
    assert len(registry.ids()) == 20
    listed = registry.listing()
    assert listed["total"] == 20 and listed["execution_authorized"] is False
    assert {item["id"] for item in listed["presets"]} == APPROVED
    catalog = Catalog()
    assert len(catalog.entries) == 35
    for identifier in registry.ids():
        entry = registry.detail(identifier)
        assert entry["id"] == identifier and entry["execution_authorized"] is False
        assert entry["sources"] and entry["verified_at"] and entry["setup"]
        assert catalog.detail(identifier)
        assert entry["transport"] in {"stdio", "http"}
        if entry["transport"] == "stdio":
            assert entry["command"] and isinstance(entry["args"], list)
            assert not any("@latest" in argument for argument in entry["args"])
            assert "url" not in entry
        else:
            assert entry["url"].startswith(("https://", "http://127.0.0.1"))
            assert "command" not in entry
    for profile in INTEGRATION_PROFILES:
        assert set(registry.select(profiles=[profile])) <= APPROVED
    assert registry.select(profiles=["software-development"]) == ["context7", "github", "serena"]
    assert "semgrep-mcp" not in json.dumps(registry.detail("semgrep").get("args", []))
    assert "mcp" in registry.detail("semgrep")["args"]
    assert not Manifest().servers


def test_selection_is_explicit_deduplicated_and_keeps_explicit_browser_choices(registry):
    with pytest.raises(CoreError, match="INTEGRATION_SELECTION"):
        registry.select()
    assert registry.select(["github", "github"], profiles=["software-development"]) == [
        "context7",
        "github",
        "serena",
    ]
    assert registry.select(["playwright", "chrome-devtools"]) == ["chrome-devtools", "playwright"]
    assert set(registry.select(all_presets=True)) == APPROVED
    with pytest.raises(CoreError, match="INTEGRATION_UNKNOWN"):
        registry.select(["not-a-preset"])
    with pytest.raises(CoreError, match="INTEGRATION_UNKNOWN"):
        registry.select(["not-a-preset"], all_presets=True)
    with pytest.raises(CoreError, match="INTEGRATION_UNKNOWN"):
        registry.select(profiles=["software-engineering"])
    # Returning details must not hand out mutable registry configuration.
    details = registry.detail("github")
    details["setup"].append("mutated caller copy")
    assert "mutated caller copy" not in registry.detail("github")["setup"]


@pytest.mark.parametrize("client", ["codex", "claude", "cordis"])
def test_exports_and_local_doctor_never_run_connect_or_expand_secrets(
    tmp_path,
    registry,
    monkeypatch,
    no_execution_or_network,
    client,
):
    from cordis.capabilities import presets

    for identifier in registry.ids():
        details = registry.detail(identifier)
        for name in details.get("env_vars", []) + details.get("required_env", []):
            monkeypatch.setenv(name, CANARY)
        if details.get("bearer_env"):
            monkeypatch.setenv(details["bearer_env"], CANARY)
    monkeypatch.setattr(presets.shutil, "which", lambda name: "/controlled/bin/" + name)
    before = list(tmp_path.iterdir())
    output = registry.export(client, registry.ids(), project_dir=tmp_path)
    diagnosis = registry.doctor(registry.ids(), project_dir=tmp_path)
    combined = json.dumps(
        [registry.listing(), output, diagnosis] + [registry.detail(name) for name in registry.ids()]
    )
    assert CANARY not in combined
    assert diagnosis["live_verified"] is False
    assert all(item["live_verified"] is False for item in diagnosis["presets"])
    assert output["execution_authorized"] is False
    assert list(tmp_path.iterdir()) == before


def test_codex_toml_roundtrip_keeps_args_paths_names_and_explicit_disabled_state(
    tmp_path,
    registry,
    monkeypatch,
):
    project = tmp_path / 'project "quoted" café'
    project.mkdir()
    monkeypatch.setenv("GITHUB_PERSONAL_ACCESS_TOKEN", CANARY)
    rendered = registry.export("codex", ["arxiv", "lean", "github"], project_dir=project)
    servers = tomllib.loads(rendered["content"])["mcp_servers"]
    assert set(servers) == {"arxiv", "lean", "github"}
    assert all(server["enabled"] is False for server in servers.values())
    assert all(server["default_tools_approval_mode"] == "prompt" for server in servers.values())
    assert servers["github"]["bearer_token_env_var"] == "GITHUB_PERSONAL_ACCESS_TOKEN"
    assert CANARY not in rendered["content"]
    assert any(str(project) in argument for argument in servers["arxiv"]["args"])
    assert "{project_dir}" not in rendered["content"]
    assert "${" not in rendered["content"]
    active = registry.export("codex", ["github"], activate=True)
    assert tomllib.loads(active["content"])["mcp_servers"]["github"]["enabled"] is True
    assert active["execution_authorized"] is False


def test_claude_code_json_keeps_environment_references_and_load_activation(registry, tmp_path):
    exported = registry.export("claude", ["github", "jupyter", "lean"], project_dir=tmp_path)
    servers = exported["configuration"]["mcpServers"]
    assert exported["activation"] == "on-client-load"
    assert servers["github"]["type"] == "http"
    assert servers["github"]["headers"]["Authorization"] == (
        "Bearer ${GITHUB_PERSONAL_ACCESS_TOKEN}"
    )
    assert servers["jupyter"]["type"] == "stdio"
    assert "${JUPYTER_TOKEN" in json.dumps(servers["jupyter"])
    assert all("enabled" not in server for server in servers.values())
    assert "{project_dir}" not in json.dumps(servers)


def test_cordis_manifest_omits_stdio_and_oauth_and_never_grants_or_activates(
    tmp_path,
    registry,
):
    exported = registry.export("cordis", ["drawio", "github", "arxiv", "sentry"])
    unsupported = {item["id"] for item in exported["unsupported"]}
    assert unsupported == {"arxiv", "sentry"}
    assert all(item["reason"] for item in exported["unsupported"])
    config = exported["configuration"]
    assert set(config["servers"]) == {"drawio", "github"}
    assert config["servers"]["github"]["bearer_env"] == "GITHUB_PERSONAL_ACCESS_TOKEN"
    path = tmp_path / "manifest.json"
    path.write_bytes(canonical_json(config))
    manifest = Manifest([path])
    for name, server in manifest.servers.items():
        assert server["enabled"] is False
        assert server["allow_tools"] == server["read_only_tools"] == []
        with pytest.raises(CoreError, match="MCP_DISABLED"):
            manifest.authorize(name, "any.tool", approve_destructive=True)
    with pytest.raises(CoreError, match="INTEGRATION_CLIENT"):
        registry.export("cordis", ["drawio"], activate=True)
    with pytest.raises(CoreError, match="INTEGRATION_CLIENT"):
        registry.export("claude", ["drawio"], activate=True)


def test_doctor_distinguishes_missing_prerequisites_from_live_health(registry, monkeypatch):
    from cordis.capabilities import presets

    monkeypatch.setattr(presets.shutil, "which", lambda name: None)
    for identifier in registry.ids():
        for name in registry.detail(identifier).get("required_env", []):
            monkeypatch.delenv(name, raising=False)
    report = registry.doctor(registry.ids())
    assert report["live_verified"] is False
    rows = {item["id"]: item for item in report["presets"]}
    assert rows["arxiv"]["missing_executables"]
    assert rows["arxiv"]["project_required"] is True
    assert rows["arxiv"]["project_available"] is False
    assert rows["arxiv"]["configuration_ready"] is False
    assert rows["github"]["missing_env"] == ["GITHUB_PERSONAL_ACCESS_TOKEN"]
    assert rows["github"]["configuration_ready"] is False
    assert rows["sentry"]["client_login_unchecked"] is True
    assert rows["sentry"]["configuration_ready"] is False
    assert all(item["live_verified"] is False for item in rows.values())


@pytest.mark.parametrize("client", ["codex", "claude"])
def test_project_required_export_rejects_missing_invalid_and_interpolated_paths(
    registry,
    tmp_path,
    client,
):
    with pytest.raises(CoreError, match="INTEGRATION_PROJECT"):
        registry.export(client, ["arxiv"])
    with pytest.raises(CoreError, match="INTEGRATION_PROJECT"):
        registry.export(client, ["lean"], project_dir=tmp_path / "absent")
    interpolation = tmp_path / "${UNTRUSTED_TOKEN}"
    interpolation.mkdir()
    with pytest.raises(CoreError, match="INTEGRATION_PROJECT"):
        registry.export(client, ["serena"], project_dir=interpolation)
    not_directory = tmp_path / "file"
    not_directory.write_text("not a project")
    with pytest.raises(CoreError, match="INTEGRATION_PROJECT"):
        registry.doctor(["arxiv"], project_dir=not_directory)
    with pytest.raises(CoreError, match="INTEGRATION_CLIENT"):
        registry.export("unsupported-client", ["github"])


@pytest.mark.parametrize(
    "change",
    [
        {"url": "https://user:secret@example.com/mcp"},
        {"url": "http://example.com/mcp"},
        {"url": "https://example.com/mcp?api_key=secret"},
        {"bearer_env": "literal-token-secret"},
        {"required_env": ["NOT_FORWARDED"]},
        {"token": "literal-token-secret"},
    ],
)
def test_bundled_recipe_validation_refuses_unsafe_urls_auth_and_unforwarded_names(
    tmp_path,
    monkeypatch,
    change,
):
    from cordis.capabilities import presets

    document = read_json(presets.data_path("integrations.json"))
    document["presets"]["github"].update(change)
    path = tmp_path / "bad-integrations.json"
    path.write_bytes(canonical_json(document))
    monkeypatch.setattr(presets, "data_path", lambda name: path)
    with pytest.raises(CoreError):
        presets.IntegrationPresets()


def test_cli_outputs_real_configs_and_diagnostics_without_execution(
    tmp_path,
    capsys,
    no_execution_or_network,
):
    assert main(["integrations", "list"]) == 0
    assert json.loads(capsys.readouterr().out)["total"] == 20
    assert main(["integrations", "show", "semantic-scholar"]) == 0
    assert json.loads(capsys.readouterr().out)["id"] == "semantic-scholar"
    assert main(["integrations", "doctor", "github"]) == 0
    assert json.loads(capsys.readouterr().out)["live_verified"] is False
    assert main(["integrations", "export", "codex", "github"]) == 0
    exported = json.loads(capsys.readouterr().out)
    assert tomllib.loads(exported["content"])["mcp_servers"]["github"]["enabled"] is False
    assert main(["integrations", "export", "cordis", "drawio"]) == 0
    assert "drawio" in json.loads(capsys.readouterr().out)["configuration"]["servers"]
    assert main(["integrations", "doctor"]) == 2
    assert json.loads(capsys.readouterr().err)["error"]["code"] == "INTEGRATION_SELECTION"


def test_new_presets_do_not_broaden_managed_provider_mcp_commands(tmp_path, registry):
    from cordis.providers.base import AgentExecution
    from cordis.providers.claude import ClaudeProvider
    from cordis.providers.codex import CodexProvider

    config = tmp_path / ".codex/config.toml"
    config.parent.mkdir()
    config.write_text(registry.export("codex", ["github"], activate=True)["content"])
    codex = CodexProvider().command(AgentExecution("inspect", tmp_path))
    assert "--ignore-user-config" in codex
    assert "mcp_servers.github.enabled=false" in codex
    claude = ClaudeProvider().command(AgentExecution("inspect", tmp_path))
    assert "--strict-mcp-config" in claude
    assert claude[claude.index("--mcp-config") + 1] == '{"mcpServers":{}}'
    assert claude[claude.index("--tools") + 1] == "Read,Grep,Glob"
    assert len(Contracts().check_all()) == 15
