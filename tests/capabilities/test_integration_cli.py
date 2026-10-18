"""CLI audit reads actual persisted attempt binding without granting authority."""

import json
from copy import deepcopy

import pytest

pytest.importorskip("mcp", reason="Install optional mcp extra")

from cordis.cli import main
from cordis.core.contracts import canonical_json
from tests.capabilities.test_managed import managed as managed

pytestmark = pytest.mark.capabilities


async def test_serve_dispatches_exact_selected_service(tmp_path, monkeypatch, capsys):
    from cordis.capabilities import preset_server

    calls = []

    async def serve(*args):
        calls.append(args)

    monkeypatch.setattr(preset_server, "serve_preset", serve)
    # main owns its event loop, just as a real standalone CLI invocation does.
    import asyncio

    result = await asyncio.to_thread(
        main,
        [
            "integrations",
            "serve",
            "arxiv",
            "--project-dir",
            str(tmp_path),
            "--allow-tool",
            "search_papers",
            "--allow-tool",
            "read_paper",
        ],
    )
    assert result == 0
    assert calls == [
        ("arxiv", tmp_path, ["search_papers", "read_paper"], "CORDIS_INTEGRATION_TOKEN", 8790)
    ]
    assert json.loads(capsys.readouterr().out)["stopped"] is True


async def test_audit_known_attempt_reports_uncertainty_without_mutations(
    managed, monkeypatch, capsys
):
    broker, harness, _, context, _, _, _ = managed
    broker.audit_path = harness.store.path(
        harness.run_id, f"outcomes/{context['attempt_id']}.mcp-audit.json"
    )
    broker._receipts.append(
        {"admission": "interrupted-effect", "capability": "echo.read", "outcome": "admitted"}
    )
    broker._persist()
    before = {path: path.read_bytes() for path in harness.store.root.rglob("*") if path.is_file()}

    def no_mutations(*args, **kwargs):
        pytest.fail("Audit attempted to mutate persisted state or artifacts")

    with monkeypatch.context() as guarded:
        guarded.setattr("cordis.storage.RunStore._atomic", no_mutations)
        assert (
            main(
                [
                    "--runs-dir",
                    str(harness.store.root),
                    "agents",
                    "audit",
                    harness.run_id,
                    context["attempt_id"],
                ]
            )
            == 0
        )
    report = json.loads(capsys.readouterr().out)
    assert report["binding_verified"] is True
    assert report["policy_binding_verified"] is False  # Generic fixture has no frozen agent job.
    assert report["uncertain_admissions"] == ["interrupted-effect"]
    assert report["replay_allowed"] is False
    assert report["completion_gate_approved"] is False
    assert report["attempt_phase"] == "reserved"
    assert before == {
        path: path.read_bytes() for path in harness.store.root.rglob("*") if path.is_file()
    }


@pytest.mark.parametrize(
    "field",
    ["attempt_id", "actor", "context_sha256", "task_sha256", "work_revision", "base", "workspace"],
)
async def test_audit_rejects_receipts_with_wrong_actual_binding(managed, capsys, field):
    broker, harness, _, context, _, _, _ = managed
    document = deepcopy(broker.audit_document())
    document["binding"][field] = "forged"
    path = harness.store.path(harness.run_id, f"outcomes/{context['attempt_id']}.mcp-audit.json")
    path.write_bytes(canonical_json(document))
    assert (
        main(
            [
                "--runs-dir",
                str(harness.store.root),
                "agents",
                "audit",
                harness.run_id,
                context["attempt_id"],
            ]
        )
        == 2
    )
    assert json.loads(capsys.readouterr().err)["error"]["code"] == "CAPABILITY_AUDIT_INVALID"


async def test_audit_requires_known_attempt_and_never_traverses_supplied_path(managed, capsys):
    _, harness, _, _, _, _, _ = managed
    assert (
        main(
            [
                "--runs-dir",
                str(harness.store.root),
                "agents",
                "audit",
                harness.run_id,
                "../../forged",
            ]
        )
        == 2
    )
    assert json.loads(capsys.readouterr().err)["error"]["code"] == "AGENT_ATTEMPT_UNKNOWN"


async def test_completed_agent_audit_verifies_frozen_policy_and_rejects_forgery(
    tmp_path, monkeypatch, upstream, capsys
):
    import asyncio

    from cordis.providers.tasks import AgentTasks
    from tests.capabilities.test_provider_tasks import prepare, specification
    from tests.helpers import ORCHESTRATOR

    harness, _ = prepare(tmp_path, monkeypatch)
    monkeypatch.setenv("GATEWAY_SECRET", "test-secret-only")
    result = await asyncio.to_thread(
        AgentTasks(harness.runtime).run,
        harness.run_id,
        specification(upstream[0], "codex"),
        ORCHESTRATOR,
        "Audit completed managed native CLI fixture",
    )
    attempt_id = result["execution"]["latest"]["T001"]
    arguments = [
        "--runs-dir",
        str(harness.store.root),
        "agents",
        "audit",
        harness.run_id,
        attempt_id,
    ]
    assert main(arguments) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["binding_verified"] is True
    assert report["policy_binding_verified"] is True
    assert report["attempt_phase"] == "success"
    assert report["uncertain_admissions"] == []
    assert report["completion_gate_approved"] is False
    audit_path = harness.store.path(harness.run_id, f"outcomes/{attempt_id}.mcp-audit.json")
    document = json.loads(audit_path.read_bytes())
    document["binding"]["policy_sha256"] = "0" * 64
    audit_path.write_bytes(canonical_json(document))
    assert main(arguments) == 2
    assert json.loads(capsys.readouterr().err)["error"]["code"] == "CAPABILITY_AUDIT_INVALID"
