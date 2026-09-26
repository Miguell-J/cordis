"""Real disposable Git repositories exercise isolation and conflict preservation."""

import subprocess
from pathlib import Path

import pytest

from codex_orchestrator.core.errors import CoreError
from codex_orchestrator.execution.worktrees import Worktrees


def git(path: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(path), *args], capture_output=True, text=True, check=True
    ).stdout.strip()


@pytest.fixture
def repository(tmp_path: Path) -> Path:
    repo = tmp_path / "repository"
    repo.mkdir()
    git(repo, "init")
    git(repo, "config", "user.name", "Test")
    git(repo, "config", "user.email", "test@localhost")
    (repo / "shared.txt").write_text("base\n")
    git(repo, "add", ".")
    git(repo, "commit", "-m", "Initial")
    return repo


def test_three_isolated_outputs_integrate_idempotently(repository: Path, tmp_path: Path) -> None:
    adapter = Worktrees(repository)
    base = adapter.head()
    commits = []
    for index in range(3):
        path = tmp_path / f"worker-{index}"
        adapter.create(path, f"worker-{index}", base)
        adapter.create(path, f"worker-{index}", base)
        name = f"output-{index}.txt"
        (path / name).write_text(str(index))
        commits.append(adapter.commit(path, base, [name], "Task output"))
    integrated = tmp_path / "integrated"
    tip = adapter.combine(integrated, "integrated", base, commits)
    assert adapter.combine(integrated, "integrated", base, commits) == tip
    assert [(integrated / f"output-{i}.txt").read_text() for i in range(3)] == ["0", "1", "2"]
    assert adapter.head() == base
    assert not (repository / "output-0.txt").exists()


def test_conflict_retained_and_resumes_after_resolution(repository: Path, tmp_path: Path) -> None:
    adapter = Worktrees(repository)
    base = adapter.head()
    commits = []
    for index in range(2):
        path = tmp_path / f"worker-{index}"
        adapter.create(path, f"worker-{index}", base)
        (path / "shared.txt").write_text(f"change {index}\n")
        commits.append(adapter.commit(path, base, ["shared.txt"], "Edit shared file"))
    path = tmp_path / "integration"
    with pytest.raises(CoreError, match="INTEGRATION_CONFLICT"):
        adapter.combine(path, "integration", base, commits)
    assert "<<<<<<<" in (path / "shared.txt").read_text()
    with pytest.raises(CoreError, match="INTEGRATION_CONFLICT"):
        adapter.combine(path, "integration", base, commits)
    (path / "shared.txt").write_text("resolved\n")
    git(path, "add", ".")
    git(path, "commit", "-m", "Resolve conflict")
    tip = adapter.combine(path, "integration", base, commits)
    assert tip == git(path, "rev-parse", "HEAD")
    assert (repository / "shared.txt").read_text() == "base\n"


def test_rename_deletion_untracked_and_unsafe_output(repository: Path, tmp_path: Path) -> None:
    adapter = Worktrees(repository)
    base = adapter.head()
    path = tmp_path / "worker"
    adapter.create(path, "worker", base)
    (path / "shared.txt").rename(path / "renamed.txt")
    assert adapter.changed(path, base) == ["renamed.txt", "shared.txt"]
    with pytest.raises(CoreError):
        adapter.commit(path, base, ["renamed.txt"], "Outside scope deletion")
    (path / "link").symlink_to("renamed.txt")
    with pytest.raises(CoreError, match="OUTPUT_UNSAFE"):
        adapter.changed(path, base)


def test_dirty_repository_and_wrong_existing_worktree_rejected(
    repository: Path, tmp_path: Path
) -> None:
    adapter = Worktrees(repository)
    path = tmp_path / "worker"
    adapter.create(path, "worker", adapter.head())
    with pytest.raises(CoreError, match="WORKTREE_INVALID"):
        adapter.create(path, "different", adapter.head())
    with pytest.raises(CoreError, match="WORKTREE_INVALID"):
        adapter.create(repository, "worker", adapter.head())
    (repository / "dirty.txt").write_text("uncommitted")
    with pytest.raises(CoreError, match="REPOSITORY_DIRTY"):
        Worktrees(repository)


def test_commit_disables_hooks_and_is_resumable(repository: Path, tmp_path: Path) -> None:
    hook = repository / ".git" / "hooks" / "pre-commit"
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)
    adapter = Worktrees(repository)
    base = adapter.head()
    path = tmp_path / "worker"
    adapter.create(path, "worker", base)
    (path / "shared.txt").write_text("changed\n")
    commit = adapter.commit(path, base, ["shared.txt"], "Output")
    assert adapter.commit(path, base, ["shared.txt"], "Retry") == commit
    assert adapter.changed(path, base) == ["shared.txt"]


def test_special_file_output_cannot_disappear_from_git_inspection(
    repository: Path, tmp_path: Path
) -> None:
    import os

    git = Worktrees(repository)
    base = git.head()
    workspace = tmp_path / "special"
    git.create(workspace, "test/special", base)
    os.mkfifo(workspace / "outside.fifo")
    with pytest.raises(CoreError, match="OUTPUT_UNSAFE"):
        git.commit(workspace, base, ["allowed.txt"], "Reject FIFO output")


def test_ignored_output_cannot_bypass_write_scope(repository: Path, tmp_path: Path) -> None:
    git = Worktrees(repository)
    workspace = tmp_path / "ignored"
    base = git.head()
    git.create(workspace, "test/ignored", base)
    (workspace / ".gitignore").write_text("*.tmp\n")
    (workspace / "outside.tmp").write_text("Ignored but still an output")
    with pytest.raises(CoreError, match="WRITE_SCOPE_VIOLATION"):
        git.commit(workspace, base, [".gitignore"], "Reject hidden out-of-scope file")
