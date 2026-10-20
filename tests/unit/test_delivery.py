"""Real managed delivery with controlled native CLI providers, without paid calls."""

import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from contextlib import suppress
from pathlib import Path

import pytest

from cordis.core.contracts import canonical_json
from cordis.core.errors import CoreError
from cordis.execution.integration import integrate
from cordis.execution.service import Executor, execution
from cordis.providers.delivery import apply_patch, prepare_patch, sha, validate_attempt_delivery
from cordis.providers.publication import Delivery
from cordis.providers.tasks import AgentTasks
from tests.helpers import INTEGRATOR, ORCHESTRATOR, RunHarness, plan, task

pytestmark = pytest.mark.skipif(os.name != "posix", reason="Managed POSIX delivery")

CLI = r"""
import hashlib,json,sys
from pathlib import Path
sys.stdin.read()
path=Path('number.py')
patch={'schema_version':'1','changes':[{'path':'number.py',
 'before_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'content':'VALUE = 42\n'}]}
text=json.dumps(patch)
if Path(sys.argv[0]).name=='codex':
 assert sys.argv[sys.argv.index('--sandbox')+1]=='read-only'
 events=[{'type':'item.completed','item':{'type':'agent_message','text':text}},
         {'type':'turn.completed','usage':{'input_tokens':8,'output_tokens':12}}]
else:
 assert sys.argv[sys.argv.index('--tools')+1]=='Read,Grep,Glob'
 events=[{'type':'result','subtype':'success','is_error':False,'result':text,
          'usage':{'input_tokens':8,'output_tokens':12}}]
for event in events: print(json.dumps(event),flush=True)
"""


def git(repository, *args):
    return subprocess.check_output(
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
            *args,
        ],
        text=True,
    ).strip()


def prepare(tmp_path, monkeypatch, provider="codex", check=None):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "number.py").write_text("VALUE = 0\n")
    git(repo, "init", "-q", "-b", "main")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "fixture baseline")
    base = git(repo, "rev-parse", "HEAD")
    contract = task("T001")
    contract["allowed_tools"] = ["agent:codex", "agent:claude"]
    contract["write_scope"] = ["number.py", "receipts/"]
    contract["outputs"] = ["receipts/T001.json"]
    harness = RunHarness(tmp_path, plan(tasks=[contract]))
    executor = Executor(harness.runtime)
    executor.configure(harness.run_id, repo, ORCHESTRATOR, "Bind controlled delivery fixture")
    harness.to_execution()
    directory = tmp_path / "bin"
    directory.mkdir()
    for name in ("codex", "claude"):
        executable = directory / name
        executable.write_text(f"#!{sys.executable}\n" + CLI)
        executable.chmod(0o700)
    monkeypatch.setenv("PATH", str(directory) + os.pathsep + os.environ.get("PATH", ""))
    monkeypatch.setenv("CORDIS_AGENT_DEPTH", "0")
    command = check or [
        sys.executable,
        "-B",
        "-c",
        "from number import VALUE; assert VALUE == 42; print('actual frozen assertion passed')",
    ]
    spec = {
        "schema_version": "1",
        "max_workers": 1,
        "tasks": {
            "T001": {
                "provider": provider,
                "output": "receipts/T001.json",
                "timeout_seconds": 10,
                "delegated": True,
                "delivery": {
                    "schema_version": "1",
                    "max_files": 4,
                    "max_patch_bytes": 4096,
                    "verification": [{"argv": command, "timeout_seconds": 5}],
                },
            }
        },
    }
    return harness, executor, repo, base, spec


@pytest.mark.parametrize("provider", ["codex", "claude"])
def test_real_managed_delivery_tests_receipt_and_independent_publication_gates(
    tmp_path, monkeypatch, provider
):
    harness, executor, repo, base, spec = prepare(tmp_path, monkeypatch, provider)
    result = AgentTasks(harness.runtime).run(
        harness.run_id, spec, ORCHESTRATOR, "Controlled provider delivery"
    )
    managed = execution(result)
    attempt = managed["attempts"][managed["latest"]["T001"]]
    outcome = json.loads(harness.store.path(harness.run_id, attempt["outcome_ref"]).read_text())
    assert result["task_status"]["T001"] == "success", outcome
    assert git(repo, "rev-parse", "HEAD") == base
    assert (repo / "number.py").read_text() == "VALUE = 0\n"
    receipt = json.loads((Path(attempt["workspace"]) / "receipts/T001.json").read_text())
    assert receipt["verification"][0]["output"] == "actual frozen assertion passed\n"
    assert receipt["binding"]["attempt_id"] == attempt["id"]
    assert receipt["usage"]["input_tokens"] == 8
    assert receipt["validated"] is False and receipt["completion_gate_approved"] is False
    # Ingestion runs again independently to prove the attempt-bound receipt is inspectable.
    assert validate_attempt_delivery(result, attempt, outcome) == receipt
    with pytest.raises(CoreError, match="completion gates"):
        Delivery(harness.runtime).publish(
            harness.run_id,
            repo,
            base,
            ORCHESTRATOR,
            "Rejected before real review gates",
            expected_branch="main",
        )
    harness.move("integration")
    integrate(executor, harness.run_id, INTEGRATOR, "Combine actual controlled task commit")
    harness.validate()  # Contract fixture actors, explicitly not a claim of real human review.
    harness.move("global_audit")
    harness.final_audit()
    receipt = Delivery(harness.runtime).publish(
        harness.run_id,
        repo,
        base,
        ORCHESTRATOR,
        "Explicit fixture publication after fixture reviews",
        expected_branch="main",
    )
    assert receipt["status"] == "published"
    assert (repo / "number.py").read_text() == "VALUE = 42\n"
    assert git(repo, "branch", "--show-current") == "main"
    assert (
        Delivery(harness.runtime).publish(
            harness.run_id,
            repo,
            base,
            ORCHESTRATOR,
            "Inspect idempotent completed fixture publication",
            expected_branch="main",
        )
        == receipt
    )


@pytest.mark.parametrize(
    "command",
    [
        [sys.executable, "-B", "-c", "print('failure-evidence-marker'); raise SystemExit(7)"],
        [sys.executable, "-B", "-c", "print('x' * 70000)"],
        [
            sys.executable,
            "-B",
            "-c",
            "from pathlib import Path; Path('escape.txt').write_text('unsafe')",
        ],
        [
            sys.executable,
            "-B",
            "-c",
            "from pathlib import Path; Path('number.py').write_text('tampered')",
        ],
    ],
)
def test_failed_or_unsafe_verification_cannot_succeed(tmp_path, monkeypatch, command):
    harness, _, repo, base, spec = prepare(tmp_path, monkeypatch, check=command)
    result = AgentTasks(harness.runtime).run(
        harness.run_id, spec, ORCHESTRATOR, "Reject failed or unsafe checks"
    )
    assert result["task_status"]["T001"] == "failed"
    attempt = next(iter(execution(result)["attempts"].values()))
    assert attempt["commit"] is None
    assert git(repo, "rev-parse", "HEAD") == base
    if "SystemExit(7)" in command[-1]:
        outcome = json.loads(harness.store.path(harness.run_id, attempt["outcome_ref"]).read_text())
        diagnostic = json.loads(outcome["output"])["error"]["verification"]
        assert diagnostic["exit_code"] == 7
        assert "failure-evidence-marker" in diagnostic["output"]
        assert diagnostic["output_sha256"] == sha(diagnostic["output"].encode())


@pytest.mark.parametrize(
    "defect",
    [
        "outside",
        "traversal",
        "dotgit",
        "duplicate",
        "receipt",
        "stale",
        "hardlink",
        "symlink",
        "executable",
        "nontext",
    ],
)
def test_patch_preflight_rejects_all_changes_before_mutation(tmp_path, defect):
    path = tmp_path / "number.py"
    path.write_text("old")
    name = "number.py"
    if defect == "hardlink":
        os.link(path, tmp_path / "linked")
    if defect == "symlink":
        path.unlink()
        path.symlink_to(tmp_path / "elsewhere")
    if defect == "executable":
        path.chmod(0o755)
    if defect == "nontext":
        path.write_bytes(b"\xff")
    if defect == "outside":
        name = "outside.txt"
    if defect == "traversal":
        name = "../number.py"
    if defect == "dotgit":
        name = ".git/config"
    if defect == "receipt":
        name = "receipts/T001.json"
    prior = hashlib.sha256(b"old").hexdigest()
    if defect == "stale":
        prior = "0" * 64
    changes = [{"path": name, "before_sha256": prior, "content": "new"}]
    if defect == "duplicate":
        changes *= 2
    contract = task("T001")
    contract["write_scope"] = ["number.py", "receipts/"]
    with pytest.raises(CoreError):
        prepare_patch(
            tmp_path,
            contract,
            "receipts/T001.json",
            {"max_files": 4, "max_patch_bytes": 4096},
            json.dumps({"schema_version": "1", "changes": changes}),
        )
    if path.is_file() and not path.is_symlink():
        assert path.read_bytes() in {b"old", b"\xff"}


def test_preflight_and_apply_create_update_delete_and_reject_duplicate_json(tmp_path):
    contract = task("T001")
    contract["write_scope"] = ["src/"]
    (tmp_path / "src").mkdir()
    (tmp_path / "src/a").write_text("a")
    (tmp_path / "src/b").write_text("b")
    document = {
        "schema_version": "1",
        "changes": [
            {"path": "src/a", "before_sha256": sha(b"a"), "content": "updated"},
            {"path": "src/b", "before_sha256": sha(b"b"), "content": None},
            {"path": "src/c", "before_sha256": None, "content": "created"},
        ],
    }
    patch, _ = prepare_patch(
        tmp_path,
        contract,
        "receipt.json",
        {"max_files": 4, "max_patch_bytes": 4096},
        json.dumps(document),
    )
    apply_patch(tmp_path, patch)
    assert (tmp_path / "src/a").read_text() == "updated"
    assert not (tmp_path / "src/b").exists()
    assert (tmp_path / "src/c").read_text() == "created"
    with pytest.raises(CoreError):
        prepare_patch(
            tmp_path,
            contract,
            "receipt.json",
            {"max_files": 4, "max_patch_bytes": 4096},
            '{"schema_version":"1","schema_version":"1","changes":[]}',
        )


def test_prefix_collisions_reject_before_any_parent_creation(tmp_path):
    contract = task("T001")
    contract["write_scope"] = ["target/"]
    patch = {
        "schema_version": "1",
        "changes": [
            {"path": "target/new/file.txt", "before_sha256": None, "content": "first"},
            {"path": "target/new", "before_sha256": None, "content": "second"},
        ],
    }
    with pytest.raises(CoreError):
        prepare_patch(
            tmp_path,
            contract,
            "target/receipt.json",
            {"max_files": 4, "max_patch_bytes": 4096},
            json.dumps(patch),
        )
    assert not (tmp_path / "target").exists()


def test_delete_prunes_only_empty_ancestors(tmp_path):
    contract = task("T001")
    contract["write_scope"] = ["target/"]
    (tmp_path / "target/nested").mkdir(parents=True)
    (tmp_path / "target/nested/only.txt").write_text("old")
    (tmp_path / "target/retained.txt").write_text("retained")
    patch, _ = prepare_patch(
        tmp_path,
        contract,
        "receipt.json",
        {"max_files": 4, "max_patch_bytes": 4096},
        json.dumps(
            {
                "schema_version": "1",
                "changes": [
                    {
                        "path": "target/nested/only.txt",
                        "before_sha256": sha(b"old"),
                        "content": None,
                    }
                ],
            }
        ),
    )
    apply_patch(tmp_path, patch)
    assert not (tmp_path / "target/nested").exists()
    assert (tmp_path / "target/retained.txt").read_text() == "retained"


def test_ingestion_rejects_forged_context_spec_receipt_and_workspace_changes(tmp_path, monkeypatch):
    harness, _, _, _, spec = prepare(tmp_path, monkeypatch)
    result = AgentTasks(harness.runtime).run(harness.run_id, spec, ORCHESTRATOR, "Bound fixture")
    attempt = next(iter(execution(result)["attempts"].values()))
    outcome = json.loads(harness.store.path(harness.run_id, attempt["outcome_ref"]).read_text())
    workspace = Path(attempt["workspace"])
    path = workspace / "receipts/T001.json"
    original = path.read_bytes()
    for mutation in ("attempt", "revision", "test", "hash", "patch", "noncanonical"):
        receipt = json.loads(original)
        if mutation == "attempt":
            receipt["binding"]["attempt_id"] = "different"
        if mutation == "revision":
            receipt["binding"]["work_revision"] += 1
        if mutation == "test":
            receipt["verification"][0]["argv_sha256"] = "0" * 64
        if mutation == "patch":
            receipt["patch_sha256"] = "0" * 64
        if mutation == "hash":
            receipt["verification"][0]["output_sha256"] = "0" * 64
        path.write_bytes(
            json.dumps(receipt).encode() if mutation == "noncanonical" else canonical_json(receipt)
        )
        with pytest.raises(CoreError):
            validate_attempt_delivery(result, attempt, outcome)
    path.write_bytes(original)
    context = harness.store.path(harness.run_id, f"outcomes/{attempt['id']}.context.json")
    original_context = context.read_bytes()
    context.write_bytes(original_context + b" ")
    with pytest.raises(CoreError):
        validate_attempt_delivery(result, attempt, outcome)
    context.write_bytes(original_context)
    job = Path(attempt["command"]["argv"][3])
    original_job = job.read_bytes()
    job.write_bytes(original_job + b" ")
    with pytest.raises(CoreError):
        validate_attempt_delivery(result, attempt, outcome)
    job.write_bytes(original_job)
    extra = workspace / "receipts/unreported.txt"
    extra.write_text("not in canonical receipt")
    with pytest.raises(CoreError):
        validate_attempt_delivery(result, attempt, outcome)
    extra.unlink()
    path.unlink()
    with pytest.raises(CoreError):
        validate_attempt_delivery(result, attempt, outcome)


def completed_fixture(tmp_path, monkeypatch):
    harness, executor, repo, base, spec = prepare(tmp_path, monkeypatch)
    AgentTasks(harness.runtime).run(harness.run_id, spec, ORCHESTRATOR, "Actual controlled change")
    harness.move("integration")
    integrate(executor, harness.run_id, INTEGRATOR, "Actual controlled integration")
    harness.validate()
    harness.move("global_audit")
    harness.final_audit()
    return harness, repo, base


def test_publication_rejects_changed_branch_dirty_target_and_moved_head(tmp_path, monkeypatch):
    harness, repo, base = completed_fixture(tmp_path, monkeypatch)
    publish = Delivery(harness.runtime)
    git(repo, "switch", "-q", "-c", "other")
    with pytest.raises(CoreError, match="branch"):
        publish.publish(
            harness.run_id,
            repo,
            base,
            ORCHESTRATOR,
            "Reject changed branch",
            expected_branch="main",
        )
    git(repo, "switch", "-q", "main")
    (repo / "untracked.txt").write_text("dirty")
    with pytest.raises(CoreError, match="DIRTY"):
        publish.publish(
            harness.run_id, repo, base, ORCHESTRATOR, "Reject dirty source", expected_branch="main"
        )
    (repo / "untracked.txt").unlink()
    git(repo, "commit", "--allow-empty", "-qm", "changed source head")
    with pytest.raises(CoreError, match="HEAD changed"):
        publish.publish(
            harness.run_id,
            repo,
            base,
            ORCHESTRATOR,
            "Reject changed source head",
            expected_branch="main",
        )


@pytest.mark.parametrize("after_merge", [False, True])
def test_publication_uncertain_effects_require_explicit_reconciliation(
    tmp_path, monkeypatch, after_merge
):
    harness, repo, base = completed_fixture(tmp_path, monkeypatch)
    publisher = Delivery(harness.runtime)
    original_record = publisher._record

    def crash(run_id, binding, status, head, journal, actor, reason):
        if (after_merge and status == "published") or (not after_merge and status == "intent"):
            if status == "intent":
                original_record(run_id, binding, status, head, journal, actor, reason)
            raise OSError("controlled crash at publication boundary")
        return original_record(run_id, binding, status, head, journal, actor, reason)

    monkeypatch.setattr(publisher, "_record", crash)
    with pytest.raises(OSError):
        publisher.publish(
            harness.run_id,
            repo,
            base,
            ORCHESTRATOR,
            "Controlled publication interruption",
            expected_branch="main",
        )
    monkeypatch.setattr(publisher, "_record", original_record)
    with pytest.raises(CoreError, match="UNCERTAIN"):
        publisher.publish(
            harness.run_id,
            repo,
            base,
            ORCHESTRATOR,
            "Reject implicit replay",
            expected_branch="main",
        )
    receipt = publisher.publish(
        harness.run_id,
        repo,
        base,
        ORCHESTRATOR,
        "Explicitly inspect known source head",
        expected_branch="main",
        recover=True,
    )
    assert receipt["status"] == ("published" if after_merge else "not_applied")
    if not after_merge:
        assert git(repo, "rev-parse", "HEAD") == base


def test_patch_preserves_private_mode_and_rejects_binary_nul(tmp_path):
    contract = task("T001")
    contract["write_scope"] = ["private.txt"]
    target = tmp_path / "private.txt"
    target.write_text("old")
    target.chmod(0o600)
    document = {
        "schema_version": "1",
        "changes": [
            {"path": "private.txt", "before_sha256": sha(b"old"), "content": "new"},
        ],
    }
    patch, _ = prepare_patch(
        tmp_path,
        contract,
        "receipt.json",
        {"max_files": 4, "max_patch_bytes": 4096},
        json.dumps(document),
    )
    apply_patch(tmp_path, patch)
    assert target.stat().st_mode & 0o777 == 0o600
    document["changes"][0]["before_sha256"] = sha(b"new")
    document["changes"][0]["content"] = "binary\x00data"
    with pytest.raises(CoreError, match="NUL"):
        prepare_patch(
            tmp_path,
            contract,
            "receipt.json",
            {"max_files": 4, "max_patch_bytes": 4096},
            json.dumps(document),
        )
    assert target.read_text() == "new"


def test_legacy_proposal_max_timeout_and_frozen_delivery_budget(tmp_path, monkeypatch):
    harness, _, _, _, spec = prepare(tmp_path, monkeypatch)
    options = spec["tasks"]["T001"]
    options.pop("delivery")
    options["timeout_seconds"] = 3600
    compiled = AgentTasks(harness.runtime).compile(
        harness.run_id, spec, ORCHESTRATOR, "Preserve legacy timeout compatibility"
    )
    assert compiled["commands"]["T001"]["timeout_seconds"] == 3605
    options["delivery"] = {
        "schema_version": "1",
        "max_files": 4,
        "max_patch_bytes": 4096,
        "verification": [{"argv": [sys.executable, "-B", "-c", "pass"], "timeout_seconds": 3600}],
    }
    compiled = AgentTasks(harness.runtime).compile(
        harness.run_id, spec, ORCHESTRATOR, "Freeze full delivery timeout budget"
    )
    assert compiled["commands"]["T001"]["timeout_seconds"] == 7205
    options["delivery"]["verification"][0]["argv"] = ["untrusted-later-mutation"]
    job = json.loads(Path(compiled["commands"]["T001"]["argv"][3]).read_text())
    assert job["invocation"]["delivery"]["verification"][0]["argv"][0] == sys.executable


def test_actual_verification_timeout_cannot_commit(tmp_path, monkeypatch):
    harness, _, repo, base, spec = prepare(
        tmp_path, monkeypatch, check=[sys.executable, "-B", "-c", "import time; time.sleep(20)"]
    )
    spec["tasks"]["T001"]["delivery"]["verification"][0]["timeout_seconds"] = 1
    result = AgentTasks(harness.runtime).run(
        harness.run_id, spec, ORCHESTRATOR, "Reject actual frozen test timeout"
    )
    attempt = next(iter(execution(result)["attempts"].values()))
    assert result["task_status"]["T001"] == "failed" and attempt["commit"] is None
    assert git(repo, "rev-parse", "HEAD") == base


def test_publication_preserves_ignored_source_collision(tmp_path, monkeypatch):
    harness, repo, base = completed_fixture(tmp_path, monkeypatch)
    ignored = repo / "receipts/T001.json"
    ignored.parent.mkdir()
    ignored.write_text("USER_IGNORED_CONTENT")
    exclude = repo / ".git/info/exclude"
    with exclude.open("a") as output:
        output.write("\nreceipts/T001.json\n")
    assert git(repo, "status", "--porcelain", "--untracked-files=all") == ""
    with pytest.raises(CoreError, match="GIT_FAILED"):
        Delivery(harness.runtime).publish(
            harness.run_id,
            repo,
            base,
            ORCHESTRATOR,
            "Reject overwrite of ignored local source data",
            expected_branch="main",
        )
    assert ignored.read_text() == "USER_IGNORED_CONTENT"
    assert git(repo, "rev-parse", "HEAD") == base


def test_publication_git_child_holds_dispatch_lease_after_publisher_dies(tmp_path, monkeypatch):
    harness, repo, base = completed_fixture(tmp_path, monkeypatch)
    real_git = shutil.which("git")
    assert real_git is not None
    directory = tmp_path / "publication-git-bin"
    directory.mkdir()
    started, release = tmp_path / "merge-child.json", tmp_path / "merge-release"
    lock = harness.store.path(harness.run_id, ".dispatch-lock")
    shim = directory / "git"
    shim.write_text(
        f"#!{sys.executable}\n"
        + f"""
import json,os,sys,time
from pathlib import Path
if 'merge' in sys.argv[1:]:
    leases=[]
    for entry in Path('/proc/self/fd').iterdir():
        try:
            if entry.resolve() == Path({str(lock)!r}).resolve():
                descriptor=int(entry.name)
                leases.append({{'fd':descriptor,'inode':os.fstat(descriptor).st_ino}})
        except (OSError,ValueError):
            pass
    Path({str(started)!r}).write_text(json.dumps({{'pid':os.getpid(),'leases':leases}}))
    deadline=time.monotonic()+20
    while not Path({str(release)!r}).exists():
        if time.monotonic()>deadline:
            raise SystemExit(8)
        time.sleep(0.01)
os.execv({real_git!r}, [{real_git!r}, *sys.argv[1:]])
"""
    )
    shim.chmod(0o700)
    environment = dict(os.environ)
    environment["PATH"] = str(directory) + os.pathsep + environment["PATH"]
    publisher = subprocess.Popen(
        [
            sys.executable,
            "-c",
            "from pathlib import Path; from cordis.application import Runtime; "
            "from cordis.storage import RunStore; from cordis.core.state import Actor; "
            "from cordis.providers.publication import Delivery; "
            f"Delivery(Runtime(RunStore(Path({str(harness.store.root)!r})))).publish("
            f"{harness.run_id!r},Path({str(repo)!r}),{base!r},"
            f"Actor(id={ORCHESTRATOR['id']!r},role='orchestrator'),'Controlled publisher death',"
            "expected_branch='main')",
        ],
        env=environment,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    details = None
    try:
        deadline = time.monotonic() + 10
        while not started.exists() and time.monotonic() < deadline:
            assert publisher.poll() is None, "Publisher exited before actual Git merge child"
            time.sleep(0.01)
        assert started.exists(), "Actual Git child did not reach its controlled wait"
        details = json.loads(started.read_text())
        assert details["leases"]
        assert {entry["inode"] for entry in details["leases"]} == {lock.stat().st_ino}
        publisher.kill()
        publisher.wait(timeout=3)
        with (
            pytest.raises(CoreError, match="EXECUTION_BUSY"),
            Executor(harness.runtime).lease(harness.run_id),
        ):
            pass
        # The orphan Git child retains the lease through its actual merge effect.
        release.write_text("Complete the controlled Git merge")
        deadline = time.monotonic() + 10
        while True:
            try:
                with Executor(harness.runtime).lease(harness.run_id):
                    break
            except CoreError as error:
                assert error.code == "EXECUTION_BUSY"
                assert time.monotonic() < deadline, "Git child did not release ownership"
                time.sleep(0.01)
        assert git(repo, "rev-parse", "HEAD") != base
        reconciled = Delivery(harness.runtime).publish(
            harness.run_id,
            repo,
            base,
            ORCHESTRATOR,
            "Reconcile actual orphan Git effect explicitly",
            expected_branch="main",
            recover=True,
        )
        assert reconciled["status"] == "published"
    finally:
        release.write_text("Release controlled Git child")
        if publisher.poll() is None:
            publisher.kill()
            publisher.wait(timeout=3)
        if details is not None:
            with suppress(ProcessLookupError):
                os.kill(details["pid"], signal.SIGKILL)
