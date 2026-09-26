"""Real Git and process faults at the recovery boundaries."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from codex_orchestrator.core.errors import CoreError
from codex_orchestrator.core.state import Actor
from codex_orchestrator.execution.integration import integrate
from codex_orchestrator.execution.service import Executor, execution
from codex_orchestrator.execution.worktrees import Worktrees
from tests.helpers import INTEGRATOR, ORCHESTRATOR, RunHarness, plan, task
from tests.integration.test_execution_v03 import setup_run, specification, write_command


def conflicting_run(tmp_path: Path, *, dependent: bool = False):
    _, _, repository = setup_run(tmp_path)
    root = tmp_path / "conflicts"
    root.mkdir()
    tasks = [task("T001"), task("T002"), task("T003", *(["T001", "T002"] if dependent else []))]
    for selected in tasks:
        selected["write_scope"] = ["README", "T003.txt"]
    harness = RunHarness(root, plan(tasks=tasks))
    harness.to_execution()
    executor = Executor(harness.runtime)
    executor.configure(harness.run_id, repository, ORCHESTRATOR, "Conflicting isolated outputs")
    spec = specification(
        {
            "T001": "from pathlib import Path; Path('README').write_text('First\\n')",
            "T002": "from pathlib import Path; Path('README').write_text('Second\\n')",
            "T003": write_command("T003"),
        }
    )
    return harness, executor, spec


def test_integration_conflict_requires_explicit_retry_and_retains_resolution(tmp_path: Path):
    harness, executor, spec = conflicting_run(tmp_path)
    executor.run(harness.run_id, spec, ORCHESTRATOR, "Produce conflicting independent commits")
    harness.move("integration")
    failed = integrate(executor, harness.run_id, INTEGRATOR, "Combine conflicting output")
    operation = next(iter(execution(failed)["integrations"].values()))
    assert operation["phase"] == "failed"
    failure_id = operation["failure"]
    failure = execution(failed)["failures"][failure_id]
    assert failure["code"] == "INTEGRATION_CONFLICT"
    harness.move("failure_triage")
    before = harness.run
    for repair in (["T001"], ["T001", "T002", "T003"]):
        with pytest.raises(CoreError, match="RETRY_NOT_AUTHORIZED"):
            harness.runtime.transition(
                harness.run_id,
                "execution",
                ORCHESTRATOR,
                "Try bypassing integration failure",
                [before["plan_ref"]],
                repair_tasks=repair,
            )
    assert harness.run["work_revision"] == before["work_revision"]
    analyst = Actor(id="conflict-reviewer", role="failure-analyst")
    executor.classify(
        harness.run_id,
        failure_id,
        "integration",
        analyst,
        "Inspect retained conflict",
        failure["evidence"],
    )
    workspace = Path(operation["workspace"])
    git = Worktrees(Path(execution(failed)["repository"]))
    assert git._git(workspace, "ls-files", "--unmerged")
    (workspace / "README").write_text("Resolved both contributors\n")
    git._git(workspace, "add", "README")
    git._git(workspace, "commit", "-m", "Resolve overlapping task outputs")
    resolved_head = git._git(workspace, "rev-parse", "HEAD").strip()
    changed = harness.evidence("Committed a reviewed combined README in the retained worktree")
    executor.retry(
        harness.run_id,
        failure_id,
        "Resolve merge conflict",
        ORCHESTRATOR,
        "Authorize reviewed integration repair",
        [changed],
    )
    with pytest.raises(CoreError, match="RETRY_ROUTE_BLOCKED"):
        harness.runtime.transition(
            harness.run_id,
            "execution",
            ORCHESTRATOR,
            "Try execution instead of authorized integration",
            [changed],
            repair_tasks=["T001"],
        )
    harness.move("integration")
    result = integrate(executor, harness.run_id, INTEGRATOR, "Accept committed resolution")
    successful = [i for i in execution(result)["integrations"].values() if i["phase"] == "success"]
    assert len(successful) == 1
    assert successful[0]["workspace"] == str(workspace)
    git._git(workspace, "merge-base", "--is-ancestor", resolved_head, successful[0]["commit"])
    assert result["gates"]["integration"]["status"] == "pass"
    assert (workspace / "README").read_text() == "Resolved both contributors\n"


def test_conflicting_dependency_parents_persist_failure_without_launch(tmp_path: Path):
    harness, executor, spec = conflicting_run(tmp_path, dependent=True)
    sentinel = tmp_path / "child-was-launched"
    spec["commands"]["T003"]["argv"] = [
        sys.executable,
        "-c",
        f"from pathlib import Path; Path({str(sentinel)!r}).write_text('launched')",
    ]
    failed = executor.run(harness.run_id, spec, ORCHESTRATOR, "Prepare conflicting parent base")
    assert failed["state"] == "failure_triage"
    assert failed["task_status"] == {"T001": "success", "T002": "success", "T003": "failed"}
    state = execution(harness.run)
    child = state["attempts"][state["latest"]["T003"]]
    assert child["phase"] == "failed"
    assert state["failures"][child["failure"]]["code"] == "DEPENDENCY_CONFLICT"
    outcome = json.loads(harness.store.path(harness.run_id, child["outcome_ref"]).read_text())
    assert outcome["code"] == "DEPENDENCY_CONFLICT"
    assert not sentinel.exists()
    assert not Path(child["workspace"]).exists()


def test_crash_after_merge_reuses_reserved_operation_and_git_head(tmp_path: Path, monkeypatch):
    harness, executor, repository = setup_run(tmp_path)
    executor.run(
        harness.run_id,
        specification({n: write_command(n) for n in ("T001", "T002", "T003")}),
        ORCHESTRATOR,
        "Produce mergeable outputs",
    )
    harness.move("integration")
    real_combine = Worktrees.combine
    merged = {}

    def merge_then_crash(self, path, branch, base, commits):
        merged["head"] = real_combine(self, path, branch, base, commits)
        raise OSError("Injected crash after Git committed the merge")

    with monkeypatch.context() as patch:
        patch.setattr(Worktrees, "combine", merge_then_crash)
        with pytest.raises(OSError, match="Injected crash"):
            integrate(executor, harness.run_id, INTEGRATOR, "Crash after actual merge")
    reserved = next(iter(execution(harness.run)["integrations"].values()))
    assert reserved["phase"] == "reserved"
    workspace = Path(reserved["workspace"])
    assert Worktrees(repository)._git(workspace, "rev-parse", "HEAD").strip() == merged["head"]
    result = integrate(executor, harness.run_id, INTEGRATOR, "Resume journaled integration")
    operations = execution(result)["integrations"]
    assert list(operations) == [reserved["id"]]
    assert operations[reserved["id"]]["workspace"] == str(workspace)
    assert operations[reserved["id"]]["commit"] == merged["head"]
    assert result["gates"]["integration"]["status"] == "pass"


def wait_for(predicate, message: str, seconds: float = 12):
    deadline = time.monotonic() + seconds
    while not predicate():
        if time.monotonic() > deadline:
            pytest.fail(message)
        time.sleep(0.02)


def test_killed_dispatcher_worker_holds_lease_until_durable_outcome(tmp_path: Path):
    harness, executor, _ = setup_run(tmp_path)
    marker, release = tmp_path / "worker-started", tmp_path / "worker-release"
    source = f"""
import time
from pathlib import Path
marker = Path({str(marker)!r})
with marker.open('a') as stream:
    stream.write('started\\n')
deadline = time.monotonic() + 12
while not Path({str(release)!r}).exists():
    if time.monotonic() > deadline:
        raise RuntimeError('test release deadline exceeded')
    time.sleep(0.02)
Path('T001.txt').write_text('completed once')
"""
    spec = specification(
        {"T001": source, "T002": write_command("T002"), "T003": write_command("T003")}
    )
    spec["max_workers"] = 1
    spec_path = tmp_path / "spec.json"
    spec_path.write_text(json.dumps(spec))
    environment = os.environ.copy()
    environment["PYTHONPATH"] = str(Path(__file__).resolve().parents[2] / "src")
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "codex_orchestrator",
            "--runs-dir",
            str(harness.store.root),
            "execution",
            "run",
            harness.run_id,
            str(spec_path),
            "--actor-id",
            ORCHESTRATOR["id"],
            "--reason",
            "Test dispatch process death",
        ],
        env=environment,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        wait_for(marker.exists, "Dispatcher worker did not start")
        process.kill()
        process.wait(timeout=5)
        with pytest.raises(CoreError, match="EXECUTION_BUSY"):
            executor.recover(harness.run_id, ORCHESTRATOR, "Reject stealing orphan worker lease")
        release.write_text("complete")
        attempt = next(iter(execution(harness.run)["attempts"].values()))
        outcome_path = harness.store.path(harness.run_id, f"outcomes/{attempt['id']}.json")
        wait_for(outcome_path.exists, "Orphan worker failed to write durable outcome")
        recovered = None
        deadline = time.monotonic() + 5
        while recovered is None:
            try:
                recovered = executor.recover(harness.run_id, ORCHESTRATOR, "Ingest orphan outcome")
            except CoreError as error:
                if error.code != "EXECUTION_BUSY" or time.monotonic() > deadline:
                    raise
                time.sleep(0.02)
        assert recovered["task_status"] == {"T001": "success", "T002": "pending", "T003": "pending"}
        assert len(execution(recovered)["attempts"]) == 1
        assert marker.read_text() == "started\n"
        again = executor.recover(harness.run_id, ORCHESTRATOR, "Idempotent second recovery")
        assert len(execution(again)["attempts"]) == 1
        assert marker.read_text() == "started\n"
    finally:
        release.write_text("complete")
        if process.poll() is None:
            process.kill()
        process.communicate(timeout=20)
