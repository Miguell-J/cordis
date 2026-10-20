"""Small JSON command interface; all orchestration rules live below this boundary."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING, NoReturn, cast

from cordis import __version__
from cordis.core.contracts import (
    CONTRACT_NAMES,
    Contracts,
    canonical_json,
    read_json,
)
from cordis.core.dag import TaskDAG
from cordis.core.errors import CoreError
from cordis.core.state import Actor, Profile, RunState, State
from cordis.storage import RunStore, checked_plan

if TYPE_CHECKING:
    from cordis.application import Runtime


class ArgumentParser(argparse.ArgumentParser):
    """Keep command errors machine-readable without printing an extra usage banner."""

    def error(self, message: str) -> NoReturn:
        raise CoreError("ARGUMENT_INVALID", message)


def _actor_options(parser: argparse.ArgumentParser, *, role: str | None = None) -> None:
    parser.add_argument("--actor-id", required=True)
    if role is None:
        parser.add_argument("--actor-role", required=True)
    else:
        parser.set_defaults(actor_role=role)
    parser.add_argument("--reason", required=True)


def _evidence_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--evidence", action="append", default=[], metavar="REFERENCE")


def build_parser() -> ArgumentParser:
    parser = ArgumentParser(
        prog="cordis",
        description="Audit orchestration state and run explicitly authorized local commands.",
        allow_abbrev=False,
    )
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--runs-dir", type=Path, default=Path(".runs"))
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("schemas", help="Check canonical JSON Schemas")

    profiles = commands.add_parser("profiles", help="Prepare pinned domain policies and packages")
    profile_commands = profiles.add_subparsers(dest="profile_command", required=True)
    show = profile_commands.add_parser("show")
    show.add_argument("profile", choices=("software", "science"))
    prepare = profile_commands.add_parser("prepare")
    prepare.add_argument("profile", choices=("software", "science"))
    prepare.add_argument("file", type=Path, metavar="PLAN")
    prepare.add_argument("specification", type=Path, metavar="SPEC")
    package = profile_commands.add_parser("package")
    package.add_argument("run_id", metavar="RUN")
    package.add_argument("file", type=Path, metavar="MANIFEST")
    _actor_options(package)
    verify_package = profile_commands.add_parser("verify")
    verify_package.add_argument("run_id", metavar="RUN")
    verify_package.add_argument("reference", metavar="REFERENCE")

    validate = commands.add_parser("validate", help="Validate a contract document")
    validate.add_argument("kind", choices=CONTRACT_NAMES)
    validate.add_argument("file", type=Path)

    init = commands.add_parser("init", help="Create a run from a validated plan")
    init.add_argument("file", type=Path, metavar="PLAN")
    init.add_argument("--profile", choices=("software", "science"), default="software")
    init.add_argument("--orchestrator", required=True, metavar="ID")

    for name, help_text in (
        ("status", "Inspect persisted state and current gate evaluation"),
        ("ready", "List ready tasks and dependency blockers"),
        ("check", "Evaluate completion; exit 1 when mandatory conditions are missing"),
    ):
        command = commands.add_parser(name, help=help_text)
        command.add_argument("run_id", metavar="RUN")

    transition = commands.add_parser("transition", help="Record a permitted stage transition")
    transition.add_argument("run_id", metavar="RUN")
    transition.add_argument("state", metavar="STATE")
    _actor_options(transition, role="orchestrator")
    _evidence_options(transition)
    transition.add_argument("--resume", metavar="STATE")
    transition.add_argument("--wait-gate", action="append", default=[], metavar="GATE")
    transition.add_argument("--repair-task", action="append", default=[], metavar="TASK")

    evidence = commands.add_parser("evidence", help="Import an immutable local evidence file")
    evidence.add_argument("run_id", metavar="RUN")
    evidence.add_argument("file", type=Path)
    evidence.add_argument("--kind", choices=("evidence", "artifact"), default="evidence")
    _actor_options(evidence)

    task = commands.add_parser("task", help="Record externally executed task activity")
    task_commands = task.add_subparsers(dest="task_command", required=True)
    start = task_commands.add_parser("start", help="Record task start after eligibility checks")
    start.add_argument("run_id", metavar="RUN")
    start.add_argument("task_id", metavar="TASK")
    _actor_options(start)
    result = task_commands.add_parser("result", help="Ingest an AgentResult contract")
    result.add_argument("run_id", metavar="RUN")
    result.add_argument("file", type=Path)
    _actor_options(result)

    gate = commands.add_parser("gate", help="Record report-backed gates and human decisions")
    gate_commands = gate.add_subparsers(dest="gate_command", required=True)
    report = gate_commands.add_parser("report", help="Ingest a gate report")
    report.add_argument("run_id", metavar="RUN")
    report.add_argument("kind", choices=("plan_audit", "integration", "validation", "global_audit"))
    report.add_argument("file", type=Path)
    _actor_options(report)
    human = gate_commands.add_parser("human", help="Record an externally obtained human decision")
    human.add_argument("run_id", metavar="RUN")
    human.add_argument("gate", metavar="GATE")
    _actor_options(human, role="human")
    _evidence_options(human)
    human.add_argument("--deny", action="store_true")
    require = gate_commands.add_parser("require", help="Require an explicit human gate")
    require.add_argument("run_id", metavar="RUN")
    require.add_argument("gate", metavar="GATE")
    _actor_options(require, role="orchestrator")
    _evidence_options(require)

    plan = commands.add_parser("plan", help="Install a revised plan through the runtime")
    plan_commands = plan.add_subparsers(dest="plan_command", required=True)
    install = plan_commands.add_parser("install", help="Install a validated plan revision")
    install.add_argument("run_id", metavar="RUN")
    install.add_argument("file", type=Path)
    _actor_options(install, role="orchestrator")
    _evidence_options(install)
    for name in ("migrate", "recover-lock"):
        mutation = commands.add_parser(name, help="Explicit snapshot/legacy lock recovery")
        mutation.add_argument("run_id", metavar="RUN")
        _actor_options(mutation, role="orchestrator")

    execution = commands.add_parser("execution", help="Trusted local isolated execution adapter")
    operations = execution.add_subparsers(dest="execution_command", required=True)
    scopes = operations.add_parser("scopes", help="Inspect declared scope overlaps")
    scopes.add_argument("run_id", metavar="RUN")
    for name in ("configure", "run", "recover", "integrate", "retry", "classify"):
        operation = operations.add_parser(name)
        operation.add_argument("run_id", metavar="RUN")
        role = (
            "integrator"
            if name == "integrate"
            else "failure-analyst"
            if name == "classify"
            else "orchestrator"
        )
        _actor_options(operation, role=role)
        if name == "configure":
            operation.add_argument("--repository", type=Path, required=True)
        if name == "run":
            operation.add_argument("file", type=Path, metavar="SPEC")
        if name in {"retry", "classify"}:
            operation.add_argument("failure_id", metavar="FAILURE")
            _evidence_options(operation)
        if name == "retry":
            operation.add_argument("--change", required=True)
        if name == "classify":
            operation.add_argument("category", metavar="CATEGORY")
    dashboard = commands.add_parser("dashboard", help="Export read-only orchestration metadata")
    dashboard_commands = dashboard.add_subparsers(dest="dashboard_command", required=True)
    export = dashboard_commands.add_parser("export")
    export.add_argument("--output-dir", type=Path, required=True)
    export.add_argument("--run", dest="run_ids", action="append")
    export.add_argument("--limit", type=int, default=20)
    export.add_argument("--watch", action="store_true")
    export.add_argument("--interval", type=float, default=2)
    delivery = commands.add_parser("delivery", help="Publish an independently reviewed integration")
    delivery_commands = delivery.add_subparsers(dest="delivery_command", required=True)
    publish = delivery_commands.add_parser("publish")
    publish.add_argument("run_id", metavar="RUN")
    publish.add_argument("--repository", type=Path, required=True)
    publish.add_argument("--expected-head", required=True)
    publish.add_argument("--expected-branch", required=True)
    publish.add_argument("--recover", action="store_true")
    _actor_options(publish, role="orchestrator")
    from cordis.extensions import register

    register(parser, commands, profile_commands)
    return parser


def _text(args: argparse.Namespace, name: str) -> str:
    return cast(str, getattr(args, name))


def _references(args: argparse.Namespace, name: str = "evidence") -> list[str]:
    return cast(list[str], getattr(args, name))


def _file(args: argparse.Namespace) -> Path:
    return cast(Path, args.file)


def _actor(args: argparse.Namespace) -> Actor:
    return Actor(id=_text(args, "actor_id"), role=_text(args, "actor_role"))


def _summary(run: RunState) -> dict[str, object]:
    return {
        "run_id": run["run_id"],
        "state": run["state"],
        "status": run["status"],
        "plan_revision": run["plan_revision"],
        "work_revision": run["work_revision"],
        "completed_gates": run["completed_gates"],
    }


def _mutate(runtime: Runtime, args: argparse.Namespace) -> dict[str, object]:
    command = _text(args, "command")
    run_id = _text(args, "run_id")
    actor = _actor(args)
    reason = _text(args, "reason")
    if command == "migrate":
        return _summary(runtime.store.migrate(run_id, actor, reason))
    if command == "recover-lock":
        runtime.store.recover_lock(run_id, actor, reason)
        return _summary(runtime.store.load(run_id))
    if command == "execution":
        from cordis.execution.service import Executor

        executor = Executor(runtime)
        operation = _text(args, "execution_command")
        if operation == "configure":
            run = executor.configure(run_id, cast(Path, args.repository), actor, reason)
        elif operation == "run":
            run = executor.run(run_id, read_json(_file(args)), actor, reason)
        elif operation == "recover":
            run = executor.recover(run_id, actor, reason)
        elif operation == "integrate":
            from cordis.execution.integration import integrate

            run = integrate(executor, run_id, actor, reason)
        elif operation == "retry":
            run = executor.retry(
                run_id,
                _text(args, "failure_id"),
                _text(args, "change"),
                actor,
                reason,
                _references(args),
            )
        else:
            run = executor.classify(
                run_id,
                _text(args, "failure_id"),
                _text(args, "category"),
                actor,
                reason,
                _references(args),
            )
        failures = run.get("execution")
        return {**_summary(run), "failures": failures["failures"] if failures else {}}
    if command == "evidence":
        reference = runtime.import_evidence(
            run_id, _file(args), actor, reason, kind=_text(args, "kind")
        )
        return {"run_id": run_id, "reference": reference}
    if command == "transition":
        return _summary(
            runtime.transition(
                run_id,
                cast(State, args.state),
                actor,
                reason,
                _references(args),
                resume=cast(State | None, args.resume),
                wait_gates=_references(args, "wait_gate"),
                repair_tasks=_references(args, "repair_task"),
            )
        )
    if command == "task":
        if args.task_command == "start":
            return _summary(runtime.start_task(run_id, _text(args, "task_id"), actor, reason))
        return _summary(runtime.record_task(run_id, read_json(_file(args)), actor, reason))
    if command == "gate":
        if args.gate_command == "report":
            return _summary(
                runtime.record_report(
                    run_id, _text(args, "kind"), read_json(_file(args)), actor, reason
                )
            )
        if args.gate_command == "human":
            return _summary(
                runtime.human_decision(
                    run_id,
                    _text(args, "gate"),
                    actor,
                    reason,
                    _references(args),
                    approved=not args.deny,
                )
            )
        return _summary(
            runtime.require_human(run_id, _text(args, "gate"), actor, reason, _references(args))
        )
    if command == "plan":
        return _summary(
            runtime.install_plan(run_id, read_json(_file(args)), actor, reason, _references(args))
        )
    raise CoreError("ARGUMENT_INVALID", f"Unsupported command: {command}")


def _dispatch(args: argparse.Namespace) -> tuple[dict[str, object], int]:
    if args.command == "dashboard":
        from cordis.observability.commands import export_command

        return export_command(args), 0
    if args.command == "delivery":
        from cordis.application import Runtime
        from cordis.providers.publication import Delivery

        return Delivery(Runtime(RunStore(args.runs_dir))).publish(
            args.run_id,
            args.repository,
            args.expected_head,
            _actor(args),
            args.reason,
            expected_branch=args.expected_branch,
            recover=args.recover,
        ), 0
    from cordis.extensions import dispatch

    extended = dispatch(args)
    if extended is not None:
        return extended, 0
    command = _text(args, "command")
    if command == "profiles":
        from .profiles.service import ProfileService, definition, prepare

        contracts = Contracts()
        operation = _text(args, "profile_command")
        if operation == "show":
            return dict(definition(contracts, _text(args, "profile"))), 0
        if operation == "prepare":
            return dict(
                prepare(
                    contracts,
                    _text(args, "profile"),
                    read_json(_file(args)),
                    read_json(cast(Path, args.specification)),
                )
            ), 0
        from .application import Runtime

        service = ProfileService(Runtime(RunStore(cast(Path, args.runs_dir), contracts)))
        run_id = _text(args, "run_id")
        if operation == "verify":
            return {"valid": True, "package": service.verify(run_id, _text(args, "reference"))}, 0
        reference = service.package(
            run_id, read_json(_file(args)), _actor(args), _text(args, "reason")
        )
        return {"run_id": run_id, "reference": reference}, 0
    if command in {"schemas", "validate"}:
        contracts = Contracts()
        if command == "schemas":
            return {"valid": True, "schemas": contracts.check_all()}, 0
        document = read_json(_file(args))
        kind = _text(args, "kind")
        if kind == "plan":
            plan = checked_plan(contracts, document)
            dag = TaskDAG(plan["tasks"])
            return {
                "valid": True,
                "contract": kind,
                "task_ids": list(dag.task_ids),
                "ready": dag.ready({task_id: "pending" for task_id in dag.task_ids}),
            }, 0
        contracts.validate(kind, document)
        return {"valid": True, "contract": kind}, 0
    store = RunStore(cast(Path, args.runs_dir))
    if command == "init":
        run = store.create(
            read_json(_file(args)), cast(Profile, args.profile), _text(args, "orchestrator")
        )
        return _summary(run), 0
    from cordis.application import Runtime

    runtime = Runtime(store)
    if command in {"status", "ready", "check"}:
        status = runtime.inspect(_text(args, "run_id"))
        if command == "ready":
            return {
                "run_id": _text(args, "run_id"),
                "ready": status["ready"],
                "blocked": status["blocked"],
            }, 0
        code = 1 if command == "check" and not status["completion_eligible"] else 0
        return status, code
    if command == "execution" and args.execution_command == "scopes":
        from cordis.execution.service import Executor

        return {
            "run_id": _text(args, "run_id"),
            "overlaps": Executor(runtime).overlaps(_text(args, "run_id")),
        }, 0
    return _mutate(runtime, args), 0


def main(argv: Sequence[str] | None = None) -> int:
    """Exit 0 on success, 1 on unmet completion, 2 on invalid input/operation."""
    try:
        args = build_parser().parse_args(argv)
        if args.command == "mcp" and args.mcp_command == "serve":
            from cordis.extensions import serve

            serve(args)
            return 0
        result, code = _dispatch(args)
        sys.stdout.write(canonical_json(result).decode("utf-8"))
        return code
    except CoreError as error:
        payload = {"error": {"code": error.code, "message": error.message}}
    except OSError as error:
        payload = {"error": {"code": "IO_ERROR", "message": str(error)}}
    sys.stderr.write(canonical_json(payload).decode("utf-8"))
    return 2


def legacy_main(argv: Sequence[str] | None = None) -> int:
    sys.stderr.write("Deprecated: codex-orchestrator is now cordis; update your command.\n")
    return main(argv)
