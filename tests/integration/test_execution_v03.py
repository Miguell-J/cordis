"""Real Git and subprocess proofs for isolated dispatch and bounded recovery."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from codex_orchestrator.core.errors import CoreError
from codex_orchestrator.core.execution import CommandSpec, ExecutionSpec
from codex_orchestrator.core.state import Actor
from codex_orchestrator.execution.service import Executor, execution
from tests.helpers import ORCHESTRATOR, RunHarness, plan, task


def setup_run(tmp_path: Path, dependencies: bool = False) -> tuple[RunHarness, Executor, Path]:
    repository = tmp_path / "repository"
    repository.mkdir()
    subprocess.run(["git", "init", "-q", str(repository)], check=True)
    (repository / "README").write_text("Baseline\n")
    subprocess.run(["git", "-C", str(repository), "add", "README"], check=True)
    subprocess.run(
        [
            "git",
            "-C",
            str(repository),
            "-c",
            "user.name=Fixture",
            "-c",
            "user.email=fixture@localhost",
            "-c",
            "commit.gpgSign=false",
            "commit",
            "-qm",
            "Baseline",
        ],
        check=True,
    )
    tasks = [task("T001"), task("T002"), task("T003", *(["T001"] if dependencies else []))]
    for selected in tasks:
        selected["write_scope"] = [f"{selected['id']}.txt"]
    harness = RunHarness(tmp_path, plan(tasks=tasks))
    harness.to_execution()
    executor = Executor(harness.runtime)
    executor.configure(harness.run_id, repository, ORCHESTRATOR, "Use isolated local repository")
    return harness, executor, repository


def specification(commands: dict[str, str]) -> ExecutionSpec:
    return ExecutionSpec(
        schema_version="0.3",
        commands={
            name: CommandSpec(argv=[sys.executable, "-c", source], timeout_seconds=15)
            for name, source in commands.items()
        },
        max_workers=3,
    )


def write_command(name: str) -> str:
    return f"from pathlib import Path; Path('{name}.txt').write_text('{name}')"


def test_three_processes_overlap_in_separate_git_worktrees(tmp_path: Path) -> None:
    harness, executor, repository = setup_run(tmp_path)
    barrier = tmp_path / "barrier"
    barrier.mkdir()
    commands = {}
    for name in ("T001", "T002", "T003"):
        commands[name] = f"""
import time
from pathlib import Path
barrier = Path({str(barrier)!r})
(barrier / {name!r}).write_text(str(Path.cwd()))
deadline = time.monotonic() + 8
while len(list(barrier.iterdir())) != 3:
    if time.monotonic() > deadline:
        raise RuntimeError('Workers did not overlap')
    time.sleep(0.01)
Path({name + ".txt"!r}).write_text({name!r})
"""
    result = executor.run(
        harness.run_id, specification(commands), ORCHESTRATOR, "Three-way barrier"
    )
    assert set(result["task_status"].values()) == {"success"}
    workspaces = {path.read_text() for path in barrier.iterdir()}
    assert len(workspaces) == 3
    assert str(repository) not in workspaces
    assert not list(repository.glob("T*.txt"))
    attempts = execution(result)["attempts"]
    outcomes = [
        json.loads(harness.store.path(harness.run_id, a["outcome_ref"]).read_text())
        for a in attempts.values()
    ]
    assert max(o["started_at"] for o in outcomes) < min(o["finished_at"] for o in outcomes)
    assert len({a["branch"] for a in attempts.values()}) == 3


def test_dependent_worker_observes_parent_commit(tmp_path: Path) -> None:
    harness, executor, _ = setup_run(tmp_path, dependencies=True)
    spec = specification(
        {
            "T001": write_command("T001"),
            "T002": write_command("T002"),
            "T003": "from pathlib import Path; "
            "assert Path('T001.txt').read_text() == 'T001'; "
            "Path('T003.txt').write_text('observed parent')",
        }
    )
    result = executor.run(harness.run_id, spec, ORCHESTRATOR, "Run dependency graph")
    assert set(result["task_status"].values()) == {"success"}
    state = execution(result)
    child = state["attempts"][state["latest"]["T003"]]
    assert (Path(child["workspace"]) / "T001.txt").read_text() == "T001"


def test_failure_drains_siblings_then_only_retries_affected_task(tmp_path: Path) -> None:
    harness, executor, _ = setup_run(tmp_path)
    spec = specification(
        {
            "T001": "raise RuntimeError('induced defect')",
            "T002": write_command("T002"),
            "T003": write_command("T003"),
        }
    )
    failed = executor.run(harness.run_id, spec, ORCHESTRATOR, "Inject one local defect")
    assert failed["state"] == "failure_triage"
    assert failed["task_status"] == {"T001": "failed", "T002": "success", "T003": "success"}
    prior = dict(execution(failed)["latest"])
    failure_id = next(iter(execution(failed)["failures"]))
    assert execution(failed)["failures"][failure_id]["route"] == "execution"
    with pytest.raises(CoreError):
        harness.runtime.transition(
            harness.run_id,
            "execution",
            ORCHESTRATOR,
            "Unapproved retry",
            [failed["plan_ref"]],
            repair_tasks=["T001"],
        )
    changed = harness.evidence("Replace deliberately failing command with bounded local write")
    executor.retry(
        harness.run_id,
        failure_id,
        "Correct command implementation",
        ORCHESTRATOR,
        "Authorize changed implementation",
        [changed],
    )
    harness.runtime.transition(
        harness.run_id,
        "execution",
        ORCHESTRATOR,
        "Repair failed task",
        [changed],
        repair_tasks=["T001"],
    )
    spec["commands"]["T001"]["argv"] = [sys.executable, "-c", write_command("T001")]
    recovered = executor.run(harness.run_id, spec, ORCHESTRATOR, "Resume affected task")
    assert set(recovered["task_status"].values()) == {"success"}
    state = execution(recovered)
    assert len(state["attempts"]) == 4
    assert state["latest"]["T002"] == prior["T002"]
    assert state["latest"]["T003"] == prior["T003"]
    assert state["latest"]["T001"] != prior["T001"]


def test_managed_tasks_reject_manual_start_and_result(tmp_path: Path) -> None:
    harness, executor, _ = setup_run(tmp_path)
    with pytest.raises(CoreError):
        harness.runtime.start_task(
            harness.run_id, "T001", Actor(id="worker", role="worker"), "Bypass dispatcher"
        )
    spec = specification({name: write_command(name) for name in ("T001", "T002", "T003")})
    with executor.lease(harness.run_id):
        attempt = executor._reserve(harness.run_id, "T001", spec, ORCHESTRATOR)
    document = harness.task_document("T001")
    with pytest.raises(CoreError):
        harness.runtime.record_task(
            harness.run_id,
            document,
            harness.run["task_actors"][attempt["task_id"]],
            "Bypass result",
        )


def test_reserved_uncertain_attempt_is_never_launched_by_recovery(tmp_path: Path) -> None:
    harness, executor, _ = setup_run(tmp_path)
    sentinel = tmp_path / "must-not-execute"
    spec = specification({name: write_command(name) for name in ("T001", "T002", "T003")})
    spec["commands"]["T001"]["argv"] = [
        sys.executable,
        "-c",
        f"from pathlib import Path; Path({str(sentinel)!r}).write_text('executed')",
    ]
    with executor.lease(harness.run_id):
        attempt = executor._reserve(harness.run_id, "T001", spec, ORCHESTRATOR)
    recovered = Executor(harness.runtime).recover(
        harness.run_id, ORCHESTRATOR, "Inspect crash intent"
    )
    assert not sentinel.exists()
    assert recovered["state"] == "failure_triage"
    assert execution(recovered)["attempts"][attempt["id"]]["phase"] == "interrupted"
    assert recovered["task_status"]["T002"] == "pending"
    again = executor.recover(harness.run_id, ORCHESTRATOR, "Repeated inspection")
    assert len(execution(again)["attempts"]) == 1
    assert not sentinel.exists()


def test_live_dispatch_lease_rejects_recovery(tmp_path: Path) -> None:
    harness, executor, _ = setup_run(tmp_path)
    with executor.lease(harness.run_id), pytest.raises(CoreError, match="EXECUTION_BUSY"):
        Executor(harness.runtime).recover(harness.run_id, ORCHESTRATOR, "Try stealing live lease")
