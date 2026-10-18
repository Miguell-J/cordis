"""Offline native plugin installation smoke check; never starts a model turn.

Run with an interpreter containing installed cordis[mcp]. All client configuration
and copied marketplace files live under a newly created evidence directory.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def isolated_environment(base: Path) -> dict[str, str]:
    environment = {
        "PATH": os.pathsep.join([str(Path(sys.executable).parent), os.environ.get("PATH", "")]),
        "LANG": "C.UTF-8",
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
        "DISABLE_AUTOUPDATER": "1",
    }
    for key, folder in {
        "HOME": "home",
        "CODEX_HOME": "codex",
        "CLAUDE_CONFIG_DIR": "claude",
        "XDG_CONFIG_HOME": "xdg-config",
        "XDG_CACHE_HOME": "xdg-cache",
        "XDG_DATA_HOME": "xdg-data",
        "XDG_STATE_HOME": "xdg-state",
    }.items():
        path = base / folder
        path.mkdir()
        environment[key] = str(path)
    return environment


async def check_mcp(folder: Path, environment: dict[str, str], cwd: Path) -> dict[str, object]:
    from mcp import Client
    from mcp.client.stdio import StdioServerParameters

    definition = json.loads((folder / ".mcp.json").read_text())["mcpServers"]["cordis"]
    server = StdioServerParameters(**definition, env=environment, cwd=str(cwd))
    async with asyncio.timeout(30), Client(server, cache=None) as client:
        listing = await client.list_tools()
        tools = sorted(tool.name for tool in listing.tools)
        assert "cordis_verify" in tools
        result = await client.call_tool("cordis_profiles", {"names": ["minimal"]})
        assert not result.is_error
        return {"tools": tools, "profiles": result.model_dump(mode="json", by_alias=True)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", default="codex", help="Codex executable")
    parser.add_argument("--claude", default="claude", help="Claude Code executable")
    parser.add_argument(
        "--output-dir", type=Path, help="New directory for isolated state and evidence"
    )
    args = parser.parse_args()
    base = args.output_dir
    if base is None:
        base = Path(tempfile.mkdtemp(prefix="cordis-plugin-check-"))
    else:
        base = base.resolve()
        base.mkdir(parents=True, exist_ok=False)
    environment = isolated_environment(base)
    root = Path(__file__).resolve().parents[1]
    marketplace = base / "marketplace"
    for source in ["plugins/cordis", ".agents/plugins", ".claude-plugin"]:
        shutil.copytree(root / source, marketplace / source)
    cwd = base / "work"
    cwd.mkdir()
    print(f"Isolated plugin evidence: {base}", flush=True)

    def run(name: str, command: list[str]) -> str:
        result = subprocess.run(
            command, cwd=cwd, env=environment, capture_output=True, text=True, timeout=45
        )
        (base / f"{name}.json").write_text(
            json.dumps(
                {
                    "argv": command,
                    "exit_code": result.returncode,
                    "stdout": result.stdout,
                    "stderr": result.stderr,
                },
                indent=2,
            )
            + "\n"
        )
        if result.returncode:
            raise RuntimeError(
                f"{name} exited {result.returncode}: {result.stderr or result.stdout}"
            )
        print(f"{name}: passed", flush=True)
        return result.stdout

    run("codex-version", [args.codex, "--version"])
    run("claude-version", [args.claude, "--version"])
    run(
        "codex-marketplace",
        [args.codex, "plugin", "marketplace", "add", str(marketplace), "--json"],
    )
    installed = json.loads(
        run("codex-install", [args.codex, "plugin", "add", "cordis@cordis-local", "--json"])
    )
    codex_folder = Path(installed["installedPath"])
    codex_listing = json.loads(
        run(
            "codex-list",
            [args.codex, "plugin", "list", "--marketplace", "cordis-local", "--json"],
        )
    )
    assert any(item["enabled"] for item in codex_listing["installed"])
    run(
        "claude-plugin-validate",
        [args.claude, "plugin", "validate", str(marketplace / "plugins/cordis"), "--strict"],
    )
    run(
        "claude-marketplace-validate",
        [args.claude, "plugin", "validate", str(marketplace), "--strict"],
    )
    run("claude-marketplace", [args.claude, "plugin", "marketplace", "add", str(marketplace)])
    run("claude-install", [args.claude, "plugin", "install", "cordis@cordis-local", "--json"])
    claude_listing = json.loads(run("claude-list", [args.claude, "plugin", "list", "--json"]))
    claude_plugin = next(item for item in claude_listing if item["id"] == "cordis@cordis-local")
    assert claude_plugin["enabled"] and "cordis" in claude_plugin["mcpServers"]
    run("claude-details", [args.claude, "plugin", "details", "cordis"])
    claude_folder = Path(claude_plugin.get("readFromFolder") or claude_plugin["installPath"])
    results = {}
    for name, folder in [("codex", codex_folder), ("claude", claude_folder)]:
        folder.resolve().relative_to(base)
        skill = folder / "skills/cordis/SKILL.md"
        assert skill.is_file() and (skill.parent / "references/workflow.md").is_file()
        results[name] = asyncio.run(check_mcp(folder, environment, cwd))
        print(f"{name} installed MCP initialize/list/call: passed", flush=True)
    (base / "mcp.json").write_text(json.dumps(results, indent=2) + "\n")
    (base / "summary.json").write_text(
        json.dumps({"passed": True, "model_calls": 0, "client_state_root": str(base)}, indent=2)
        + "\n"
    )


if __name__ == "__main__":
    main()
