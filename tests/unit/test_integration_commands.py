"""Explicit single-service CLI selection and disabled HTTP router exports."""

import builtins
import json

import pytest

from cordis.capabilities.presets import IntegrationPresets
from cordis.cli import main
from cordis.core.errors import CoreError
from tests.unit.test_integration_presets import (
    no_execution_or_network as no_execution_or_network,
)


def test_mcp_one_export_http_defaults_and_precise_blockers(no_execution_or_network):
    registry = IntegrationPresets()
    exported = registry.export("mcp-one", registry.ids())
    assert exported["execution_authorized"] is False
    assert exported["activation"] == "disabled"
    config = exported["configuration"]
    assert set(config) == {"version", "policy", "defaults", "servers"}
    assert config["version"] == 1
    assert config["policy"] == {"allow": [], "deny": ["*"]}
    assert config["defaults"] == {"retry": {"call_attempts": 1, "safe_tools": []}}
    servers = {server["id"]: server for server in config["servers"]}
    assert set(servers) == {"context7", "drawio", "github", "hugging-face", "wolfram"}
    for name, server in servers.items():
        assert server["enabled"] is False
        assert server["namespace"] == name
        assert server["transport"] == {
            "type": "streamable_http",
            "url": registry.detail(name)["url"],
        }
        assert set(server) <= {"id", "namespace", "enabled", "transport", "auth"}
    assert servers["github"]["auth"] == {"bearer_token_env": "GITHUB_PERSONAL_ACCESS_TOKEN"}
    assert "auth" not in servers["drawio"]
    unsupported = {item["id"]: item["reason"] for item in exported["unsupported"]}
    assert set(unsupported) == set(registry.ids()) - set(servers)
    assert "OAuth" in unsupported["sentry"]
    assert "STDIO" in unsupported["arxiv"]


def test_explicit_adapters_cover_all_recipes_without_secret_expansion(
    no_execution_or_network, monkeypatch, capsys
):
    registry = IntegrationPresets()
    monkeypatch.setenv("ADAPTER_TOKEN", "secret-that-must-stay-in-environment")
    arguments = [
        "integrations",
        "export",
        "mcp-one",
        "--all",
        "--adapter-token-env",
        "ADAPTER_TOKEN",
    ]
    for index, name in enumerate(registry.ids()):
        arguments.extend(["--endpoint", f"{name}=http://127.0.0.1:{8790 + index}/mcp"])
    assert main(arguments) == 0
    output = capsys.readouterr().out
    assert "secret-that-must-stay-in-environment" not in output
    exported = json.loads(output)
    assert exported["unsupported"] == []
    assert len(exported["configuration"]["servers"]) == 20
    assert all(
        server["auth"] == {"bearer_token_env": "ADAPTER_TOKEN"} and server["enabled"] is False
        for server in exported["configuration"]["servers"]
    )


@pytest.mark.parametrize(
    "endpoint",
    [
        "arxiv",
        "arxiv=",
        "github=https://example.com/mcp",
        "arxiv=http://example.com/mcp",
        "arxiv=https://user:secret@example.com/mcp",
        "arxiv=https://example.com/mcp?token=secret",
        "arxiv=https://example.com/mcp#secret",
        "arxiv=file:///tmp/mcp",
    ],
)
def test_adapter_export_rejects_unselected_or_unsafe_endpoints(endpoint):
    with pytest.raises(CoreError):
        IntegrationPresets().export("mcp-one", ["arxiv"], endpoints=[endpoint])


def test_adapter_export_rejects_duplicate_or_wrong_client_and_env():
    registry = IntegrationPresets()
    with pytest.raises(CoreError, match="INTEGRATION_ENDPOINT"):
        registry.export("mcp-one", ["arxiv"], endpoints=["arxiv=https://example.com"] * 2)
    for client in ("codex", "claude", "cordis"):
        with pytest.raises(CoreError, match="INTEGRATION_CLIENT"):
            registry.export(client, ["github"], endpoints=["github=https://example.com"])
    with pytest.raises(CoreError, match="INTEGRATION_AUTH"):
        registry.export("mcp-one", ["github"], adapter_token_env="literal-secret")
    with pytest.raises(CoreError, match="INTEGRATION_CLIENT"):
        registry.export("mcp-one", ["github"], activate=True)


@pytest.mark.parametrize(
    "arguments",
    [
        ["serve"],
        ["serve", "arxiv", "--allow-tool", "search_papers"],
        ["serve", "arxiv", "--project-dir", "/tmp"],
        ["serve", "--all", "--project-dir", "/tmp", "--allow-tool", "search_papers"],
    ],
)
def test_serve_requires_one_name_project_and_explicit_tools(arguments, capsys):
    assert main(["integrations", *arguments]) == 2
    assert json.loads(capsys.readouterr().err)["error"]["code"] == "ARGUMENT_INVALID"


def test_serve_missing_optional_mcp_has_clean_error(tmp_path, monkeypatch, capsys):
    original = builtins.__import__

    def unavailable(name, *args, **kwargs):
        if name == "cordis.capabilities.preset_server":
            raise ModuleNotFoundError("mcp")
        return original(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", unavailable)
    assert (
        main(
            [
                "integrations",
                "serve",
                "arxiv",
                "--project-dir",
                str(tmp_path),
                "--allow-tool",
                "search_papers",
            ]
        )
        == 2
    )
    assert json.loads(capsys.readouterr().err)["error"]["code"] == "DEPENDENCY_MISSING"
