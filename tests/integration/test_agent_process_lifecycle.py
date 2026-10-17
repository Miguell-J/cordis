"""Real subprocess proofs for task context, group cleanup and immediate-CLI leases."""

import json
import os
import signal
import subprocess
import sys
import time
from contextlib import suppress
from pathlib import Path

import pytest

from cordis.core.errors import CoreError
from cordis.execution.process import worker
from cordis.execution.service import execution
from cordis.providers.base import AgentExecution, validate_request
from cordis.providers.codex import CodexProvider
from tests.helpers import ORCHESTRATOR
from tests.integration.test_execution_v03 import setup_run, specification, write_command
from tests.integration.test_recovery_edges_v03 import wait_for

pytestmark = pytest.mark.skipif(os.name != "posix", reason="Managed execution uses POSIX leases")


def environment() -> dict[str, str]:
    values = dict(os.environ)
    values["PYTHONPATH"] = str(Path(__file__).resolve().parents[2] / "src")
    values["CORDIS_AGENT_DEPTH"] = "0"
    return values


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    status = Path(f"/proc/{pid}/stat")
    # Orphans may briefly remain as zombies under a container's init process.
    return not status.exists() or status.read_text().split(") ", 1)[1].split()[0] != "Z"


def test_context_binds_exact_stored_attempt_and_overrides_inherited_spoofs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    harness, executor, _ = setup_run(tmp_path)
    monkeypatch.setenv("CORDIS_TASK_CONTEXT_FILE", "/nonexistent/spoof-context")
    monkeypatch.setenv("CORDIS_EXECUTION_LEASE_FD", "999999")
    commands = {}
    for name in ("T001", "T002", "T003"):
        commands[name] = f"""
import json, os
from pathlib import Path
context_path = Path(os.environ['CORDIS_TASK_CONTEXT_FILE'])
context = json.loads(context_path.read_text())
assert context_path.is_absolute()
assert context['task_id'] == {name!r}
assert context['workspace'] == str(Path.cwd())
os.fstat(int(os.environ['CORDIS_EXECUTION_LEASE_FD']))
Path({name + ".txt"!r}).write_text(context['attempt_id'])
"""
    result = executor.run(harness.run_id, specification(commands), ORCHESTRATOR, "Bind contexts")
    assert set(result["task_status"].values()) == {"success"}
    for attempt in execution(result)["attempts"].values():
        context_path = harness.store.path(harness.run_id, f"outcomes/{attempt['id']}.context.json")
        assert json.loads(context_path.read_text()) == {
            "schema_version": "1",
            "run_id": harness.run_id,
            "task_id": attempt["task_id"],
            "attempt_id": attempt["id"],
            "actor": result["task_actors"][attempt["task_id"]],
            "plan_ref": result["plan_ref"],
            "plan_revision": attempt["plan_revision"],
            "work_revision": attempt["work_revision"],
            "base": attempt["base"],
            "workspace": attempt["workspace"],
            "task": next(t for t in result["plan"]["tasks"] if t["id"] == attempt["task_id"]),
        }


def test_legacy_worker_removes_inherited_managed_interface(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CORDIS_TASK_CONTEXT_FILE", "/spoof")
    monkeypatch.setenv("CORDIS_EXECUTION_LEASE_FD", "999999")
    spec_path, receipt = tmp_path / "spec.json", tmp_path / "receipt.json"
    spec_path.write_text(
        json.dumps(
            {
                "argv": [
                    sys.executable,
                    "-c",
                    "import os; "
                    "assert 'CORDIS_TASK_CONTEXT_FILE' not in os.environ; "
                    "assert 'CORDIS_EXECUTION_LEASE_FD' not in os.environ; print('legacy')",
                ],
                "timeout_seconds": 3,
            }
        )
    )
    with (tmp_path / "lease").open("wb") as lease:
        worker(spec_path, tmp_path, receipt, lease.fileno())
    outcome = json.loads(receipt.read_text())
    assert outcome["code"] == "PROCESS_EXIT" and outcome["exit_code"] == 0
    assert outcome["output"] == "legacy\n"


def test_launch_rejects_forged_attempt_before_any_worktree_side_effect(tmp_path: Path) -> None:
    harness, executor, repository = setup_run(tmp_path)
    spec = specification({name: write_command(name) for name in ("T001", "T002", "T003")})
    with executor.lease(harness.run_id) as descriptor:
        attempt = executor._reserve(harness.run_id, "T001", spec, ORCHESTRATOR)
        attempt["work_revision"] += 1
        with pytest.raises(CoreError, match="EXECUTION_CONTEXT_INVALID"):
            executor._launch(harness.run_id, attempt, descriptor, str(repository))
        assert not Path(attempt["workspace"]).exists()
        assert not harness.store.path(
            harness.run_id, f"outcomes/{attempt['id']}.context.json"
        ).exists()


def test_managed_provider_rejects_invalid_descriptor_before_launch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    context = tmp_path / "context.json"
    context.write_text("{}")
    monkeypatch.setenv("CORDIS_AGENT_DEPTH", "0")
    monkeypatch.setenv("CORDIS_TASK_CONTEXT_FILE", str(context))
    monkeypatch.setenv("CORDIS_EXECUTION_LEASE_FD", "999999")
    with pytest.raises(CoreError, match="AGENT_MANAGED_CONTEXT"):
        validate_request(
            CodexProvider(),
            AgentExecution("inspect", tmp_path, delegated=True, managed_lease_fd=999999),
        )


def wrapper_script(tmp_path: Path, provider_script: Path, *, timeout: float) -> Path:
    wrapper = tmp_path / "trusted_worker.py"
    wrapper.write_text(f"""
import asyncio, json, os, sys
from pathlib import Path
from cordis.core.errors import CoreError
from cordis.providers.base import AgentExecution
from cordis.providers.codex import CodexProvider
from cordis.providers.service import Providers
Path({str(tmp_path / "wrapper.json")!r}).write_text(json.dumps({{
    'pid': os.getpid(), 'supervisor': os.getppid(), 'group': os.getpgrp()
}}))
async def run():
    try:
        await Providers([CodexProvider((sys.executable, {str(provider_script)!r}))]).run(
            AgentExecution('inspect', Path.cwd(), timeout_seconds={timeout!r},
                           delegated=True,
                           managed_lease_fd=int(os.environ['CORDIS_EXECUTION_LEASE_FD'])),
            preferred='codex')
    except CoreError as error:
        print(error.code, flush=True)
        return 7
    return 0
sys.exit(asyncio.run(run()))
""")
    return wrapper


@pytest.mark.parametrize("failure", ["provider-timeout", "wrapper-exit", "supervisor-timeout"])
def test_supervisor_cleans_non_detached_provider_grandchildren(
    tmp_path: Path, failure: str
) -> None:
    metadata = tmp_path / "provider.json"
    provider = tmp_path / "provider.py"
    provider.write_text(f"""
import json, os, subprocess, sys, time
from pathlib import Path
child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])
Path({str(metadata)!r}).write_text(json.dumps({{
    'pid': os.getpid(), 'grandchild': child.pid, 'group': os.getpgrp(),
    'lease': os.fstat(int(os.environ['CORDIS_EXECUTION_LEASE_FD'])).st_ino,
    'context': os.environ['CORDIS_TASK_CONTEXT_FILE']
}}))
sys.stdin.read()
{'print("invalid-json", flush=True)' if failure == "wrapper-exit" else "time.sleep(30)"}
""")
    wrapper = wrapper_script(
        tmp_path, provider, timeout=0.25 if failure == "provider-timeout" else 20
    )
    context = tmp_path / "context.json"
    context.write_text("{}")
    spec_path, receipt = tmp_path / "spec.json", tmp_path / "receipt.json"
    spec_path.write_text(
        json.dumps(
            {
                "argv": [sys.executable, str(wrapper)],
                "timeout_seconds": 0.7 if failure == "supervisor-timeout" else 10,
            }
        )
    )
    with (tmp_path / "lease").open("wb") as lease:
        started = time.monotonic()
        completed = subprocess.run(
            [
                sys.executable,
                "-m",
                "cordis.execution.process",
                str(spec_path),
                str(tmp_path),
                str(receipt),
                str(lease.fileno()),
                str(context),
            ],
            pass_fds=(lease.fileno(),),
            env=environment(),
            timeout=12,
            check=False,
        )
        assert completed.returncode == 0
        assert time.monotonic() - started < 8
        details = json.loads(metadata.read_text())
        assert details["lease"] == os.fstat(lease.fileno()).st_ino
    trusted = json.loads((tmp_path / "wrapper.json").read_text())
    assert details["group"] == trusted["pid"] == trusted["group"]
    assert details["context"] == str(context)
    for pid in (details["pid"], details["grandchild"]):
        wait_for(lambda pid=pid: not alive(pid), "Managed process survived supervisor cleanup")
    outcome = json.loads(receipt.read_text())
    if failure == "supervisor-timeout":
        assert outcome["code"] == "CALL_TIMEOUT"
    else:
        assert outcome["code"] == "PROCESS_EXIT" and outcome["exit_code"] == 7
        assert ("AGENT_TIMEOUT" if failure == "provider-timeout" else "AGENT_PROTOCOL") in outcome[
            "output"
        ]


def test_immediate_cli_retains_lease_after_both_wrappers_die_and_recovery_never_relaunches(
    tmp_path: Path,
) -> None:
    harness, executor, _ = setup_run(tmp_path)
    metadata, release, launches = (
        tmp_path / name for name in ("provider.json", "release", "launches")
    )
    provider = tmp_path / "provider.py"
    provider.write_text(f"""
import json, os, sys, time
from pathlib import Path
with Path({str(launches)!r}).open('a') as output:
    output.write('launched\\n')
Path({str(metadata)!r}).write_text(json.dumps({{'pid': os.getpid()}}))
deadline = time.monotonic() + 15
while not Path({str(release)!r}).exists() and time.monotonic() < deadline:
    time.sleep(0.02)
""")
    wrapper = wrapper_script(tmp_path, provider, timeout=20)
    spec = specification({name: write_command(name) for name in ("T001", "T002", "T003")})
    spec["max_workers"] = 1
    spec["commands"]["T001"]["argv"] = [sys.executable, str(wrapper)]
    spec_path = tmp_path / "spec.json"
    spec_path.write_text(json.dumps(spec))
    dispatcher = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "cordis",
            "--runs-dir",
            str(harness.store.root),
            "execution",
            "run",
            harness.run_id,
            str(spec_path),
            "--actor-id",
            ORCHESTRATOR["id"],
            "--reason",
            "Exercise immediate CLI lease",
        ],
        env=environment(),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    details: dict[str, int] = {}
    trusted: dict[str, int] = {}
    try:
        wait_for(metadata.exists, "Managed provider never started")
        details = json.loads(metadata.read_text())
        trusted = json.loads((tmp_path / "wrapper.json").read_text())
        dispatcher.kill()
        dispatcher.wait(timeout=3)
        os.kill(trusted["supervisor"], signal.SIGKILL)
        os.kill(trusted["pid"], signal.SIGKILL)
        assert alive(details["pid"])
        with pytest.raises(CoreError, match="EXECUTION_BUSY"):
            executor.recover(
                harness.run_id, ORCHESTRATOR, "Reject recovery during live CLI effects"
            )
        release.write_text("exit")
        wait_for(lambda: not alive(details["pid"]), "Provider did not release its lease")
        recovered = executor.recover(harness.run_id, ORCHESTRATOR, "Record missing durable outcome")
        assert recovered["task_status"] == {"T001": "failed", "T002": "pending", "T003": "pending"}
        attempt = next(iter(execution(recovered)["attempts"].values()))
        assert attempt["phase"] == "interrupted"
        assert len(execution(recovered)["attempts"]) == 1
        executor.recover(harness.run_id, ORCHESTRATOR, "Repeat reconciliation only")
        assert launches.read_text() == "launched\n"
        assert len(execution(harness.run)["attempts"]) == 1
    finally:
        release.write_text("exit")
        if dispatcher.poll() is None:
            dispatcher.kill()
            dispatcher.wait(timeout=3)
        if details:
            with suppress(ProcessLookupError):
                os.kill(details["pid"], signal.SIGKILL)
        if trusted:
            with suppress(ProcessLookupError):
                os.killpg(trusted["group"], signal.SIGKILL)
