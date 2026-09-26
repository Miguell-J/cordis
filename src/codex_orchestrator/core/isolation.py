"""Pure repository-relative write-scope checks; adapters inspect actual writes."""

from codex_orchestrator.core.errors import CoreError


def normalize_scope(scope: str) -> str:
    """Accept exact paths, directory prefixes, and terminal ``/**`` only.

    A trailing slash is the canonical subtree marker. Root-wide scopes and
    ambiguous path spellings are rejected instead of silently broadening access.
    """
    if scope.endswith("/**"):
        scope = scope[:-2]
    subtree = scope.endswith("/")
    path = scope[:-1] if subtree else scope
    parts = path.split("/")
    if (
        not path
        or any(part in {"", ".", ".."} or part.casefold() == ".git" for part in parts)
        or any(char in scope for char in "\\:*?[]")
        or any(ord(char) < 32 or ord(char) == 127 for char in scope)
    ):
        raise CoreError("SCOPE_INVALID", f"Unsafe or unsupported repository path: {scope!r}")
    return path + ("/" if subtree else "")


def check_paths(paths: list[str], scopes: list[str]) -> None:
    """Reject any changed path not granted by an explicitly declared scope."""
    normalized = [normalize_scope(scope) for scope in scopes]
    for path in paths:
        checked = normalize_scope(path)
        if checked.endswith("/") or checked != path:
            raise CoreError("SCOPE_INVALID", f"Changed resource must be an exact path: {path!r}")
        if not any(
            checked.startswith(scope) if scope.endswith("/") else checked == scope
            for scope in normalized
        ):
            raise CoreError("WRITE_SCOPE_VIOLATION", f"Write outside task scope: {path!r}")


def conflicts(scopes_a: list[str], scopes_b: list[str]) -> bool:
    """Conservatively detect overlapping writes and file/directory collisions."""
    left = [normalize_scope(scope).removesuffix("/") for scope in scopes_a]
    right = [normalize_scope(scope).removesuffix("/") for scope in scopes_b]
    return any(
        a == b or a.startswith(b + "/") or b.startswith(a + "/") for a in left for b in right
    )
