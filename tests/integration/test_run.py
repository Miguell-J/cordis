"""A complete run records real subprocess computation, independent review and reload."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from codex_orchestrator.application import Runtime
from codex_orchestrator.core.contracts import Contracts
from codex_orchestrator.core.errors import CoreError
from codex_orchestrator.core.state import Actor
from codex_orchestrator.storage import RunStore
from tests.helpers import AUDITOR, INTEGRATOR, ORCHESTRATOR, VALIDATOR, RunHarness, plan, task


def test_complete_branched_run_with_real_computation_and_independent_check(tmp_path: Path) -> None:
    h = RunHarness(
        tmp_path, plan("arithmetic-e2e", [task("T001"), task("T002"), task("T003", "T001", "T002")])
    )
    h.to_execution()
    assert h.runtime.inspect(h.run_id)["startable"] == ["T001", "T002"]
    outputs: dict[str, int] = {}
    for task_id, expression in (("T001", "6 * 7"), ("T002", "sum(range(7))")):
        actor = Actor(id=f"worker-{task_id}", role="worker")
        h.runtime.start_task(h.run_id, task_id, actor, "Run bounded local arithmetic")
        command = [sys.executable, "-I", "-c", f"import json; print(json.dumps({expression}))"]
        process = subprocess.run(command, capture_output=True, text=True, timeout=10, check=False)
        assert process.returncode == 0, process.stderr
        outputs[task_id] = json.loads(process.stdout)
        evidence = h.evidence(
            json.dumps(
                {
                    "command": command,
                    "exit_code": process.returncode,
                    "stdout": process.stdout,
                    "stderr": process.stderr,
                }
            )
        )
        artifact = h.evidence(process.stdout, artifact=True, actor=actor)
        report = h.task_document(task_id, [artifact])
        report["evidence"].append(evidence)
        h.runtime.record_task(
            h.run_id, report, actor, "Persist command, exit status and exact output"
        )
    assert outputs == {"T001": 42, "T002": 21}
    assert h.runtime.inspect(h.run_id)["startable"] == ["T003"]
    combined = h.evidence(json.dumps({"answer": outputs["T001"] + outputs["T002"]}), artifact=True)
    h.complete_task("T003", [combined])
    h.move("integration")
    integration = h.integration_document()
    integration["artifacts"] = [combined]
    h.runtime.record_report(
        h.run_id, "integration", integration, INTEGRATOR, "Combine arithmetic outputs"
    )
    h.move("validation")
    check = subprocess.run(
        [
            sys.executable,
            "-I",
            "-c",
            "import json,sys; value=json.load(open(sys.argv[1])); "
            "assert value == {'answer': 63}; print('1 reference assertion passed')",
            str(h.store.path(h.run_id, combined)),
        ],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert check.returncode == 0, check.stderr
    validation_log = h.evidence(
        json.dumps(
            {
                "command": check.args,
                "exit_code": check.returncode,
                "stdout": check.stdout,
                "stderr": check.stderr,
                "assertions": 1,
            }
        ),
        actor=VALIDATOR,
    )
    validation = h.validation_document()
    validation["evidence"].append(validation_log)
    h.runtime.record_report(
        h.run_id, "validation", validation, VALIDATOR, "Check integrated value against reference"
    )
    h.move("global_audit")
    with pytest.raises(CoreError, match="COMPLETION_BLOCKED"):
        h.move("done")
    h.final_audit()
    h.move("done")

    reopened_store = RunStore(h.store.root)
    recovered = reopened_store.load(h.run_id)
    status = Runtime(reopened_store).inspect(h.run_id)
    assert status["state"] == "done" and status["status"] == "completed"
    assert status["ready"] == [] and status["blocked"] == {}
    assert status["gates"]["completion_eligible"]
    assert not status["gates"]["missing"]
    assert json.loads(reopened_store.path(h.run_id, combined).read_text()) == {"answer": 63}
    assert recovered["gates"]["global_audit"]["actor"] == AUDITOR
    assert AUDITOR["id"] not in recovered["contributors"]
    assert ORCHESTRATOR["id"] not in recovered["contributors"]
    Contracts().validate("run-state", recovered)
    for task_ref in recovered["task_results"].values():
        Contracts().validate(
            "agent-result", json.loads(reopened_store.path(h.run_id, task_ref).read_text())
        )
    events = [
        json.loads(line)
        for line in (reopened_store.directory(h.run_id) / "events.jsonl").read_text().splitlines()
    ]
    assert events == recovered["history"]
    assert [event["sequence"] for event in events] == list(range(1, len(events) + 1))
    assert events[-1]["from_state"] == "global_audit" and events[-1]["to_state"] == "done"
