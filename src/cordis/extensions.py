"""CLI adapter for capability/application services; existing run commands stay intact."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any, cast

from cordis import __version__
from cordis.capabilities.catalog import Catalog
from cordis.capabilities.config import Manifest
from cordis.core.contracts import read_json
from cordis.core.errors import CoreError
from cordis.providers.base import AgentExecution, AgentSession
from cordis.providers.service import Providers


def register(parser: argparse.ArgumentParser, commands: Any, profile_commands: Any) -> None:
    parser.add_argument(
        "--manifest",
        type=Path,
        action="append",
        default=[],
        help="Trusted user/project/session layers, lowest precedence first",
    )
    commands.add_parser("doctor", help="Diagnose local providers and declared capabilities")
    providers = commands.add_parser("providers")
    providers.add_subparsers(dest="provider_command", required=True).add_parser("list")
    agents = commands.add_parser("agents", help="Explicit independent read-only agent execution")
    agent_commands = agents.add_subparsers(dest="agent_command", required=True)
    agent_commands.add_parser("list")
    run = agent_commands.add_parser("run")
    run.add_argument("file", type=Path, help="Local UTF-8 prompt file; passed on stdin")
    run.add_argument("--provider", choices=("codex", "claude"), required=True)
    run.add_argument("--cwd", type=Path, default=Path.cwd())
    run.add_argument("--session")
    run.add_argument("--model")
    run.add_argument("--timeout", type=float, default=300)
    run.add_argument("--max-budget-usd", type=float)
    run.add_argument("--output-schema", type=Path)
    run.add_argument("--delegated", action="store_true")
    execute = agent_commands.add_parser(
        "execute", help="Run task-bound read-only proposals through managed execution"
    )
    execute.add_argument("run_id", metavar="RUN")
    execute.add_argument("file", type=Path, metavar="SPEC")
    execute.add_argument("--actor-id", required=True)
    execute.add_argument("--reason", required=True)
    profile_commands.add_parser("list", help="List capability profiles")
    resolve = profile_commands.add_parser("resolve", help="Compose capability profiles")
    resolve.add_argument("names", nargs="*")
    config = commands.add_parser(
        "config", help="Print a client registration; never edit client files"
    )
    config.add_argument("client", choices=("codex", "claude"))
    integrations = commands.add_parser(
        "integrations", help="Export reviewed MCP recipes and diagnose local prerequisites"
    )
    recipes = integrations.add_subparsers(dest="integration_command", required=True)
    recipes.add_parser("list")
    recipe = recipes.add_parser("show")
    recipe.add_argument("name")
    for operation in ("doctor", "export"):
        recipe = recipes.add_parser(operation)
        if operation == "export":
            recipe.add_argument("client", choices=("codex", "claude", "cordis"))
            recipe.add_argument(
                "--activate",
                action="store_true",
                help="Enable selected Codex entries on client load",
            )
        recipe.add_argument("names", nargs="*")
        recipe.add_argument("--profile", action="append", default=[])
        recipe.add_argument("--all", action="store_true", dest="all_presets")
        recipe.add_argument("--project-dir", type=Path)
    mcp = commands.add_parser("mcp", help="Catalog and controlled native MCP interface")
    operations = mcp.add_subparsers(dest="mcp_command", required=True)
    for name in ("list", "search"):
        search = operations.add_parser(name)
        search.add_argument("query", nargs="?", default="")
        search.add_argument("--category")
        search.add_argument("--capability")
        search.add_argument("--profile", action="append")
        search.add_argument("--offset", type=int, default=0)
        search.add_argument("--limit", type=int, default=10)
    show = operations.add_parser("show")
    show.add_argument("name")
    operations.add_parser("doctor")
    tools = operations.add_parser(
        "tools", help="Load summaries or one schema from an enrolled server"
    )
    tools.add_argument("server")
    tools.add_argument("--schema")
    tools.add_argument("--offset", type=int, default=0)
    call = operations.add_parser("call", help="One allowlisted call; never retried automatically")
    call.add_argument("server")
    call.add_argument("tool")
    call.add_argument("file", type=Path, help="JSON arguments file")
    call.add_argument(
        "--approve-destructive",
        action="store_true",
        help="Explicit local operator approval for this single operation",
    )
    serve = operations.add_parser("serve")
    serve.add_argument("--transport", choices=("stdio", "http"), default="stdio")
    serve.add_argument("--port", type=int, default=8770)


def dispatch(args: argparse.Namespace) -> dict[str, object] | None:
    command = args.command
    if command not in {"doctor", "providers", "agents", "config", "mcp", "integrations"} and not (
        command == "profiles" and args.profile_command in {"list", "resolve"}
    ):
        return None
    manifest = Manifest(cast(list[Path], args.manifest))
    catalog = Catalog(manifest)
    if command == "integrations":
        from cordis.capabilities.presets import IntegrationPresets

        presets = IntegrationPresets()
        if args.integration_command == "list":
            return presets.listing()
        if args.integration_command == "show":
            return presets.detail(args.name)
        names = presets.select(args.names, args.profile, args.all_presets)
        if args.integration_command == "doctor":
            return presets.doctor(names, args.project_dir)
        return presets.export(args.client, names, args.project_dir, args.activate)
    if command == "doctor":
        return {
            "version": __version__,
            "providers": Providers().describe(),
            "servers": manifest.diagnostics(),
            "capabilities": catalog.resolve(),
            "managed_execution_platform": "linux",
            "current_platform": sys.platform,
        }
    if command == "providers" or command == "agents" and args.agent_command == "list":
        return {"providers": Providers().describe()}
    if command == "agents":
        if args.agent_command == "execute":
            from cordis.application import Runtime
            from cordis.core.state import Actor
            from cordis.providers.tasks import AgentTasks
            from cordis.storage import RunStore

            runtime = Runtime(RunStore(cast(Path, args.runs_dir)))
            run_state = AgentTasks(runtime).run(
                args.run_id,
                read_json(cast(Path, args.file)),
                Actor(id=args.actor_id, role="orchestrator"),
                args.reason,
            )
            managed = run_state.get("execution")
            return {
                "run_id": run_state["run_id"],
                "state": run_state["state"],
                "task_status": run_state["task_status"],
                "failures": managed["failures"] if managed else {},
                "mode": "managed-read-only-proposals",
                "completion_gate_approved": False,
            }
        path = cast(Path, args.file)
        if not path.is_file() or path.stat().st_size > 1024 * 1024:
            raise CoreError("AGENT_REQUEST_INVALID", "Prompt must be a local file <= 1 MiB")
        try:
            prompt = path.read_text(encoding="utf-8")
        except UnicodeError as error:
            raise CoreError("AGENT_REQUEST_INVALID", "Prompt must be valid UTF-8") from error
        request = AgentExecution(
            prompt,
            args.cwd,
            AgentSession(args.provider, args.session),
            args.model,
            timeout_seconds=args.timeout,
            max_budget_usd=args.max_budget_usd,
            output_schema=args.output_schema,
            delegated=args.delegated,
        )
        return {
            "result": asdict(asyncio.run(Providers().run(request, preferred=args.provider))),
            "mode": "independent-read-only",
            "completion_gate_approved": False,
        }
    if command == "profiles":
        if args.profile_command == "list":
            return {"profiles": catalog.profiles}
        return catalog.resolve(args.names or None)
    if command == "config":
        # Explicit argv registration works across OSs and avoids activating a shell.
        arguments = ["-m", "cordis"]
        for path in cast(list[Path], args.manifest):
            arguments.extend(["--manifest", str(path.resolve())])
        arguments.extend(["mcp", "serve"])
        if args.client == "claude":
            return {"mcpServers": {"cordis": {"command": sys.executable, "args": arguments}}}
        return {
            "format": "toml",
            "content": (
                "[mcp_servers.cordis]\ncommand = "
                + json.dumps(sys.executable)
                + "\nargs = "
                + json.dumps(arguments)
                + "\n"
            ),
        }
    if command == "mcp":
        operation = args.mcp_command
        if operation in {"list", "search"}:
            return catalog.search(
                args.query,
                category=args.category,
                capability=args.capability,
                profiles=args.profile,
                offset=args.offset,
                limit=args.limit,
            )
        if operation == "show":
            return catalog.detail(args.name)
        try:
            from cordis.mcp.client import GatewayClient

            client = GatewayClient(manifest)
            if operation == "doctor":
                return {"servers": asyncio.run(client.doctor())}
            if operation == "tools":
                return asyncio.run(
                    client.tools(args.server, schema=args.schema, offset=args.offset)
                )
            if operation == "call":
                arguments_document = read_json(args.file)
                if not isinstance(arguments_document, dict):
                    raise CoreError("MCP_ARGUMENT", "Expected an arguments object")
                return asyncio.run(
                    client.call(
                        args.server,
                        args.tool,
                        arguments_document,
                        approve_destructive=args.approve_destructive,
                    )
                )
        except ModuleNotFoundError as error:
            raise CoreError("DEPENDENCY_MISSING", "Install Cordis with its mcp extra") from error
        except CoreError:
            raise
        except Exception as error:
            raise CoreError(
                "MCP_OPERATION_FAILED", "MCP operation failed; no automatic retry"
            ) from error
    return None


def serve(args: argparse.Namespace) -> None:
    try:
        from cordis.mcp.server import create_server

        server = create_server(Manifest(args.manifest), args.runs_dir)
        os.environ.setdefault("CORDIS_AGENT_DEPTH", "1")
        if args.transport == "stdio":
            server.run()
        else:
            import uvicorn

            if not 1024 <= args.port <= 65535:
                raise CoreError("ARGUMENT_INVALID", "HTTP port must be 1024–65535")
            uvicorn.run(
                server.streamable_http_app(
                    json_response=True, stateless_http=True, max_request_body_size=256 * 1024
                ),
                host="127.0.0.1",
                port=args.port,
                access_log=False,
            )
    except ModuleNotFoundError as error:
        raise CoreError("DEPENDENCY_MISSING", "Install Cordis with its mcp extra") from error
