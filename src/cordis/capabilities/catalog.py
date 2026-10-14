"""Search bounded metadata first. Discovery never enables or authorizes execution."""

from __future__ import annotations

import re
from typing import cast

from cordis.capabilities.config import Manifest, data_path
from cordis.core.contracts import read_json
from cordis.core.errors import CoreError


class Catalog:
    def __init__(self, manifest: Manifest | None = None) -> None:
        self.manifest = manifest or Manifest()
        document = cast(dict[str, object], read_json(data_path("catalog.json")))
        self.entries = cast(list[dict[str, object]], document["entries"])
        self.profiles = cast(dict[str, dict[str, object]], read_json(data_path("profiles.json")))
        self.profiles.update(cast(dict[str, dict[str, object]], self.manifest.document["profiles"]))
        self._ids = {str(entry["id"]) for entry in self.entries}
        if len(self._ids) != len(self.entries):
            raise CoreError("CATALOG_INVALID", "Duplicate catalog entry")

    def resolve(self, names: list[str] | None = None) -> dict[str, object]:
        names = (
            names
            if names is not None
            else cast(list[str], self.manifest.document["active_profiles"])
        )
        selected: set[str] = set()
        visited: set[str] = set()

        def visit(name: str, active: set[str]) -> None:
            if name in active:
                raise CoreError("PROFILE_CYCLE", "Capability profiles contain a cycle")
            if name in visited:
                return
            profile = self.profiles.get(name)
            if not profile:
                raise CoreError("PROFILE_UNKNOWN", f"Unknown capability profile: {name}")
            for parent in cast(list[str], profile.get("extends", [])):
                visit(parent, active | {name})
            selected.update(cast(list[str], profile.get("include", [])))
            selected.difference_update(cast(list[str], profile.get("exclude", [])))
            visited.add(name)

        for name in names:
            visit(name, set())
        selected.update(cast(list[str], self.manifest.document.get("enabled", [])))
        selected.difference_update(cast(list[str], self.manifest.document.get("disabled", [])))
        unknown = selected - self._ids
        if unknown:
            raise CoreError("PROFILE_DEPENDENCY", f"Unknown catalog IDs: {sorted(unknown)}")
        browser = self.manifest.document.get("preferred_browser", "playwright")
        if {"playwright", "chrome-devtools"} <= selected:
            selected.remove("chrome-devtools" if browser == "playwright" else "playwright")
        return {
            "profiles": names,
            "selected": sorted(selected),
            "execution_authorized": False,
            "unconfigured": sorted(selected - set(self.manifest.servers)),
        }

    def search(
        self,
        query: str = "",
        *,
        category: str | None = None,
        capability: str | None = None,
        profiles: list[str] | None = None,
        offset: int = 0,
        limit: int = 10,
    ) -> dict[str, object]:
        if len(query) > 512 or offset < 0 or not 1 <= limit <= 50:
            raise CoreError("CATALOG_QUERY", "Query/page exceeds catalog bounds")
        selected = set(cast(list[str], self.resolve(profiles)["selected"])) if profiles else None
        tokens = re.findall(r"[\w.-]+", query.casefold())
        ranked: list[tuple[int, str, dict[str, object]]] = []
        for entry in self.entries:
            identifier = str(entry["id"])
            if selected is not None and identifier not in selected:
                continue
            if category and category not in cast(list[str], entry["categories"]):
                continue
            if capability and capability not in cast(list[str], entry["capabilities"]):
                continue
            haystack = " ".join(
                str(entry[key]) for key in ("id", "name", "summary", "categories", "capabilities")
            ).casefold()
            if tokens and not all(token in haystack for token in tokens):
                continue
            score = sum(3 if token in identifier else 1 for token in tokens)
            ranked.append(
                (
                    -score,
                    identifier,
                    {
                        "id": identifier,
                        "name": entry["name"],
                        "summary": entry["summary"],
                        "support": entry["support"],
                        "capabilities": entry["capabilities"],
                        "configured": identifier in self.manifest.servers,
                        "enabled": self.manifest.servers.get(identifier, {}).get("enabled", False),
                    },
                )
            )
        ranked.sort(key=lambda item: (item[0], item[1]))
        page = [item[2] for item in ranked[offset : offset + limit]]
        return {
            "entries": page,
            "total": len(ranked),
            "next_offset": offset + limit if offset + limit < len(ranked) else None,
            "execution_authorized": False,
        }

    def detail(self, name: str) -> dict[str, object]:
        for entry in self.entries:
            if entry["id"] == name:
                return {**entry, "execution_authorized": False}
        raise CoreError("CATALOG_UNKNOWN", "Unknown catalog ID")
