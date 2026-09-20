"""The public command boundary stays small, deterministic and scriptable."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from codex_orchestrator.cli import build_parser, main
from codex_orchestrator.core.contracts import CONTRACT_NAMES


def test_global_store_option_and_task_identity() -> None:
    args = build_parser().parse_args(
        [
            "--runs-dir",
            "/tmp/example-runs",
            "task",
            "start",
            "run-1",
            "T001",
            "--actor-id",
            "worker-1",
            "--actor-role",
            "worker",
            "--reason",
            "Task ready",
        ]
    )
    assert args.runs_dir == Path("/tmp/example-runs")
    assert args.task_command == "start"
    assert args.task_id == "T001"
    assert args.actor_role == "worker"


def test_transition_preserves_repeated_references_and_repairs() -> None:
    args = build_parser().parse_args(
        [
            "transition",
            "run-1",
            "execution",
            "--actor-id",
            "manager",
            "--reason",
            "Repair",
            "--evidence",
            "evidence/one.blob",
            "--evidence",
            "evidence/two.blob",
            "--repair-task",
            "T001",
            "--repair-task",
            "T002",
        ]
    )
    assert args.actor_role == "orchestrator"
    assert args.evidence == ["evidence/one.blob", "evidence/two.blob"]
    assert args.repair_task == ["T001", "T002"]


def test_human_command_does_not_allow_actor_role_override() -> None:
    args = build_parser().parse_args(
        [
            "gate",
            "human",
            "run-1",
            "human:risk",
            "--actor-id",
            "researcher",
            "--reason",
            "Budget denied",
            "--evidence",
            "evidence/decision.blob",
            "--deny",
        ]
    )
    assert args.actor_role == "human"
    assert args.deny is True


@pytest.mark.parametrize("argv", [[], ["unknown"], ["task"], ["validate", "unknown", "file.json"]])
def test_invalid_arguments_have_json_error_without_traceback(
    argv: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(argv) == 2
    output = capsys.readouterr()
    assert output.out == ""
    error = json.loads(output.err)
    assert error["error"]["code"] == "ARGUMENT_INVALID"
    assert error["error"]["message"]
    assert "Traceback" not in output.err


def test_schemas_command_checks_actual_contracts(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["schemas"]) == 0
    output = capsys.readouterr()
    assert output.err == ""
    assert json.loads(output.out) == {"valid": True, "schemas": list(CONTRACT_NAMES)}


def test_invalid_schema_document_fails_explicitly(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    document = tmp_path / "plan.json"
    document.write_text('{"schema_version":"0.1"}')
    assert main(["validate", "plan", str(document)]) == 2
    output = capsys.readouterr()
    assert output.out == ""
    assert json.loads(output.err)["error"]["code"] == "SCHEMA_INVALID"


def test_missing_document_is_a_scriptable_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["validate", "task", str(tmp_path / "absent.json")]) == 2
    assert json.loads(capsys.readouterr().err)["error"]["code"] == "READ_FAILED"


def test_module_entrypoint_has_real_process_exit_code() -> None:
    process = subprocess.run(
        [sys.executable, "-m", "codex_orchestrator", "unknown"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert process.returncode == 2
    assert process.stdout == ""
    assert json.loads(process.stderr)["error"]["code"] == "ARGUMENT_INVALID"


def test_version_is_small_and_side_effect_free(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as stop:
        main(["--version"])
    assert stop.value.code == 0
    assert capsys.readouterr().out.strip() == "0.2.0"
