"""Trusted argv executor with bounded capture and a child-held execution lease."""

import os
import selectors
import signal
import subprocess
import sys
import time
from contextlib import suppress
from pathlib import Path
from typing import cast

from ..core.contracts import canonical_json, read_json
from ..core.execution import CommandSpec
from ..storage import RunStore

MAX_OUTPUT = 1024 * 1024


def worker(
    spec_path: Path,
    workspace: Path,
    receipt: Path,
    lease_fd: int,
    context_path: Path | None = None,
) -> None:
    spec = cast(CommandSpec, read_json(spec_path))
    started = time.time()
    code = "PROCESS_EXIT"
    exit_code = -1
    output_path = receipt.with_suffix(".log")
    environment = dict(os.environ)
    # Only the supervisor's actual arguments can select this internal interface.
    environment.pop("CORDIS_TASK_CONTEXT_FILE", None)
    environment.pop("CORDIS_EXECUTION_LEASE_FD", None)
    if context_path is not None:
        environment["CORDIS_TASK_CONTEXT_FILE"] = str(context_path.absolute())
        environment["CORDIS_EXECUTION_LEASE_FD"] = str(lease_fd)
    child: subprocess.Popen[bytes] | None = None
    size = 0
    with output_path.open("wb") as output:
        try:
            child = subprocess.Popen(
                spec["argv"],
                cwd=workspace,
                env=environment,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                start_new_session=True,
                pass_fds=(lease_fd,),
                bufsize=0,
            )
            if child.stdout is None:
                raise OSError("Command output pipe unavailable")
            os.set_blocking(child.stdout.fileno(), False)
            with selectors.DefaultSelector() as selector:
                selector.register(child.stdout, selectors.EVENT_READ)
                deadline = time.monotonic() + spec["timeout_seconds"]
                while child.poll() is None:
                    if time.monotonic() >= deadline:
                        code = "CALL_TIMEOUT"
                        break
                    if selector.select(timeout=0.02):
                        data = os.read(child.stdout.fileno(), 8192)
                        permitted = min(len(data), MAX_OUTPUT - size)
                        output.write(data[:permitted])
                        size += permitted
                        if len(data) > permitted:
                            code = "OUTPUT_LIMIT"
                            break
                        if not data:
                            # A closed pipe need not mean that the command has exited.
                            selector.unregister(child.stdout)
                    if not selector.get_map():
                        time.sleep(0.02)
                # Kill ordinary grandchildren after *every* wrapper exit or timeout.
                with suppress(ProcessLookupError):
                    os.killpg(child.pid, signal.SIGKILL)
                try:
                    exit_code = child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    code = "PROCESS_CLEANUP_FAILED"
                # Drain only within a fixed bound. Detached descendants may retain
                # the pipe; they must not make this supervisor hang indefinitely.
                cleanup_deadline = time.monotonic() + 1
                while selector.get_map():
                    if time.monotonic() >= cleanup_deadline:
                        if code == "PROCESS_EXIT":
                            code = "PROCESS_CLEANUP_FAILED"
                        break
                    if selector.select(timeout=0.02):
                        data = os.read(child.stdout.fileno(), 8192)
                        if not data:
                            break
                        permitted = min(len(data), MAX_OUTPUT - size)
                        output.write(data[:permitted])
                        size += permitted
                        if len(data) > permitted:
                            code = "OUTPUT_LIMIT"
                            break
        except OSError as error:
            code = "PROCESS_START_FAILED"
            output.write(str(error).encode()[:MAX_OUTPUT])
        finally:
            if child is not None:
                with suppress(ProcessLookupError):
                    os.killpg(child.pid, signal.SIGKILL)
                with suppress(subprocess.TimeoutExpired):
                    child.wait(timeout=5)
                if child.stdout is not None:
                    child.stdout.close()
    with output_path.open("rb") as source:
        data = source.read(MAX_OUTPUT)
    RunStore._atomic(
        receipt,
        canonical_json(
            {
                "exit_code": exit_code,
                "code": code,
                "started_at": started,
                "finished_at": time.time(),
                "output": data.decode("utf-8", errors="replace"),
            }
        ),
    )


if __name__ == "__main__":
    worker(
        Path(sys.argv[1]),
        Path(sys.argv[2]),
        Path(sys.argv[3]),
        int(sys.argv[4]),
        Path(sys.argv[5]) if len(sys.argv) > 5 else None,
    )
