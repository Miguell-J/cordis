"""Immutable operator bindings, separate from model-controlled task text."""

from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import cast
from urllib.parse import urlparse

from jsonschema import Draft202012Validator

from ..core.contracts import canonical_json, read_json
from ..core.errors import CoreError


@dataclass(frozen=True)
class Binding:
    tool: str
    human_gate: str | None = None


@dataclass(frozen=True)
class Policy:
    gateway_url: str
    bindings: MappingProxyType[str, Binding]
    token_env: str | None
    call_seconds: float
    session_seconds: float
    digest: str

    @classmethod
    def load(cls, path: Path) -> "Policy":
        return cls.from_document(read_json(path))

    @classmethod
    def from_document(cls, document: object) -> "Policy":
        """Validate immutable inline bindings without a mutable operator file path."""
        import hashlib

        package = Path(__file__).resolve().parents[1]
        schema = package / "schemas/capability-policy.schema.json"
        if not schema.is_file():
            schema = package.parents[1] / "contracts/capability-policy.schema.json"
        definition = cast(dict[str, object], read_json(schema))
        Draft202012Validator.check_schema(definition)
        if not Draft202012Validator(definition).is_valid(document):
            raise CoreError("CAPABILITY_POLICY_INVALID", "Invalid trusted binding document")
        data = cast(dict[str, object], document)
        endpoint = str(data["gateway_url"])
        url = urlparse(endpoint)
        if (
            url.scheme not in {"http", "https"}
            or not url.hostname
            or url.username
            or url.password
            or url.query
            or url.fragment
            or url.path != "/mcp"
            or (url.scheme == "http" and url.hostname not in {"127.0.0.1", "localhost", "::1"})
        ):
            raise CoreError(
                "CAPABILITY_POLICY_INVALID", "Use HTTPS or loopback /mcp without secrets"
            )
        bindings = cast(dict[str, dict[str, str]], data["capabilities"])
        names = [entry["tool"] for entry in bindings.values()]
        if len(names) != len(set(names)):
            raise CoreError("CAPABILITY_POLICY_INVALID", "Duplicate concrete tool binding")
        return cls(
            endpoint,
            MappingProxyType(
                {
                    name: Binding(entry["tool"], entry.get("human_gate"))
                    for name, entry in bindings.items()
                }
            ),
            cast(str | None, data.get("gateway_token_env")),
            float(cast(float, data.get("call_seconds", 30))),
            float(cast(float, data.get("session_seconds", 300))),
            hashlib.sha256(canonical_json(document)).hexdigest(),
        )
