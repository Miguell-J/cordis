"""Read-only metadata projections from real persisted runs, with bounded disclosures."""

import argparse
import hashlib
import json
import os
from pathlib import Path

import pytest

from cordis.core.errors import CoreError
from cordis.observability import commands
from cordis.observability.snapshot import export, snapshot
from tests.helpers import RunHarness, plan


def tree(root: Path) -> dict[str, str]:
    return {
        str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in root.rglob("*")
        if path.is_file()
    }


def test_actual_store_export_is_read_only_and_excludes_prose(tmp_path: Path) -> None:
    document = plan()
    document["goal"] = "SECRET_GOAL_CANARY"
    harness = RunHarness(tmp_path, document)
    harness.to_execution()
    harness.evidence("SECRET_ARTIFACT_CANARY")
    before = tree(harness.store.root)
    projection = export(harness.store.root, tmp_path / "observations")
    assert tree(harness.store.root) == before
    encoded = json.dumps(projection)
    assert "SECRET_" not in encoded
    run = projection["runs"][0]
    assert run["available"] and run["state"] == "execution"
    assert run["tasks"][0]["status"] == "pending"
    assert run["usage"]["cost_usd"] is None
    assert all(item["verification"] == "registration_only" for item in run["evidence"])
    assert json.loads((tmp_path / "observations/snapshot.json").read_text()) == projection


@pytest.mark.skipif(os.name != "posix", reason="POSIX shared writer fence")
def test_busy_writer_yields_unknown_without_touching_store(tmp_path: Path) -> None:
    import fcntl

    harness = RunHarness(tmp_path)
    path = harness.store.path(harness.run_id, ".writer-lock")
    with path.open("a+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        before = tree(harness.store.root)
        run = snapshot(harness.store.root)["runs"][0]
        assert not run["available"] and run["error"] == "RUN_BUSY"
        assert run["plan_revision"] is None and run["work_revision"] is None
        assert tree(harness.store.root) == before


@pytest.mark.parametrize("defect", ["corrupt", "oversized", "symlink"])
def test_bad_run_does_not_hide_other_runs(tmp_path: Path, defect: str) -> None:
    harness = RunHarness(tmp_path, plan("healthy-run"))
    bad = harness.store.root / "bad-run"
    bad.mkdir()
    path = bad / "run.json"
    if defect == "corrupt":
        path.write_text('{"schema_version":"wrong"}')
    elif defect == "oversized":
        path.write_bytes(b" " * (16 * 1024 * 1024 + 1))
    else:
        bad.rmdir()
        bad.symlink_to(harness.store.root / "healthy-run", target_is_directory=True)
    results = {item["run_id"]: item for item in snapshot(harness.store.root)["runs"]}
    assert results["healthy-run"]["available"]
    assert not results["bad-run"]["available"]


def test_export_limits_and_path_boundaries(tmp_path: Path) -> None:
    harness = RunHarness(tmp_path, plan("first-run"))
    RunHarness(tmp_path, plan("second-run"))
    result = snapshot(harness.store.root, limit=1)
    assert result["total_runs"] == 2 and result["exported_runs"] == 1 and result["truncated"]
    for output in (harness.store.root, harness.store.root / "metadata", tmp_path):
        with pytest.raises(CoreError, match="OBSERVATION_OUTPUT"):
            export(harness.store.root, output)
    with pytest.raises(CoreError, match="OBSERVATION_LIMIT"):
        snapshot(harness.store.root, limit=51)
    with pytest.raises(CoreError, match="INVALID_RUN_ID"):
        snapshot(harness.store.root, ["../escape"])


def test_missing_explicit_run_is_unknown_not_revision_zero(tmp_path: Path) -> None:
    run = snapshot(tmp_path / "missing", ["missing-run"])["runs"][0]
    assert not run["available"] and run["state"] is None
    assert run["plan_revision"] is None and run["usage"]["duration_ms"] is None


def test_legacy_marker_is_busy_until_explicit_recovery(tmp_path: Path) -> None:
    harness = RunHarness(tmp_path)
    harness.store.path(harness.run_id, ".lock").write_text("legacy or unknown owner")
    before = tree(harness.store.root)
    run = snapshot(harness.store.root)["runs"][0]
    assert not run["available"] and run["error"] == "RUN_BUSY"
    assert tree(harness.store.root) == before


def test_export_never_reads_arbitrary_artifact_contents(tmp_path: Path, monkeypatch) -> None:
    import cordis.observability.snapshot as module

    harness = RunHarness(tmp_path)
    reference = harness.evidence("secret blob")
    original = module._read

    def guarded(path, limit=module.MAX_BYTES):
        assert path != harness.store.path(harness.run_id, reference)
        return original(path, limit)

    monkeypatch.setattr(module, "_read", guarded)
    assert module.snapshot(harness.store.root)["runs"][0]["available"]


def test_watch_interrupt_and_interval_validation(tmp_path: Path, monkeypatch, capsys) -> None:
    args = argparse.Namespace(
        runs_dir=tmp_path / "runs",
        output_dir=tmp_path / "export",
        run_ids=None,
        limit=20,
        interval=0.2,
        watch=True,
    )

    def stop(_):
        raise KeyboardInterrupt

    monkeypatch.setattr(commands.time, "sleep", stop)
    assert commands.export_command(args)["stopped"]
    assert json.loads(capsys.readouterr().out)["exported_runs"] == 0
    args.interval = float("nan")
    with pytest.raises(CoreError, match="OBSERVATION_INTERVAL"):
        commands.export_command(args)


def test_observed_delivery_usage_is_exported_without_provider_output(tmp_path: Path, monkeypatch):
    from cordis.providers.tasks import AgentTasks
    from tests.helpers import ORCHESTRATOR
    from tests.unit.test_delivery import prepare

    harness, _, _, _, spec = prepare(tmp_path, monkeypatch)
    AgentTasks(harness.runtime).run(harness.run_id, spec, ORCHESTRATOR, "Snapshot fixture")
    run = snapshot(harness.store.root)["runs"][0]
    assert run["available"], run["error"]
    assert run["attempts"][0]["provider"] == "codex"
    assert run["usage"]["input_tokens"] == 8 and run["usage"]["output_tokens"] == 12
    assert run["usage"]["cost_usd"] is None
    encoded = json.dumps(run)
    assert "actual frozen assertion passed" not in encoded and "VALUE = 42" not in encoded
