"""Production profiles use real managed Git results and explicit independent checks."""

from __future__ import annotations

import json
import subprocess
import sys
from copy import deepcopy
from pathlib import Path

import pytest

from codex_orchestrator.application import Runtime
from codex_orchestrator.core.contracts import Contracts, canonical_json, read_json
from codex_orchestrator.core.errors import CoreError
from codex_orchestrator.core.execution import CommandSpec, ExecutionSpec
from codex_orchestrator.core.gates import evaluate
from codex_orchestrator.core.packages import (
    PackageMember,
    ResultPackage,
    binding,
    specification_digest,
)
from codex_orchestrator.core.state import Actor, ValidationReport
from codex_orchestrator.execution.integration import integrate
from codex_orchestrator.execution.service import Executor
from codex_orchestrator.profiles.service import ProfileService, prepare
from codex_orchestrator.storage import RunStore
from tests.helpers import INTEGRATOR, ORCHESTRATOR, RunHarness, plan, task

ROOT = Path(__file__).resolve().parents[2]
REVIEWER = Actor(id="fixture-package-reviewer", role="artifact-reviewer")


def managed_package(tmp_path: Path) -> tuple[RunHarness, Executor, ResultPackage]:
    specification = read_json(ROOT / "examples/profiles/software/specification.json")
    selected = task("T001")
    selected["write_scope"] = ["artifact.py"]
    selected["required_validation"] = []
    accepted = prepare(
        Contracts(),
        "software",
        plan(tasks=[selected]),
        specification,
    )
    h = RunHarness(tmp_path / "managed", accepted)
    repository = tmp_path / "repository"
    repository.mkdir()
    (repository / "artifact.py").write_text("value = 0\n")
    (repository / "specification.json").write_bytes(canonical_json(specification))
    (repository / "link.py").symlink_to("artifact.py")
    subprocess.run(["git", "init", "-q", str(repository)], check=True)
    subprocess.run(["git", "-C", str(repository), "add", "."], check=True)
    subprocess.run(
        [
            "git",
            "-C",
            str(repository),
            "-c",
            "user.name=Fixture",
            "-c",
            "user.email=fixture@example.invalid",
            "-c",
            "commit.gpgSign=false",
            "commit",
            "-qm",
            "Profile fixture baseline",
        ],
        check=True,
    )
    executor = Executor(h.runtime)
    executor.configure(h.run_id, repository, ORCHESTRATOR, "Configure trusted fixture repository")
    h.to_execution()
    executor.run(h.run_id, command_spec(42), ORCHESTRATOR, "Produce actual Git artifact")
    h.move("integration")
    integrate(executor, h.run_id, INTEGRATOR, "Merge actual managed output")
    h.move("validation")
    run = h.run
    operation = max(run["execution"]["integrations"].values(), key=lambda item: item["sequence"])
    profile = binding(run["plan"])
    assert profile is not None
    members = []
    for category, origin in profile["definition"]["artifact_categories"].items():
        if origin == "integration":
            path = "specification.json" if category == "specification" else "artifact.py"
            reference = h.runtime.import_evidence(
                h.run_id,
                Path(operation["workspace"]) / path,
                ORCHESTRATOR,
                "Preserve integrated file bytes",
                "artifact",
            )
        else:
            path = f"review/{category}.json"
            reference = h.evidence(json.dumps({"fixture_category": category}))
        stored = h.run["evidence"][reference]
        members.append(
            PackageMember(
                path=path,
                category=category,
                origin=origin,
                reference=reference,
                sha256=stored["sha256"],
                size=stored["size"],
            )
        )
    return (
        h,
        executor,
        ResultPackage(
            schema_version="0.4",
            run_id=h.run_id,
            profile_id="software",
            profile_version="0.4",
            plan_ref=run["plan_ref"],
            plan_revision=run["plan_revision"],
            work_revision=run["work_revision"],
            specification_sha256=specification_digest(profile),
            integration_ref=operation["evidence"],
            integration_commit=operation["commit"],
            artifacts=members,
        ),
    )


def command_spec(value: int) -> ExecutionSpec:
    return ExecutionSpec(
        schema_version="0.3",
        max_workers=1,
        commands={
            "T001": CommandSpec(
                argv=[
                    sys.executable,
                    "-c",
                    "from pathlib import Path; "
                    f"Path('artifact.py').write_text('value = {value}\\n')",
                ],
                timeout_seconds=10,
            )
        },
    )


def package_report(h: RunHarness, package: ResultPackage, reference: str) -> ValidationReport:
    return ValidationReport(
        schema_version="0.1",
        run_id=h.run_id,
        validator_role=REVIEWER["role"],
        status="pass",
        checks=["profile-package"],
        findings=[],
        evidence=[
            h.run["gates"]["integration"]["report"],
            reference,
            *[item["reference"] for item in package["artifacts"]],
        ],
        blocking_issues=[],
        metadata={**h.metadata, "package_ref": reference},
    )


def test_registration_verifies_git_bytes_but_never_approves_package(tmp_path: Path) -> None:
    h, _, package = managed_package(tmp_path)
    service = ProfileService(h.runtime)
    reference = service.package(h.run_id, package, ORCHESTRATOR, "Register actual result package")
    assert service.verify(h.run_id, reference) == package
    assert "profile-package" in evaluate(h.run).missing
    h.runtime.record_report(
        h.run_id,
        "validation",
        package_report(h, package, reference),
        REVIEWER,
        "Review registered package and integrated bytes",
    )
    assert "profile-package" in evaluate(h.run).satisfied
    assert "security" in evaluate(h.run).missing
    with pytest.raises(CoreError, match="GATES_BLOCKED"):
        h.move("global_audit")


@pytest.mark.parametrize("kind", ["absent", "unregistered", "ordinary-evidence"])
def test_package_gate_cannot_use_missing_or_wrong_kind_reference(tmp_path: Path, kind: str) -> None:
    h, _, package = managed_package(tmp_path)
    reference = h.evidence("This is ordinary evidence, not a result package")
    report = package_report(h, package, reference)
    if kind == "absent":
        report["metadata"].pop("package_ref")
    elif kind == "unregistered":
        report["metadata"]["package_ref"] = "artifacts/unregistered.blob"
    before = h.run
    with pytest.raises(CoreError, match="PACKAGE_REQUIRED"):
        h.runtime.record_report(
            h.run_id, "validation", report, REVIEWER, "Attempt invalid package gate"
        )
    assert h.run == before


def test_package_gate_requires_citation_of_package_and_every_member(tmp_path: Path) -> None:
    h, _, package = managed_package(tmp_path)
    reference = ProfileService(h.runtime).package(
        h.run_id, package, ORCHESTRATOR, "Register package"
    )
    for missing in [reference, package["artifacts"][0]["reference"]]:
        report = package_report(h, package, reference)
        report["evidence"].remove(missing)
        with pytest.raises(CoreError, match="EVIDENCE_SCOPE"):
            h.runtime.record_report(
                h.run_id, "validation", report, REVIEWER, "Missing package citation"
            )
    assert "profile-package" in evaluate(h.run).missing


def test_failed_package_review_can_record_the_missing_package_as_a_blocker(tmp_path: Path) -> None:
    h, _, package = managed_package(tmp_path)
    diagnostic = h.evidence("FIXTURE: result package is absent and needs repair")
    report = package_report(h, package, diagnostic)
    report["status"] = "fail"
    report["blocking_issues"] = ["Required result package is absent"]
    report["evidence"] = [diagnostic, h.run["gates"]["integration"]["report"]]
    report["metadata"].pop("package_ref")
    h.runtime.record_report(
        h.run_id, "validation", report, REVIEWER, "Record actual missing-package failure"
    )
    assert h.run["gates"]["profile-package"]["status"] == "fail"
    assert h.run["blocking_reports"]
    assert "profile-package" in evaluate(h.run).missing
    with pytest.raises(CoreError, match="GATES_BLOCKED"):
        h.move("global_audit")


def test_tester_cannot_satisfy_security_review(tmp_path: Path) -> None:
    h, _, _ = managed_package(tmp_path)
    report = h.validation_document()
    report["checks"] = ["security"]
    before = h.run
    with pytest.raises(CoreError, match="PROFILE_ROLE"):
        h.runtime.record_report(
            h.run_id,
            "validation",
            report,
            Actor(id="fixture-independent-tester", role="tester"),
            "Try to substitute test role for security review",
        )
    assert h.run == before


def test_old_registered_bytes_cannot_be_relabelled_as_repaired_integration(tmp_path: Path) -> None:
    h, executor, package = managed_package(tmp_path)
    old = deepcopy(package)
    h.move("failure_triage")
    changed = h.evidence("FIXTURE correction: value must be 43 rather than 42")
    h.runtime.transition(
        h.run_id,
        "execution",
        ORCHESTRATOR,
        "Repair only the affected task",
        [changed],
        repair_tasks=["T001"],
    )
    executor.run(h.run_id, command_spec(43), ORCHESTRATOR, "Execute changed work")
    h.move("integration")
    integrate(executor, h.run_id, INTEGRATOR, "Integrate repaired output")
    h.move("validation")
    service = ProfileService(h.runtime)
    with pytest.raises(CoreError, match="PACKAGE_STALE"):
        service.package(h.run_id, old, ORCHESTRATOR, "Attempt stale package")
    current = h.run
    operation = max(
        current["execution"]["integrations"].values(), key=lambda item: item["sequence"]
    )
    old.update(
        work_revision=current["work_revision"],
        integration_commit=operation["commit"],
        integration_ref=operation["evidence"],
    )
    assert old["integration_commit"] != package["integration_commit"]
    with pytest.raises(CoreError, match="PACKAGE_INTEGRITY.*integrated Git bytes"):
        service.package(h.run_id, old, ORCHESTRATOR, "Relabel old bytes under new integration")


def test_git_symlink_cannot_be_packaged_as_an_ordinary_integrated_file(tmp_path: Path) -> None:
    h, _, package = managed_package(tmp_path)
    item = next(a for a in package["artifacts"] if a["category"] == "code")
    reference = h.evidence("artifact.py", artifact=True)
    stored = h.run["evidence"][reference]
    item.update(
        path="link.py",
        reference=reference,
        sha256=stored["sha256"],
        size=stored["size"],
    )
    with pytest.raises(CoreError, match="PACKAGE_FILE_TYPE"):
        ProfileService(h.runtime).package(
            h.run_id, package, ORCHESTRATOR, "Attempt symlink artifact"
        )


def test_registered_member_bytes_are_rechecked_after_package_registration(tmp_path: Path) -> None:
    h, _, package = managed_package(tmp_path)
    service = ProfileService(h.runtime)
    reference = service.package(h.run_id, package, ORCHESTRATOR, "Register original bytes")
    member = package["artifacts"][0]
    h.store.path(h.run_id, member["reference"]).write_bytes(b"tampered stored bytes")
    with pytest.raises(CoreError, match="EVIDENCE_CORRUPT"):
        service.verify(h.run_id, reference)


def test_nontrivial_software_profile_completes_through_real_cli(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "examples/profiles/run.py"),
            "software",
            "--runs-dir",
            str(runs),
            "--run-id",
            "software-v04-acceptance",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert result.returncode == 0, result.stderr
    output = json.loads(result.stdout)
    assert output["status"] == "completed"
    assert set(output["tasks"].values()) == {"success"}
    assert len(output["tasks"]) >= 4
    assert output["reload_verified"]
    assert output["validator_count"] >= 5
    assert {"security", "quality", "ci", "profile-package"} <= set(output["gates"])
    assert "COMPLETION_BLOCKED" in output["rejected"]
    persisted = json.loads((runs / output["run_id"] / "run.json").read_text())
    assert persisted["state"] == "done"
    package = ProfileService(Runtime(RunStore(runs))).verify(
        output["run_id"], output["package_ref"]
    )
    assert {"code", "specification", "ci", "pr-handoff", "security"} <= {
        member["category"] for member in package["artifacts"]
    }
    workspace = Path(output["integration_workspace"])
    assert (workspace / "csvstats/reading.py").is_file()
    assert (workspace / "tests/test_project.py").is_file()
    report = json.loads((runs / f"{output['run_id']}-report.json").read_text())
    assert all(command["exit_code"] in {0, 2} for command in report["commands"])
