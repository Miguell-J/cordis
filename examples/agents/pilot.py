"""Opt-in provider pilot; preparation/inspection never invoke a provider or approve gates."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import random
import re
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

from cordis.application import Runtime, command
from cordis.core.contracts import canonical_json, read_json
from cordis.core.errors import CoreError
from cordis.core.evidence import require_orchestrator, validate_actor
from cordis.core.execution import require_settled
from cordis.core.state import Actor
from cordis.execution.service import Executor, execution
from cordis.providers.task_worker import regular_document
from cordis.providers.tasks import AgentTasks
from cordis.storage import RunStore

OUTPUT = "proposals/T001.json"
SOURCE = "inventory.json"
MAX_BYTES = 2 * 1024 * 1024


def require(condition: bool, message: str, code: str = "PILOT_BINDING") -> None:
    if not condition:
        raise CoreError(code, message)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git(repository: Path, *args: str) -> bytes:
    environment = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    environment.update(
        GIT_TERMINAL_PROMPT="0",
        GIT_AUTHOR_NAME="Cordis pilot",
        GIT_AUTHOR_EMAIL="pilot@localhost",
        GIT_COMMITTER_NAME="Cordis pilot",
        GIT_COMMITTER_EMAIL="pilot@localhost",
    )
    result = subprocess.run(
        [
            "git",
            "-c",
            "core.hooksPath=/dev/null",
            "-c",
            "commit.gpgSign=false",
            "-C",
            str(repository),
            *args,
        ],
        env=environment,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=30,
    )
    require(result.returncode == 0, "Pilot Git operation failed", "PILOT_GIT")
    return result.stdout


def blob(repository: Path, commit: str, name: str) -> bytes:
    require(bool(re.fullmatch(r"(?:[a-f0-9]{40}|[a-f0-9]{64})", commit)), "Invalid commit ID")
    entry = git(repository, "ls-tree", commit, "--", name).decode().strip().split()
    require(
        len(entry) == 4 and entry[0] == "100644" and entry[1] == "blob" and entry[3] == name,
        "Expected an ordinary committed pilot file",
    )
    size = int(git(repository, "cat-file", "-s", entry[2]))
    require(0 < size <= MAX_BYTES, "Committed pilot file exceeds the inspection limit")
    return git(repository, "cat-file", "blob", entry[2])


def strict_json(content: str | bytes) -> object:
    def pairs(values: list[tuple[str, object]]) -> dict[str, object]:
        document = dict(values)
        require(len(document) == len(values), "Duplicate JSON properties", "PILOT_ANSWER")
        return document

    def constant(value: str) -> object:
        raise CoreError("PILOT_ANSWER", "Non-finite JSON values are not accepted")

    try:
        return json.loads(content, object_pairs_hook=pairs, parse_constant=constant)
    except (ValueError, UnicodeError, RecursionError) as error:
        raise CoreError("PILOT_ANSWER", "Expected one strict JSON answer") from error


def inventory(seed: int) -> dict:
    generator = random.Random(seed)
    quantities = generator.sample(range(1, 40), 5)
    return {
        "marker": f"pilot-{seed}-{generator.getrandbits(64):016x}",
        "items": [
            {"sku": f"SKU-{index:03}", "active": index in (1, 3, 4), "quantity": quantity}
            for index, quantity in enumerate(quantities, 1)
        ],
    }


def task(provider: str) -> dict:
    return {
        "schema_version": "0.1",
        "id": "T001",
        "owner_role": "worker",
        "goal": (
            "Read inventory.json and return ONLY a JSON object with exactly these keys: "
            "marker (copy the source marker), active_skus (sorted SKU strings of active items), "
            "total_active_quantity (integer sum of active item quantities), least_stock_sku "
            "(SKU of the active item with the smallest quantity). No Markdown or extra text."
        ),
        "dependencies": [],
        "inputs": [SOURCE],
        "write_scope": [OUTPUT],
        "allowed_tools": [f"agent:{provider}"],
        "constraints": ["Read-only proposal; never run suggested code or approve workflow gates"],
        "acceptance_criteria": ["The strict JSON answer matches the committed source inventory"],
        "risk": "low",
        "outputs": [OUTPUT],
        "required_validation": ["live-proposal"],
    }


def create_file(path: Path, content: bytes) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "wb") as destination:
        destination.write(content)
        destination.flush()
        os.fsync(destination.fileno())


def prepare(
    root: Path,
    run_id: str,
    *,
    provider: str,
    model: str,
    account_label: str,
    consumption_note: str,
    timeout_seconds: float = 120,
    max_budget_usd: float | None = None,
    seed: int = 42,
    delegated: bool = False,
    actor_id: str = "pilot-orchestrator",
) -> dict:
    store = RunStore(root)
    directory = store.directory(run_id)
    actor = Actor(id=actor_id, role="orchestrator")
    validate_actor(actor)
    require(provider in {"codex", "claude"}, "Choose codex or claude", "PILOT_OPTIONS")
    require(
        all(
            isinstance(value, str) and value.strip() and "\x00" not in value and len(value) <= 1024
            for value in (model, account_label, consumption_note)
        ),
        "Provide a model and nonsecret account/consumption labels",
        "PILOT_OPTIONS",
    )
    require(
        math.isfinite(timeout_seconds) and 1 <= timeout_seconds <= 120,
        "Pilot timeout must be between 1 and 120 seconds",
        "PILOT_OPTIONS",
    )
    require(
        type(seed) is int and 0 <= seed < 2**32,
        "Seed must be an unsigned 32-bit integer",
        "PILOT_OPTIONS",
    )
    if provider == "codex":
        require(max_budget_usd is None, "Codex does not enforce a USD cap", "PILOT_OPTIONS")
    else:
        require(
            max_budget_usd is not None and math.isfinite(max_budget_usd) and max_budget_usd > 0,
            "Claude pilot requires a positive USD cap",
            "PILOT_OPTIONS",
        )
    options = {
        "provider": provider,
        "model": model,
        "output": OUTPUT,
        "timeout_seconds": timeout_seconds,
        "max_output_bytes": 256 * 1024,
        "delegated": delegated,
    }
    if max_budget_usd is not None:
        options["max_budget_usd"] = max_budget_usd
    specification = {"schema_version": "1", "max_workers": 1, "tasks": {"T001": options}}
    store.contracts.validate("agent-task-spec", specification)
    root = store.root
    repository = root / f"{run_id}-repository"
    spec_path, plan_path = root / f"{run_id}-spec.json", root / f"{run_id}-plan.json"
    require(
        all(
            not path.exists() and not path.is_symlink()
            for path in (directory, repository, spec_path, plan_path)
        ),
        "Pilot resources already exist; choose a fresh run ID",
        "PILOT_EXISTS",
    )
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    repository.mkdir(mode=0o700)
    source = canonical_json(inventory(seed))
    create_file(repository / SOURCE, source)
    git(repository, "init", "-q", "--template=")
    git(repository, "add", "--", SOURCE)
    git(repository, "commit", "-qm", "Bounded inventory pilot baseline")
    base = git(repository, "rev-parse", "HEAD").decode().strip()
    plan = {
        "schema_version": "0.1",
        "run_id": run_id,
        "risk": "low",
        "goal": "Collect and independently inspect one explicitly authorized provider proposal",
        "tasks": [task(provider)],
        "required_gates": ["human:live-provider"],
        "assumptions": ["Provider CLI identity and account labels are operator declarations"],
        "human_decisions": [],
        "metadata": {
            "live_pilot": {
                "version": "1",
                "seed": seed,
                "repository": str(repository),
                "base": base,
                "source_sha256": sha(source),
                "spec_sha256": sha(canonical_json(specification)),
                "provider": provider,
                "model": model,
                "account_label": account_label,
                "consumption_note": consumption_note,
                "max_provider_attempts": 1,
                "budget_mode": "provider-usd-cap"
                if provider == "claude"
                else "account-quota-no-usd-cap",
            }
        },
    }
    store.contracts.validate("plan", plan)
    create_file(spec_path, canonical_json(specification))
    create_file(plan_path, canonical_json(plan))
    store.create(plan, "software", actor_id)
    runtime = Runtime(store)
    Executor(runtime).configure(run_id, repository, actor, "Bind one-attempt pilot repository")
    for stage in ("intake", "discovery", "requirements", "options", "plan", "plan_audit"):
        runtime.transition(run_id, stage, actor, "Prepare pilot for actual independent review", [])
    current = store.load(run_id)
    return {
        "status": "awaiting-review",
        "run_id": run_id,
        "repository": str(repository),
        "spec_path": str(spec_path),
        "plan_path": str(plan_path),
        "plan_ref": current["plan_ref"],
        "plan_revision": current["plan_revision"],
        "work_revision": current["work_revision"],
        "provider_launches": 0,
        "required_approval": ["plan_audit", "human:live-provider"],
        "completion_gate_approved": False,
    }


def bound_run(store: RunStore, run_id: str) -> tuple[dict, dict, Path]:
    run = store.load(run_id)
    pin = run["plan"].get("metadata", {}).get("live_pilot", {})
    require(
        isinstance(pin, dict)
        and pin.get("version") == "1"
        and pin.get("max_provider_attempts") == 1,
        "Not a supported single-attempt pilot",
    )
    require(
        run["plan"]["tasks"] == [task(pin.get("provider"))]
        and run["plan"]["required_gates"] == ["human:live-provider"],
        "Pilot task or required gate changed",
    )
    managed = execution(run)
    repository = Path(managed["repository"])
    require(
        str(repository) == pin.get("repository") and managed["base"] == pin.get("base"),
        "Configured repository/base differs from the reviewed plan",
    )
    source = blob(repository, managed["base"], SOURCE)
    require(
        sha(source) == pin.get("source_sha256")
        and source == canonical_json(inventory(pin["seed"])),
        "Pinned source changed",
    )
    return run, pin, repository


def check_spec(store: RunStore, pin: dict, specification: object) -> dict:
    store.contracts.validate("agent-task-spec", specification)
    require(sha(canonical_json(specification)) == pin["spec_sha256"], "Reviewed spec changed")
    require(set(specification["tasks"]) == {"T001"}, "Pilot requires exactly one task")
    options = specification["tasks"]["T001"]
    require(
        options["provider"] == pin["provider"] and options["model"] == pin["model"],
        "Provider/model does not match the reviewed plan",
    )
    require(
        options["output"] == OUTPUT
        and 1 <= options["timeout_seconds"] <= 120
        and options.get("max_output_bytes") == 256 * 1024,
        "Specification exceeds the pilot process/output limits",
    )
    require(
        (
            options["provider"] == "codex"
            and "max_budget_usd" not in options
            and pin["budget_mode"] == "account-quota-no-usd-cap"
        )
        or (
            options["provider"] == "claude"
            and "max_budget_usd" in options
            and pin["budget_mode"] == "provider-usd-cap"
        ),
        "Budget mode differs from the pilot provider limits",
    )
    return options


def execute(root: Path, run_id: str, spec_path: Path, actor_id: str, reason: str) -> dict:
    store = RunStore(root)
    run, pin, repository = bound_run(store, run_id)
    actor = Actor(id=actor_id, role="orchestrator")
    command(run, actor, reason)
    require_orchestrator(run, actor)
    require_settled(run)
    specification = read_json(spec_path)
    check_spec(store, pin, specification)
    require(
        not execution(run)["attempts"],
        "Pilot already attempted; inspect it without relaunch",
        "PILOT_ATTEMPTED",
    )
    require(
        Runtime(store).inspect(run_id)["startable"] == ["T001"],
        "Record actual plan review/consent and transition to execution first",
        "PILOT_BLOCKED",
    )
    require(
        run["plan_ref"] in run["gates"]["human:live-provider"]["evidence"],
        "Consumption consent must reference the current reviewed pilot plan",
        "PILOT_BLOCKED",
    )
    require(
        git(repository, "rev-parse", "HEAD").decode().strip() == pin["base"]
        and not git(repository, "status", "--porcelain", "--untracked-files=all"),
        "Pilot checkout must remain clean at the reviewed baseline",
    )
    result = AgentTasks(Runtime(store)).run(run_id, specification, actor, reason)
    managed = execution(result)
    return {
        "status": "collected" if result["task_status"]["T001"] == "success" else "failed",
        "run_id": run_id,
        "stage": result["state"],
        "task_status": result["task_status"],
        "provider_attempts": len(managed["attempts"]),
        "failures": sorted(managed["failures"]),
        "completion_gate_approved": False,
    }


def inspect_success(store: RunStore, run_id: str) -> dict:
    run, pin, repository = bound_run(store, run_id)
    managed = execution(run)
    if not managed["attempts"] or run["task_status"]["T001"] != "success":
        return {
            "status": "incomplete",
            "run_id": run_id,
            "provider_attempts": len(managed["attempts"]),
            "stage": run["state"],
            "checks": {"successful_attempt": False},
            "completion_gate_approved": False,
        }
    require(len(managed["attempts"]) == 1, "Pilot has more than one historical attempt")
    identifier = managed["latest"]["T001"]
    attempt = managed["attempts"][identifier]
    require(
        attempt["phase"] == "success"
        and attempt["base"] == pin["base"]
        and all(attempt[key] == run[key] for key in ("plan_revision", "work_revision")),
        "Attempt is not a current successful pilot attempt",
    )
    argv = attempt["command"]["argv"]
    require(
        len(argv) == 6
        and argv[1:3] == ["-m", "cordis.providers.task_worker"]
        and argv[4] == "--sha256"
        and bool(re.fullmatch(r"[a-f0-9]{64}", argv[5])),
        "Attempt did not invoke the managed proposal worker",
    )
    job_path = store.path(run_id, f"outcomes/agent-jobs/{argv[5]}.json")
    require(Path(argv[3]) == job_path, "Preparation path differs from the managed attempt")
    job = regular_document(job_path)
    require(sha(canonical_json(job)) == argv[5], "Frozen job digest changed")
    options = check_spec(
        store,
        pin,
        {
            "schema_version": "1",
            "max_workers": 1,
            "tasks": {"T001": job["invocation"]},
        },
    )
    expected_job = {
        "schema_version": "1",
        "run_id": run_id,
        "plan_ref": run["plan_ref"],
        "plan_revision": run["plan_revision"],
        "work_revision": run["work_revision"],
        "task": run["plan"]["tasks"][0],
        "task_sha256": sha(canonical_json(run["plan"]["tasks"][0])),
        "invocation": options,
    }
    require(
        job == expected_job
        and attempt["command"]["timeout_seconds"] == options["timeout_seconds"] + 5,
        "Frozen task no longer matches the current attempt",
    )
    actor = run["task_actors"]["T001"]
    require(actor == {"id": f"worker-{identifier}", "role": "worker"}, "Actual worker changed")
    context = regular_document(store.path(run_id, f"outcomes/{identifier}.context.json"))
    expected_context = {
        "schema_version": "1",
        "run_id": run_id,
        "task_id": "T001",
        "attempt_id": identifier,
        "actor": actor,
        "plan_ref": run["plan_ref"],
        "plan_revision": run["plan_revision"],
        "work_revision": run["work_revision"],
        "base": attempt["base"],
        "workspace": attempt["workspace"],
        "task": job["task"],
    }
    require(context == expected_context, "Coordinator context changed")
    content = blob(repository, attempt["commit"], OUTPUT)
    proposal = strict_json(content)
    store.contracts.validate("agent-proposal", proposal)
    expected_binding = {
        key: context[key]
        for key in (
            "run_id",
            "task_id",
            "attempt_id",
            "actor",
            "plan_ref",
            "plan_revision",
            "work_revision",
            "base",
        )
    } | {
        "task_sha256": job["task_sha256"],
        "preparation_sha256": argv[5],
        "context_sha256": sha(canonical_json(context)),
    }
    require(
        proposal["binding"] == expected_binding and proposal["provider"] == pin["provider"],
        "Committed proposal binding differs from the actual coordinator records",
    )
    result_ref = run["task_results"]["T001"]
    result = read_json(store.path(run_id, result_ref))
    require(
        result["metadata"]
        == {
            "plan_revision": run["plan_revision"],
            "work_revision": run["work_revision"],
            "attempt_id": identifier,
        }
        and result["status"] == "success"
        and result["changed_resources"] == [OUTPUT]
        and attempt["outcome_ref"] in result["evidence"],
        "Task result lineage changed",
    )
    outputs = [
        read_json(store.path(run_id, reference))
        for reference in result["artifacts"]
        if run["evidence"][reference]["kind"] == "git-output"
    ]
    require(
        outputs
        == [
            {
                "attempt": identifier,
                "base": attempt["base"],
                "commit": attempt["commit"],
                "changed": [OUTPUT],
            }
        ],
        "Git output evidence differs from the accepted attempt",
    )
    outcome = read_json(store.path(run_id, attempt["outcome_ref"]))
    require(
        outcome["exit_code"] == 0
        and outcome["code"] == "PROCESS_EXIT"
        and strict_json(outcome["output"])
        == {
            "run_id": run_id,
            "task_id": "T001",
            "attempt_id": identifier,
            "output": OUTPUT,
            "sha256": sha(content),
            "status": "proposal-collected",
            "completion_gate_approved": False,
        },
        "Durable process receipt does not cover the proposal bytes",
    )
    require(
        git(repository, "rev-list", "--parents", "-n", "1", attempt["commit"]).decode().split()
        == [attempt["commit"], attempt["base"]]
        and git(repository, "diff", "--name-only", attempt["base"], attempt["commit"], "--")
        .decode()
        .splitlines()
        == [OUTPUT],
        "Proposal commit has unexpected ancestry or changes",
    )
    answer = strict_json(proposal["output"])
    source = strict_json(blob(repository, pin["base"], SOURCE))
    active = [item for item in source["items"] if item["active"]]
    expected = {
        "marker": source["marker"],
        "active_skus": sorted(item["sku"] for item in active),
        "total_active_quantity": sum(item["quantity"] for item in active),
        "least_stock_sku": min(active, key=lambda item: item["quantity"])["sku"],
    }
    exact = (
        isinstance(answer, dict)
        and set(answer) == set(expected)
        and type(answer["total_active_quantity"]) is int
        and answer == expected
    )
    return {
        "status": "pass" if exact else "fail",
        "run_id": run_id,
        "checks": {"committed_lineage": True, "inventory_answer": exact},
        "plan_ref": run["plan_ref"],
        "plan_revision": run["plan_revision"],
        "work_revision": run["work_revision"],
        "attempt_id": identifier,
        "provider_attempts": 1,
        "commit": attempt["commit"],
        "source_sha256": pin["source_sha256"],
        "proposal_sha256": sha(content),
        "task_result_ref": result_ref,
        "outcome_ref": attempt["outcome_ref"],
        "provider": proposal["provider"],
        "session_id": proposal["session_id"],
        "usage": proposal["usage"],
        "cost_usd": proposal["cost_usd"],
        "elapsed_seconds": proposal["elapsed_seconds"],
        "budget_mode": pin["budget_mode"],
        "account_label": pin["account_label"],
        "provider_identity": "operator-selected-cli-not-attested",
        "completion_gate_approved": False,
        "remaining_review": (
            "integration, independent validation including live-proposal, final audit"
        ),
    }


def inspect(root: Path, run_id: str) -> dict:
    try:
        return inspect_success(RunStore(root), run_id)
    except (
        CoreError,
        OSError,
        KeyError,
        TypeError,
        ValueError,
        subprocess.SubprocessError,
    ) as error:
        return {
            "status": "fail",
            "run_id": run_id,
            "checks": {"inspectable_artifact": False},
            "error": {"code": error.code if isinstance(error, CoreError) else "PILOT_INSPECTION"},
            "completion_gate_approved": False,
        }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="operation", required=True)
    for name in ("prepare", "execute", "inspect"):
        operation = commands.add_parser(name, allow_abbrev=False)
        operation.add_argument("--runs-dir", type=Path, required=True)
        operation.add_argument(
            "--run-id", required=name != "prepare", default=f"pilot-{uuid4().hex[:12]}"
        )
        if name == "prepare":
            operation.add_argument("--provider", choices=("codex", "claude"), required=True)
            operation.add_argument("--model", required=True)
            operation.add_argument("--account-label", required=True)
            operation.add_argument("--consumption-note", required=True)
            operation.add_argument("--timeout-seconds", type=float, default=120)
            operation.add_argument("--max-budget-usd", type=float)
            operation.add_argument("--seed", type=int, default=42)
            operation.add_argument("--delegated", action="store_true")
            operation.add_argument("--actor-id", default="pilot-orchestrator")
        if name == "execute":
            operation.add_argument("--spec", type=Path, required=True)
            operation.add_argument("--actor-id", required=True)
            operation.add_argument("--reason", required=True)
        if name == "inspect":
            operation.add_argument("--output", type=Path)
    arguments = vars(parser.parse_args())
    operation = arguments.pop("operation")
    root, run_id = arguments.pop("runs_dir"), arguments.pop("run_id")
    try:
        if operation == "prepare":
            result = prepare(root, run_id, **arguments)
        elif operation == "execute":
            arguments["spec_path"] = arguments.pop("spec")
            result = execute(root, run_id, **arguments)
        else:
            result = inspect(root, run_id)
            if arguments["output"] is not None:
                create_file(arguments["output"], canonical_json(result))
        print(canonical_json(result).decode(), end="")
        return 0 if result["status"] in {"awaiting-review", "collected", "pass"} else 1
    except (CoreError, OSError, subprocess.SubprocessError) as error:
        code = error.code if isinstance(error, CoreError) else "PILOT_IO"
        print(
            canonical_json({"error": {"code": code}, "completion_gate_approved": False}).decode(),
            end="",
        )
        return 2


if __name__ == "__main__":
    sys.exit(main())
