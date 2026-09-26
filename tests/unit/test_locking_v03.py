import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from codex_orchestrator.core.errors import CoreError
from codex_orchestrator.locking import exclusive_lock, process_alive, process_identity
from tests.helpers import ORCHESTRATOR, RunHarness


def test_identity_detects_pid_reuse_and_unknown_host() -> None:
    identity = process_identity()
    assert process_alive(identity) is True
    assert process_alive({**identity, "start": "different"}) is False
    assert process_alive({**identity, "host": "not-this-host"}) is None


def test_lock_released_after_process_crash(tmp_path: Path) -> None:
    path = tmp_path / ".writer-lock"
    source = (
        "import os; from pathlib import Path; "
        "from codex_orchestrator.locking import exclusive_lock; "
        f"guard=exclusive_lock(Path({str(path)!r})); guard.__enter__(); os._exit(7)"
    )
    result = subprocess.run([sys.executable, "-c", source], check=False)
    assert result.returncode == 7
    with exclusive_lock(path):
        assert path.exists()


def test_current_marker_cannot_be_stolen(harness: RunHarness) -> None:
    marker = harness.store.path(harness.run_id, ".lock")
    marker.write_text(json.dumps(process_identity()))
    with pytest.raises(CoreError, match="RUN_BUSY"):
        harness.store.load(harness.run_id)
    marker.unlink()


def test_dead_modern_marker_recovers_automatically(harness: RunHarness) -> None:
    marker = harness.store.path(harness.run_id, ".lock")
    marker.write_text(json.dumps({**process_identity(), "start": "old-start"}))
    assert harness.store.load(harness.run_id)["run_id"] == harness.run_id
    assert not marker.exists()


def test_legacy_live_marker_requires_inspection(harness: RunHarness) -> None:
    marker = harness.store.path(harness.run_id, ".lock")
    marker.write_text(f"pid={os.getpid()}\n")
    with pytest.raises(CoreError, match="RUN_BUSY"):
        harness.store.recover_lock(harness.run_id, ORCHESTRATOR, "Inspect legacy writer")
    marker.unlink()


def test_explicit_dead_legacy_recovery_records_event(harness: RunHarness) -> None:
    child = subprocess.Popen([sys.executable, "-c", "pass"])
    child.wait()
    marker = harness.store.path(harness.run_id, ".lock")
    marker.write_text(f"pid={child.pid}\n")
    with pytest.raises(CoreError, match="RUN_BUSY"):
        harness.store.load(harness.run_id)
    run = harness.store.recover_lock(harness.run_id, ORCHESTRATOR, "Writer exit verified")
    assert run["history"][-1]["kind"] == "lock_recovered"
    assert not marker.exists()


def test_lock_inode_persists_across_transactions(harness: RunHarness) -> None:
    path = harness.store.path(harness.run_id, ".writer-lock")
    before = path.stat().st_ino
    harness.store.load(harness.run_id)
    assert path.stat().st_ino == before


def test_migrate_preserves_validated_history_and_evidence(harness: RunHarness) -> None:
    run = harness.run
    run["schema_version"] = "0.2"
    run.pop("execution", None)
    harness.store._commit(run)
    migrated = harness.store.migrate(harness.run_id, ORCHESTRATOR, "Upgrade local run")
    assert migrated["schema_version"] == "0.3"
    assert migrated["execution"] is None
    assert migrated["history"][:-1] == run["history"]
    assert migrated["evidence"] == run["evidence"]
    assert migrated["history"][-1]["kind"] == "migrated"
    assert harness.store.load(harness.run_id) == migrated
    with pytest.raises(CoreError, match="MIGRATION_INVALID"):
        harness.store.migrate(harness.run_id, ORCHESTRATOR, "Duplicate migration")


def test_migration_refuses_invalid_legacy_snapshot(harness: RunHarness) -> None:
    path = harness.store.path(harness.run_id, "run.json")
    original = json.loads(path.read_text())
    original["schema_version"] = "0.2"
    original.pop("execution", None)
    original["status"] = "completed"
    path.write_text(json.dumps(original))
    before = path.read_bytes()
    with pytest.raises(CoreError, match="STATE_CORRUPT"):
        harness.store.migrate(harness.run_id, ORCHESTRATOR, "Invalid migration")
    assert path.read_bytes() == before
