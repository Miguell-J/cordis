"""Versioned profile preparation and immutable result packaging, without approval."""

from __future__ import annotations

import os
import subprocess
from copy import deepcopy
from typing import TYPE_CHECKING, cast

from ..core.contracts import Contracts, canonical_json, read_json
from ..core.errors import CoreError
from ..core.execution import require_settled
from ..core.packages import (
    ProfileDefinition,
    ResultPackage,
    binding,
    validate_package,
)
from ..core.state import Actor, Json, Plan, RunState, record_event
from ..storage import MAX_ARTIFACT_BYTES, RunStore, checked_plan

if TYPE_CHECKING:
    from ..application import Runtime


def definition(contracts: Contracts, name: str) -> ProfileDefinition:
    document = cast(
        dict[str, object], read_json(contracts.directory / "profile-definition.schema.json")
    )
    for value in cast(list[ProfileDefinition], document["enum"]):
        if value["id"] == name:
            return deepcopy(value)
    raise CoreError("PROFILE_UNKNOWN", f"Unknown production profile: {name!r}")


def prepare(contracts: Contracts, name: str, document: object, specification: object) -> Plan:
    plan = checked_plan(contracts, document)
    bound = {
        "schema_version": "0.4",
        "definition": definition(contracts, name),
        "specification": specification,
    }
    contracts.validate("profile-binding", bound)
    metadata = plan.setdefault("metadata", {})
    if "domain_profile" in metadata:
        raise CoreError("PROFILE_ALREADY_BOUND", "Reprepare from an unbound plan explicitly")
    metadata["domain_profile"] = cast(dict[str, Json], deepcopy(bound))
    return checked_plan(contracts, plan)


def _git_blob(repository: str, commit: str, path: str) -> bytes:
    """Read immutable Git blobs, bounding output before retrieval; never follow symlinks."""
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(GIT_TERMINAL_PROMPT="0", GIT_NO_REPLACE_OBJECTS="1")
    base = [
        "git",
        "--no-pager",
        "--literal-pathspecs",
        "-c",
        "core.hooksPath=/dev/null",
        "-C",
        repository,
    ]

    def git(*args: str) -> bytes:
        try:
            result = subprocess.run(
                [*base, *args],
                env=env,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=30,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise CoreError("PACKAGE_GIT", "Cannot inspect integrated Git objects") from error
        if result.returncode:
            raise CoreError("PACKAGE_GIT", f"Missing integrated artifact: {path!r}")
        return result.stdout

    tree = git("ls-tree", "-z", commit, "--", path)
    expected_suffix = b"\t" + path.encode("utf-8") + b"\x00"
    if not tree.endswith(expected_suffix) or tree.split(b" ", 1)[0] not in {b"100644", b"100755"}:
        raise CoreError(
            "PACKAGE_FILE_TYPE", f"Integrated member must be an ordinary file: {path!r}"
        )
    identity = f"{commit}:{path}"
    size = int(git("cat-file", "-s", identity))
    if not 0 < size <= MAX_ARTIFACT_BYTES:
        raise CoreError("PACKAGE_SIZE", "Integrated member must be nonempty and at most 16 MiB")
    data = git("cat-file", "blob", identity)
    if len(data) != size:
        raise CoreError("PACKAGE_INTEGRITY", "Integrated blob size changed unexpectedly")
    return data


def verify_files(store: RunStore, run: RunState, package: ResultPackage) -> None:
    managed = run.get("execution")
    if managed is None:
        raise CoreError("PACKAGE_INTEGRATION", "Managed Git integration is required")
    for item in package["artifacts"]:
        if item["origin"] == "integration":
            integrated = _git_blob(
                managed["repository"], package["integration_commit"], item["path"]
            )
            preserved = store._read_bytes(store.path(run["run_id"], item["reference"]))
            if integrated != preserved:
                raise CoreError(
                    "PACKAGE_INTEGRITY",
                    f"Member differs from integrated Git bytes: {item['path']!r}",
                )


def report_package(store: RunStore, run: RunState, document: object) -> None:
    """Validate a cited package before the report can satisfy its completeness gate."""
    if binding(run["plan"]) is None or not isinstance(document, dict):
        return
    if "profile-package" not in document.get("checks", []):
        return
    if document.get("status") != "pass":
        return
    metadata = document.get("metadata", {})
    reference = metadata.get("package_ref") if isinstance(metadata, dict) else None
    if (
        not isinstance(reference, str)
        or reference not in run["evidence"]
        or run["evidence"][reference]["kind"] != "result-package"
    ):
        raise CoreError("PACKAGE_REQUIRED", "profile-package requires a registered result package")
    package = validate_package(
        store.contracts, run, read_json(store.path(run["run_id"], reference))
    )
    expected = {reference, *[item["reference"] for item in package["artifacts"]]}
    if not expected.issubset(set(document.get("evidence", []))):
        raise CoreError(
            "EVIDENCE_SCOPE", "Package validation must cite package and all its members"
        )
    verify_files(store, run, package)


class ProfileService:
    def __init__(self, runtime: Runtime) -> None:
        self.runtime = runtime
        self.store = runtime.store

    def package(self, run_id: str, document: object, actor: Actor, reason: str) -> str:
        from ..application import command

        with self.store.edit(run_id) as run:
            command(run, actor, reason)
            require_settled(run)
            if run["state"] != "validation":
                raise CoreError(
                    "REPORT_STAGE", "Register packages in the post-integration validation stage"
                )
            package = validate_package(self.store.contracts, run, document)
            verify_files(self.store, run, package)
            reference = self.store.put(
                run, canonical_json(package), kind="result-package", folder="artifacts"
            )
            record_event(
                run,
                "package_registered",
                actor,
                reason,
                [reference, *[item["reference"] for item in package["artifacts"]]],
            )
        return reference

    def verify(self, run_id: str, reference: str) -> ResultPackage:
        run = self.store.load(run_id)
        if (
            reference not in run["evidence"]
            or run["evidence"][reference]["kind"] != "result-package"
        ):
            raise CoreError("PACKAGE_REQUIRED", "Reference must name a registered package")
        package = validate_package(
            self.store.contracts, run, read_json(self.store.path(run_id, reference))
        )
        verify_files(self.store, run, package)
        return package
