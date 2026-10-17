"""Actual-attempt binding and exclusive artifact publication, without provider calls."""

import hashlib
import os

import pytest

from cordis.core.contracts import canonical_json
from cordis.core.errors import CoreError
from cordis.providers.task_worker import check_destination, load_binding, write_proposal
from cordis.providers.tasks import freeze_job
from tests.helpers import task


@pytest.fixture
def binding(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    run = tmp_path / "run"
    outcomes = run / "outcomes"
    preparations = outcomes / "agent-jobs"
    preparations.mkdir(parents=True)
    selected = task("T001")
    selected["outputs"] = ["proposals/result.json"]
    selected["write_scope"] = ["proposals/"]
    selected["allowed_tools"] = ["agent:codex"]
    job = {
        "schema_version": "1",
        "run_id": "binding-test",
        "plan_ref": "artifacts/plan.blob",
        "plan_revision": 1,
        "work_revision": 0,
        "task": selected,
        "task_sha256": hashlib.sha256(canonical_json(selected)).hexdigest(),
        "invocation": {
            "provider": "codex",
            "output": "proposals/result.json",
            "timeout_seconds": 2,
            "delegated": True,
        },
    }
    digest = hashlib.sha256(canonical_json(job)).hexdigest()
    prepared = preparations / f"{digest}.json"
    prepared.write_bytes(canonical_json(job))
    context = {
        "schema_version": "1",
        "run_id": job["run_id"],
        "task_id": "T001",
        "attempt_id": "actual-attempt",
        "actor": {"id": "worker-actual-attempt", "role": "worker"},
        "plan_ref": job["plan_ref"],
        "plan_revision": 1,
        "work_revision": 0,
        "base": "actual-base",
        "workspace": str(workspace),
        "task": selected,
    }
    context_path = outcomes / "actual-attempt.context.json"
    context_path.write_bytes(canonical_json(context))
    descriptor = os.open(run / ".dispatch-lock", os.O_RDWR | os.O_CREAT, 0o600)
    monkeypatch.setenv("CORDIS_TASK_CONTEXT_FILE", str(context_path))
    monkeypatch.setenv("CORDIS_EXECUTION_LEASE_FD", str(descriptor))
    try:
        yield prepared, digest, context_path, job, context, workspace
    finally:
        os.close(descriptor)


def test_binding_uses_exact_actual_actor_attempt_and_revisions(binding):
    prepared, digest, _, job, context, workspace = binding
    actual_job, actual_context, descriptor = load_binding(prepared, digest, workspace)
    assert actual_job == job and actual_context == context
    assert actual_context["actor"] == {"id": "worker-actual-attempt", "role": "worker"}
    assert os.fstat(descriptor)


@pytest.mark.parametrize(
    "field,value",
    [
        ("run_id", "other-run"),
        ("work_revision", 4),
        ("task_id", "T002"),
        ("actor", {"id": "forged", "role": "orchestrator"}),
        ("actor", {"id": "forged-worker", "role": "worker"}),
        ("workspace", "/"),
        ("plan_revision", True),
        ("attempt_id", "other-attempt"),
    ],
)
def test_changed_or_malformed_actual_context_is_rejected(binding, field, value):
    prepared, digest, context_path, _, context, workspace = binding
    context[field] = value
    context_path.write_bytes(canonical_json(context))
    with pytest.raises(CoreError):
        load_binding(prepared, digest, workspace)


def test_tampered_preparation_and_noncanonical_bytes_are_rejected(binding):
    prepared, digest, _, job, _, workspace = binding
    job["invocation"]["provider"] = "claude"
    prepared.write_bytes(canonical_json(job))
    with pytest.raises(CoreError, match="AGENT_TASK_PREPARATION"):
        load_binding(prepared, digest, workspace)
    prepared.write_bytes(b" " + canonical_json(job))
    with pytest.raises(CoreError, match="canonical"):
        load_binding(prepared, digest, workspace)


def test_missing_or_foreign_execution_lease_is_rejected(binding, monkeypatch, tmp_path):
    prepared, digest, _, _, _, workspace = binding
    monkeypatch.delenv("CORDIS_EXECUTION_LEASE_FD")
    with pytest.raises(CoreError, match="AGENT_TASK_CONTEXT"):
        load_binding(prepared, digest, workspace)
    unrelated = os.open(tmp_path / "foreign-lock", os.O_RDWR | os.O_CREAT, 0o600)
    try:
        monkeypatch.setenv("CORDIS_EXECUTION_LEASE_FD", str(unrelated))
        with pytest.raises(CoreError, match="lease"):
            load_binding(prepared, digest, workspace)
    finally:
        os.close(unrelated)


def test_coordinator_symlink_is_not_a_context_document(binding):
    prepared, digest, context_path, _, _, workspace = binding
    saved = context_path.with_suffix(".saved")
    context_path.rename(saved)
    context_path.symlink_to(saved)
    with pytest.raises(CoreError, match="regular"):
        load_binding(prepared, digest, workspace)


def test_proposal_publishes_complete_bytes_once_and_never_overwrites(tmp_path):
    check_destination(tmp_path, "proposals/result.json")
    write_proposal(tmp_path, "proposals/result.json", b'{"untrusted":true}')
    with pytest.raises(CoreError, match="new file"):
        check_destination(tmp_path, "proposals/result.json")
    with pytest.raises(FileExistsError):
        write_proposal(tmp_path, "proposals/result.json", b"replacement")
    assert (tmp_path / "proposals/result.json").read_bytes() == b'{"untrusted":true}'
    assert not list((tmp_path / "proposals").glob(".cordis-*"))


def test_output_parent_symlink_or_regular_file_is_rejected(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (tmp_path / "symlink").symlink_to(outside, target_is_directory=True)
    with pytest.raises(CoreError, match="symlinks"):
        check_destination(tmp_path, "symlink/leak.json")
    with pytest.raises(OSError):
        write_proposal(tmp_path, "symlink/leak.json", b"never")
    assert not (outside / "leak.json").exists()
    (tmp_path / "file").write_text("existing")
    with pytest.raises(CoreError, match="directory"):
        check_destination(tmp_path, "file/output.json")


def test_preparation_is_immutable_and_rejects_symlinks_and_special_files(tmp_path):
    path = tmp_path / "job.json"
    freeze_job(path, b"original")
    freeze_job(path, b"original")
    with pytest.raises(CoreError, match="changed"):
        freeze_job(path, b"replacement")
    link = tmp_path / "link.json"
    link.symlink_to(path)
    with pytest.raises(OSError):
        freeze_job(link, b"original")
    fifo = tmp_path / "pipe"
    os.mkfifo(fifo)
    with pytest.raises(CoreError, match="regular"):
        freeze_job(fifo, b"never")
