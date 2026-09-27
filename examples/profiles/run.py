"""Two domain fixtures through one real CLI; reviewer IDs are illustrative declarations."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from uuid import uuid4

from codex_orchestrator.core.contracts import canonical_json


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", choices=("software", "science"))
    parser.add_argument("--runs-dir", type=Path, default=Path(".runs"))
    parser.add_argument("--run-id")
    parser.add_argument(
        "--approval", type=Path, help="Actual human authorization bound to spec digest"
    )
    parser.add_argument(
        "--plan-review", type=Path, help="External approval bound to plan/spec digests"
    )
    parser.add_argument(
        "--await-independent-review",
        action="store_true",
        help="Stop in validation before package/final approval; requires --plan-review",
    )
    options = parser.parse_args()
    fixture = Path(__file__).parent / options.profile
    scenario = json.loads((fixture / "scenario.json").read_text())
    specification = json.loads((fixture / scenario["specification"]).read_text())
    spec_digest = hashlib.sha256(canonical_json(specification)).hexdigest()
    plan = json.loads((fixture / scenario["plan"]).read_text())
    plan_digest = hashlib.sha256(canonical_json(plan)).hexdigest()
    if options.await_independent_review and options.plan_review is None:
        parser.error("Independent-review mode requires --plan-review")
    plan_review = None
    if options.plan_review is not None:
        plan_review = json.loads(options.plan_review.read_text())
        if (
            not isinstance(plan_review, dict)
            or plan_review.get("decision") != "approved"
            or plan_review.get("specification_sha256") != spec_digest
            or plan_review.get("plan_sha256") != plan_digest
            or not isinstance(plan_review.get("actor_id"), str)
            or not plan_review["actor_id"].strip()
            or not isinstance(plan_review.get("source"), str)
            or not plan_review["source"].strip()
        ):
            parser.error(
                "Plan review must approve the exact plan/specification and name its source/reviewer"
            )
    if options.profile == "science":
        if options.approval is None:
            parser.error("Science execution requires --approval; see science/README.md")
        authorization = json.loads(options.approval.read_text())
        if (
            authorization.get("decision") != "approved"
            or authorization.get("specification_sha256") != spec_digest
            or not authorization.get("actor_id")
            or not authorization.get("source")
        ):
            parser.error(
                "Approval must name the human, source, decision and exact specification hash"
            )
    else:
        authorization = None
    root = options.runs_dir.absolute()
    root.mkdir(parents=True, exist_ok=True)
    run_id = options.run_id or f"{options.profile}-v04-{uuid4().hex}"
    repository = Path(tempfile.mkdtemp(prefix=f"{options.profile}-v04-project-"))
    project_source = fixture / scenario.get("repository", "initial")
    shutil.copytree(project_source, repository, dirs_exist_ok=True)
    (repository / "specification.json").write_bytes(canonical_json(specification))
    base = [sys.executable, "-m", "codex_orchestrator", "--runs-dir", str(root)]
    commands = []
    actor = ["--actor-id", "fixture-coordinator", "--reason", "Bounded domain profile acceptance"]

    def execute(argv: list[str], cwd: Path | None = None, timeout: int = 120) -> dict:
        result = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=timeout)
        return {
            "argv": argv,
            "cwd": str(cwd) if cwd else None,
            "exit_code": result.returncode,
            "stdout": result.stdout,
            "stderr": result.stderr,
        }

    def git(*args: str) -> None:
        result = execute(["git", "-c", "core.hooksPath=/dev/null", "-C", str(repository), *args])
        if result["exit_code"]:
            raise RuntimeError(result)

    git("init", "-q")
    git("config", "user.name", "Profile fixture")
    git("config", "user.email", "fixture@example.invalid")
    git("add", ".")
    git("commit", "-qm", "Disposable profile fixture baseline")
    with tempfile.TemporaryDirectory(prefix="profile-inputs-") as temporary:
        inputs = Path(temporary)

        def document(name: str, value: object) -> str:
            path = inputs / name
            path.write_bytes(canonical_json(value))
            return str(path)

        def cli(*args: str, expected: int = 0) -> dict:
            result = execute([*base, *args])
            commands.append(result)
            if result["exit_code"] != expected:
                raise RuntimeError(result)
            return json.loads(result["stderr"] if expected == 2 else result["stdout"])

        def status() -> dict:
            return cli("status", run_id)

        def move(stage: str, expected: int = 0) -> dict:
            return cli("transition", run_id, stage, *actor, expected=expected)

        def evidence(name: str, value: object, role: str = "recorder") -> str:
            return cli(
                "evidence",
                run_id,
                document(name, value),
                "--actor-id",
                "fixture-" + role,
                "--actor-role",
                role,
                "--reason",
                "Register actual profile evidence",
            )["reference"]

        def report(kind: str, payload: dict, identity: str, role: str) -> None:
            current = status()
            metadata = payload.setdefault("metadata", {})
            metadata.update({key: current[key] for key in ("plan_revision", "work_revision")})
            payload.update(schema_version="0.1", run_id=run_id)
            cli(
                "gate",
                "report",
                run_id,
                kind,
                document(kind + identity + ".json", payload),
                "--actor-id",
                identity,
                "--actor-role",
                role,
                "--reason",
                "Fixture declaration with actual registered outputs",
            )

        plan["run_id"] = run_id
        prepared = cli(
            "profiles",
            "prepare",
            options.profile,
            document("plan.json", plan),
            document("specification.json", specification),
        )
        cli(
            "init",
            document("prepared.json", prepared),
            "--profile",
            options.profile,
            "--orchestrator",
            "fixture-coordinator",
        )
        rejected = [move("done", expected=2)["error"]["code"]]
        for stage in ("intake", "discovery", "requirements", "options", "plan", "plan_audit"):
            move(stage)
        plan_refs = [status()["plan_ref"]]
        if plan_review is not None:
            plan_refs.append(evidence("actual-plan-review.json", plan_review, "auditor"))
        report(
            "plan_audit",
            {
                "stage": "plan",
                "disposition": "approve",
                "findings": [],
                "blocking_issues": [],
                "evidence_reviewed": plan_refs,
            },
            plan_review["actor_id"] if plan_review else "fixture-plan-auditor",
            "auditor",
        )
        if authorization is not None:
            rejected.append(move("execution", expected=2)["error"]["code"])
            approval_ref = evidence("human-authorization.json", authorization)
            cli(
                "gate",
                "human",
                run_id,
                "human:specification",
                "--actor-id",
                authorization["actor_id"],
                "--reason",
                "Record externally obtained approval of this exact specification",
                "--evidence",
                approval_ref,
                "--evidence",
                status()["plan_ref"],
            )
        cli("execution", "configure", run_id, "--repository", str(repository), *actor)
        move("execution")
        spec = {"schema_version": "0.3", "max_workers": scenario["max_workers"], "commands": {}}
        for task_id, command in scenario["tasks"].items():
            spec["commands"][task_id] = {
                **command,
                "argv": [
                    argument.replace("{python}", sys.executable) for argument in command["argv"]
                ],
            }
        cli("execution", "run", run_id, document("execution.json", spec), *actor)
        if any(value != "success" for value in status()["task_status"].values()):
            raise RuntimeError(status())
        move("integration")
        cli(
            "execution",
            "integrate",
            run_id,
            "--actor-id",
            "fixture-integrator",
            "--reason",
            "Integrate domain outputs",
        )
        current = status()
        operations = current["execution"]["integrations"].values()
        operation = max(operations, key=lambda value: value["sequence"])
        workspace = Path(operation["workspace"])
        move("validation")
        validator_refs = []
        members = []

        def member(path: str, category: str, origin: str, reference: str) -> None:
            run = json.loads((root / run_id / "run.json").read_text())
            stored = run["evidence"][reference]
            members.append(
                {
                    "path": path,
                    "category": category,
                    "origin": origin,
                    "reference": reference,
                    "sha256": stored["sha256"],
                    "size": stored["size"],
                }
            )

        for number, validator in enumerate(scenario["validators"]):
            argv = [part.replace("{python}", sys.executable) for part in validator["argv"]]
            checked = execute(argv, workspace)
            if checked["exit_code"]:
                raise RuntimeError(checked)
            ref = evidence(f"validator-{number}.json", checked, validator["role"])
            validator_refs.append(ref)
            category = "reproduction" if "reproducibility" in validator["checks"] else "validation"
            member(f"review/validator-{number}.json", category, "evidence", ref)
            report(
                "validation",
                {
                    "validator_role": validator["role"],
                    "status": "pass",
                    "checks": validator["checks"],
                    "findings": [],
                    "blocking_issues": [],
                    "evidence": [ref, status()["gate_receipts"]["integration"]["report"]],
                },
                "fixture-" + validator["role"],
                validator["role"],
            )
        bound = prepared["metadata"]["domain_profile"]
        categories = bound["definition"]["artifact_categories"]
        artifacts = [
            *scenario["artifacts"],
            {"path": "specification.json", "category": "specification"},
        ]
        for artifact in artifacts:
            ref = cli(
                "evidence",
                run_id,
                str(workspace / artifact["path"]),
                "--kind",
                "artifact",
                "--actor-id",
                "fixture-recorder",
                "--actor-role",
                "recorder",
                "--reason",
                "Preserve integrated domain output bytes",
            )["reference"]
            member(
                artifact["path"],
                artifact["category"],
                categories.get(artifact["category"], artifact.get("origin", "integration")),
                ref,
            )
        environment = {
            "python": sys.version,
            "platform": platform.platform(),
            "machine": platform.machine(),
            "processor": platform.processor(),
            "dependencies": "Python standard library only",
            "source_commit": operation["commit"],
        }
        env_ref = evidence("environment.json", environment)
        member("review/environment.json", "environment", "evidence", env_ref)
        package = {
            "schema_version": "0.4",
            "run_id": run_id,
            "profile_id": options.profile,
            "profile_version": "0.4",
            "plan_ref": status()["plan_ref"],
            "plan_revision": current["plan_revision"],
            "work_revision": current["work_revision"],
            "specification_sha256": spec_digest,
            "integration_ref": operation["evidence"],
            "integration_commit": operation["commit"],
            "artifacts": members,
        }
        package_ref = cli(
            "profiles",
            "package",
            run_id,
            document("package.json", package),
            "--actor-id",
            "fixture-recorder",
            "--actor-role",
            "recorder",
            "--reason",
            "Register complete bytes without approving results",
        )["reference"]
        cli("profiles", "verify", run_id, package_ref)
        if options.await_independent_review:
            final = cli("check", run_id, expected=1)
        else:
            report(
                "validation",
                {
                    "validator_role": "artifact-reviewer",
                    "status": "pass",
                    "checks": ["profile-package"],
                    "findings": [],
                    "blocking_issues": [],
                    "metadata": {"package_ref": package_ref},
                    "evidence": [
                        package_ref,
                        *[item["reference"] for item in members],
                        status()["gate_receipts"]["integration"]["report"],
                    ],
                },
                "fixture-package-reviewer",
                "artifact-reviewer",
            )
            move("global_audit")
            rejected.append(move("done", expected=2)["error"]["code"])
            report(
                "global_audit",
                {
                    "stage": "final",
                    "disposition": "approve",
                    "findings": [],
                    "blocking_issues": [],
                    "evidence_reviewed": [
                        status()["plan_ref"],
                        *[r["report"] for r in status()["gate_receipts"].values()],
                    ],
                },
                "fixture-final-auditor",
                "auditor",
            )
            cli("check", run_id)
            move("done")
            final = cli("check", run_id)
        cli("profiles", "verify", run_id, package_ref)
        output = {
            "run_id": run_id,
            "profile": options.profile,
            "status": "awaiting-independent-review"
            if options.await_independent_review
            else final["status"],
            "awaiting_independent_review": options.await_independent_review,
            "run_directory": str(root / run_id),
            "repository": str(repository),
            "integration_workspace": str(workspace),
            "integration_commit": operation["commit"],
            "package_ref": package_ref,
            "specification_sha256": spec_digest,
            "tasks": final["task_status"],
            "gates": final["gates"]["satisfied"],
            "artifact_count": len(members),
            "validator_count": len(validator_refs),
            "reload_verified": True,
            "rejected": rejected,
            "limitations": "Fixture reviewer labels are declarations, not authenticated reviews.",
            "commands": commands,
        }
        (root / f"{run_id}-report.json").write_bytes(canonical_json(output))
        print(json.dumps({k: v for k, v in output.items() if k != "commands"}, indent=2))


if __name__ == "__main__":
    main()
