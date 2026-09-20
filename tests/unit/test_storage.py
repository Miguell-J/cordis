"""Persistence integrity, transactional rejection and path boundaries."""

import json
from copy import deepcopy
from pathlib import Path

import pytest

from codex_orchestrator.application import Runtime
from codex_orchestrator.core.contracts import MAX_JSON_BYTES, canonical_json
from codex_orchestrator.core.errors import CoreError
from codex_orchestrator.storage import RunStore
from tests.helpers import ORCHESTRATOR, RunHarness, plan


def test_run_layout_and_projections_recover_from_authoritative_snapshot(
    harness: RunHarness,
) -> None:
    harness.to_execution()
    harness.complete_task("T001")
    expected = harness.run
    directory = harness.store.directory(harness.run_id)
    assert all(
        (directory / name).is_dir()
        for name in ("tasks", "evidence", "artifacts", "validation", "audit")
    )
    (directory / "plan.json").write_text("broken projection", encoding="utf-8")
    (directory / "events.jsonl").unlink()
    actual = RunStore(harness.store.root).load(harness.run_id)
    assert actual == expected
    assert json.loads((directory / "plan.json").read_text()) == expected["plan"]
    events = [json.loads(line) for line in (directory / "events.jsonl").read_text().splitlines()]
    assert events == expected["history"]


def test_same_persisted_state_has_same_deterministic_evaluation(harness: RunHarness) -> None:
    harness.to_execution()
    expected = harness.runtime.inspect(harness.run_id)
    independent = Runtime(RunStore(harness.store.root))
    assert independent.inspect(harness.run_id) == expected
    assert independent.inspect(harness.run_id) == expected


@pytest.mark.parametrize("mutation", ["missing", "corrupt", "symlink"])
def test_missing_corrupt_or_symlink_evidence_fails_closed(
    harness: RunHarness,
    mutation: str,
) -> None:
    reference = harness.evidence("Recorded test output\n")
    path = harness.store.path(harness.run_id, reference)
    if mutation == "corrupt":
        path.write_text("Altered test output\n", encoding="utf-8")
        code = "EVIDENCE_CORRUPT"
    elif mutation == "missing":
        path.unlink()
        code = "ARTIFACT_INVALID"
    else:
        target = harness.root / "external-evidence.txt"
        target.write_text("Recorded test output\n", encoding="utf-8")
        path.unlink()
        path.symlink_to(target)
        code = "PATH_UNSAFE"
    with pytest.raises(CoreError, match=code):
        harness.store.load(harness.run_id)
    assert not (harness.store.directory(harness.run_id) / ".lock").exists()


def test_evidence_import_rejects_symlink_source(harness: RunHarness) -> None:
    source = harness.root / "source.txt"
    source.write_text("External data", encoding="utf-8")
    link = harness.root / "source-link.txt"
    link.symlink_to(source)
    before = harness.run
    with pytest.raises(CoreError, match="ARTIFACT_INVALID"):
        harness.runtime.import_evidence(harness.run_id, link, ORCHESTRATOR, "Import symlink")
    assert harness.run == before


@pytest.mark.parametrize(
    "reference",
    ["../outside", "/etc/passwd", "evidence/../run.json", "evidence\\outside", "./run.json"],
)
def test_artifact_paths_cannot_escape_managed_directory(
    harness: RunHarness, reference: str
) -> None:
    with pytest.raises(CoreError, match="PATH_UNSAFE"):
        harness.store.path(harness.run_id, reference)


@pytest.mark.parametrize("run_id", ["../escape", "nested/run", ".", "", "x" * 129])
def test_run_id_cannot_escape_root_or_exceed_limit(tmp_path: Path, run_id: str) -> None:
    with pytest.raises(CoreError, match="RUN_ID_INVALID|SCHEMA_INVALID"):
        RunStore(tmp_path / ".runs").create(plan(run_id), "software", ORCHESTRATOR["id"])


def test_run_root_and_managed_folders_cannot_be_symlinks(harness: RunHarness) -> None:
    root_link = harness.root / "runs-link"
    root_link.symlink_to(harness.store.root, target_is_directory=True)
    with pytest.raises(CoreError, match="PATH_UNSAFE"):
        RunStore(root_link)
    evidence = harness.store.directory(harness.run_id) / "evidence"
    evidence.rmdir()
    evidence.symlink_to(harness.root, target_is_directory=True)
    with pytest.raises(CoreError, match="PATH_UNSAFE"):
        harness.evidence("Must not write through a directory symlink")


def test_second_writer_fails_without_waiting_and_releases_lock(harness: RunHarness) -> None:
    with harness.store.locked(harness.run_id), pytest.raises(CoreError, match="RUN_BUSY"):
        RunStore(harness.store.root).load(harness.run_id)
    assert harness.run["state"] == "start"


def test_exception_in_edit_keeps_previous_snapshot_and_releases_lock(harness: RunHarness) -> None:
    before = harness.run
    with (
        pytest.raises(ValueError, match="abort transaction"),
        harness.store.edit(harness.run_id) as run,
    ):
        run["goal"] = "Uncommitted mutation"
        raise ValueError("abort transaction")
    assert harness.run == before


def test_duplicate_run_is_not_overwritten(harness: RunHarness) -> None:
    before = harness.run
    with pytest.raises(CoreError, match="RUN_EXISTS"):
        harness.store.create(before["plan"], "software", ORCHESTRATOR["id"])
    assert harness.run == before


def test_oversized_snapshot_rejected_before_commit(harness: RunHarness) -> None:
    before = harness.run
    with pytest.raises(CoreError, match="RUN_TOO_LARGE"):
        harness.runtime.transition(
            harness.run_id,
            "intake",
            ORCHESTRATOR,
            "x" * MAX_JSON_BYTES,
            [before["plan_ref"]],
        )
    assert RunStore(harness.store.root).load(harness.run_id) == before


@pytest.mark.parametrize(
    "corruption", ["status", "history", "plan", "gates", "task_success_without_result"]
)
def test_corrupt_authoritative_state_is_rejected(harness: RunHarness, corruption: str) -> None:
    document = deepcopy(harness.run)
    if corruption == "status":
        document["status"] = "completed"
    elif corruption == "history":
        document["history"][0]["sequence"] = 9
    elif corruption == "plan":
        document["plan"]["tasks"][0]["goal"] = "Mutated accepted contract"
    elif corruption == "gates":
        document["completed_gates"] = ["plan_audit"]
    else:
        document["task_status"]["T001"] = "success"
    path = harness.store.directory(harness.run_id) / "run.json"
    path.write_bytes(canonical_json(document))
    with pytest.raises(CoreError, match="STATE_CORRUPT"):
        harness.store.load(harness.run_id)


def test_success_result_status_must_match_persisted_task(harness: RunHarness) -> None:
    harness.to_execution()
    harness.complete_task("T001")
    document = harness.run
    document["task_status"]["T001"] = "failed"
    (harness.store.directory(harness.run_id) / "run.json").write_bytes(canonical_json(document))
    with pytest.raises(CoreError, match="STATE_CORRUPT"):
        harness.store.load(harness.run_id)


def test_timestamp_format_is_actually_enforced(harness: RunHarness) -> None:
    document = harness.run
    document["created_at"] = "2026-02-30T10:00:00Z"
    path = harness.store.directory(harness.run_id) / "run.json"
    path.write_bytes(canonical_json(document))
    with pytest.raises(CoreError, match="SCHEMA_INVALID.*date-time"):
        harness.store.load(harness.run_id)


def test_failed_snapshot_replace_preserves_previous_commit(
    harness: RunHarness, monkeypatch: pytest.MonkeyPatch
) -> None:
    import os

    before = harness.run
    original = os.replace

    def fail_snapshot(source: object, destination: Path) -> None:
        if destination.name == "run.json":
            raise OSError("injected write failure before commit")
        original(source, destination)

    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", fail_snapshot)
        with pytest.raises(OSError, match="injected write failure"):
            harness.move("intake")
    assert harness.run == before


def test_projection_failure_after_commit_is_repaired_on_reload(
    harness: RunHarness, monkeypatch: pytest.MonkeyPatch
) -> None:
    import os

    original = os.replace
    plan_ref = harness.run["plan_ref"]

    def fail_projection(source: object, destination: Path) -> None:
        if destination.name == "events.jsonl":
            raise OSError("injected projection failure after commit")
        original(source, destination)

    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", fail_projection)
        with pytest.raises(OSError, match="injected projection failure"):
            harness.runtime.transition(
                harness.run_id, "intake", ORCHESTRATOR, "Injected I/O scenario", [plan_ref]
            )
    assert harness.run["state"] == "intake"
    event_file = harness.store.directory(harness.run_id) / "events.jsonl"
    assert json.loads(event_file.read_text().splitlines()[-1])["to_state"] == "intake"
