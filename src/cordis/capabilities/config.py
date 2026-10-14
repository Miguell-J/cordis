"""Portable, layered manifests: explicit enrollment, env names, no installers."""

from __future__ import annotations

import copy
import os
import re
from pathlib import Path
from typing import cast
from urllib.parse import urlsplit

from cordis.core.contracts import Contracts, read_json
from cordis.core.errors import CoreError


def data_path(name: str) -> Path:
    return Path(__file__).parent / "data" / name


class Manifest:
    def __init__(self, paths: list[Path] | None = None) -> None:
        self.document: dict[str, object] = {
            "version": 1,
            "profiles": {},
            "servers": {},
            "active_profiles": ["minimal"],
        }
        contracts = Contracts()
        for path in paths or []:
            value = read_json(path)
            contracts.validate("capability-manifest", value)
            layer = cast(dict[str, object], value)
            for key in ("profiles", "servers"):
                current = cast(dict[str, object], self.document[key])
                for name, entry in cast(dict[str, object], layer.get(key, {})).items():
                    # Whole server replacement avoids retaining stale grants or credentials.
                    current[name] = copy.deepcopy(entry)
            for key in ("active_profiles", "disabled", "enabled", "preferred_browser"):
                if key in layer:
                    self.document[key] = copy.deepcopy(layer[key])
        self._validate_urls()

    def _validate_urls(self) -> None:
        for server in self.servers.values():
            url = str(server["url"])
            parts = urlsplit(url)
            if parts.username or parts.password or parts.query or parts.fragment:
                raise CoreError("MANIFEST_URL", "Endpoint must not contain credentials or query")
            if not parts.hostname or parts.scheme not in {"https", "http"}:
                raise CoreError("MANIFEST_URL", "Expected an HTTP(S) endpoint")
            if parts.scheme == "http" and parts.hostname not in {"localhost", "127.0.0.1", "::1"}:
                raise CoreError("MANIFEST_URL", "Plain HTTP is allowed only on loopback")

    @property
    def servers(self) -> dict[str, dict[str, object]]:
        return cast(dict[str, dict[str, object]], self.document["servers"])

    def headers(self, server: dict[str, object]) -> dict[str, str]:
        name = server.get("bearer_env")
        if not name:
            return {}
        value = os.environ.get(str(name))
        if not value or re.search(r"[\r\n]", value):
            raise CoreError(
                "MCP_CREDENTIAL", "Required credential environment reference unavailable"
            )
        return {"Authorization": f"Bearer {value}"}

    def enabled_server(self, name: str) -> dict[str, object]:
        server = self.servers.get(name)
        if not server or server.get("enabled") is not True:
            raise CoreError("MCP_DISABLED", "Server has not been explicitly enabled")
        return server

    def authorize(self, name: str, tool: str, *, approve_destructive: bool = False) -> None:
        server = self.enabled_server(name)
        if tool not in cast(list[str], server.get("allow_tools", [])):
            raise CoreError("MCP_DENIED", "Tool is not in the operator allowlist")
        if (
            tool not in cast(list[str], server.get("read_only_tools", []))
            and not approve_destructive
        ):
            raise CoreError("MCP_APPROVAL", "An explicit operator approval is required")

    def diagnostics(self) -> list[dict[str, object]]:
        return [
            {
                "id": name,
                "enabled": server.get("enabled", False),
                "credential_available": not server.get("bearer_env")
                or bool(os.environ.get(str(server["bearer_env"]))),
                "allow_tools": server.get("allow_tools", []),
            }
            for name, server in self.servers.items()
        ]
