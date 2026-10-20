"""Canonical contracts, strict serialization and local reference boundaries."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from cordis.core import contracts
from cordis.core.contracts import Contracts, canonical_json, read_json
from cordis.core.errors import CoreError


def task() -> dict[str, object]:
    return {
        "schema_version": "0.1",
        "id": "T001",
        "goal": "Produce an inspectable artifact",
        "owner_role": "worker",
        "dependencies": [],
        "inputs": [],
        "write_scope": ["artifacts/**"],
        "allowed_tools": ["filesystem"],
        "constraints": [],
        "acceptance_criteria": ["Artifact exists"],
        "risk": "low",
        "outputs": ["artifact"],
    }


def plan() -> dict[str, object]:
    return {
        "schema_version": "0.1",
        "run_id": "sample-run",
        "goal": "Produce evidence",
        "risk": "low",
        "tasks": [task()],
        "required_gates": [],
    }


@pytest.fixture
def validator() -> Contracts:
    return Contracts()


def test_all_canonical_schemas_are_loaded(validator: Contracts) -> None:
    assert validator.check_all() == [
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
    ]


def test_valid_plan_resolves_canonical_task_reference(validator: Contracts) -> None:
    validator.validate("task", task())
    validator.validate("plan", plan())


@pytest.mark.parametrize("name", contracts.CONTRACT_NAMES)
def test_each_contract_rejects_missing_required_properties(validator: Contracts, name: str) -> None:
    with pytest.raises(CoreError, match="SCHEMA_INVALID"):
        validator.validate(name, {})


def test_nested_plan_error_has_json_pointer(validator: Contracts) -> None:
    invalid_task = task() | {"id": "not-a-task-id"}
    with pytest.raises(CoreError, match="/tasks/0/id"):
        validator.validate("plan", plan() | {"tasks": [invalid_task]})


@pytest.mark.parametrize(
    "change",
    [
        {"schema_version": "9.0"},
        {"unexpected": "field"},
        {"risk": "unlimited"},
        {"acceptance_criteria": []},
    ],
)
def test_task_schema_rules_are_used(validator: Contracts, change: dict[str, object]) -> None:
    with pytest.raises(CoreError, match="SCHEMA_INVALID"):
        validator.validate("task", task() | change)


def test_reports_use_their_existing_schemas(validator: Contracts) -> None:
    validator.validate(
        "agent-result",
        {
            "schema_version": "0.1",
            "run_id": "sample-run",
            "task_id": "T001",
            "agent_role": "worker",
            "status": "success",
            "summary": "Artifact produced",
            "evidence": ["evidence/result.txt"],
            "artifacts": ["artifacts/result.json"],
            "assumptions": [],
            "unresolved": [],
            "recommended_next_action": "Validate the artifact",
        },
    )
    validator.validate(
        "validation-report",
        {
            "schema_version": "0.1",
            "run_id": "sample-run",
            "validator_role": "tester",
            "status": "pass",
            "checks": ["artifact exists"],
            "findings": [],
            "evidence": ["evidence/test.txt"],
            "blocking_issues": [],
        },
    )
    validator.validate(
        "audit-report",
        {
            "schema_version": "0.1",
            "run_id": "sample-run",
            "stage": "final",
            "disposition": "approve",
            "findings": [],
            "evidence_reviewed": ["evidence/test.txt"],
            "blocking_issues": [],
        },
    )


def test_unknown_contract_is_explicit(validator: Contracts) -> None:
    with pytest.raises(CoreError, match="CONTRACT_UNKNOWN"):
        validator.validate("not-a-contract", {})


def copy_contracts(tmp_path: Path) -> Path:
    return Path(shutil.copytree(Contracts().directory, tmp_path / "contracts"))


def test_remote_ref_fails_closed(tmp_path: Path) -> None:
    directory = copy_contracts(tmp_path)
    path = directory / "plan.schema.json"
    schema = json.loads(path.read_text())
    schema["properties"]["tasks"]["items"]["$ref"] = "https://example.invalid/task.json"
    path.write_text(json.dumps(schema))
    with pytest.raises(CoreError, match="SCHEMA_REFERENCE_ERROR"):
        Contracts(directory).validate("plan", plan())


def test_schema_metaschema_is_checked(tmp_path: Path) -> None:
    directory = copy_contracts(tmp_path)
    path = directory / "task.schema.json"
    schema = json.loads(path.read_text())
    schema["type"] = "not-a-json-schema-type"
    path.write_text(json.dumps(schema))
    with pytest.raises(CoreError, match="SCHEMA_INVALID"):
        Contracts(directory)


def test_format_checker_is_enabled(tmp_path: Path) -> None:
    directory = copy_contracts(tmp_path)
    path = directory / "plan.schema.json"
    schema = json.loads(path.read_text())
    schema["properties"]["run_id"]["format"] = "uuid"
    path.write_text(json.dumps(schema))
    with pytest.raises(CoreError, match="/run_id"):
        Contracts(directory).validate("plan", plan())


def test_json_pointer_escapes_property_names(tmp_path: Path) -> None:
    directory = copy_contracts(tmp_path)
    path = directory / "task.schema.json"
    schema = json.loads(path.read_text())
    schema["properties"]["metadata"]["properties"] = {"a/b~c": {"type": "integer"}}
    path.write_text(json.dumps(schema))
    with pytest.raises(CoreError, match="/metadata/a~1b~0c"):
        Contracts(directory).validate("task", task() | {"metadata": {"a/b~c": "wrong"}})


@pytest.mark.parametrize(
    "content", [b'{"x":1,"x":2}', b"NaN", b"Infinity", b"1e9999", b"{", b"\xff"]
)
def test_strict_json_rejects_ambiguous_or_invalid_input(tmp_path: Path, content: bytes) -> None:
    path = tmp_path / "input.json"
    path.write_bytes(content)
    with pytest.raises(CoreError, match="INVALID_JSON"):
        read_json(path)


def test_json_read_is_bounded(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "input.json"
    path.write_bytes(b'"123456789"')
    monkeypatch.setattr(contracts, "MAX_JSON_BYTES", 8)
    with pytest.raises(CoreError, match="JSON_TOO_LARGE"):
        read_json(path)


def test_missing_json_file_is_explicit(tmp_path: Path) -> None:
    with pytest.raises(CoreError, match="READ_FAILED"):
        read_json(tmp_path / "missing.json")


def test_canonical_json_round_trip_and_order(tmp_path: Path) -> None:
    first = {"z": "ciência", "a": {"y": 2, "x": [None, True, 1.5]}}
    second = {"a": {"x": [None, True, 1.5], "y": 2}, "z": "ciência"}
    assert canonical_json(first) == canonical_json(second)
    assert canonical_json(first).endswith(b"\n")
    path = tmp_path / "input.json"
    path.write_bytes(canonical_json(first))
    assert read_json(path) == first


@pytest.mark.parametrize(
    "document", [{1: "not a string key"}, {"bad": float("nan")}, (1, 2), object()]
)
def test_canonical_json_rejects_non_json_values(document: object) -> None:
    with pytest.raises(CoreError, match="INVALID_JSON"):
        canonical_json(document)


def test_cyclic_objects_are_not_serialized() -> None:
    cycle: list[object] = []
    cycle.append(cycle)
    with pytest.raises(CoreError, match="INVALID_JSON"):
        canonical_json(cycle)


def test_contract_validation_rejects_cyclic_metadata(validator: Contracts) -> None:
    cycle: dict[str, object] = {}
    cycle["self"] = cycle
    with pytest.raises(CoreError, match="INVALID_JSON"):
        validator.validate("task", task() | {"metadata": cycle})


def test_shared_containers_remain_valid_json(validator: Contracts) -> None:
    shared = [1, 2, 3]
    metadata = {"a": shared, "b": shared}
    validator.validate("task", task() | {"metadata": metadata})
    assert canonical_json(metadata) == b'{"a":[1,2,3],"b":[1,2,3]}\n'
