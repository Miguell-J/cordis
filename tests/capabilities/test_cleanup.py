import pytest

pytest.importorskip("mcp", reason="Install optional mcp extra")

from codex_orchestrator.capabilities.sandbox import Sandbox

pytestmark = pytest.mark.capabilities


@pytest.mark.parametrize(
    "responses,expected",
    [
        ([(0, b"")], True),
        ([(1, b""), (0, b"")], True),
        ([(1, b""), (1, b"")], False),
        ([(1, b""), (0, b"container")], False),
    ],
)
async def test_cleanup_requires_successful_remove_or_confirmed_absence(
    monkeypatch, responses, expected
):
    sandbox = Sandbox("sha256:" + "a" * 64)

    async def docker(*args):
        return responses.pop(0)

    monkeypatch.setattr(sandbox, "_docker", docker)
    assert await sandbox._remove("owned-fixture") is expected


async def test_cleanup_daemon_timeout_fails_closed(monkeypatch):
    sandbox = Sandbox("sha256:" + "a" * 64)

    async def docker(*args):
        raise TimeoutError()

    monkeypatch.setattr(sandbox, "_docker", docker)
    assert not await sandbox._remove("owned-fixture")
