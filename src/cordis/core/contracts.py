"""Canonical JSON Schema validation with no remote schema retrieval."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import cast

from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import SchemaError
from jsonschema.protocols import Validator
from referencing import Registry, Resource
from referencing.exceptions import Unresolvable
from referencing.jsonschema import Schema

from cordis.core.errors import CoreError

MAX_JSON_BYTES = 16 * 1024 * 1024
type JSONValue = None | bool | int | float | str | list[JSONValue] | dict[str, JSONValue]
CONTRACT_NAMES = (
    "agent-task-spec",
    "agent-proposal",
    "agent-patch",
    "agent-delivery",
    "dashboard-snapshot",
    "capability-manifest",
    "capability-policy",
    "profile-definition",
    "software-spec",
    "experiment-spec",
    "profile-binding",
    "result-package",
    "execution-spec",
    "agent-result",
    "audit-report",
    "plan",
    "run-state",
    "task",
    "validation-report",
)


def _object_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise CoreError("INVALID_JSON", f"Duplicate JSON property: {key!r}")
        result[key] = value
    return result


def _reject_constant(value: str) -> object:
    raise CoreError("INVALID_JSON", f"Non-finite JSON number: {value}")


def read_json(path: Path) -> object:
    """Read a bounded JSON document, rejecting ambiguous/non-standard inputs."""
    try:
        if not path.is_file():
            raise CoreError("READ_FAILED", f"Expected a regular JSON file: {path}")
        with path.open("rb") as source:
            content = source.read(MAX_JSON_BYTES + 1)
    except OSError as error:
        raise CoreError("READ_FAILED", f"Cannot read {path}: {error.strerror}") from error
    if len(content) > MAX_JSON_BYTES:
        raise CoreError("JSON_TOO_LARGE", f"{path} exceeds {MAX_JSON_BYTES} bytes")
    try:
        document = cast(
            object,
            json.loads(
                content,
                object_pairs_hook=_object_pairs,
                parse_constant=_reject_constant,
            ),
        )
        _check_json_values(document)
        return document
    except (ValueError, UnicodeError, RecursionError) as error:
        raise CoreError("INVALID_JSON", f"Cannot decode {path}: {error}") from error


def _check_json_values(value: object) -> None:
    """Avoid json.dumps' implicit coercion of non-JSON keys and containers."""
    pending: list[tuple[object, bool]] = [(value, False)]
    active: set[int] = set()
    checked: set[int] = set()
    while pending:
        item, leaving = pending.pop()
        if leaving:
            active.remove(id(item))
            checked.add(id(item))
            continue
        if item is None or isinstance(item, (str, bool, int)):
            continue
        if isinstance(item, float):
            if not math.isfinite(item):
                raise CoreError("INVALID_JSON", "JSON numbers must be finite")
        elif isinstance(item, (dict, list)):
            if id(item) in active:
                raise CoreError("INVALID_JSON", "Cyclic JSON container")
            if id(item) in checked:
                continue
            active.add(id(item))
            pending.append((item, True))
            if isinstance(item, dict):
                if any(not isinstance(key, str) for key in item):
                    raise CoreError("INVALID_JSON", "JSON object keys must be strings")
                pending.extend((child, False) for child in item.values())
            else:
                pending.extend((child, False) for child in item)
        else:
            raise CoreError("INVALID_JSON", f"Not a JSON value: {type(item).__name__}")


def canonical_json(obj: object) -> bytes:
    """Stable UTF-8 encoding for persisted documents and integrity digests."""
    _check_json_values(obj)
    try:
        return (
            json.dumps(
                obj, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
            )
            + "\n"
        ).encode("utf-8")
    except (TypeError, ValueError, UnicodeError, RecursionError) as error:
        raise CoreError("INVALID_JSON", f"Cannot encode JSON: {error}") from error


def _default_directory() -> Path:
    package = Path(__file__).resolve().parents[1]
    bundled = package / "schemas"
    if bundled.is_dir():
        return bundled
    return package.parent.parent / "contracts"


class Contracts:
    """Load canonical contracts once and validate without network I/O."""

    def __init__(self, directory: Path | None = None) -> None:
        self.directory = directory if directory is not None else _default_directory()
        schemas: dict[str, dict[str, object]] = {}
        # Registry's default retrieval function fails closed; no network resolver.
        registry: Registry[Schema] = Registry()
        identifiers: set[str] = set()
        for name in CONTRACT_NAMES:
            document = read_json(self.directory / f"{name}.schema.json")
            if not isinstance(document, dict):
                raise CoreError("SCHEMA_INVALID", f"{name}: contract must be an object")
            schema = cast(dict[str, object], document)
            identifier = schema.get("$id")
            if not isinstance(identifier, str) or not identifier or identifier in identifiers:
                raise CoreError("SCHEMA_INVALID", f"{name}: missing or duplicate schema $id")
            identifiers.add(identifier)
            try:
                Draft202012Validator.check_schema(schema)
                resource: Resource[Schema] = Resource.from_contents(schema)
            except (SchemaError, ValueError) as error:
                raise CoreError("SCHEMA_INVALID", f"Invalid {name} schema: {error}") from error
            registry = registry.with_resource(identifier, resource)
            schemas[name] = schema
        self._validators: dict[str, Validator] = {
            name: Draft202012Validator(schema, registry=registry, format_checker=FormatChecker())
            for name, schema in schemas.items()
        }

    def check_all(self) -> list[str]:
        """Return the names of the canonical schemas checked during construction."""
        return list(CONTRACT_NAMES)

    def validate(self, name: str, document: object) -> None:
        validator = self._validators.get(name)
        if validator is None:
            raise CoreError("CONTRACT_UNKNOWN", f"Unknown contract {name!r}")
        _check_json_values(document)
        failures: list[str] = []
        try:
            for error in validator.iter_errors(cast(JSONValue, document)):
                path = "/" + "/".join(
                    str(part).replace("~", "~0").replace("/", "~1") for part in error.absolute_path
                )
                failures.append(f"{path}: {error.message}")
                if len(failures) == 10:
                    failures.append("Further errors omitted; correct these and validate again")
                    break
        except (Unresolvable, RecursionError) as error:
            raise CoreError("SCHEMA_REFERENCE_ERROR", f"{name}: {error}") from error
        if failures:
            raise CoreError("SCHEMA_INVALID", f"{name}: " + "; ".join(failures))
