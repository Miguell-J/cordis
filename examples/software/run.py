"""Executable fixture, not a provider adapter or an autonomous auditor.

The script does real local work and records actual command outcomes through the
public CLI. Named worker/reviewer identities simulate external actors solely to
demonstrate the control contract. No claim of independent human/LLM review.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from uuid import uuid4


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs-dir", type=Path, default=Path(".runs"))
    parser.add_argument("--run-id", default=f"demo-{uuid4().hex}")
    options = parser.parse_args()
    root = options.runs_dir.absolute()
    run_id = options.run_id
    base = [sys.executable, "-m", "codex_orchestrator", "--runs-dir", str(root)]
    commands: list[dict[str, object]] = []

    def cli(*arguments: str, expected: int = 0) -> dict:
        completed = subprocess.run([*base, *arguments], capture_output=True, text=True, check=False)
        commands.append({"arguments": list(arguments), "exit_code": completed.returncode})
        if completed.returncode != expected:
            raise RuntimeError(f"Unexpected exit {completed.returncode}: {completed.stderr}")
        return json.loads(completed.stdout if completed.returncode != 2 else completed.stderr)

    def move(state: str, *, expected: int = 0) -> dict:
        return cli(
            "transition",
            run_id,
            state,
            "--actor-id",
            "manager",
            "--reason",
            f"Fixture transition to {state}",
            expected=expected,
        )

    with tempfile.TemporaryDirectory(prefix="orchestration-example-") as temporary:
        workspace = Path(temporary)

        def document(name: str, value: object) -> str:
            path = workspace / name
            path.write_text(json.dumps(value, indent=2) + "\n")
            return str(path)

        def evidence(name: str, value: object, *, kind: str = "evidence") -> str:
            return cli(
                "evidence",
                run_id,
                document(name, value),
                "--kind",
                kind,
                "--actor-id",
                "fixture-recorder",
                "--actor-role",
                "recorder",
                "--reason",
                "Record inspectable fixture artifact",
            )["reference"]

        def status() -> dict:
            return cli("status", run_id)

        def revisions() -> dict:
            state = status()
            return {key: state[key] for key in ("plan_revision", "work_revision")}

        def report(kind: str, data: object, actor_id: str, role: str) -> dict:
            return cli(
                "gate",
                "report",
                run_id,
                kind,
                document(f"{kind}.json", data),
                "--actor-id",
                actor_id,
                "--actor-role",
                role,
                "--reason",
                "Demonstration report; identities are fixture actors",
            )

        plan = json.loads(Path(__file__).with_name("plan.json").read_text())
        plan["run_id"] = run_id
        plan_path = document("plan.json", plan)
        cli("schemas")
        validation = cli("validate", "plan", plan_path)
        assert validation["ready"] == ["T001", "T002"]
        cli("init", plan_path, "--profile", "software", "--orchestrator", "manager")
        initial = (root / run_id / "run.json").read_bytes()
        premature = move("done", expected=2)
        assert (root / run_id / "run.json").read_bytes() == initial
        assert cli("check", run_id, expected=1)["completion_eligible"] is False
        for stage in ("intake", "discovery", "requirements", "options", "plan", "plan_audit"):
            move(stage)
        gate_rejection = move("execution", expected=2)
        plan_ref = status()["plan_ref"]
        report(
            "plan_audit",
            {
                "schema_version": "0.1",
                "run_id": run_id,
                "stage": "plan",
                "disposition": "approve",
                "findings": [],
                "blocking_issues": [],
                "evidence_reviewed": [plan_ref],
                "metadata": revisions(),
            },
            "fixture-plan-auditor",
            "auditor",
        )
        move("execution")
        ready = cli("ready", run_id)
        assert ready["ready"] == ["T001", "T002"]

        # Work is executed here, outside the runtime, as an external worker would do.
        source = workspace / "calculation.py"
        source.write_text("def square(value):\n    return value * value\n")
        source_ref = cli(
            "evidence",
            run_id,
            str(source),
            "--kind",
            "artifact",
            "--actor-id",
            "fixture-recorder",
            "--actor-role",
            "recorder",
            "--reason",
            "Preserve actual source",
        )["reference"]
        cases = [[-3, 9], [0, 0], [4, 16]]
        cases_ref = evidence("cases.json", cases, kind="artifact")
        command = [
            sys.executable,
            "-c",
            "from calculation import square; assert square(-3)==9; assert square(0)==0; "
            "assert square(4)==16; print('3 arithmetic checks passed')",
        ]
        result = subprocess.run(command, cwd=workspace, capture_output=True, text=True, check=False)
        assert result.returncode == 0, result.stderr
        checks_ref = evidence(
            "checks.json",
            {
                "command": command,
                "exit_code": result.returncode,
                "stdout": result.stdout,
                "stderr": result.stderr,
                "checks": 3,
                "python": sys.version,
            },
        )
        for task_id, artifact in (("T001", source_ref), ("T002", cases_ref)):
            actor = f"fixture-worker-{task_id}"
            cli(
                "task",
                "start",
                run_id,
                task_id,
                "--actor-id",
                actor,
                "--actor-role",
                "worker",
                "--reason",
                "Begin bounded fixture task",
            )
            output = {
                "schema_version": "0.1",
                "run_id": run_id,
                "task_id": task_id,
                "agent_role": "worker",
                "status": "success",
                "summary": "Reference artifact recorded",
                "evidence": [checks_ref],
                "artifacts": [artifact],
                "assumptions": [],
                "unresolved": [],
                "recommended_next_action": "Integrate reference artifacts",
                "metadata": revisions(),
            }
            cli(
                "task",
                "result",
                run_id,
                document(f"{task_id}.json", output),
                "--actor-id",
                actor,
                "--actor-role",
                "worker",
                "--reason",
                "Record actual fixture output and command evidence",
            )
        move("integration")
        report(
            "integration",
            {
                "schema_version": "0.1",
                "run_id": run_id,
                "task_id": "integration",
                "agent_role": "integrator",
                "status": "success",
                "summary": "Source and reference cases combined",
                "evidence": [*status()["task_results"].values(), checks_ref],
                "artifacts": [source_ref, cases_ref],
                "assumptions": [],
                "unresolved": [],
                "recommended_next_action": "Validate integrated arithmetic",
                "metadata": revisions(),
            },
            "fixture-integrator",
            "integrator",
        )
        move("validation")
        integration_ref = status()["gate_receipts"]["integration"]["report"]
        report(
            "validation",
            {
                "schema_version": "0.1",
                "run_id": run_id,
                "validator_role": "tester",
                "status": "pass",
                "checks": ["arithmetic"],
                "findings": [],
                "blocking_issues": [],
                "evidence": [integration_ref, checks_ref],
                "metadata": revisions(),
            },
            "fixture-tester",
            "tester",
        )
        move("global_audit")
        completion_rejection = move("done", expected=2)
        state = status()
        report(
            "global_audit",
            {
                "schema_version": "0.1",
                "run_id": run_id,
                "stage": "final",
                "disposition": "approve",
                "findings": [],
                "blocking_issues": [],
                "evidence_reviewed": sorted(
                    {
                        plan_ref,
                        *(
                            r["report"]
                            for r in state["gate_receipts"].values()
                            if r["work_revision"] is not None
                        ),
                    }
                ),
                "metadata": revisions(),
            },
            "fixture-final-auditor",
            "auditor",
        )
        assert cli("check", run_id)["completion_eligible"] is True
        move("done")
        final = cli("check", run_id)  # a fresh CLI process reloads persisted state each time
        assert final["status"] == "completed"
        output = {
            "run_id": run_id,
            "run_directory": str(root / run_id),
            "status": final["status"],
            "tasks": final["task_status"],
            "gates": final["gates"]["satisfied"],
            "arithmetic_checks": 3,
            "reload_verified": True,
            "rejected": [
                premature["error"]["code"],
                gate_rejection["error"]["code"],
                completion_rejection["error"]["code"],
            ],
            "commands": commands,
            "limitation": "Review identities are fixture actors, not human or model reviews.",
        }
        # A diagnostic sibling file, never a mutation of the completed run directory.
        (root / f"{run_id}-example-report.json").write_text(json.dumps(output, indent=2) + "\n")
        print(json.dumps({k: v for k, v in output.items() if k != "commands"}, indent=2))


if __name__ == "__main__":
    main()
