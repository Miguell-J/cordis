"""Offline pilot acceptance with explicitly fictitious review/consent fixtures.

Every provider executable below is a controlled local protocol process. Fixture
auditor/human identities and receipts are test data, never actual authorization.
"""

import importlib.util
import json
import os
import subprocess
import sys
from hashlib import sha256
from pathlib import Path
from types import ModuleType

import pytest

from cordis.application import Runtime
from cordis.core.contracts import canonical_json
from cordis.core.errors import CoreError
from cordis.core.state import Actor
from cordis.execution.service import execution
from cordis.storage import RunStore

PILOT_PATH = Path(__file__).resolve().parents[2] / "examples/agents/pilot.py"
FIXTURE_ORCHESTRATOR = Actor(id="pilot-orchestrator", role="orchestrator")
FIXTURE_REASON = "Controlled offline fixture; no actual review or account consent"

pytestmark = pytest.mark.skipif(os.name != "posix", reason="Managed POSIX proposal pilot")

CONTROLLED_CLI = r"""
import json, os, sys, time
from pathlib import Path

with Path(os.environ['CORDIS_PILOT_TEST_LAUNCHES']).open('a') as log:
    log.write(json.dumps({'provider': Path(sys.argv[0]).name, 'argv': sys.argv[1:]}) + '\n')
mode = os.environ.get('CORDIS_PILOT_TEST_MODE', 'correct')
if mode == 'must-not-launch':
    raise RuntimeError('Controlled CLI was touched during preparation/inspection')
if mode == 'timeout':
    time.sleep(15)
if mode == 'process-failure':
    sys.exit(9)
prompt = sys.stdin.read()
assert 'inventory.json' in prompt
source = json.loads(Path('inventory.json').read_text())
active = [item for item in source['items'] if item['active']]
assert active and len({item['quantity'] for item in active}) == len(active)
answer = {
    'marker': source['marker'],
    'active_skus': sorted(item['sku'] for item in active),
    'total_active_quantity': sum(item['quantity'] for item in active),
    'least_stock_sku': min(active, key=lambda item: item['quantity'])['sku'],
}
if mode == 'wrong-total':
    answer['total_active_quantity'] += 1
elif mode == 'wrong-marker':
    answer['marker'] = 'not-the-source-marker'
elif mode == 'extra-key':
    answer['validated'] = True
elif mode == 'boolean-total':
    answer['total_active_quantity'] = True
output = json.dumps(answer)
if mode == 'malformed':
    output = '```json\n' + output + '\n```'
elif mode == 'duplicate-key':
    output = output[:-1] + ', "marker":' + json.dumps(answer['marker']) + '}'
elif mode == 'nonfinite':
    output = json.dumps({**answer, 'total_active_quantity': float('nan')})
session = '00000000-0000-4000-8000-000000000001'
provider = Path(sys.argv[0]).name
if provider == 'codex':
    assert '--sandbox' in sys.argv and 'read-only' in sys.argv
    assert '--ignore-user-config' in sys.argv
    events = [
        {'type':'thread.started', 'thread_id':session},
        {'type':'item.completed', 'item':{'type':'agent_message', 'text':output}},
        {'type':'turn.completed'},
    ]
else:
    assert '--strict-mcp-config' in sys.argv and 'Read,Grep,Glob' in sys.argv
    assert '--max-budget-usd' in sys.argv
    events = [{'type':'result', 'session_id':session, 'subtype':'success',
               'is_error':False, 'result':output, 'total_cost_usd':0.0125,
               'usage':{'input_tokens':31, 'output_tokens':11}}]
for event in events:
    print(json.dumps(event), flush=True)
"""


@pytest.fixture
def pilot() -> ModuleType:
    spec = importlib.util.spec_from_file_location("cordis_live_pilot_example", PILOT_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def controlled_clis(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    directory = tmp_path / "controlled-bin"
    directory.mkdir()
    for name in ("codex", "claude"):
        executable = directory / name
        executable.write_text(f"#!{sys.executable}\n" + CONTROLLED_CLI)
        executable.chmod(0o700)
    launches = tmp_path / "controlled-launches.jsonl"
    monkeypatch.setenv("PATH", str(directory) + os.pathsep + os.environ.get("PATH", ""))
    monkeypatch.setenv("CORDIS_PILOT_TEST_LAUNCHES", str(launches))
    monkeypatch.setenv("CORDIS_PILOT_TEST_MODE", "must-not-launch")
    monkeypatch.setenv("CORDIS_AGENT_DEPTH", "0")
    return launches


def launch_count(path: Path) -> int:
    return len(path.read_text().splitlines()) if path.exists() else 0


def prepare(pilot: ModuleType, root: Path, run_id: str, **options: object) -> dict:
    selected = {
        "provider": "codex",
        "model": "controlled-offline-fixture-model",
        "account_label": "fictional-offline-test-account",
        "consumption_note": FIXTURE_REASON,
        "seed": 42,
        "delegated": True,
        **options,
    }
    return pilot.prepare(root, run_id, **selected)


def fixture_reviews(
    root: Path,
    run_id: str,
    *,
    plan_approved: bool = True,
    human_approved: bool | None = True,
    transition: bool = True,
) -> Runtime:
    """Record explicitly fictional reviews solely to exercise the offline gates."""
    runtime = Runtime(RunStore(root))
    current = runtime.store.load(run_id)
    review = root / f"{run_id}-fictional-test-review.txt"
    review.write_text(FIXTURE_REASON)
    reference = runtime.import_evidence(run_id, review, FIXTURE_ORCHESTRATOR, FIXTURE_REASON)
    if plan_approved:
        runtime.record_report(
            run_id,
            "plan_audit",
            {
                "schema_version": "0.1",
                "run_id": run_id,
                "stage": "plan",
                "disposition": "approve",
                "findings": [],
                "blocking_issues": [],
                "residual_risks": [FIXTURE_REASON],
                "evidence_reviewed": [current["plan_ref"], reference],
                "metadata": {
                    "plan_revision": current["plan_revision"],
                    "work_revision": current["work_revision"],
                },
            },
            Actor(id="fictional-offline-pilot-auditor", role="auditor"),
            FIXTURE_REASON,
        )
    if human_approved is not None:
        runtime.human_decision(
            run_id,
            "human:live-provider",
            Actor(id="fictional-offline-pilot-human", role="human"),
            FIXTURE_REASON,
            [current["plan_ref"], reference],
            approved=human_approved,
        )
    if transition:
        runtime.transition(run_id, "execution", FIXTURE_ORCHESTRATOR, FIXTURE_REASON, [])
    return runtime


def execute_refused(pilot: ModuleType, root: Path, run_id: str, path: Path, **options: str) -> None:
    try:
        result = pilot.execute(
            root, run_id, path, options.get("actor_id", "pilot-orchestrator"), FIXTURE_REASON
        )
    except CoreError:
        return
    assert result["status"] == "failed"


def proposal(root: Path, run_id: str) -> tuple[dict, dict]:
    current = RunStore(root).load(run_id)
    managed = execution(current)
    attempt = managed["attempts"][managed["latest"]["T001"]]
    accepted = subprocess.run(
        ["git", "-C", managed["repository"], "show", f"{attempt['commit']}:proposals/T001.json"],
        check=True,
        capture_output=True,
        text=True,
    )
    return attempt, json.loads(accepted.stdout)


def test_prepare_and_inspect_never_launch_or_fabricate_receipts(
    tmp_path: Path, pilot: ModuleType, controlled_clis: Path
) -> None:
    root, run_id = tmp_path / "runs", "offline-prepare"
    prepared = prepare(pilot, root, run_id)
    assert prepared["status"] == "awaiting-review" and prepared["run_id"] == run_id
    assert Path(prepared["repository"]) == root / f"{run_id}-repository"
    assert Path(prepared["spec_path"]) == root / f"{run_id}-spec.json"
    assert Path(prepared["plan_path"]).is_file()
    current = RunStore(root).load(run_id)
    assert current["state"] == "plan_audit" and current["gates"] == {}
    assert {"human:live-provider", "live-proposal"} <= set(current["required_gates"])
    metadata = current["plan"]["metadata"]["live_pilot"]
    spec = json.loads(Path(prepared["spec_path"]).read_text())
    source = root / f"{run_id}-repository/inventory.json"
    pins = canonical_json(metadata).decode()
    assert sha256(canonical_json(spec)).hexdigest() in pins
    assert sha256(source.read_bytes()).hexdigest() in pins
    assert metadata["max_provider_attempts"] == 1
    before = canonical_json(current)
    inspected = pilot.inspect(root, run_id)
    assert inspected["status"] == "incomplete"
    assert inspected["completion_gate_approved"] is False
    assert canonical_json(RunStore(root).load(run_id)) == before
    assert launch_count(controlled_clis) == 0
    second = prepare(pilot, root, "same-seed", seed=42)
    inventory = json.loads(source.read_text())
    repeated = json.loads((Path(second["repository"]) / "inventory.json").read_text())
    assert inventory["items"] == repeated["items"]
    with pytest.raises((CoreError, FileExistsError)):
        prepare(pilot, root, run_id)
    assert source.read_bytes() == canonical_json(inventory)


@pytest.mark.parametrize(
    "options",
    [
        {"provider": "codex", "max_budget_usd": 0.1},
        {"provider": "claude"},
        {"provider": "claude", "max_budget_usd": 0},
        {"provider": "claude", "max_budget_usd": float("nan")},
        {"timeout_seconds": 0},
        {"timeout_seconds": 121},
        {"model": "bad\x00model"},
        {"account_label": ""},
        {"consumption_note": ""},
    ],
)
def test_invalid_preparation_is_non_destructive_and_never_probes_provider(
    tmp_path: Path, pilot: ModuleType, controlled_clis: Path, options: dict
) -> None:
    root = tmp_path / "runs"
    root.mkdir()
    with pytest.raises((CoreError, ValueError)):
        prepare(pilot, root, "invalid-prepare", **options)
    assert list(root.iterdir()) == []
    assert launch_count(controlled_clis) == 0


@pytest.mark.parametrize("run_id", ["../escape", "unsafe/run"])
def test_invalid_run_id_cannot_create_resources_outside_runs_directory(
    tmp_path: Path, pilot: ModuleType, controlled_clis: Path, run_id: str
) -> None:
    root = tmp_path / "runs"
    root.mkdir()
    with pytest.raises(CoreError):
        prepare(pilot, root, run_id)
    assert list(root.iterdir()) == []
    assert launch_count(controlled_clis) == 0


@pytest.mark.parametrize("resource", ["run", "repository", "spec", "plan", "symlink-spec"])
def test_existing_pilot_resources_are_preserved_without_partial_preparation(
    tmp_path: Path, pilot: ModuleType, controlled_clis: Path, resource: str
) -> None:
    root, run_id = tmp_path / "runs", "existing-pilot"
    root.mkdir()
    if resource in {"run", "repository"}:
        existing = root / (run_id if resource == "run" else f"{run_id}-repository")
        existing.mkdir()
        (existing / "user-work").write_text("preserve")
    else:
        existing = root / f"{run_id}-{'plan' if resource == 'plan' else 'spec'}.json"
        if resource == "symlink-spec":
            outside = tmp_path / "outside.json"
            outside.write_text("preserve")
            existing.symlink_to(outside)
        else:
            existing.write_text("preserve")
    with pytest.raises(CoreError):
        prepare(pilot, root, run_id)
    assert list(root.iterdir()) == [existing]
    if existing.is_dir():
        assert (existing / "user-work").read_text() == "preserve"
    else:
        assert existing.read_text() == "preserve"
    assert launch_count(controlled_clis) == 0


@pytest.mark.parametrize("guard", ["no-plan-review", "no-human", "denied-human", "no-transition"])
def test_execute_requires_actual_current_gates_and_explicit_stage_transition(
    tmp_path: Path, pilot: ModuleType, controlled_clis: Path, guard: str
) -> None:
    root, run_id = tmp_path / "runs", "blocked-pilot"
    prepared = prepare(pilot, root, run_id)
    fixture_reviews(
        root,
        run_id,
        plan_approved=guard != "no-plan-review",
        human_approved=None if guard == "no-human" else guard != "denied-human",
        transition=False,
    )
    execute_refused(pilot, root, run_id, Path(prepared["spec_path"]))
    assert execution(RunStore(root).load(run_id))["attempts"] == {}
    assert launch_count(controlled_clis) == 0


def test_old_review_and_consumption_receipts_cannot_authorize_a_revised_plan(
    tmp_path: Path, pilot: ModuleType, controlled_clis: Path
) -> None:
    root, run_id = tmp_path / "runs", "revised-pilot"
    prepared = prepare(pilot, root, run_id)
    runtime = fixture_reviews(root, run_id, transition=False)
    current = runtime.store.load(run_id)
    assert {"plan_audit", "human:live-provider"} <= set(current["completed_gates"])
    runtime.transition(run_id, "plan", FIXTURE_ORCHESTRATOR, FIXTURE_REASON, [])
    replacement = current["plan"]
    replacement["assumptions"].append("Changed fixture context requires fresh review and consent")
    runtime.install_plan(
        run_id, replacement, FIXTURE_ORCHESTRATOR, FIXTURE_REASON, [current["plan_ref"]]
    )
    runtime.transition(run_id, "plan_audit", FIXTURE_ORCHESTRATOR, FIXTURE_REASON, [])
    with pytest.raises(CoreError):
        runtime.transition(run_id, "execution", FIXTURE_ORCHESTRATOR, FIXTURE_REASON, [])
    execute_refused(pilot, root, run_id, Path(prepared["spec_path"]))
    assert execution(runtime.store.load(run_id))["attempts"] == {}
    assert launch_count(controlled_clis) == 0


def test_consumption_receipt_must_explicitly_cover_current_plan_before_launch(
    tmp_path: Path, pilot: ModuleType, controlled_clis: Path
) -> None:
    root, run_id = tmp_path / "runs", "unbound-consent-pilot"
    prepared = prepare(pilot, root, run_id)
    runtime = fixture_reviews(root, run_id, human_approved=None, transition=False)
    current = runtime.store.load(run_id)
    runtime.human_decision(
        run_id,
        "human:live-provider",
        Actor(id="fictional-offline-unbound-human", role="human"),
        FIXTURE_REASON,
        [current["gates"]["plan_audit"]["report"]],
    )
    # Generic custom-human gates accept registered evidence. The pilot requires
    # explicit coverage of the plan that pins account/model/consumption options.
    runtime.transition(run_id, "execution", FIXTURE_ORCHESTRATOR, FIXTURE_REASON, [])
    execute_refused(pilot, root, run_id, Path(prepared["spec_path"]))
    assert execution(runtime.store.load(run_id))["attempts"] == {}
    assert launch_count(controlled_clis) == 0


@pytest.mark.parametrize("change", ["model", "budget", "source", "base", "wrong-actor"])
def test_reviewed_spec_source_base_and_orchestrator_cannot_change_before_launch(
    tmp_path: Path, pilot: ModuleType, controlled_clis: Path, change: str
) -> None:
    root, run_id = tmp_path / "runs", "changed-pilot"
    prepared = prepare(pilot, root, run_id)
    fixture_reviews(root, run_id)
    path, repository = Path(prepared["spec_path"]), Path(prepared["repository"])
    if change in {"model", "budget"}:
        specification = json.loads(path.read_text())
        specification["tasks"]["T001"]["model" if change == "model" else "max_budget_usd"] = (
            "changed-model" if change == "model" else 0.5
        )
        path.write_bytes(canonical_json(specification))
    elif change == "source":
        (repository / "inventory.json").write_text("{}")
    elif change == "base":
        subprocess.run(
            [
                "git",
                "-C",
                str(repository),
                "-c",
                "user.name=Fixture",
                "-c",
                "user.email=fixture@localhost",
                "-c",
                "commit.gpgSign=false",
                "commit",
                "--allow-empty",
                "-qm",
                "Changed fixture baseline",
            ],
            check=True,
        )
    execute_refused(
        pilot,
        root,
        run_id,
        path,
        actor_id="other-orchestrator" if change == "wrong-actor" else "pilot-orchestrator",
    )
    assert execution(RunStore(root).load(run_id))["attempts"] == {}
    assert launch_count(controlled_clis) == 0


@pytest.mark.parametrize("provider", ["codex", "claude"])
def test_both_controlled_protocols_accept_source_derived_answer_once_without_approval(
    tmp_path: Path,
    pilot: ModuleType,
    controlled_clis: Path,
    monkeypatch: pytest.MonkeyPatch,
    provider: str,
) -> None:
    root, run_id = tmp_path / "runs", "accepted-pilot"
    prepared = prepare(
        pilot,
        root,
        run_id,
        provider=provider,
        **({"max_budget_usd": 0.1} if provider == "claude" else {}),
    )
    runtime = fixture_reviews(root, run_id)
    monkeypatch.setenv("CORDIS_PILOT_TEST_MODE", "correct")
    collected = pilot.execute(
        root, run_id, Path(prepared["spec_path"]), "pilot-orchestrator", FIXTURE_REASON
    )
    assert collected["status"] == "collected"
    attempt, output = proposal(root, run_id)
    assert output["cost_usd"] == (None if provider == "codex" else 0.0125)
    assert output["usage"] == (
        {}
        if provider == "codex"
        else {
            "input_tokens": 31,
            "output_tokens": 11,
        }
    )
    current = runtime.store.load(run_id)
    assert output["binding"]["actor"] == current["task_actors"]["T001"]
    before = canonical_json(current)
    accepted = pilot.inspect(root, run_id)
    assert accepted["status"] == "pass" and accepted["checks"]
    assert all(value is True for value in accepted["checks"].values())
    assert accepted["completion_gate_approved"] is False
    assert accepted["cost_usd"] == output["cost_usd"]
    assert accepted["usage"] == output["usage"]
    assert accepted["attempt_id"] == attempt["id"]
    assert accepted["commit"] == attempt["commit"]
    assert canonical_json(runtime.store.load(run_id)) == before
    assert "live-proposal" not in current["gates"]
    assert current["state"] == "execution"
    # Inspection must use the accepted Git blob, never this mutable workspace file.
    (Path(attempt["workspace"]) / "proposals/T001.json").write_text("tampered workspace")
    assert pilot.inspect(root, run_id)["status"] == "pass"
    execute_refused(pilot, root, run_id, Path(prepared["spec_path"]))
    assert launch_count(controlled_clis) == 1
    assert len(execution(runtime.store.load(run_id))["attempts"]) == 1


@pytest.mark.parametrize(
    "mode",
    [
        "wrong-total",
        "wrong-marker",
        "extra-key",
        "boolean-total",
        "malformed",
        "duplicate-key",
        "nonfinite",
    ],
)
def test_completed_provider_does_not_make_incorrect_or_non_strict_json_semantically_pass(
    tmp_path: Path,
    pilot: ModuleType,
    controlled_clis: Path,
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
) -> None:
    root, run_id = tmp_path / "runs", "wrong-answer-pilot"
    prepared = prepare(pilot, root, run_id)
    fixture_reviews(root, run_id)
    monkeypatch.setenv("CORDIS_PILOT_TEST_MODE", mode)
    assert (
        pilot.execute(
            root, run_id, Path(prepared["spec_path"]), "pilot-orchestrator", FIXTURE_REASON
        )["status"]
        == "collected"
    )
    inspected = pilot.inspect(root, run_id)
    assert inspected["status"] == "fail"
    assert any(value is False for value in inspected["checks"].values())
    assert inspected["completion_gate_approved"] is False
    assert launch_count(controlled_clis) == 1


@pytest.mark.parametrize("artifact", ["context", "preparation", "task-result"])
def test_inspection_rejects_changed_authoritative_lineage_without_relaunch(
    tmp_path: Path,
    pilot: ModuleType,
    controlled_clis: Path,
    monkeypatch: pytest.MonkeyPatch,
    artifact: str,
) -> None:
    root, run_id = tmp_path / "runs", "lineage-pilot"
    prepared = prepare(pilot, root, run_id)
    runtime = fixture_reviews(root, run_id)
    monkeypatch.setenv("CORDIS_PILOT_TEST_MODE", "correct")
    pilot.execute(root, run_id, Path(prepared["spec_path"]), "pilot-orchestrator", FIXTURE_REASON)
    assert pilot.inspect(root, run_id)["status"] == "pass"
    current = runtime.store.load(run_id)
    managed = execution(current)
    attempt = managed["attempts"][managed["latest"]["T001"]]
    if artifact == "context":
        path = runtime.store.path(run_id, f"outcomes/{attempt['id']}.context.json")
    elif artifact == "preparation":
        path = Path(attempt["command"]["argv"][3])
    else:
        path = runtime.store.path(run_id, current["task_results"]["T001"])
    path.write_bytes(b"{}\n")
    inspected = pilot.inspect(root, run_id)
    assert inspected["status"] == "fail"
    assert inspected["completion_gate_approved"] is False
    assert launch_count(controlled_clis) == 1


@pytest.mark.parametrize("mode", ["process-failure", "timeout"])
def test_failed_attempt_stops_and_never_consumes_another_attempt(
    tmp_path: Path,
    pilot: ModuleType,
    controlled_clis: Path,
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
) -> None:
    root, run_id = tmp_path / "runs", "failed-pilot"
    prepared = prepare(pilot, root, run_id, timeout_seconds=1)
    runtime = fixture_reviews(root, run_id)
    monkeypatch.setenv("CORDIS_PILOT_TEST_MODE", mode)
    result = pilot.execute(
        root, run_id, Path(prepared["spec_path"]), "pilot-orchestrator", FIXTURE_REASON
    )
    assert result["status"] == "failed"
    inspected = pilot.inspect(root, run_id)
    assert inspected["status"] in {"fail", "incomplete"}
    assert inspected["completion_gate_approved"] is False
    execute_refused(pilot, root, run_id, Path(prepared["spec_path"]))
    assert launch_count(controlled_clis) == 1
    assert len(execution(runtime.store.load(run_id))["attempts"]) == 1


def test_actual_pilot_cli_prepare_execute_inspect_is_offline_and_never_completes_a_gate(
    tmp_path: Path,
    controlled_clis: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root, run_id = tmp_path / "runs", "cli-pilot"

    def invoke(action: str, *arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [
                sys.executable,
                str(PILOT_PATH),
                action,
                "--runs-dir",
                str(root),
                "--run-id",
                run_id,
                *arguments,
            ],
            capture_output=True,
            text=True,
            timeout=20,
        )

    initialized = invoke(
        "prepare",
        "--provider",
        "codex",
        "--model",
        "controlled-model",
        "--account-label",
        "fictional-offline-account",
        "--consumption-note",
        FIXTURE_REASON,
        "--delegated",
    )
    assert initialized.returncode == 0, initialized.stderr + initialized.stdout
    prepared = json.loads(initialized.stdout)
    assert prepared["status"] == "awaiting-review"
    assert launch_count(controlled_clis) == 0
    fixture_reviews(root, run_id)
    monkeypatch.setenv("CORDIS_PILOT_TEST_MODE", "correct")
    collected = invoke(
        "execute",
        "--spec",
        prepared["spec_path"],
        "--actor-id",
        "pilot-orchestrator",
        "--reason",
        FIXTURE_REASON,
    )
    assert collected.returncode == 0, collected.stderr + collected.stdout
    assert json.loads(collected.stdout)["status"] == "collected"
    inspected = invoke("inspect")
    assert inspected.returncode == 0, inspected.stderr + inspected.stdout
    report = json.loads(inspected.stdout)
    assert report["status"] == "pass" and report["completion_gate_approved"] is False
    assert launch_count(controlled_clis) == 1
    assert "live-proposal" not in RunStore(root).load(run_id)["gates"]
