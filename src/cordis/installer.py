"""Stdlib checkout installer; native clients own their configuration formats."""

from __future__ import annotations

import argparse
import copy
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import tomllib
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

MARKETPLACE = "cordis-setup"
PLUGIN = f"cordis@{MARKETPLACE}"
UV_VERSION = "0.12.13"


class InstallerError(Exception):
    """An actionable setup failure whose message contains no command output."""


def absolute(path: Path) -> Path:
    # Resolving Python's venv symlink would select the base interpreter instead.
    return path.expanduser().absolute()


def runtime_python(install_dir: Path) -> Path:
    folder = "Scripts" if os.name == "nt" else "bin"
    executable = "python.exe" if os.name == "nt" else "python"
    return absolute(install_dir) / "runtime" / folder / executable


def run(
    argv: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    timeout: int = 60,
) -> subprocess.CompletedProcess[str]:
    try:
        result = subprocess.run(
            argv, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout, check=False
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise InstallerError(
            f"{Path(argv[0]).name}: unavailable or exceeded {timeout}s; check prerequisites"
        ) from error
    if result.returncode:
        # Native stderr can contain credentials or arbitrary existing configuration.
        raise InstallerError(
            f"{Path(argv[0]).name}: command failed (exit {result.returncode}); "
            "check the client/version, network and prerequisites before retrying"
        )
    return result


def read_document(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise InstallerError(f"Cannot read valid JSON: {path}") from error
    if not isinstance(value, dict):
        raise InstallerError(f"Expected a JSON object: {path}")
    return value


def write_document(path: Path, value: dict[str, Any]) -> None:
    if path.is_symlink():
        raise InstallerError(f"Refusing to overwrite a symbolic link: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    content = json.dumps(value, indent=2, ensure_ascii=False) + "\n"
    if path.exists() and path.read_text(encoding="utf-8") == content:
        return
    temporary = path.with_suffix(path.suffix + ".tmp")
    if temporary.exists() or temporary.is_symlink():
        raise InstallerError(f"Preserve or remove the interrupted temporary file: {temporary}")
    temporary.write_text(content, encoding="utf-8")
    temporary.replace(path)


def validate_gateway(url: str | None, token_env: str | None) -> None:
    if token_env and (
        not isinstance(token_env, str) or not re.fullmatch(r"[A-Z][A-Z0-9_]{0,127}", token_env)
    ):
        raise InstallerError("Gateway credential must be an uppercase environment variable name")
    if not url:
        return
    try:
        parts = urlsplit(url)
        valid = (
            len(url) <= 2048
            and parts.hostname
            and parts.scheme in {"http", "https"}
            and not (parts.username or parts.password or parts.query or parts.fragment)
            and (parts.scheme == "https" or parts.hostname in {"localhost", "127.0.0.1", "::1"})
        )
        _ = parts.port
    except ValueError:
        valid = False
    if not valid:
        raise InstallerError("Gateway requires HTTPS or loopback HTTP, without credentials/query")


def validate_manifest(document: dict[str, Any]) -> None:
    if document.get("version") != 1 or not isinstance(document.get("servers", {}), dict):
        raise InstallerError("Manifest requires version 1 and an object of servers")
    for server in document.get("servers", {}).values():
        if not isinstance(server, dict) or not isinstance(server.get("url"), str):
            raise InstallerError("Every manifest server requires a URL")
        validate_gateway(server["url"], server.get("bearer_env"))


def prepare_manifest(
    path: Path,
    gateway_url: str | None = None,
    gateway_token_env: str | None = None,
    allow_tools: list[str] | None = None,
) -> dict[str, Any]:
    validate_gateway(gateway_url, gateway_token_env)
    document: dict[str, Any] = (
        read_document(path)
        if path.exists()
        else {"version": 1, "active_profiles": ["minimal"], "servers": {}}
    )
    validate_manifest(document)
    if allow_tools and not gateway_url and "gateway" not in document.get("servers", {}):
        raise InstallerError("--allow-tool requires an enrolled gateway or --gateway-url")
    if gateway_url:
        servers = document.setdefault("servers", {})
        gateway = servers.setdefault(
            "gateway", {"enabled": True, "allow_tools": [], "read_only_tools": []}
        )
        if gateway.get("url") != gateway_url:
            gateway["allow_tools"] = []
            gateway["read_only_tools"] = []
            if not gateway_token_env:
                gateway.pop("bearer_env", None)
        gateway["url"] = gateway_url
        if gateway_token_env:
            gateway["bearer_env"] = gateway_token_env
    elif gateway_token_env:
        if "gateway" not in document.get("servers", {}):
            raise InstallerError("--gateway-token-env requires an enrolled gateway")
        document["servers"]["gateway"]["bearer_env"] = gateway_token_env
    if allow_tools:
        gateway = document["servers"]["gateway"]
        for key in ("allow_tools", "read_only_tools"):
            gateway[key] = list(dict.fromkeys([*gateway.get(key, []), *allow_tools]))
    validate_manifest(document)
    write_document(path, document)
    return document


def detect_client(name: str, override: str | None, project_dir: Path) -> Path | None:
    if override:
        candidates = [Path(override).expanduser()]
    else:
        found = shutil.which(name)
        candidates = [Path(found)] if found else []
        home = Path.home()
        candidates.extend([home / ".local/bin" / name, home / ".npm-global/bin" / name])
        if name == "claude":
            candidates.append(home / ".claude/local/claude")
        # Bounded standard nvm directories and the workspace-local npm installation.
        candidates.extend(sorted((home / ".nvm/versions/node").glob(f"*/bin/{name}"), reverse=True))
        for base in dict.fromkeys([absolute(project_dir), absolute(project_dir).parent]):
            candidates.extend(
                [
                    base / ".tools" / f"{name}-code" / "node_modules/.bin" / name,
                    base / "node_modules/.bin" / name,
                ]
            )
    for candidate in candidates:
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return absolute(candidate)
    return None


def install_runtime(source: Path, install_dir: Path) -> Path:
    python = runtime_python(install_dir)
    uv = shutil.which("uv")
    if not uv:
        for candidate in [source / ".venv/bin/uv", source.parent / "mcp-stack/.venv/bin/uv"]:
            if candidate.is_file() and os.access(candidate, os.X_OK):
                uv = str(absolute(candidate))
                break
    if not uv:
        tools = install_dir / "tools"
        tools_python = tools / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        if not tools_python.is_file():
            run([sys.executable, "-m", "venv", str(tools)], timeout=120)
        run([str(tools_python), "-m", "pip", "install", f"uv=={UV_VERSION}"], timeout=300)
        uv = str(tools / ("Scripts/uv.exe" if os.name == "nt" else "bin/uv"))
    environment = dict(os.environ)
    environment["UV_PROJECT_ENVIRONMENT"] = str(python.parent.parent)
    environment["UV_CACHE_DIR"] = str(install_dir / "cache/uv")
    run(
        [
            uv,
            "sync",
            "--project",
            str(source),
            "--locked",
            "--extra",
            "mcp",
            "--no-dev",
            "--no-editable",
            "--reinstall-package",
            "cordis",
            "--python",
            sys.executable,
        ],
        env=environment,
        timeout=900,
    )
    return python


def preflight_install_dir(install_dir: Path) -> None:
    marker = install_dir / "installation.json"
    if install_dir.is_symlink() or marker.is_symlink():
        raise InstallerError("Install directory and ownership marker must not be symbolic links")
    if (
        install_dir.exists()
        and any(install_dir.iterdir())
        and (not marker.is_file() or read_document(marker).get("owner") != "cordis-installer")
    ):
        raise InstallerError(
            "Install directory is not owned by Cordis; choose a fresh --install-dir"
        )
    for relative in ("runtime", "tools", "cache", "marketplace", "backups"):
        if (install_dir / relative).is_symlink():
            raise InstallerError(f"Refusing symbolic link at owned installation path: {relative}")


def prepare_marketplace(
    source: Path, install_dir: Path, python: Path, manifest: Path, runs_dir: Path
) -> Path:
    destination = install_dir / "marketplace"
    marker = destination / "cordis-setup.json"
    if destination.exists() and not marker.is_file():
        raise InstallerError(f"Marketplace directory is not owned by this installer: {destination}")
    if destination.is_symlink():
        raise InstallerError("The owned marketplace directory must not be a symbolic link")
    if destination.exists():
        if read_document(marker).get("owner") != "cordis-installer":
            raise InstallerError("The marketplace marker belongs to another application")
        if any(path.is_symlink() for path in destination.rglob("*")):
            raise InstallerError("Preserve symbolic links before updating the owned marketplace")
        stamp = datetime.now(UTC).strftime("marketplace-%Y%m%dT%H%M%S%fZ")
        backup = install_dir / "backups" / stamp
        backup.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        backup.parent.chmod(0o700)
        shutil.copytree(destination, backup)
    for relative in ["plugins/cordis", ".agents/plugins", ".claude-plugin"]:
        target = destination / relative
        if target.is_symlink():
            raise InstallerError(f"Refusing a symbolic link in the owned marketplace: {target}")
        shutil.copytree(source / relative, target, dirs_exist_ok=True)
    for relative in [".agents/plugins/marketplace.json", ".claude-plugin/marketplace.json"]:
        path = destination / relative
        catalog = read_document(path)
        catalog["name"] = MARKETPLACE
        write_document(path, catalog)
    write_document(
        destination / "plugins/cordis/.mcp.json",
        {
            "mcpServers": {
                "cordis": {
                    "command": str(absolute(python)),
                    "args": [
                        "-m",
                        "cordis",
                        "--runs-dir",
                        str(absolute(runs_dir)),
                        "--manifest",
                        str(absolute(manifest)),
                        "mcp",
                        "serve",
                    ],
                }
            }
        },
    )
    launcher = [
        str(absolute(python)),
        "-m",
        "cordis",
        "--runs-dir",
        str(absolute(runs_dir)),
        "--manifest",
        str(absolute(manifest)),
    ]
    command = subprocess.list2cmdline(launcher) if os.name == "nt" else shlex.join(launcher)
    note = (
        "\nInstalled CLI: for every Cordis CLI invocation below, use `"
        + command
        + "` as the command prefix. This absolute launcher includes this installation's "
        "manifest and run store.\n\n"
    )
    for relative in ("skills/cordis/SKILL.md", "skills/cordis/references/workflow.md"):
        path = destination / "plugins/cordis" / relative
        content = path.read_text(encoding="utf-8")
        if content.startswith("---\n"):
            end = content.index("\n---", 4) + 4
            content = content[:end] + "\n" + note + content[end:]
        else:
            content = note + content
        content = re.sub(r"(?m)^cordis(?=\s)", lambda _: command, content)
        path.write_text(content, encoding="utf-8")
    write_document(marker, {"owner": "cordis-installer", "source": str(absolute(source))})
    return absolute(destination)


def client_root(name: str) -> Path:
    variable = "CODEX_HOME" if name == "codex" else "CLAUDE_CONFIG_DIR"
    return absolute(Path(os.environ.get(variable, str(Path.home() / f".{name}"))))


def backup_client(name: str, install_dir: Path) -> Path:
    root = client_root(name)
    destination = install_dir / "backups" / datetime.now(UTC).strftime(f"{name}-%Y%m%dT%H%M%S%fZ")
    destination.mkdir(parents=True, mode=0o700)
    paths = (
        ["config.toml", "plugins/config.json", "plugins/marketplaces.json"]
        if name == "codex"
        else [
            "settings.json",
            ".claude.json",
            "plugins/known_marketplaces.json",
            "plugins/installed_plugins.json",
        ]
    )
    for relative in paths:
        source = root / relative
        if source.is_file():
            target = destination / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
            target.chmod(0o600)
    return destination


def registration_enabled(name: str) -> bool:
    try:
        if name == "codex":
            document = tomllib.loads((client_root(name) / "config.toml").read_text())
            return document.get("plugins", {}).get(PLUGIN, {}).get("enabled") is True
        document = read_document(client_root(name) / "settings.json")
        return document.get("enabledPlugins", {}).get(PLUGIN) is True
    except (OSError, ValueError, InstallerError):
        return False


def configure_client(
    name: str, executable: Path, marketplace: Path, install_dir: Path
) -> dict[str, Any]:
    # Even native listing can initialize client metadata, so snapshot first.
    backup = backup_client(name, install_dir)
    prefix = [str(executable), "plugin"]
    listing = run([*prefix, "marketplace", "list", "--json"])
    try:
        document = json.loads(listing.stdout)
        if name == "codex" and not isinstance(document, dict):
            raise ValueError
        entries = document.get("marketplaces", []) if name == "codex" else document
        if not isinstance(entries, list) or any(not isinstance(entry, dict) for entry in entries):
            raise ValueError
        for entry in entries:
            if entry.get("name") != MARKETPLACE:
                continue
            source = (
                entry.get("marketplaceSource", {}).get("source", entry.get("root"))
                if name == "codex"
                else entry.get("path", entry.get("installLocation"))
            )
            if not source or absolute(Path(source)) != absolute(marketplace):
                raise InstallerError(
                    f"{name}: {MARKETPLACE} belongs to another source; preserve it and choose "
                    "its original --install-dir or explicitly remove that registration yourself"
                )
    except (ValueError, TypeError, AttributeError) as error:
        raise InstallerError(
            f"{name}: unsupported marketplace listing; update the client"
        ) from error
    version = run([str(executable), "--version"]).stdout.strip().splitlines()
    run([*prefix, "marketplace", "add", str(marketplace), *(["--json"] if name == "codex" else [])])
    operation = "add" if name == "codex" else "install"
    scope = ["--scope", "user"] if name == "claude" else []
    run([*prefix, operation, PLUGIN, *scope, "--json"])
    try:
        installed = json.loads(run([*prefix, "list", "--json"]).stdout)
    except ValueError as error:
        raise InstallerError(f"{name}: unsupported plugin listing; update the client") from error
    if name == "codex" and not isinstance(installed, dict):
        raise InstallerError(f"{name}: unsupported plugin listing; update the client")
    entries = installed.get("installed", []) if name == "codex" else installed
    if (
        not isinstance(entries, list)
        or any(not isinstance(item, dict) for item in entries)
        or not any(
            item.get("enabled")
            and (
                item.get("id") == PLUGIN
                or (item.get("name") == "cordis" and item.get("marketplaceName") == MARKETPLACE)
                or item.get("pluginId") == PLUGIN
            )
            for item in entries
        )
    ):
        raise InstallerError(f"{name}: native plugin listing did not confirm enabled {PLUGIN}")
    return {
        "status": "configured",
        "path": str(executable),
        "version": version[0][:120] if version else "unknown",
        "backup": str(backup),
    }


def gateway_ready(url: str) -> bool:
    parts = urlsplit(url)
    health = urlunsplit((parts.scheme, parts.netloc, "/ready", "", ""))
    try:
        with urllib.request.urlopen(health, timeout=3) as response:
            return bool(response.status == 200)
    except (OSError, urllib.error.URLError):
        return False


def stack_configuration(stack_dir: Path, with_stack: bool) -> dict[str, Any]:
    if not (stack_dir / "config/stack.yaml").is_file():
        if with_stack:
            raise InstallerError(
                "--with-stack requires an existing mcp-stack checkout (--stack-dir)"
            )
        return {"status": "unavailable", "detail": "mcp-stack checkout not found"}
    if with_stack:
        for executable in ["make", "git", "docker"]:
            if not shutil.which(executable):
                raise InstallerError(f"--with-stack requires {executable} on PATH")
        run(["docker", "compose", "version"])
        run(["make", "bootstrap"], cwd=stack_dir, timeout=1200)
    python = stack_dir / ".venv/bin/python"
    if not python.is_file():
        return {"status": "pending", "detail": "Run with --with-stack to prepare mcp-stack"}
    script = (
        "import json; from pathlib import Path; from mcp_stack.config import load_config; "
        "g=load_config(Path('config/stack.yaml')).gateway; "
        "print(json.dumps({'url':g.endpoint,'token_env':g.token_env}))"
    )
    result = run([str(python), "-B", "-c", script], cwd=stack_dir)
    document: dict[str, Any] = json.loads(result.stdout)
    validate_gateway(document["url"], document.get("token_env"))
    ready = gateway_ready(document["url"])
    if with_stack and not ready:
        run(["make", "up"], cwd=stack_dir, timeout=1200)
        ready = gateway_ready(document["url"])
    document["status"] = "ready" if ready else "pending"
    if with_stack and not ready:
        raise InstallerError("Stack readiness failed after make up; inspect make health")
    return document


def verify_runtime(python: Path, manifest: Path, runs_dir: Path) -> dict[str, Any]:
    # Native SDK verifies the exact generated argv, without a model turn or run writes.
    plugin = manifest.parent / "marketplace/plugins/cordis/.mcp.json"
    if plugin.is_file():
        definition = read_document(plugin)["mcpServers"]["cordis"]
    else:
        definition = {
            "command": str(python),
            "args": [
                "-m",
                "cordis",
                "--manifest",
                str(manifest),
                "--runs-dir",
                str(runs_dir),
                "mcp",
                "serve",
            ],
        }
    script = """
import asyncio, json, os, sys
from mcp import Client
from mcp.client.stdio import StdioServerParameters
async def check():
    definition=json.loads(sys.argv[1])
    environment=dict(os.environ)
    environment.update(definition.pop('env',{}))
    environment['PYTHONDONTWRITEBYTECODE']='1'
    p=StdioServerParameters(**definition,env=environment)
    async with asyncio.timeout(30), Client(p,cache=None) as client:
        tools=await client.list_tools()
        response=await client.call_tool('cordis_profiles',{'names':['minimal']})
        if response.is_error: raise RuntimeError('Cordis profile inspection failed')
        print(json.dumps({'status':'ready','mcp_tools':len(tools.tools),'model_calls':0}))
asyncio.run(check())
"""
    environment = dict(os.environ)
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    result = run(
        [str(python), "-B", "-c", script, json.dumps(definition)],
        env=environment,
        cwd=Path(tempfile.gettempdir()),
        timeout=45,
    )
    return dict(json.loads(result.stdout))


def diagnose_gateway(python: Path, manifest: Path) -> dict[str, Any]:
    environment = dict(os.environ)
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    result = run(
        [str(python), "-B", "-m", "cordis", "--manifest", str(manifest), "mcp", "doctor"],
        env=environment,
        timeout=45,
    )
    document: dict[str, Any] = json.loads(result.stdout)
    return document


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Install Cordis and configure detected native clients"
    )
    default = Path(os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local/share"))) / "cordis"
    parser.add_argument("--install-dir", type=Path, default=default)
    parser.add_argument(
        "--project-dir", type=Path, help="Project run store (default: current directory)"
    )
    parser.add_argument(
        "--client", choices=["auto", "codex", "claude", "both", "none"], default="auto"
    )
    parser.add_argument("--codex", help="Explicit Codex executable")
    parser.add_argument("--claude", help="Explicit Claude Code executable")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--dry-run", action="store_true", help="Inspect proposed setup without changes"
    )
    mode.add_argument(
        "--check", action="store_true", help="Read existing status and check installed MCP"
    )
    parser.add_argument(
        "--with-stack", action="store_true", help="Bootstrap/start the existing mcp-stack"
    )
    parser.add_argument("--stack-dir", type=Path)
    parser.add_argument("--gateway-url")
    parser.add_argument("--gateway-token-env", help="Credential environment name, never its value")
    parser.add_argument(
        "--manifest", type=Path, help="Trusted manifest to seed a fresh installation"
    )
    parser.add_argument(
        "--allow-tool", action="append", default=[], help="Explicit exact read tool grant"
    )
    return parser


def main(argv: list[str] | None = None, *, source: Path | None = None) -> int:
    args = build_parser().parse_args(argv)
    source = absolute(source or Path(__file__).parents[2])
    install_dir = absolute(args.install_dir)
    project_dir = absolute(args.project_dir or Path.cwd())
    manifest, runs_dir = install_dir / "manifest.json", project_dir / ".runs"
    status: dict[str, Any] = {
        "status": "planned",
        "install_dir": str(install_dir),
        "project_dir": str(project_dir),
        "clients": {},
        "pending": [],
        "errors": [],
    }
    mutation_started = False
    try:
        validate_gateway(args.gateway_url, args.gateway_token_env)
        if args.allow_tool and any(
            not re.fullmatch(r"[a-zA-Z0-9_.-]{1,128}", t) for t in args.allow_tool
        ):
            raise InstallerError("--allow-tool requires an exact tool name")
        seed = read_document(absolute(args.manifest)) if args.manifest else None
        if seed is not None:
            validate_manifest(seed)
        if manifest.exists():
            validate_manifest(read_document(manifest))
        selected = (
            ["codex", "claude"]
            if args.client in {"auto", "both"}
            else ([] if args.client == "none" else [args.client])
        )
        detected = {
            name: detect_client(name, getattr(args, name), project_dir) for name in selected
        }
        for name, executable in detected.items():
            status["clients"][name] = {
                "status": "detected" if executable else "missing",
                "path": str(executable) if executable else None,
            }
        missing = [name for name, executable in detected.items() if not executable]
        for name in missing:
            status["pending"].append(f"{name}: install a native client or provide --{name} PATH")
        if args.dry_run:
            status["runtime"] = {"python": str(runtime_python(install_dir)), "status": "planned"}
            status["stack"] = {"status": "planned" if args.with_stack else "not checked"}
        elif args.check:
            previous = install_dir / "status.json"
            status["previous"] = read_document(previous) if previous.is_file() else None
            if not args.project_dir and status["previous"]:
                project_dir = absolute(Path(status["previous"]["project_dir"]))
                status["project_dir"] = str(project_dir)
                runs_dir = project_dir / ".runs"
            python = runtime_python(install_dir)
            if not python.is_file() or not manifest.is_file():
                raise InstallerError("No installed runtime/manifest; run python3 install.py first")
            status["runtime"] = verify_runtime(python, manifest, runs_dir)
            status["gateway"] = diagnose_gateway(python, manifest)
            servers = status["gateway"].get("servers", [])
            unavailable = not servers or any(
                item.get("status") not in {"connected", "disabled"} for item in servers
            )
            for name, executable in detected.items():
                if executable:
                    enabled = registration_enabled(name)
                    status["clients"][name]["status"] = "enabled" if enabled else "not configured"
                    unavailable = unavailable or not enabled
            status["status"] = "partial" if missing or unavailable else "ready"
        else:
            if sys.version_info < (3, 12):  # noqa: UP036 -- bootstrap supports older Python diagnostics
                raise InstallerError("Cordis requires Python 3.12+; rerun with python3.12 or newer")
            preflight_install_dir(install_dir)
            mutation_started = True
            install_dir.mkdir(parents=True, exist_ok=True)
            write_document(
                install_dir / "installation.json", {"owner": "cordis-installer", "version": 1}
            )
            stack_dir = absolute(args.stack_dir or source.parent / "mcp-stack")
            try:
                status["stack"] = stack_configuration(stack_dir, args.with_stack)
            except InstallerError as error:
                status["stack"] = {"status": "failed", "detail": str(error)}
                if args.with_stack:
                    status["errors"].append(str(error))
            stack = status.get("stack", {})
            existing = read_document(manifest) if manifest.exists() else (seed or {})
            has_gateway = "gateway" in existing.get("servers", {})
            gateway_url = args.gateway_url or (
                stack.get("url") if stack.get("status") == "ready" and not has_gateway else None
            )
            token_env = args.gateway_token_env or (
                stack.get("token_env") if gateway_url and not args.gateway_url else None
            )
            if seed is not None and not manifest.exists():
                write_document(manifest, copy.deepcopy(seed))
            prepare_manifest(manifest, gateway_url, token_env, args.allow_tool)
            python = install_runtime(source, install_dir)
            marketplace = prepare_marketplace(source, install_dir, python, manifest, runs_dir)
            status["runtime"] = verify_runtime(python, manifest, runs_dir)
            status["runtime"]["python"] = str(python)
            status["gateway"] = diagnose_gateway(python, manifest)
            gateway_servers = status["gateway"].get("servers", [])
            gateway_unavailable = not gateway_servers or any(
                item.get("status") not in {"connected", "disabled"} for item in gateway_servers
            )
            status["marketplace"] = str(marketplace)
            for name, executable in detected.items():
                if executable is None:
                    continue
                try:
                    status["clients"][name] = configure_client(
                        name, executable, marketplace, install_dir
                    )
                except (InstallerError, ValueError, OSError) as error:
                    detail = (
                        str(error)
                        if isinstance(error, InstallerError)
                        else "Invalid native client response"
                    )
                    status["clients"][name] = {
                        "status": "failed",
                        "path": str(executable),
                        "detail": detail,
                    }
                    status["errors"].append(f"{name}: {detail}")
            if stack.get("status") != "ready":
                status["pending"].append(
                    "Stack unavailable: use --with-stack or provide a reviewed gateway"
                )
            if token_env and not os.environ.get(token_env):
                status["pending"].append(f"Gateway credential environment {token_env} is missing")
            status["pending"].append(
                "Integration recipes require prerequisites; use cordis integrations doctor --all"
            )
            status["provider_authentication"] = "not checked; use the native client login if needed"
            status["status"] = (
                "failed"
                if status["errors"]
                else ("partial" if missing or gateway_unavailable else "ready")
            )
        if missing and (
            args.client not in {"auto", "none"} or any(getattr(args, n) for n in missing)
        ):
            status["errors"].append("An explicitly selected client is unavailable")
            status["status"] = "failed"
    except (InstallerError, OSError, ValueError) as error:
        detail = (
            str(error)
            if isinstance(error, InstallerError)
            else "Setup could not read/write its owned files"
        )
        status["errors"].append(detail)
        status["status"] = "failed"
    if mutation_started:
        try:
            write_document(install_dir / "status.json", status)
        except (OSError, InstallerError):
            status["errors"].append("Could not save installer status")
            status["status"] = "failed"
    print(json.dumps(status, indent=2, ensure_ascii=False))
    return 1 if status["status"] == "failed" else 0
