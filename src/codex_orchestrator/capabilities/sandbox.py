"""Artifact-only Docker boundary; worker bytes are never authority for runtime gates."""

import asyncio
import base64
import json
import re
import stat
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from ..core.contracts import canonical_json
from ..core.errors import CoreError
from ..core.isolation import check_paths, normalize_scope
from .broker import MAX_BYTES, Broker


@dataclass(frozen=True)
class Outcome:
    exit_code: int
    code: str
    artifact_refs: tuple[str, ...]
    audit_ref: str
    outcome_ref: str


class Sandbox:
    def __init__(self, image: str, timeout_seconds: float = 60):
        if not re.fullmatch(r"sha256:[a-f0-9]{64}", image):
            raise CoreError("SANDBOX_IMAGE_INVALID", "Require an inspected local image ID")
        if not 1 <= timeout_seconds <= 300:
            raise CoreError("SANDBOX_LIMIT_INVALID", "Timeout must be bounded")
        self.image, self.timeout = image, timeout_seconds

    async def _docker(self, *args: str) -> tuple[int, bytes]:
        child = await asyncio.create_subprocess_exec(
            "docker", *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL
        )
        try:
            output, _ = await asyncio.wait_for(child.communicate(), 10)
            return child.returncode or 0, output[:MAX_BYTES]
        except BaseException:
            if child.returncode is None:
                child.kill()
                await child.wait()
            raise

    async def _remove(self, name: str) -> bool:
        try:
            removed, _ = await self._docker("rm", "--force", name)
            if not removed:
                return True
            listed, existing = await self._docker(
                "ps", "-a", "--filter", f"name=^/{name}$", "--format", "{{.ID}}"
            )
            return not listed and not existing.strip()
        except (OSError, TimeoutError):
            return False

    async def run(self, broker: Broker, program: Path, parent: Path) -> Outcome:
        run = broker.runtime.store.load(broker.run_id)
        broker._check(run)
        task = next(t for t in run["plan"]["tasks"] if t["id"] == broker.task_id)
        if [normalize_scope(s) for s in task["write_scope"]] != ["artifacts/"]:
            raise CoreError("SANDBOX_SCOPE_INVALID", "This adapter requires only artifacts/ scope")
        if not stat.S_ISREG(program.lstat().st_mode) or program.stat().st_size > MAX_BYTES:
            raise CoreError("SANDBOX_PROGRAM_INVALID", "Require a bounded regular operator program")
        status, _ = await self._docker("image", "inspect", self.image)
        if status:
            raise CoreError("SANDBOX_IMAGE_UNAVAILABLE", "Pinned image must exist locally")
        name = "capability-" + uuid4().hex
        directory = parent / name
        directory.mkdir(mode=0o700)
        copied = directory / "program.py"
        copied.write_bytes(program.read_bytes())
        copied.chmod(0o444)
        launcher = directory / "launcher.py"
        launcher.write_bytes(Path(__file__).with_name("worker_launcher.py").read_bytes())
        launcher.chmod(0o444)
        refs: list[str] = []
        mappings: list[dict[str, str]] = []
        exit_code, code = -1, "SANDBOX_START_FAILED"
        process = None
        captured = bytearray()
        cleanup_failed = False
        try:
            async with broker.serve(parent) as (socket_path, token_path):
                command = [
                    "docker",
                    "run",
                    "--rm",
                    "--pull",
                    "never",
                    "--name",
                    name,
                    "--network",
                    "none",
                    "--user",
                    "10001:10001",
                    "--read-only",
                    "--cap-drop",
                    "ALL",
                    "--security-opt",
                    "no-new-privileges:true",
                    "--pids-limit",
                    "64",
                    "--memory",
                    "256m",
                    "--cpus",
                    "1",
                    "--tmpfs",
                    "/tmp:rw,nosuid,nodev,noexec,size=16777216,mode=1777",
                    "--tmpfs",
                    "/workspace/artifacts:rw,nosuid,nodev,noexec,size=1048576,uid=10001,gid=10001,mode=0700",
                    "--workdir",
                    "/workspace/artifacts",
                    "--log-driver",
                    "none",
                    "--env",
                    "CAPABILITY_SOCKET=/run/task/mcp.sock",
                    "--env",
                    "CAPABILITY_TOKEN_PATH=/run/task/token",
                    "--env",
                    "PYTHONDONTWRITEBYTECODE=1",
                ]
                for source, target in [
                    (socket_path, "/run/task/mcp.sock"),
                    (token_path, "/run/task/token"),
                    (copied, "/run/task/program.py"),
                    (launcher, "/run/task/launcher.py"),
                ]:
                    command += ["--mount", f"type=bind,src={source},dst={target},readonly"]
                command += ["--entrypoint", "python", self.image, "/run/task/launcher.py"]
                process = await asyncio.create_subprocess_exec(
                    *command,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.DEVNULL,
                    stdin=asyncio.subprocess.DEVNULL,
                )
                assert process.stdout is not None
                try:
                    async with asyncio.timeout(self.timeout):
                        while data := await process.stdout.read(8192):
                            captured.extend(data)
                            if len(captured) > MAX_BYTES:
                                raise CoreError("SANDBOX_OUTPUT_LIMIT", "Export exceeds bound")
                        exit_code = await process.wait()
                        code = "success" if exit_code == 0 else "SANDBOX_PROCESS_FAILED"
                except TimeoutError:
                    code = "SANDBOX_TIMEOUT"
                finally:
                    broker.revoke()
                    cleanup_failed = not await self._remove(name)
                    if process.returncode is None:
                        process.kill()
                    # Drain discarded bytes: Process.wait can hang on a paused stdout transport.
                    while await asyncio.wait_for(process.stdout.read(8192), 5):
                        pass
                    await asyncio.wait_for(process.wait(), 5)
                if cleanup_failed:
                    code = "SANDBOX_CLEANUP_FAILED"
            if code == "success":
                # Export is untrusted JSON, not an approval or executable host path.
                try:
                    payload = json.loads(captured)
                    if type(payload["exit_code"]) is not int or len(payload["artifacts"]) > 32:
                        raise ValueError("Invalid export")
                    exit_code = payload["exit_code"]
                    code = "success" if exit_code == 0 else "SANDBOX_PROCESS_FAILED"
                    total = 0
                    decoded = []
                    names = set()
                    for artifact in payload["artifacts"]:
                        artifact_path = artifact["path"]
                        check_paths([artifact_path], task["write_scope"])
                        if artifact_path in names:
                            raise ValueError("Duplicate output name")
                        names.add(artifact_path)
                        data = base64.b64decode(artifact["data"], validate=True)
                        total += len(data)
                        if total > MAX_BYTES or broker.token.encode() in data:
                            raise ValueError("Output byte or credential limit")
                        decoded.append((artifact_path, data))
                except (ValueError, TypeError, KeyError, CoreError):
                    raise CoreError("SANDBOX_ARTIFACT_INVALID", "Invalid worker export") from None
                for index, (artifact_path, data) in enumerate(decoded):
                    source = directory / f"artifact-{index}.bin"
                    source.write_bytes(data)
                    ref = broker.runtime.import_evidence(
                        broker.run_id,
                        source,
                        broker.actor,
                        "Explicit bounded worker artifact collection",
                        kind="artifact",
                    )
                    refs.append(ref)
                    mappings.append({"path": artifact_path, "reference": ref})
        finally:
            try:
                if process is not None and process.returncode is None:
                    cleanup_failed = not await self._remove(name) or cleanup_failed
                    process.kill()
                    await asyncio.wait_for(process.communicate(), 5)
            finally:
                await broker.close()
                audit_ref = broker.save_audit(directory / "audit.json")
        if cleanup_failed:
            code = "SANDBOX_CLEANUP_FAILED"
        outcome = {
            "schema_version": "1",
            "session": broker.session_id,
            "run_id": broker.run_id,
            "task_id": broker.task_id,
            "plan_revision": broker.revisions[0],
            "work_revision": broker.revisions[1],
            "image": self.image,
            "container_name": name,
            "exit_code": exit_code,
            "code": code,
            "artifacts": mappings,
            "audit_ref": audit_ref,
        }
        source = directory / "outcome.json"
        source.write_bytes(canonical_json(outcome))
        reference = broker.runtime.import_evidence(
            broker.run_id, source, broker.actor, "Isolated capability worker outcome"
        )
        return Outcome(exit_code, code, tuple(refs), audit_ref, reference)
