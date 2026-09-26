"""Real local CLI execution fixture; reviewer identities are illustrative declarations."""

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
    parser.add_argument("--run-id", default=f"parallel-{uuid4().hex}")
    options = parser.parse_args()
    root = options.runs_dir.absolute()
    run_id = options.run_id
    base = [sys.executable, "-m", "codex_orchestrator", "--runs-dir", str(root)]
    commands = []
    actor = ["--actor-id", "demo-manager", "--reason", "Run bounded local acceptance fixture"]
    root.mkdir(parents=True, exist_ok=True)
    # Keep the repository available for inspection, outside the source checkout and run state.
    repository = Path(tempfile.mkdtemp(prefix="parallel-demo-repository-"))

    def cli(*args: str, expected: int = 0) -> dict:
        if args[0] in {"configure", "run", "recover", "classify", "retry", "integrate"}:
            args = ("execution", *args)
        result = subprocess.run([*base, *args], capture_output=True, text=True, timeout=30)
        commands.append({"arguments": list(args), "exit_code": result.returncode})
        if result.returncode != expected:
            raise RuntimeError(f"CLI {args}: exit {result.returncode}: {result.stderr}")
        return json.loads(result.stderr if result.returncode == 2 else result.stdout)

    def git(*args: str) -> None:
        subprocess.run(
            ["git", "-C", str(repository), *args],
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        )

    git("init", "-q")
    git("config", "user.name", "Acceptance fixture")
    git("config", "user.email", "fixture@example.invalid")
    (repository / "README.md").write_text("Disposable parallel acceptance repository.\n")
    git("add", "README.md")
    git("commit", "-qm", "Fixture baseline")

    with tempfile.TemporaryDirectory(prefix="parallel-demo-inputs-") as temporary:
        inputs = Path(temporary)

        def document(name: str, value: object) -> str:
            path = inputs / name
            path.write_text(json.dumps(value, indent=2) + "\n")
            return str(path)

        def status() -> dict:
            return cli("status", run_id)

        def move(state: str, *extra: str, expected: int = 0) -> dict:
            return cli("transition", run_id, state, *actor, *extra, expected=expected)

        def evidence(name: str, value: object, identity: str = "demo-recorder") -> str:
            return cli(
                "evidence",
                run_id,
                document(name, value),
                "--actor-id",
                identity,
                "--actor-role",
                "recorder",
                "--reason",
                "Preserve actual demo evidence",
            )["reference"]

        def report(kind: str, value: dict, identity: str, role: str) -> None:
            current = status()
            value.update(
                schema_version="0.1",
                run_id=run_id,
                metadata={key: current[key] for key in ("plan_revision", "work_revision")},
            )
            cli(
                "gate",
                "report",
                run_id,
                kind,
                document(f"{kind}.json", value),
                "--actor-id",
                identity,
                "--actor-role",
                role,
                "--reason",
                "Illustrative report backed by actual fixture evidence",
            )

        tasks = [
            {
                "schema_version": "0.1",
                "id": name,
                "goal": f"Write isolated reference value {value}",
                "owner_role": "worker",
                "dependencies": [],
                "inputs": [],
                "write_scope": [f"{name}.json"],
                "allowed_tools": ["filesystem", "shell"],
                "constraints": ["Use the Python standard library"],
                "acceptance_criteria": [f"JSON value equals {value}"],
                "risk": "low",
                "outputs": [f"{name}.json"],
            }
            for name, value in (("T001", 42), ("T002", 21), ("T003", 7))
        ]
        plan = {
            "schema_version": "0.1",
            "run_id": run_id,
            "goal": "Execute three isolated tasks, repair only C, integrate and validate",
            "risk": "low",
            "required_gates": ["reference-values"],
            "tasks": tasks,
        }
        cli("init", document("plan.json", plan), "--orchestrator", "demo-manager")
        before = (root / run_id / "run.json").read_bytes()
        premature = move("done", expected=2)
        assert (root / run_id / "run.json").read_bytes() == before
        for stage in ("intake", "discovery", "requirements", "options", "plan", "plan_audit"):
            move(stage)
        report(
            "plan_audit",
            {
                "stage": "plan",
                "disposition": "approve",
                "findings": [],
                "blocking_issues": [],
                "evidence_reviewed": [status()["plan_ref"]],
            },
            "demo-plan-auditor",
            "auditor",
        )
        cli("configure", run_id, "--repository", str(repository), *actor)
        move("execution")

        def spec(fail: bool) -> dict:
            workers = {}
            for name, value in (("T001", 42), ("T002", 21), ("T003", 7)):
                code = (
                    "import json,time,pathlib,sys; start=time.monotonic(); time.sleep(1); "
                    f"data={{'value':{value},'start':start,'end':time.monotonic()}}; "
                    "print(json.dumps(data),flush=True); "
                    f"pathlib.Path('{name}.json').write_text(json.dumps(data)); "
                    f"sys.exit({3 if fail and name == 'T003' else 0})"
                )
                workers[name] = {"argv": [sys.executable, "-I", "-c", code], "timeout_seconds": 10}
            return {"schema_version": "0.3", "max_workers": 3, "commands": workers}

        cli("run", run_id, document("initial-spec.json", spec(True)), *actor)
        failed = status()
        assert failed["state"] == "failure_triage"
        assert failed["task_status"] == {"T001": "success", "T002": "success", "T003": "failed"}
        execution = failed["execution"]
        attempts = execution["attempts"]
        first = [attempts[execution["latest"][name]] for name in ("T001", "T002", "T003")]
        intervals = [
            json.loads(json.loads((root / run_id / a["outcome_ref"]).read_text())["output"].strip())
            for a in first
        ]
        assert max(item["start"] for item in intervals) < min(item["end"] for item in intervals)
        preserved = {
            name: (execution["latest"][name], failed["task_results"][name])
            for name in ("T001", "T002")
        }
        cli("recover", run_id, *actor)
        assert status()["execution"]["latest"] == execution["latest"]
        failure_id = first[2]["failure"]
        cli(
            "classify",
            run_id,
            failure_id,
            "local",
            "--actor-id",
            "demo-failure-analyst",
            "--reason",
            "C intentionally exited 3; siblings succeeded",
            "--evidence",
            first[2]["outcome_ref"],
        )
        fixed = spec(False)
        changed_ref = evidence("corrected-spec.json", fixed)
        cli(
            "retry",
            run_id,
            failure_id,
            "--change",
            "Remove intentional C exit 3",
            "--evidence",
            changed_ref,
            *actor,
        )
        move("execution", "--repair-task", "T003", "--evidence", changed_ref)
        cli("run", run_id, document("fixed-spec.json", fixed), *actor)
        repaired = status()
        assert repaired["task_status"] == {"T001": "success", "T002": "success", "T003": "success"}
        assert all(
            (repaired["execution"]["latest"][name], repaired["task_results"][name]) == saved
            for name, saved in preserved.items()
        )
        assert len(repaired["execution"]["attempts"]) == 4
        move("integration")
        cli(
            "integrate",
            run_id,
            "--actor-id",
            "demo-integrator",
            "--reason",
            "Combine successful isolated Git commits",
        )
        integrated = status()
        operation = list(integrated["execution"]["integrations"].values())[-1]
        assert operation["phase"] == "success"
        move("validation")
        validation_argv = [
            sys.executable,
            "-I",
            "-c",
            "import json,pathlib,sys; root=pathlib.Path(sys.argv[1]); "
            "values={n:json.loads((root/(n+'.json')).read_text())['value'] "
            "for n in ('T001','T002','T003')}; assert values=={'T001':42,'T002':21,'T003':7}; "
            "print('3 independent reference assertions passed')",
            operation["workspace"],
        ]
        checked = subprocess.run(validation_argv, capture_output=True, text=True, timeout=10)
        assert checked.returncode == 0, checked.stderr
        validation_ref = evidence(
            "validation-command.json",
            {
                "command": validation_argv,
                "exit_code": checked.returncode,
                "stdout": checked.stdout,
                "stderr": checked.stderr,
                "assertions": 3,
            },
            "demo-validator",
        )
        report(
            "validation",
            {
                "validator_role": "tester",
                "status": "pass",
                "checks": ["reference-values"],
                "findings": [],
                "blocking_issues": [],
                "evidence": [validation_ref, integrated["gate_receipts"]["integration"]["report"]],
            },
            "demo-validator",
            "tester",
        )
        move("global_audit")
        blocked = move("done", expected=2)
        current = status()
        report(
            "global_audit",
            {
                "stage": "final",
                "disposition": "approve",
                "findings": [],
                "blocking_issues": [],
                "evidence_reviewed": [
                    current["plan_ref"],
                    *[r["report"] for r in current["gate_receipts"].values()],
                ],
            },
            "demo-final-auditor",
            "auditor",
        )
        cli("check", run_id)
        move("done")
        final = cli("check", run_id)
        assert final["status"] == "completed"
        output = {
            "run_id": run_id,
            "run_directory": str(root / run_id),
            "repository": str(repository),
            "status": final["status"],
            "tasks": final["task_status"],
            "gates": final["gates"]["satisfied"],
            "max_workers": 3,
            "concurrency_verified": True,
            "first_attempt_intervals": intervals,
            "attempt_count": 4,
            "successful_siblings_preserved": True,
            "recovery_verified": True,
            "reload_verified": True,
            "validation_assertions": 3,
            "integration_workspace": operation["workspace"],
            "integration_commit": operation["commit"],
            "rejected": [premature["error"]["code"], blocked["error"]["code"]],
            "limitation": "Reviewer identities are illustrative, not real independent reviews.",
            "commands": commands,
        }
        (root / f"{run_id}-example-report.json").write_text(json.dumps(output, indent=2) + "\n")
        print(json.dumps({k: v for k, v in output.items() if k != "commands"}, indent=2))


if __name__ == "__main__":
    main()
