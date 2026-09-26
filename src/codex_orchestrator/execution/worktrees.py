"""Bounded Git worktree operations, without changing the caller's checkout."""

import os
import stat
import subprocess
from pathlib import Path

from ..core.errors import CoreError
from ..core.isolation import check_paths


class Worktrees:
    def __init__(self, repository: Path, *, lease_fd: int | None = None) -> None:
        self.lease_fd = lease_fd
        self.repository = repository.resolve()
        top = self._git(self.repository, "rev-parse", "--show-toplevel").strip()
        if Path(top).resolve() != self.repository:
            raise CoreError("REPOSITORY_INVALID", "Repository must be the Git top-level directory")
        if self._git(self.repository, "status", "--porcelain", "--untracked-files=all"):
            raise CoreError("REPOSITORY_DIRTY", "Commit or preserve repository changes first")
        self.common = self._git(
            self.repository, "rev-parse", "--path-format=absolute", "--git-common-dir"
        ).strip()

    def _git(self, path: Path, *args: str) -> str:
        env = os.environ.copy()
        for name in list(env):
            if name.startswith("GIT_"):
                env.pop(name)
        env.update(
            GIT_TERMINAL_PROMPT="0",
            GIT_EDITOR="true",
            GIT_MERGE_AUTOEDIT="no",
            GIT_AUTHOR_NAME="Codex Orchestrator",
            GIT_AUTHOR_EMAIL="orchestrator@localhost",
            GIT_COMMITTER_NAME="Codex Orchestrator",
            GIT_COMMITTER_EMAIL="orchestrator@localhost",
        )
        try:
            result = subprocess.run(
                [
                    "git",
                    "-c",
                    "core.hooksPath=/dev/null",
                    "-c",
                    "commit.gpgSign=false",
                    "-c",
                    "merge.gpgSign=false",
                    "-c",
                    "protocol.file.allow=never",
                    "-C",
                    str(path),
                    *args,
                ],
                env=env,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="surrogateescape",
                timeout=60,
                check=False,
                pass_fds=() if self.lease_fd is None else (self.lease_fd,),
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise CoreError("GIT_FAILED", f"Git command could not finish: {exc}") from exc
        if result.returncode:
            raise CoreError("GIT_FAILED", result.stderr.strip() or result.stdout.strip())
        return result.stdout

    def _commit_id(self, reference: str) -> str:
        return self._git(
            self.repository, "rev-parse", "--verify", "--end-of-options", f"{reference}^{{commit}}"
        ).strip()

    def head(self) -> str:
        return self._commit_id("HEAD")

    def _owned(self, path: Path) -> None:
        if path.is_symlink() or path.resolve() == self.repository:
            raise CoreError("WORKTREE_INVALID", "Expected a separate non-symlink worktree")
        top = self._git(path, "rev-parse", "--show-toplevel").strip()
        common = self._git(path, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()
        if Path(top).resolve() != path.resolve() or common != self.common:
            raise CoreError("WORKTREE_INVALID", "Worktree belongs to another repository or path")

    def create(self, path: Path, branch: str, base: str) -> None:
        base = self._commit_id(base)
        if branch.startswith("-"):
            raise CoreError("WORKTREE_INVALID", "Invalid branch name")
        self._git(self.repository, "check-ref-format", "--branch", branch)
        if path.exists():
            self._owned(path)
            actual = self._git(path, "symbolic-ref", "--short", "HEAD").strip()
            if actual != branch:
                raise CoreError("WORKTREE_INVALID", "Existing worktree has a different branch")
            self._git(path, "merge-base", "--is-ancestor", base, "HEAD")
            return
        if path.is_symlink():
            raise CoreError("WORKTREE_INVALID", "Worktree cannot be a symlink")
        self._git(self.repository, "worktree", "add", "-b", branch, "--", str(path), base)

    def changed(self, path: Path, base: str) -> list[str]:
        """Include tracked changes and all untracked files, including ignored outputs."""
        self._owned(path)
        base = self._commit_id(base)
        tracked = self._git(path, "diff", "--name-only", "--no-renames", "-z", base, "--")
        untracked = self._git(path, "ls-files", "--others", "-z")
        paths = sorted(set(filter(None, (tracked + untracked).split("\0"))))
        baseline_links = {
            entry.split("\t", 1)[1]
            for entry in self._git(path, "ls-tree", "-r", "-z", base).split("\0")
            if entry.startswith("160000 ")
        }
        # Git omits FIFO/socket/device outputs and empty directories entirely.
        # Walk without following links before accepting a Git-only changed-path view.
        try:

            def unreadable(error: OSError) -> None:
                raise CoreError(
                    "OUTPUT_UNSAFE", "Cannot inspect every workspace directory"
                ) from error

            for directory, folders, files in os.walk(path, followlinks=False, onerror=unreadable):
                if Path(directory) == path:
                    files = [name for name in files if name != ".git"]
                folders[:] = [
                    name
                    for name in folders
                    if (Path(directory) / name).relative_to(path).as_posix() not in baseline_links
                    or (Path(directory) / name).relative_to(path).as_posix() in paths
                ]
                for name in folders + files:
                    target = Path(directory) / name
                    file_mode = target.lstat().st_mode
                    if stat.S_ISLNK(file_mode) and target.relative_to(path).as_posix() not in paths:
                        continue  # Preserve unchanged symlinks already present in the Git base.
                    if stat.S_ISLNK(file_mode) or not (
                        stat.S_ISDIR(file_mode) or stat.S_ISREG(file_mode)
                    ):
                        raise CoreError(
                            "OUTPUT_UNSAFE",
                            f"Unsupported workspace output: {target.relative_to(path)}",
                        )
                    if name == ".git":
                        raise CoreError("OUTPUT_UNSAFE", "Nested Git repositories are unsupported")
                if Path(directory) != path and not folders and not files:
                    raise CoreError("OUTPUT_UNSAFE", "Git cannot preserve empty directory outputs")
        except OSError as error:
            raise CoreError(
                "OUTPUT_UNSAFE", f"Cannot inspect workspace outputs: {error.strerror}"
            ) from error
        for name in paths:
            target = path / name
            if target.is_symlink():
                raise CoreError("OUTPUT_UNSAFE", f"Symlink output is unsupported: {name}")
        entries = self._git(path, "ls-files", "--stage", "-z")
        for entry in filter(None, entries.split("\0")):
            mode, name = entry.split(" ", 1)[0], entry.split("\t", 1)[1]
            if name in paths and mode in {"120000", "160000"}:
                raise CoreError("OUTPUT_UNSAFE", f"Symlink/submodule output is unsupported: {name}")
        return paths

    def commit(self, path: Path, base: str, scopes: list[str], message: str) -> str:
        paths = self.changed(path, base)
        check_paths(paths, scopes)
        self._git(path, "add", "--all", "--", ".")
        # Validate the staged modes too: git add may have introduced a nested repository.
        check_paths(self.changed(path, base), scopes)
        if self._git(path, "ls-files", "--others", "-z"):
            raise CoreError(
                "OUTPUT_UNTRACKED", "Ignored outputs require an explicit Git tracking decision"
            )
        if self._git(path, "diff", "--cached", "--name-only", "-z"):
            self._git(path, "commit", "--no-verify", "-m", message)
        return self._git(path, "rev-parse", "HEAD").strip()

    def combine(self, path: Path, branch: str, base: str, commits: list[str]) -> str:
        self.create(path, branch, base)
        if self._git(path, "ls-files", "--unmerged", "-z"):
            raise CoreError("INTEGRATION_CONFLICT", f"Resolve and commit conflict in {path}")
        if self._git(path, "status", "--porcelain", "--untracked-files=all"):
            raise CoreError("WORKTREE_DIRTY", "Integration worktree has uncommitted changes")
        for reference in commits:
            commit = self._commit_id(reference)
            # Already merged commits make retries after a process crash idempotent.
            ancestor = self._git(path, "merge-base", "HEAD", commit).strip()
            if commit == ancestor:
                continue
            try:
                self._git(
                    path, "merge", "--no-ff", "--no-edit", "-m", f"Integrate {commit}", commit
                )
            except CoreError as exc:
                if self._git(path, "ls-files", "--unmerged", "-z"):
                    raise CoreError(
                        "INTEGRATION_CONFLICT", f"Merge conflict retained in {path}: {commit}"
                    ) from exc
                raise
        return self._git(path, "rev-parse", "HEAD").strip()
