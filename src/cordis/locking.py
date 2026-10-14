"""Local POSIX ownership checks. Unknown ownership never authorizes recovery."""

import os
import socket
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TypedDict

from .core.errors import CoreError


class ProcessIdentity(TypedDict):
    pid: int
    host: str
    boot_id: str
    start: str


def process_identity(pid: int | None = None) -> ProcessIdentity:
    if os.name != "posix" or not Path("/proc/self/stat").exists():
        raise CoreError("PLATFORM_UNSUPPORTED", "Managed run ownership requires Linux /proc")
    selected = os.getpid() if pid is None else pid
    if selected <= 0:
        raise ValueError("Process ID must be positive")
    # comm may contain spaces and parentheses; fields following its final ')' are stable.
    fields = Path(f"/proc/{selected}/stat").read_text().rsplit(")", 1)[1].split()
    return {
        "pid": selected,
        "host": socket.gethostname(),
        "boot_id": Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
        "start": fields[19],
    }


def process_alive(identity: ProcessIdentity) -> bool | None:
    if identity["host"] != socket.gethostname():
        return None
    try:
        current = process_identity(identity["pid"])
    except FileNotFoundError:
        return False if Path("/proc/self/stat").exists() else None
    except (OSError, ValueError, IndexError):
        return None
    return current == identity


@contextmanager
def exclusive_lock(path: Path) -> Iterator[None]:
    """Never unlink this inode: waiters must always lock the same persistent file."""
    if os.name != "posix":
        raise CoreError("PLATFORM_UNSUPPORTED", "Managed run mutations require POSIX locks")
    import fcntl

    try:
        descriptor = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    except OSError as exc:
        raise CoreError("LOCK_UNAVAILABLE", "Cannot open writer lock safely") from exc
    try:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise CoreError("RUN_BUSY", "A writer owns this run") from exc
        yield
    finally:
        os.close(descriptor)
