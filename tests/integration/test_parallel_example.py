"""The advertised acceptance driver uses actual CLI processes and persisted state."""

import json
import subprocess
import sys
from pathlib import Path


def test_parallel_cli_example(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[2]
    runs = tmp_path / "runs"
    result = subprocess.run(
        [
            sys.executable,
            str(root / "examples/parallel/run.py"),
            "--runs-dir",
            str(runs),
            "--run-id",
            "parallel-acceptance",
        ],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr
    output = json.loads(result.stdout)
    assert output["status"] == "completed"
    assert output["tasks"] == {"T001": "success", "T002": "success", "T003": "success"}
    assert output["attempt_count"] == 4
    assert output["concurrency_verified"] and output["successful_siblings_preserved"]
    assert output["reload_verified"] and output["recovery_verified"]
    assert output["validation_assertions"] == 3
    assert "COMPLETION_BLOCKED" in output["rejected"]
    persisted = json.loads((runs / "parallel-acceptance" / "run.json").read_text())
    assert persisted["state"] == "done"
    assert len(persisted["execution"]["attempts"]) == 4
    report = json.loads((runs / "parallel-acceptance-example-report.json").read_text())
    assert any(c["arguments"][:2] == ["execution", "recover"] for c in report["commands"])
    assert any(c["arguments"][:2] == ["execution", "retry"] for c in report["commands"])
    workspace = Path(output["integration_workspace"])
    for name, value in (("T001", 42), ("T002", 21), ("T003", 7)):
        assert json.loads((workspace / f"{name}.json").read_text())["value"] == value
    repository = Path(output["repository"])
    assert not repository.is_relative_to(root)
    assert not repository.is_relative_to(runs)
