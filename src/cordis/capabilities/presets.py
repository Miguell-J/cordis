"""Reviewed native client recipes. Export and local diagnosis never start servers."""

from __future__ import annotations

import copy
import json
import os
import re
import shutil
from pathlib import Path
from typing import cast

from jsonschema import Draft202012Validator, FormatChecker

from cordis.capabilities.catalog import Catalog
from cordis.capabilities.config import Manifest, data_path
from cordis.core.contracts import Contracts, read_json
from cordis.core.errors import CoreError


class IntegrationPresets:
    """Configuration recipes are not capability grants or live health evidence."""

    def __init__(self) -> None:
        contracts = Contracts()
        schema = cast(
            dict[str, object],
            read_json(contracts.directory / "integration-presets.schema.json"),
        )
        Draft202012Validator.check_schema(schema)
        document = read_json(data_path("integrations.json"))
        validator = Draft202012Validator(schema, format_checker=FormatChecker())
        if not validator.is_valid(document):
            raise CoreError("INTEGRATION_INVALID", "Invalid bundled integration recipes")
        self.presets = cast(
            dict[str, dict[str, object]], cast(dict[str, object], document)["presets"]
        )
        self.catalog = Catalog()
        for name, preset in self.presets.items():
            self.catalog.detail(name)
            if preset["transport"] == "http":
                # Reuse the enrollment URL rules without enrolling anything.
                check = Manifest()
                check.document["servers"] = {name: {"url": preset["url"], "enabled": False}}
                check._validate_urls()
            forwarded = set(cast(list[str], preset.get("env_vars", [])))
            if preset.get("bearer_env"):
                forwarded.add(str(preset["bearer_env"]))
            if not set(cast(list[str], preset.get("required_env", []))) <= forwarded:
                raise CoreError("INTEGRATION_INVALID", "Required environment is not forwarded")
            constants = cast(dict[str, str], preset.get("env", {}))
            if set(constants) & forwarded:
                raise CoreError("INTEGRATION_INVALID", "Conflicting environment recipe")

    def ids(self) -> list[str]:
        return sorted(self.presets)

    def detail(self, name: str) -> dict[str, object]:
        preset = self.presets.get(name)
        if preset is None:
            raise CoreError("INTEGRATION_UNKNOWN", f"Unknown integration preset: {name}")
        return {"id": name, **copy.deepcopy(preset), "execution_authorized": False}

    def listing(self) -> dict[str, object]:
        return {
            "presets": [
                {
                    "id": name,
                    "name": self.catalog.detail(name)["name"],
                    "transport": self.presets[name]["transport"],
                    "version": self.presets[name]["version"],
                    "project_required": self.presets[name].get("project_required", False),
                    "required_env": self.presets[name].get("required_env", []),
                    "setup": self.presets[name]["setup"],
                }
                for name in self.ids()
            ],
            "total": len(self.presets),
            "execution_authorized": False,
        }

    def select(
        self,
        names: list[str] | None = None,
        profiles: list[str] | None = None,
        all_presets: bool = False,
    ) -> list[str]:
        selected = set(names or [])
        if all_presets:
            selected.update(self.ids())
        if profiles:
            selected.update(cast(list[str], self.catalog.resolve(profiles)["selected"]))
        if not selected:
            raise CoreError(
                "INTEGRATION_SELECTION", "Select integration IDs, --profile NAME, or --all"
            )
        for name in sorted(selected):
            self.detail(name)
        return sorted(selected)

    @staticmethod
    def _project(project_dir: Path | None) -> Path | None:
        if project_dir is None:
            return None
        try:
            path = project_dir.resolve(strict=True)
            if not path.is_dir() or "${" in str(path):
                raise ValueError("Expected a directory without client interpolation syntax")
        except (OSError, ValueError, RuntimeError) as error:
            raise CoreError(
                "INTEGRATION_PROJECT", "Use an existing explicit project directory"
            ) from error
        return path

    @staticmethod
    def _render(value: str, project: Path | None) -> str:
        if "{project_dir}" in value:
            if project is None:
                raise CoreError("INTEGRATION_PROJECT", "This preset requires --project-dir PATH")
            return value.replace("{project_dir}", str(project))
        return value

    def doctor(self, names: list[str], project_dir: Path | None = None) -> dict[str, object]:
        project = self._project(project_dir)
        results: list[dict[str, object]] = []
        for name in self.select(names):
            preset = self.presets[name]
            executables = set(cast(list[str], preset.get("executables", [])))
            if preset.get("command"):
                executables.add(str(preset["command"]))
            missing_executables = sorted(item for item in executables if not shutil.which(item))
            missing_env = sorted(
                item
                for item in cast(list[str], preset.get("required_env", []))
                if not os.environ.get(item)
            )
            project_required = bool(preset.get("project_required", False))
            requires_client_login = preset.get("auth") == "oauth"
            results.append(
                {
                    "id": name,
                    "transport": preset["transport"],
                    "missing_executables": missing_executables,
                    "missing_env": missing_env,
                    "project_required": project_required,
                    "project_available": project is not None,
                    "configuration_ready": not missing_executables
                    and not missing_env
                    and (not project_required or project is not None)
                    and not requires_client_login,
                    "client_login_unchecked": requires_client_login,
                    "external_setup": preset["setup"],
                    "live_verified": False,
                }
            )
        return {"presets": results, "live_verified": False}

    def export(
        self,
        client: str,
        names: list[str],
        project_dir: Path | None = None,
        activate: bool = False,
        endpoints: list[str] | None = None,
        adapter_token_env: str = "CORDIS_INTEGRATION_TOKEN",
    ) -> dict[str, object]:
        if client not in {"codex", "claude", "cordis", "mcp-one"} or (
            activate and client != "codex"
        ):
            raise CoreError("INTEGRATION_CLIENT", "--activate is supported only for Codex exports")
        project = self._project(project_dir)
        selected = self.select(names)
        if client == "mcp-one":
            return self._mcp_one(selected, endpoints or [], adapter_token_env)
        if endpoints or adapter_token_env != "CORDIS_INTEGRATION_TOKEN":
            raise CoreError("INTEGRATION_CLIENT", "Adapter endpoints require an mcp-one export")
        native: dict[str, dict[str, object]] = {}
        unsupported: list[dict[str, str]] = []
        setup: dict[str, object] = {}
        for name in selected:
            preset = self.presets[name]
            setup[name] = preset["setup"]
            if client == "cordis":
                if preset["transport"] != "http" or preset.get("auth") == "oauth":
                    unsupported.append(
                        {
                            "id": name,
                            "reason": "Cordis enrollment requires HTTP with no auth or bearer env",
                        }
                    )
                    continue
                server: dict[str, object] = {
                    "url": preset["url"],
                    "enabled": False,
                    "allow_tools": [],
                    "read_only_tools": [],
                }
                if preset.get("bearer_env"):
                    server["bearer_env"] = preset["bearer_env"]
                native[name] = server
                continue
            if preset.get("project_required") and project is None:
                raise CoreError("INTEGRATION_PROJECT", f"{name} requires --project-dir PATH")
            native[name] = self._native(client, preset, project)

        result: dict[str, object] = {
            "client": client,
            "format": "toml" if client == "codex" else "json",
            "external_setup": setup,
            "unsupported": unsupported,
            "execution_authorized": False,
        }
        if client == "codex":
            result["content"] = self._toml(native, activate)
            result["activation"] = "on-client-load" if activate else "disabled"
        elif client == "claude":
            result["configuration"] = {"mcpServers": native}
            result["activation"] = "on-client-load"
        else:
            result["configuration"] = {"version": 1, "servers": native}
            result["activation"] = "disabled"
        return result

    def _mcp_one(
        self, selected: list[str], endpoints: list[str], adapter_token_env: str
    ) -> dict[str, object]:
        if not re.fullmatch(r"[A-Z][A-Z0-9_]*", adapter_token_env):
            raise CoreError("INTEGRATION_AUTH", "Use an uppercase adapter token environment name")
        overrides: dict[str, str] = {}
        for assignment in endpoints:
            name, separator, url = assignment.partition("=")
            if not separator or name not in selected or name in overrides or not url:
                raise CoreError(
                    "INTEGRATION_ENDPOINT", "Use one --endpoint SELECTED_ID=URL per adapter"
                )
            check = Manifest()
            check.document["servers"] = {name: {"url": url, "enabled": False}}
            check._validate_urls()
            overrides[name] = url
        servers: list[dict[str, object]] = []
        unsupported: list[dict[str, str]] = []
        for name in selected:
            preset = self.presets[name]
            bearer: str | None
            if name in overrides:
                url = overrides[name]
                bearer = adapter_token_env
            elif preset["transport"] == "stdio":
                unsupported.append(
                    {
                        "id": name,
                        "reason": "MCP One supports Streamable HTTP only; start the selected "
                        "STDIO adapter explicitly and supply --endpoint ID=URL",
                    }
                )
                continue
            elif preset.get("auth") == "oauth":
                unsupported.append(
                    {
                        "id": name,
                        "reason": "MCP One has no OAuth flow; configure an authenticated "
                        "HTTP adapter separately and supply --endpoint ID=URL",
                    }
                )
                continue
            else:
                url = str(preset["url"])
                bearer = str(preset["bearer_env"]) if preset.get("bearer_env") else None
            server: dict[str, object] = {
                "id": name,
                "namespace": name,
                "enabled": False,
                "transport": {"type": "streamable_http", "url": url},
            }
            if bearer:
                server["auth"] = {"bearer_token_env": bearer}
            servers.append(server)
        return {
            "client": "mcp-one",
            "format": "json",
            "configuration": {
                "version": 1,
                "policy": {"allow": [], "deny": ["*"]},
                "defaults": {"retry": {"call_attempts": 1, "safe_tools": []}},
                "servers": servers,
            },
            "activation": "disabled",
            "external_setup": {name: self.presets[name]["setup"] for name in selected},
            "unsupported": unsupported,
            "execution_authorized": False,
        }

    def _native(
        self, client: str, preset: dict[str, object], project: Path | None
    ) -> dict[str, object]:
        server: dict[str, object] = {}
        if preset["transport"] == "http":
            server["url"] = preset["url"]
            bearer = preset.get("bearer_env")
            if client == "claude":
                server["type"] = "http"
                if bearer:
                    server["headers"] = {"Authorization": "Bearer ${" + str(bearer) + "}"}
            elif bearer:
                server["bearer_token_env_var"] = bearer
            return server
        server["command"] = preset["command"]
        server["args"] = [self._render(value, project) for value in cast(list[str], preset["args"])]
        environment = {
            key: self._render(value, project)
            for key, value in cast(dict[str, str], preset.get("env", {})).items()
        }
        forwarded = cast(list[str], preset.get("env_vars", []))
        if client == "claude":
            server["type"] = "stdio"
            required = cast(list[str], preset.get("required_env", []))
            environment.update(
                {key: "${" + key + ("}" if key in required else ":-}") for key in forwarded}
            )
        else:
            if forwarded:
                server["env_vars"] = forwarded
        if environment:
            server["env"] = environment
        return server

    @staticmethod
    def _toml(servers: dict[str, dict[str, object]], activate: bool) -> str:
        lines: list[str] = []
        for name, server in servers.items():
            lines.extend(
                [
                    f"[mcp_servers.{name}]",
                    f"enabled = {'true' if activate else 'false'}",
                    'default_tools_approval_mode = "prompt"',
                    "startup_timeout_sec = 120",
                ]
            )
            for key, value in server.items():
                if key != "env":
                    lines.append(f"{key} = {json.dumps(value, ensure_ascii=False)}")
            if server.get("env"):
                lines.append(f"[mcp_servers.{name}.env]")
                for key, value in cast(dict[str, str], server["env"]).items():
                    lines.append(f"{key} = {json.dumps(value, ensure_ascii=False)}")
            lines.append("")
        return "\n".join(lines)
