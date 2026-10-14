"""Trusted argv executor with bounded capture and a child-held execution lease."""

import os
import signal
import subprocess
import sys
import time
from contextlib import suppress
from pathlib import Path
from threading import Event, Thread
from typing import BinaryIO, cast

from ..core.contracts import canonical_json, read_json
from ..core.execution import CommandSpec
from ..storage import RunStore

MAX_OUTPUT = 1024 * 1024


def _capture(stream: BinaryIO, output: BinaryIO, exceeded: Event, failed: Event) -> None:
    size = 0
    try:
        while data := stream.read(8192):
            permitted = min(len(data), MAX_OUTPUT - size)
            output.write(data[:permitted])
            size += permitted
            if len(data) > permitted:
                exceeded.set()
    except (OSError, ValueError):
        failed.set()


def worker(spec_path: Path, workspace: Path, receipt: Path, lease_fd: int) -> None:
    spec = cast(CommandSpec, read_json(spec_path))
    started = time.time()
    code = "PROCESS_EXIT"
    exit_code = -1
    output_path = receipt.with_suffix(".log")
    exceeded, failed = Event(), Event()
    with output_path.open("wb") as output:
        try:
            with subprocess.Popen(
                spec["argv"],
                cwd=workspace,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                start_new_session=True,
                pass_fds=(lease_fd,),
            ) as child:
                if child.stdout is None:
                    raise OSError("Command output pipe unavailable")
                reader = Thread(
                    target=_capture, args=(child.stdout, output, exceeded, failed), daemon=True
                )
                reader.start()
                deadline = time.monotonic() + spec["timeout_seconds"]
                while child.poll() is None:
                    if time.monotonic() >= deadline:
                        code = "CALL_TIMEOUT"
                        break
                    if exceeded.is_set() or failed.is_set():
                        break
                    time.sleep(0.02)
                # Kill ordinary grandchildren too; commands must not detach external work.
                with suppress(ProcessLookupError):
                    os.killpg(child.pid, signal.SIGKILL)
                exit_code = child.wait()
                reader.join(timeout=1)
        except OSError as error:
            code = "PROCESS_START_FAILED"
            output.write(str(error).encode()[:MAX_OUTPUT])
    if exceeded.is_set():
        code = "OUTPUT_LIMIT"
    elif failed.is_set():
        code = "OUTPUT_IO_ERROR"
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
    worker(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), int(sys.argv[4]))
