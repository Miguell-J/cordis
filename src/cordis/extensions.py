"""CLI adapter for capability/application services; existing run commands stay intact."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import re
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any, cast

from cordis import __version__
from cordis.capabilities.catalog import Catalog
from cordis.capabilities.config import Manifest
from cordis.core.contracts import canonical_json, read_json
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
    audit = agent_commands.add_parser("audit", help="Inspect actual attempt MCP receipts")
    audit.add_argument("run_id", metavar="RUN")
    audit.add_argument("attempt_id", metavar="ATTEMPT")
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
    recipe = recipes.add_parser("serve", help="Start one explicitly selected STDIO adapter")
    recipe.add_argument("name")
    recipe.add_argument("--project-dir", type=Path, required=True)
    recipe.add_argument("--allow-tool", action="append", required=True, dest="allow_tools")
    recipe.add_argument("--token-env", default="CORDIS_INTEGRATION_TOKEN")
    recipe.add_argument("--port", type=int, default=8790)
    for operation in ("doctor", "export"):
        recipe = recipes.add_parser(operation)
        if operation == "export":
            recipe.add_argument("client", choices=("codex", "claude", "cordis", "mcp-one"))
            recipe.add_argument("--endpoint", action="append", default=[], metavar="ID=URL")
            recipe.add_argument("--adapter-token-env", default="CORDIS_INTEGRATION_TOKEN")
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
        if args.integration_command == "serve":
            try:
                from cordis.capabilities.preset_server import serve_preset

                asyncio.run(
                    serve_preset(
                        args.name, args.project_dir, args.allow_tools, args.token_env, args.port
                    )
                )
            except ModuleNotFoundError as error:
                raise CoreError(
                    "DEPENDENCY_MISSING", "Install Cordis with its mcp extra"
                ) from error
            return {"integration": args.name, "stopped": True, "execution_authorized": False}
        names = presets.select(args.names, args.profile, args.all_presets)
        if args.integration_command == "doctor":
            return presets.doctor(names, args.project_dir)
        return presets.export(
            args.client,
            names,
            args.project_dir,
            args.activate,
            args.endpoint,
            args.adapter_token_env,
        )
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
        if args.agent_command == "audit":
            return _inspect_agent_audit(args.runs_dir, args.run_id, args.attempt_id)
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


def _inspect_agent_audit(runs_dir: Path, run_id: str, attempt_id: str) -> dict[str, object]:
    from cordis.storage import RunStore

    try:
        from cordis.capabilities.managed import ManagedBroker
    except ModuleNotFoundError as error:
        raise CoreError("DEPENDENCY_MISSING", "Install Cordis with its mcp extra") from error

    store = RunStore(runs_dir)
    # Public load rebuilds projections. Audit reads the verified snapshot directly
    # and never acquires authority, registers evidence, or changes recovery state.
    run = store._load(run_id)
    execution = run.get("execution")
    attempt = execution["attempts"].get(attempt_id) if execution else None
    if attempt is None:
        raise CoreError("AGENT_ATTEMPT_UNKNOWN", "Select a persisted actual managed attempt")
    context_raw = store._read_bytes(store.path(run_id, f"outcomes/{attempt_id}.context.json"))
    try:
        context = json.loads(context_raw)
    except ValueError:
        raise CoreError("CAPABILITY_AUDIT_INVALID", "Invalid actual attempt context") from None
    inspected = ManagedBroker.inspect_audit(
        store.path(run_id, f"outcomes/{attempt_id}.mcp-audit.json")
    )
    document = cast(dict[str, object], inspected["document"])
    binding = document.get("binding")
    task_id = attempt["task_id"]
    if not isinstance(context, dict) or context_raw != canonical_json(context):
        raise CoreError("CAPABILITY_AUDIT_INVALID", "Invalid actual attempt context")
    plan_ref = context.get("plan_ref")
    if not isinstance(plan_ref, str) or plan_ref not in run["evidence"]:
        raise CoreError("CAPABILITY_AUDIT_INVALID", "Unknown actual attempt plan")
    snapshot = read_json(store.path(run_id, plan_ref))
    store.contracts.validate("plan", snapshot)
    plan = cast(dict[str, object], snapshot)
    task = next(
        (item for item in cast(list[dict[str, object]], plan["tasks"]) if item["id"] == task_id),
        None,
    )
    if task is None:
        raise CoreError("CAPABILITY_AUDIT_INVALID", "Actual attempt task is absent from plan")
    expected_context = {
        "schema_version": "1",
        "run_id": run_id,
        "attempt_id": attempt_id,
        "task_id": task_id,
        "actor": {"id": f"worker-{attempt_id}", "role": task["owner_role"]},
        "plan_ref": plan_ref,
        "plan_revision": attempt["plan_revision"],
        "work_revision": attempt["work_revision"],
        "base": attempt["base"],
        "workspace": str(Path(attempt["workspace"]).absolute()),
        "task": task,
    }
    expected_binding = {
        key: value
        for key, value in expected_context.items()
        if key not in {"schema_version", "task"}
    }
    expected_binding.update(
        context_sha256=hashlib.sha256(context_raw).hexdigest(),
        task_sha256=hashlib.sha256(canonical_json(task)).hexdigest(),
    )
    capabilities = document.get("capabilities")
    if (
        context != expected_context
        or plan["run_id"] != run_id
        or not isinstance(binding, dict)
        or not re.fullmatch(r"[a-f0-9]{64}", str(binding.get("policy_sha256", "")))
        or {key: value for key, value in binding.items() if key != "policy_sha256"}
        != expected_binding
        or not isinstance(capabilities, list)
        or not capabilities
        or any(
            not isinstance(name, str)
            or name.startswith("agent:")
            or name not in cast(list[str], task["allowed_tools"])
            for name in capabilities
        )
        or len(set(capabilities)) != len(capabilities)
    ):
        raise CoreError("CAPABILITY_AUDIT_INVALID", "Audit differs from actual attempt binding")
    policy_binding_verified = False
    argv = attempt["command"]["argv"]
    if "cordis.providers.task_worker" in argv:
        from cordis.providers.tasks import mcp_options

        if (
            len(argv) != 6
            or argv[1:3] != ["-m", "cordis.providers.task_worker"]
            or argv[4] != "--sha256"
            or not re.fullmatch(r"[a-f0-9]{64}", argv[5])
        ):
            raise CoreError("CAPABILITY_AUDIT_INVALID", "Invalid actual frozen worker command")
        job_path = store.path(run_id, f"outcomes/agent-jobs/{argv[5]}.json")
        job_raw = store._read_bytes(job_path)
        job = read_json(job_path)
        if (
            Path(argv[3]).absolute() != job_path
            or hashlib.sha256(job_raw).hexdigest() != argv[5]
            or job_raw != canonical_json(job)
            or not isinstance(job, dict)
            or any(
                job.get(key) != expected_context[key]
                for key in (
                    "schema_version",
                    "run_id",
                    "plan_ref",
                    "plan_revision",
                    "work_revision",
                    "task",
                )
            )
            or job.get("task_sha256") != expected_binding["task_sha256"]
            or not isinstance(job.get("invocation"), dict)
        ):
            raise CoreError("CAPABILITY_AUDIT_INVALID", "Frozen worker differs from actual context")
        options = job["invocation"]
        store.contracts.validate(
            "agent-task-spec",
            {"schema_version": "1", "max_workers": 1, "tasks": {task_id: options}},
        )
        selected_mcp = mcp_options(cast(Any, task), options)
        if (
            selected_mcp is None
            or binding["policy_sha256"] != selected_mcp[0].digest
            or capabilities != selected_mcp[1]
        ):
            raise CoreError("CAPABILITY_AUDIT_INVALID", "Audit differs from frozen MCP selection")
        policy_binding_verified = True
    assert execution is not None
    return {
        **inspected,
        "run_id": run_id,
        "attempt_id": attempt_id,
        "attempt_phase": attempt["phase"],
        "latest_attempt": execution["latest"].get(task_id) == attempt_id,
        "binding_verified": True,
        "policy_binding_verified": policy_binding_verified,
        "completion_gate_approved": False,
    }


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
