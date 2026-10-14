"""Generic pinned evidence policies; domain names and semantics live in contract data."""

from __future__ import annotations

import hashlib
from typing import TypedDict, cast

from .contracts import Contracts, canonical_json
from .errors import CoreError
from .evidence import require_evidence
from .state import Actor, Json, Plan, RunState, ValidationReport


class ProfileDefinition(TypedDict):
    id: str
    version: str
    checks: dict[str, str]
    artifact_categories: dict[str, str]
    human_gates: list[str]


class ProfileBinding(TypedDict):
    schema_version: str
    definition: ProfileDefinition
    specification: dict[str, Json]


class PackageMember(TypedDict):
    path: str
    category: str
    origin: str
    reference: str
    sha256: str
    size: int


class ResultPackage(TypedDict):
    schema_version: str
    run_id: str
    profile_id: str
    profile_version: str
    plan_ref: str
    plan_revision: int
    work_revision: int
    specification_sha256: str
    integration_ref: str
    integration_commit: str
    artifacts: list[PackageMember]


def binding(plan: Plan) -> ProfileBinding | None:
    value = plan.get("metadata", {}).get("domain_profile")
    return cast(ProfileBinding, value) if value is not None else None


def specification_digest(profile: ProfileBinding) -> str:
    return hashlib.sha256(canonical_json(profile["specification"])).hexdigest()


def member_path(path: str) -> None:
    try:
        path.encode("utf-8")
    except UnicodeError as error:
        raise CoreError("PACKAGE_PATH_INVALID", "Package paths must be valid UTF-8") from error
    parts = path.split("/")
    if (
        len(path) > 1024
        or any(p in {"", ".", "..", ".git"} for p in parts)
        or any(c in path for c in ("\\", ":", "\x00", "\n", "\r"))
    ):
        raise CoreError("PACKAGE_PATH_INVALID", f"Unsafe package path: {path!r}")


def validate_package(contracts: Contracts, run: RunState, document: object) -> ResultPackage:
    contracts.validate("result-package", document)
    package = cast(ResultPackage, document)
    profile = binding(run["plan"])
    if profile is None:
        raise CoreError("PROFILE_REQUIRED", "Adopt an explicit versioned profile first")
    expected = {
        "run_id": run["run_id"],
        "profile_id": profile["definition"]["id"],
        "profile_version": profile["definition"]["version"],
        "plan_ref": run["plan_ref"],
        "plan_revision": run["plan_revision"],
        "work_revision": run["work_revision"],
        "specification_sha256": specification_digest(profile),
    }
    if any(cast(dict[str, object], package)[key] != value for key, value in expected.items()):
        raise CoreError("PACKAGE_STALE", "Package identity/specification/revision differs from run")
    integration = run["gates"].get("integration")
    if not integration or integration["status"] != "pass":
        raise CoreError("PACKAGE_INTEGRATION", "Package requires current successful integration")
    managed = run.get("execution")
    if not managed or not any(
        op["phase"] == "success"
        and op["commit"] == package["integration_commit"]
        and op["evidence"] == package["integration_ref"]
        and op["evidence"] in integration["evidence"]
        and op["plan_revision"] == run["plan_revision"]
        and op["work_revision"] == run["work_revision"]
        for op in managed["integrations"].values()
    ):
        raise CoreError("PACKAGE_INTEGRATION", "Package must identify the current Git integration")
    paths: set[str] = set()
    references: set[str] = set()
    categories: set[str] = set()
    for item in package["artifacts"]:
        member_path(item["path"])
        if item["path"] in paths or item["reference"] in references:
            raise CoreError(
                "PACKAGE_DUPLICATE", "Package paths and member references must be unique"
            )
        paths.add(item["path"])
        references.add(item["reference"])
        require_evidence(run, [item["reference"]])
        stored = run["evidence"][item["reference"]]
        if (
            stored["kind"] not in {"evidence", "artifact"}
            or stored["sha256"] != item["sha256"]
            or stored["size"] != item["size"]
        ):
            raise CoreError("PACKAGE_INTEGRITY", "Package member differs from registered bytes")
        categories.add(item["category"])
        required_origin = profile["definition"]["artifact_categories"].get(item["category"])
        if required_origin and item["origin"] != required_origin:
            raise CoreError("PACKAGE_ORIGIN", "Artifact category has the wrong provenance kind")
        if item["category"] == "specification" and item["sha256"] != specification_digest(profile):
            raise CoreError(
                "PACKAGE_SPECIFICATION", "Packaged specification differs from pinned input"
            )
    missing = sorted(set(profile["definition"]["artifact_categories"]) - categories)
    if missing:
        raise CoreError("PACKAGE_INCOMPLETE", f"Missing artifact categories: {', '.join(missing)}")
    if not any(item["origin"] == "integration" for item in package["artifacts"]):
        raise CoreError("PACKAGE_INTEGRATION", "Package must include actual integrated artifacts")
    return package


def validation_roles(run: RunState, report: ValidationReport, actor: Actor) -> None:
    profile = binding(run["plan"])
    if profile is None:
        return
    for check in report["checks"]:
        expected = profile["definition"]["checks"].get(check)
        if expected and actor["role"] != expected:
            raise CoreError("PROFILE_ROLE", f"Check {check!r} requires role {expected!r}")
