"""Container-side bounded export. Descriptor-relative traversal never follows worker links."""

import base64
import json
import os
import stat
import subprocess

MAX_BYTES = 1024 * 1024


def main() -> int:
    child = subprocess.run(
        ["python", "/run/task/program.py"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    if child.returncode != 0:
        print(json.dumps({"exit_code": child.returncode, "artifacts": []}))
        return 0
    root_fd = os.open("/workspace/artifacts", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    pending = [(root_fd, "artifacts/")]
    artifacts = []
    entries, size = 0, 0
    try:
        while pending:
            directory_fd, prefix = pending.pop()
            try:
                with os.scandir(directory_fd) as listing:
                    for entry in listing:
                        entries += 1
                        if entries > 32:
                            raise ValueError("Artifact entry limit")
                        mode = entry.stat(follow_symlinks=False).st_mode
                        if stat.S_ISDIR(mode):
                            nested = os.open(
                                entry.name,
                                os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                                dir_fd=directory_fd,
                            )
                            pending.append((nested, prefix + entry.name + "/"))
                        elif stat.S_ISREG(mode):
                            fd = os.open(
                                entry.name,
                                os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                                dir_fd=directory_fd,
                            )
                            with os.fdopen(fd, "rb") as source:
                                if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
                                    raise ValueError("Artifact changed type")
                                content = source.read(MAX_BYTES + 1)
                            size += len(content)
                            if size > MAX_BYTES:
                                raise ValueError("Artifact byte limit")
                            artifacts.append(
                                {
                                    "path": prefix + entry.name,
                                    "data": base64.b64encode(content).decode(),
                                }
                            )
                        else:
                            raise ValueError("Non-regular artifact")
            finally:
                os.close(directory_fd)
    finally:
        for directory_fd, _ in pending:
            os.close(directory_fd)
    print(json.dumps({"exit_code": child.returncode, "artifacts": artifacts}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
