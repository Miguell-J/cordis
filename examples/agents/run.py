"""Offline managed proposals: real controlled CLI children, no model/account calls.

The plan reviewer and failure analyst below are explicit demonstration fixtures.
They are not independent real reviews or actual human approval.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

from cordis.application import Runtime
from cordis.core.contracts import canonical_json
from cordis.core.state import Actor
from cordis.execution.service import Executor, execution
from cordis.providers.tasks import AgentTasks
from cordis.storage import RunStore

FIXTURE_CLI = r"""
import json
import os
import sys
from pathlib import Path

context = json.loads(sys.stdin.read().splitlines()[-1])
task_id = context["task_id"]
assert Path("README.md").read_text() == "A controlled repository for read-only proposals.\n"
with Path(os.environ["CORDIS_DEMO_LAUNCH_LOG"]).open("a") as log:
    log.write(task_id + "\n")
if os.environ.get("CORDIS_DEMO_FAIL_TASK") == task_id:
    sys.exit(9)
output = "Proposal for " + task_id + ": add a clear usage example; independent review is required."
events = [
    {"type": "thread.started", "thread_id": "00000000-0000-4000-8000-000000000001"},
    {"type": "item.completed", "item": {"type": "agent_message", "text": output}},
    {"type": "turn.completed", "usage": {"input_tokens": 12, "output_tokens": 9}},
]
for event in events:
    print(json.dumps(event), flush=True)
"""


def repository(path: Path) -> None:
    path.mkdir()
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    (path / "README.md").write_text("A controlled repository for read-only proposals.\n")
    subprocess.run(["git", "-C", str(path), "add", "README.md"], check=True)
    subprocess.run(
        [
            "git",
            "-C",
            str(path),
            "-c",
            "user.name=Cordis fixture",
            "-c",
            "user.email=fixture@localhost",
            "-c",
            "commit.gpgSign=false",
            "commit",
            "-qm",
            "Controlled fixture baseline",
        ],
        check=True,
    )


def demonstrate(root: Path, run_id: str) -> dict:
    store = RunStore(root)
    store.directory(run_id)  # Validate the identifier before creating fixture resources.
    checkout = root / f"{run_id}-repository"
    repository(checkout)
    tools = root / f"{run_id}-controlled-bin"
    tools.mkdir()
    stub = tools / "codex"
    stub.write_text(f"#!{sys.executable}\n" + FIXTURE_CLI)
    stub.chmod(0o700)
    launches = root / f"{run_id}-launches.txt"
    os.environ["PATH"] = str(tools) + os.pathsep + os.environ.get("PATH", "")
    os.environ["CORDIS_DEMO_LAUNCH_LOG"] = str(launches)
    os.environ["CORDIS_DEMO_FAIL_TASK"] = "T002"
    os.environ["CORDIS_AGENT_DEPTH"] = "0"
    tasks = [
        {
            "schema_version": "0.1",
            "id": name,
            "goal": "Propose a README improvement",
            "owner_role": "worker",
            "dependencies": [],
            "inputs": ["README.md"],
            "write_scope": [f"proposals/{name}.json"],
            "allowed_tools": ["agent:codex"],
            "constraints": ["Read-only reasoning; proposal text requires independent review"],
            "acceptance_criteria": ["A bound proposal artifact is recorded"],
            "risk": "low",
            "outputs": [f"proposals/{name}.json"],
            "required_validation": [],
        }
        for name in ("T001", "T002")
    ]
    plan = {
        "schema_version": "0.1",
        "run_id": run_id,
        "goal": "Demonstrate controlled task proposals and explicit failure recovery",
        "risk": "low",
        "tasks": tasks,
        "required_gates": [],
        "assumptions": ["CLI and reviewer declarations are deterministic offline fixtures"],
        "human_decisions": [],
    }
    runtime = Runtime(store)
    scheduler = Actor(id="fixture-scheduler", role="orchestrator")
    store.create(plan, "software", scheduler["id"])
    executor = Executor(runtime)
    executor.configure(run_id, checkout, scheduler, "Bind controlled demonstration repository")
    for stage in ("intake", "discovery", "requirements", "options", "plan", "plan_audit"):
        runtime.transition(run_id, stage, scheduler, "Advance controlled fixture", [])
    current = store.load(run_id)
    runtime.record_report(
        run_id,
        "plan_audit",
        {
            "schema_version": "0.1",
            "run_id": run_id,
            "stage": "plan",
            "disposition": "approve",
            "findings": [],
            "blocking_issues": [],
            "residual_risks": ["This reviewer is a fixture, not an actual independent reviewer"],
            "evidence_reviewed": [current["plan_ref"]],
            "metadata": {
                "plan_revision": current["plan_revision"],
                "work_revision": current["work_revision"],
            },
        },
        Actor(id="fixture-plan-auditor", role="auditor"),
        "Explicit demonstration review fixture, not actual approval",
    )
    runtime.transition(run_id, "execution", scheduler, "Start controlled fixture", [])
    spec = {
        "schema_version": "1",
        "max_workers": 1,
        "tasks": {
            name: {
                "provider": "codex",
                "output": f"proposals/{name}.json",
                "timeout_seconds": 10,
                "delegated": True,
            }
            for name in ("T001", "T002")
        },
    }
    service = AgentTasks(runtime)
    failed = service.run(run_id, spec, scheduler, "Collect one success and one deliberate failure")
    assert failed["task_status"] == {"T001": "success", "T002": "failed"}
    successful_ref = failed["task_results"]["T001"]
    before = launches.read_text()
    executor.recover(run_id, scheduler, "Reconcile receipts without another provider launch")
    assert launches.read_text() == before
    failure_id = next(iter(execution(failed)["failures"]))

    def evidence(name: str, text: str) -> str:
        source = root / f"{run_id}-{name}.txt"
        source.write_text(text)
        return runtime.import_evidence(
            run_id, source, scheduler, "Register actual fixture evidence"
        )

    classified = evidence("diagnosis", "Fixture CLI deliberately exited 9 for T002")
    executor.classify(
        run_id,
        failure_id,
        "environment",
        Actor(id="fixture-failure-analyst", role="failure-analyst"),
        "Fixture classification of deliberate environment failure",
        [classified],
    )
    del os.environ["CORDIS_DEMO_FAIL_TASK"]
    changed = evidence("changed-input", "Removed deliberate T002 failure from fixture environment")
    executor.retry(
        run_id,
        failure_id,
        "Remove deliberate environment failure",
        scheduler,
        "Explicitly authorize changed fixture attempt",
        [changed],
    )
    runtime.transition(
        run_id,
        "execution",
        scheduler,
        "Repair only failed proposal task",
        [changed],
        repair_tasks=["T002"],
    )
    result = service.run(run_id, spec, scheduler, "Collect repaired proposal")
    assert result["task_results"]["T001"] == successful_ref
    assert result["task_status"] == {"T001": "success", "T002": "success"}
    assert launches.read_text().splitlines() == ["T001", "T002", "T002"]
    proposals = []
    for task_id, identifier in execution(result)["latest"].items():
        attempt = execution(result)["attempts"][identifier]
        proposal_path = Path(attempt["workspace"]) / f"proposals/{task_id}.json"
        proposal = json.loads(proposal_path.read_text())
        store.contracts.validate("agent-proposal", proposal)
        assert proposal["validated"] is False and proposal["completion_gate_approved"] is False
        proposals.append(str(proposal_path))
    check = runtime.inspect(run_id)
    assert check["completion_eligible"] is False
    return {
        "run_id": run_id,
        "mode": "offline-controlled-processes",
        "reviewers_are_fixtures": True,
        "live_model_calls": 0,
        "provider_launches": 3,
        "recovery_launched_provider": False,
        "successful_sibling_preserved": True,
        "task_status": result["task_status"],
        "stage": result["state"],
        "completion_eligible": check["completion_eligible"],
        "proposal_files": proposals,
        "remaining_review": "integration, validation, global audit",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs-dir", type=Path, default=Path(".runs/agent-proposals"))
    parser.add_argument("--run-id", default=f"proposal-{uuid4().hex[:12]}")
    options = parser.parse_args()
    root = options.runs_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    print(canonical_json(demonstrate(root, options.run_id)).decode())


if __name__ == "__main__":
    main()
