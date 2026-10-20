"""Offline software delivery: controlled CLI and review fixtures, no paid calls.

Review declarations below are fixtures, never actual independent review or human
approval. Real runs require the actual reviewer artifacts through normal gates.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, cast

from cordis.application import Runtime
from cordis.core.contracts import canonical_json
from cordis.core.state import Actor, AuditReport, Plan, ValidationReport
from cordis.execution.integration import integrate
from cordis.execution.service import Executor
from cordis.observability.snapshot import export
from cordis.providers.publication import Delivery
from cordis.providers.tasks import AgentTasks
from cordis.storage import RunStore

CONTROLLED_CLI = r"""
import hashlib,json,sys
from pathlib import Path
sys.stdin.read()
assert sys.argv[sys.argv.index('--sandbox')+1]=='read-only'
patch={'schema_version':'1','changes':[{
 'path':'number.py','before_sha256':hashlib.sha256(Path('number.py').read_bytes()).hexdigest(),
 'content':'VALUE = 42\n'}]}
for event in [
 {'type':'item.completed','item':{'type':'agent_message','text':json.dumps(patch)}},
 {'type':'turn.completed','usage':{'input_tokens':8,'output_tokens':12}}]:
 print(json.dumps(event),flush=True)
"""
CHECK = [
    sys.executable,
    "-B",
    "-c",
    "from number import VALUE; assert VALUE == 42; print('VALUE=42 verified')",
]


def git(repository: Path, *argv: str) -> str:
    return subprocess.check_output(
        [
            "git",
            "-C",
            str(repository),
            "-c",
            "user.name=Cordis controlled fixture",
            "-c",
            "user.email=fixture@localhost",
            "-c",
            "commit.gpgSign=false",
            *argv,
        ],
        text=True,
    ).strip()


def demonstrate(root: Path, run_id: str) -> dict[str, Any]:
    store = RunStore(root / "runs")
    store.directory(run_id)
    repository = root / "repository"
    repository.mkdir()
    (repository / "number.py").write_text("VALUE = 0\n")
    git(repository, "init", "-q", "-b", "main")
    git(repository, "add", ".")
    git(repository, "commit", "-qm", "Controlled delivery baseline")
    base = git(repository, "rev-parse", "HEAD")
    before = subprocess.run(CHECK, cwd=repository, capture_output=True, text=True, check=False)
    assert before.returncode != 0
    (root / "actual-before-test.json").write_bytes(
        canonical_json(
            {
                "exit_code": before.returncode,
                "stdout": before.stdout,
                "stderr": before.stderr,
            }
        )
    )
    runtime = Runtime(store)
    scheduler = Actor(id="fixture-scheduler", role="orchestrator")
    plan = cast(
        Plan,
        {
            "schema_version": "0.1",
            "run_id": run_id,
            "goal": "Implement the requested VALUE=42 change with inspectable frozen tests",
            "risk": "low",
            "tasks": [
                {
                    "schema_version": "0.1",
                    "id": "T001",
                    "goal": "Set VALUE to 42",
                    "owner_role": "worker",
                    "dependencies": [],
                    "inputs": ["number.py"],
                    "write_scope": ["number.py", "receipts/T001.json"],
                    "allowed_tools": ["agent:codex"],
                    "constraints": ["Bounded regular text patch"],
                    "acceptance_criteria": ["Frozen test imports VALUE and asserts equality to 42"],
                    "risk": "low",
                    "outputs": ["receipts/T001.json"],
                    "required_validation": ["unit"],
                }
            ],
            "required_gates": ["unit"],
            "assumptions": [
                "Controlled provider and reviewer fixtures; no live model or human approval"
            ],
            "human_decisions": [],
        },
    )
    store.create(plan, "software", scheduler["id"])
    executor = Executor(runtime)
    executor.configure(run_id, repository, scheduler, "Bind isolated controlled fixture")
    for stage in ("intake", "discovery", "requirements", "options", "plan", "plan_audit"):
        runtime.transition(run_id, stage, scheduler, "Advance controlled fixture", [])

    def audit(final: bool) -> None:
        run = store.load(run_id)
        refs = [run["plan_ref"]]
        if final:
            refs.extend(
                receipt["report"]
                for name, receipt in run["gates"].items()
                if name != "global_audit" and receipt["work_revision"] is not None
            )
        runtime.record_report(
            run_id,
            "global_audit" if final else "plan_audit",
            AuditReport(
                schema_version="0.1",
                run_id=run_id,
                stage="final" if final else "plan",
                disposition="approve",
                findings=[],
                blocking_issues=[],
                residual_risks=["Reviewer is an explicit fixture, not real independent review"],
                evidence_reviewed=sorted(set(refs)),
                metadata={
                    "plan_revision": run["plan_revision"],
                    "work_revision": run["work_revision"],
                },
            ),
            Actor(id="fixture-final-auditor" if final else "fixture-plan-auditor", role="auditor"),
            "Demonstration review fixture; never actual approval",
        )

    audit(False)
    runtime.transition(run_id, "execution", scheduler, "Start audited fixture task", [])
    tools = root / "controlled-bin"
    tools.mkdir()
    shim = tools / "codex"
    shim.write_text(f"#!{sys.executable}\n" + CONTROLLED_CLI)
    shim.chmod(0o700)
    old_path, old_depth = os.environ.get("PATH"), os.environ.get("CORDIS_AGENT_DEPTH")
    os.environ["PATH"] = str(tools) + os.pathsep + (old_path or "")
    os.environ["CORDIS_AGENT_DEPTH"] = "0"
    try:
        run = AgentTasks(runtime).run(
            run_id,
            {
                "schema_version": "1",
                "max_workers": 1,
                "tasks": {
                    "T001": {
                        "provider": "codex",
                        "output": "receipts/T001.json",
                        "timeout_seconds": 10,
                        "delegated": True,
                        "delivery": {
                            "schema_version": "1",
                            "max_files": 4,
                            "max_patch_bytes": 4096,
                            "verification": [{"argv": CHECK, "timeout_seconds": 5}],
                        },
                    }
                },
            },
            scheduler,
            "Run actual controlled read-only CLI and bounded trusted delivery",
        )
    finally:
        for key, value in (("PATH", old_path), ("CORDIS_AGENT_DEPTH", old_depth)):
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
    assert run["task_status"]["T001"] == "success"
    assert git(repository, "rev-parse", "HEAD") == base
    runtime.transition(
        run_id, "integration", scheduler, "Combine actual controlled task commit", []
    )
    integrated = integrate(
        executor,
        run_id,
        Actor(id="fixture-integrator", role="integrator"),
        "Integrate successful controlled managed output",
    )
    managed = integrated["execution"]
    assert managed is not None
    operation = max(managed["integrations"].values(), key=lambda item: item["sequence"])
    checked = subprocess.run(
        CHECK, cwd=operation["workspace"], capture_output=True, text=True, check=False
    )
    assert checked.returncode == 0
    source = root / "actual-integrated-test.txt"
    source.write_text(
        canonical_json(
            {"exit_code": checked.returncode, "stdout": checked.stdout, "stderr": checked.stderr}
        ).decode()
    )
    tester = Actor(id="fixture-validator", role="tester")
    evidence = runtime.import_evidence(
        run_id, source, tester, "Actual local integrated assertion output"
    )
    runtime.transition(run_id, "validation", scheduler, "Validate actual integration", [])
    run = store.load(run_id)
    runtime.record_report(
        run_id,
        "validation",
        ValidationReport(
            schema_version="0.1",
            run_id=run_id,
            validator_role="tester",
            status="pass",
            checks=["unit"],
            findings=[],
            blocking_issues=[],
            residual_risks=["Validator identity is a demonstration fixture"],
            evidence=[evidence, run["gates"]["integration"]["report"]],
            metadata={"plan_revision": run["plan_revision"], "work_revision": run["work_revision"]},
        ),
        tester,
        "Fixture report cites actual integrated subprocess result",
    )
    runtime.transition(run_id, "global_audit", scheduler, "Final fixture review", [])
    audit(True)
    receipt = Delivery(runtime).publish(
        run_id,
        repository,
        base,
        scheduler,
        "Explicit local publication of reviewed fixture commit",
        expected_branch="main",
    )
    runtime.transition(
        run_id, "done", scheduler, "Complete explicitly labelled controlled demonstration", []
    )
    exported = export(store.root, root / "export", [run_id])
    return {
        "run_id": run_id,
        "reviewers_are_fixtures": True,
        "live_model_calls": 0,
        "before_test_exit": before.returncode,
        "integrated_test_exit": checked.returncode,
        "publication": receipt["status"],
        "branch": git(repository, "branch", "--show-current"),
        "repository": str(repository),
        "snapshot": str(root / "export/snapshot.json"),
        "completion_eligible": runtime.inspect(run_id)["completion_eligible"],
        "export": exported,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--run-id", default="delivery-demo")
    args = parser.parse_args()
    root = args.output_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    print(canonical_json(demonstrate(root, args.run_id)).decode(), end="")


if __name__ == "__main__":
    main()
