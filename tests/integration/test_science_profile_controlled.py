"""Controlled authorization fixtures exercise mechanics; they are not researcher consent."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

from codex_orchestrator.core.contracts import canonical_json

ROOT = Path(__file__).resolve().parents[2]
DRIVER = ROOT / "examples/profiles/run.py"


def test_science_driver_refuses_missing_authorization(tmp_path: Path) -> None:
    result = subprocess.run(
        [sys.executable, str(DRIVER), "science", "--runs-dir", str(tmp_path / "runs")],
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 2
    assert "requires --approval" in result.stderr
    assert not (tmp_path / "runs").exists()


def test_controlled_science_profile_kernel_e2e(tmp_path: Path) -> None:
    specification = json.loads((ROOT / "examples/profiles/science/specification.json").read_text())
    digest = hashlib.sha256(canonical_json(specification)).hexdigest()
    authorization = tmp_path / "fixture-authorization.json"
    authorization.write_bytes(
        canonical_json(
            {
                "decision": "approved",
                "actor_id": "controlled-test-human",
                "source": "Controlled test fixture only; no real researcher consent is asserted",
                "specification_sha256": digest,
            }
        )
    )
    run_id = "controlled-science"
    result = subprocess.run(
        [
            sys.executable,
            str(DRIVER),
            "science",
            "--runs-dir",
            str(tmp_path / "runs"),
            "--run-id",
            run_id,
            "--approval",
            str(authorization),
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    report = json.loads(result.stdout)
    assert report["status"] == "completed"
    assert report["tasks"] == {f"T00{i}": "success" for i in range(1, 5)}
    assert report["validator_count"] == 5
    assert report["reload_verified"]
    assert "GATES_BLOCKED" in report["rejected"]
    assert set(report["gates"]) >= {
        "human:specification",
        "fidelity",
        "numerical",
        "reproducibility",
        "benchmark",
        "result-integrity",
        "profile-package",
        "global_audit",
    }
    workspace = Path(report["integration_workspace"])
    metrics = json.loads((workspace / "results/metrics.json").read_text())
    assert len(metrics["rows"]) == 18
    assert len(list((workspace / "figures").glob("*.svg"))) == 3
    assert len((workspace / "results/raw/trajectories.csv").read_text().splitlines()) == 8437
    persisted = json.loads((tmp_path / "runs" / run_id / "run.json").read_text())
    assert persisted["gates"]["human:specification"]["actor"]["id"] == "controlled-test-human"
    assert persisted["plan_ref"] in persisted["gates"]["human:specification"]["evidence"]
