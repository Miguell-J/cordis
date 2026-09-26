"""Scope authorization checks include structural filesystem collisions."""

import pytest

from codex_orchestrator.core.errors import CoreError
from codex_orchestrator.core.isolation import check_paths, conflicts, normalize_scope


def test_scope_forms_and_exact_file_authority() -> None:
    assert normalize_scope("src/**") == "src/"
    assert normalize_scope("src/") == "src/"
    assert normalize_scope("README.md") == "README.md"
    check_paths(["README.md", "src/pkg/new.py"], ["README.md", "src/**"])
    with pytest.raises(CoreError, match="WRITE_SCOPE_VIOLATION"):
        check_paths(["src/new.py"], ["src"])
    with pytest.raises(CoreError, match="WRITE_SCOPE_VIOLATION"):
        check_paths(["src-other/new.py"], ["src/"])
    with pytest.raises(CoreError, match="WRITE_SCOPE_VIOLATION"):
        check_paths(["src"], ["src/"])


@pytest.mark.parametrize(
    "path",
    [
        "",
        "/etc/passwd",
        "../x",
        "a/../x",
        "./x",
        "a//b",
        ".git/config",
        "a/.GIT/config",
        "a\\b",
        "C:/x",
        "src/*.py",
        "**",
        "a/**/b",
        "a/[x]",
        "a\n",
    ],
)
def test_unsafe_and_unsupported_paths_fail_closed(path: str) -> None:
    with pytest.raises(CoreError, match="SCOPE_INVALID"):
        normalize_scope(path)
    with pytest.raises(CoreError, match="SCOPE_INVALID"):
        check_paths([path], ["src/**"])


def test_changed_paths_cannot_be_scope_patterns() -> None:
    for path in ["src/", "src/**"]:
        with pytest.raises(CoreError, match="SCOPE_INVALID"):
            check_paths([path], ["src/**"])


def test_conflicts_are_symmetric_and_conservative() -> None:
    for left, right in [
        ("src/**", "src/a.py"),
        ("src", "src/a.py"),
        ("src/a.py", "src/a.py"),
        ("src/", "src/a/"),
    ]:
        assert conflicts([left], [right])
        assert conflicts([right], [left])
    assert not conflicts(["src/a.py"], ["src/b.py"])
    assert not conflicts(["src/"], ["src-other/"])
    assert not conflicts([], ["src/"])


def test_every_changed_path_requires_authority() -> None:
    with pytest.raises(CoreError, match="WRITE_SCOPE_VIOLATION.*destination"):
        check_paths(["src/old.py", "destination/new.py"], ["src/**"])
    with pytest.raises(CoreError, match="WRITE_SCOPE_VIOLATION"):
        check_paths(["new-untracked.txt"], [])
    with pytest.raises(CoreError, match="SCOPE_INVALID"):
        conflicts([], ["../x"])
