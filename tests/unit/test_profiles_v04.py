"""Pinned profile policies and pure package checks, without fabricated execution claims."""

from __future__ import annotations

import hashlib
from copy import deepcopy
from pathlib import Path
from typing import cast

import pytest

from codex_orchestrator.core.contracts import Contracts, canonical_json, read_json
from codex_orchestrator.core.errors import CoreError
from codex_orchestrator.core.execution import Execution, Integration
from codex_orchestrator.core.gates import required_gates
from codex_orchestrator.core.packages import (
    PackageMember,
    ResultPackage,
    binding,
    member_path,
    specification_digest,
    validate_package,
    validation_roles,
)
from codex_orchestrator.core.state import Actor, Plan, Receipt, RunState, new_run, timestamp
from codex_orchestrator.profiles.service import prepare
from codex_orchestrator.storage import RunStore
from tests.helpers import HUMAN, ORCHESTRATOR, RunHarness, plan

ROOT = Path(__file__).resolve().parents[2]


def prepared(name: str = "software") -> Plan:
    return prepare(
        Contracts(),
        name,
        plan(),
        read_json(ROOT / "examples/profiles" / name / "specification.json"),
    )


def package_context() -> tuple[RunState, ResultPackage]:
    """Pure core fixture: synthetic Git receipt, never used as end-to-end evidence."""
    run = new_run(prepared(), "software", ORCHESTRATOR["id"])
    run["plan_ref"] = "artifacts/fixture-plan.blob"
    profile = binding(run["plan"])
    assert profile is not None
    integration_ref = "artifacts/fixture-integration.blob"
    commit = "a" * 40
    run["gates"]["integration"] = Receipt(
        gate="integration",
        status="pass",
        actor=Actor(id="fixture-integrator", role="integrator"),
        timestamp=timestamp(),
        plan_revision=run["plan_revision"],
        work_revision=run["work_revision"],
        evidence=[integration_ref],
        report="artifacts/fixture-report.blob",
    )
    operation = Integration(
        sequence=1,
        id="fixture-operation",
        base="b" * 40,
        commits=[commit],
        workspace="/unused/unit-fixture",
        branch="unused-unit-fixture",
        phase="success",
        commit=commit,
        evidence=integration_ref,
        failure=None,
        plan_revision=run["plan_revision"],
        work_revision=run["work_revision"],
    )
    run["execution"] = Execution(
        repository="/unused/unit-fixture",
        base="b" * 40,
        attempts={},
        latest={},
        failures={},
        integrations={operation["id"]: operation},
    )
    members = []
    for category, origin in profile["definition"]["artifact_categories"].items():
        data = (
            canonical_json(profile["specification"])
            if category == "specification"
            else category.encode()
        )
        digest = hashlib.sha256(data).hexdigest()
        reference = f"evidence/{digest}.blob"
        run["evidence"][reference] = {
            "path": reference,
            "sha256": digest,
            "size": len(data),
            "kind": "artifact" if origin == "integration" else "evidence",
        }
        members.append(
            PackageMember(
                path=f"outputs/{category}.json",
                category=category,
                origin=origin,
                reference=reference,
                sha256=digest,
                size=len(data),
            )
        )
    return run, ResultPackage(
        schema_version="0.4",
        run_id=run["run_id"],
        profile_id="software",
        profile_version="0.4",
        plan_ref=run["plan_ref"],
        plan_revision=run["plan_revision"],
        work_revision=run["work_revision"],
        specification_sha256=specification_digest(profile),
        integration_ref=integration_ref,
        integration_commit=commit,
        artifacts=members,
    )


@pytest.mark.parametrize("name", ["software", "science"])
def test_profiles_pin_valid_specifications_and_all_required_checks(name: str) -> None:
    accepted = prepared(name)
    profile = binding(accepted)
    assert profile is not None
    assert profile["definition"]["id"] == name
    accepted["required_gates"] = []
    for selected in accepted["tasks"]:
        selected["required_validation"] = []
    effective = required_gates(accepted, name)
    assert set(profile["definition"]["checks"]) <= set(effective)
    assert set(profile["definition"]["human_gates"]) <= set(effective)
    if name == "science":
        assert "human:specification" in effective


@pytest.mark.parametrize("name", ["software", "science"])
def test_missing_specification_fields_fail_explicitly(name: str) -> None:
    specification = cast(dict, read_json(ROOT / "examples/profiles" / name / "specification.json"))
    del specification["objective" if name == "software" else "human_specification"]
    with pytest.raises(CoreError, match="SCHEMA_INVALID"):
        prepare(Contracts(), name, plan(), specification)


@pytest.mark.parametrize("field", ["checks", "artifact_categories", "human_gates"])
def test_canonical_science_definition_cannot_be_weakened(field: str) -> None:
    accepted = prepared("science")
    definition = binding(accepted)["definition"]
    definition[field] = {} if field != "human_gates" else []
    with pytest.raises(CoreError, match="SCHEMA_INVALID"):
        Contracts().validate("plan", accepted)


def test_bound_profile_must_match_run_profile(tmp_path: Path) -> None:
    store = RunStore(tmp_path / "runs")
    accepted = prepared("science")
    with pytest.raises(CoreError, match="PROFILE_MISMATCH"):
        store.create(accepted, "software", "coordinator")
    assert not store.root.exists()
    run = store.create(accepted, "science", "coordinator")
    assert run["profile"] == "science"
    assert store.load(run["run_id"])["plan"] == accepted


def test_preparation_does_not_mutate_input_or_silently_replace_binding() -> None:
    source = plan()
    before = deepcopy(source)
    accepted = prepare(
        Contracts(),
        "software",
        source,
        read_json(ROOT / "examples/profiles/software/specification.json"),
    )
    assert source == before
    with pytest.raises(CoreError, match="PROFILE_ALREADY_BOUND"):
        prepare(Contracts(), "software", accepted, binding(accepted)["specification"])


def test_replan_cannot_remove_a_previously_bound_profile(tmp_path: Path) -> None:
    h = RunHarness(tmp_path, prepared())
    h.to_plan_audit()
    h.move("plan")
    replacement = deepcopy(h.run["plan"])
    del replacement["metadata"]["domain_profile"]
    before = h.run
    with pytest.raises(CoreError, match="PROFILE_DOWNGRADE"):
        h.runtime.install_plan(
            h.run_id,
            replacement,
            ORCHESTRATOR,
            "Try to bypass profile checks",
            [before["plan_ref"]],
        )
    assert h.run == before


def test_fixture_science_consent_must_cite_pinned_plan_and_expires_after_replan(
    tmp_path: Path,
) -> None:
    """Only a policy fixture; this does not authorize or execute a scientific experiment."""
    h = RunHarness(tmp_path, prepared("science"), profile="science")
    h.to_plan_audit()
    h.approve_plan()
    with pytest.raises(CoreError, match="GATES_BLOCKED.*human:specification"):
        h.move("execution")
    decision = h.evidence(
        "FIXTURE ONLY: test human approves the pinned computational specification"
    )
    old_plan_ref = h.run["plan_ref"]
    with pytest.raises(CoreError, match="EVIDENCE_SCOPE"):
        h.runtime.human_decision(
            h.run_id, "human:specification", HUMAN, "Fixture omits exact plan", [decision]
        )
    h.runtime.human_decision(
        h.run_id,
        "human:specification",
        HUMAN,
        "Record fixture consent, not actual experiment authorization",
        [decision, old_plan_ref],
    )
    h.move("plan")
    replacement = deepcopy(h.run["plan"])
    binding(replacement)["specification"]["experiment_id"] = "changed-fixture-experiment"
    h.runtime.install_plan(
        h.run_id, replacement, ORCHESTRATOR, "Change fixture specification", [decision]
    )
    assert "human:specification" not in h.run["completed_gates"]
    with pytest.raises(CoreError, match="EVIDENCE_SCOPE"):
        h.runtime.human_decision(
            h.run_id,
            "human:specification",
            HUMAN,
            "Try stale plan consent",
            [decision, old_plan_ref],
        )


def test_security_check_requires_security_reviewer() -> None:
    run, _ = package_context()
    report = {"checks": ["security"]}
    with pytest.raises(CoreError, match="PROFILE_ROLE"):
        validation_roles(run, report, Actor(id="fixture-tester", role="tester"))
    validation_roles(run, report, Actor(id="fixture-security", role="security-reviewer"))


def test_complete_core_package_is_accepted() -> None:
    run, package = package_context()
    assert validate_package(Contracts(), run, package) == package


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("run_id", "another-run"),
        ("profile_id", "science"),
        ("profile_version", "future"),
        ("plan_ref", "artifacts/old-plan.blob"),
        ("plan_revision", 2),
        ("work_revision", 1),
        ("specification_sha256", "f" * 64),
    ],
)
def test_package_rejects_stale_identity_and_specification(field: str, value: object) -> None:
    run, package = package_context()
    package[field] = value
    with pytest.raises(CoreError, match="PACKAGE_STALE"):
        validate_package(Contracts(), run, package)


@pytest.mark.parametrize("field", ["integration_ref", "integration_commit"])
def test_package_rejects_wrong_integration(field: str) -> None:
    run, package = package_context()
    package[field] = "f" * 40 if field == "integration_commit" else "artifacts/old-operation.blob"
    with pytest.raises(CoreError, match="PACKAGE_INTEGRATION"):
        validate_package(Contracts(), run, package)


def test_package_requires_successful_integration() -> None:
    run, package = package_context()
    run["gates"]["integration"]["status"] = "fail"
    with pytest.raises(CoreError, match="PACKAGE_INTEGRATION"):
        validate_package(Contracts(), run, package)


def test_package_missing_category_blocks_completion_evidence() -> None:
    run, package = package_context()
    package["artifacts"] = [a for a in package["artifacts"] if a["category"] != "security"]
    with pytest.raises(CoreError, match="PACKAGE_INCOMPLETE.*security"):
        validate_package(Contracts(), run, package)


@pytest.mark.parametrize("field", ["path", "reference"])
def test_package_rejects_duplicate_paths_or_references(field: str) -> None:
    run, package = package_context()
    package["artifacts"][1][field] = package["artifacts"][0][field]
    with pytest.raises(CoreError, match="PACKAGE_DUPLICATE"):
        validate_package(Contracts(), run, package)


@pytest.mark.parametrize("field", ["sha256", "size"])
def test_package_rejects_tampered_member_digest_or_size(field: str) -> None:
    run, package = package_context()
    package["artifacts"][0][field] = "0" * 64 if field == "sha256" else 999
    with pytest.raises(CoreError, match="PACKAGE_INTEGRITY"):
        validate_package(Contracts(), run, package)


def test_package_rejects_unregistered_member_and_wrong_origin() -> None:
    run, package = package_context()
    original = package["artifacts"][0]["reference"]
    package["artifacts"][0]["reference"] = "evidence/missing.blob"
    with pytest.raises(CoreError, match="EVIDENCE_MISSING"):
        validate_package(Contracts(), run, package)
    package["artifacts"][0]["reference"] = original
    package["artifacts"][0]["origin"] = "evidence"
    with pytest.raises(CoreError, match="PACKAGE_ORIGIN"):
        validate_package(Contracts(), run, package)


def test_registered_specification_cannot_differ_from_pinned_input() -> None:
    run, package = package_context()
    item = next(a for a in package["artifacts"] if a["category"] == "specification")
    digest = hashlib.sha256(b"A different specification").hexdigest()
    reference = f"evidence/{digest}.blob"
    run["evidence"][reference] = {
        "path": reference,
        "sha256": digest,
        "size": 25,
        "kind": "artifact",
    }
    item.update(reference=reference, sha256=digest, size=25)
    with pytest.raises(CoreError, match="PACKAGE_SPECIFICATION"):
        validate_package(Contracts(), run, package)


@pytest.mark.parametrize(
    "path",
    [
        "../result",
        "/result",
        "a/../b",
        "a//b",
        "a/./b",
        ".git/config",
        "a\\b",
        "a:b",
        "a\nfile",
        "bad\ud800file",
    ],
)
def test_package_member_paths_reject_traversal_and_ambiguous_names(path: str) -> None:
    with pytest.raises(CoreError, match="PACKAGE_PATH_INVALID"):
        member_path(path)
