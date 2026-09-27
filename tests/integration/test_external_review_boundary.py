"""Example review declarations below are test fixtures, never actual reviewer consent."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

from codex_orchestrator.core.contracts import canonical_json

ROOT = Path(__file__).resolve().parents[2]
DRIVER = ROOT / "examples/profiles/run.py"


def review_packet() -> dict:
    fixture = ROOT / "examples/profiles/software"
    return {
        "decision": "approved",
        "actor_id": "controlled-plan-auditor",
        "source": "Controlled test fixture, not a real independent review",
        **{
            name + "_sha256": hashlib.sha256(
                canonical_json(json.loads((fixture / file).read_text()))
            ).hexdigest()
            for name, file in [("plan", "plan.json"), ("specification", "specification.json")]
        },
    }


def invoke(tmp_path: Path, *extra: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            str(DRIVER),
            "software",
            "--runs-dir",
            str(tmp_path / "runs"),
            "--run-id",
            "external-review",
            *extra,
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_review_boundary_requires_current_plan_and_external_source(tmp_path: Path) -> None:
    missing = invoke(tmp_path, "--await-independent-review")
    assert missing.returncode == 2
    assert not (tmp_path / "runs").exists()
    packet = review_packet()
    packet["plan_sha256"] = "0" * 64
    path = tmp_path / "review.json"
    path.write_bytes(canonical_json(packet))
    stale = invoke(tmp_path, "--await-independent-review", "--plan-review", str(path))
    assert stale.returncode == 2
    assert "exact plan/specification" in stale.stderr
    assert not (tmp_path / "runs").exists()


def test_driver_stops_before_package_approval_and_completion(tmp_path: Path) -> None:
    path = tmp_path / "review.json"
    path.write_bytes(canonical_json(review_packet()))
    outcome = invoke(tmp_path, "--await-independent-review", "--plan-review", str(path))
    assert outcome.returncode == 0, outcome.stdout + outcome.stderr
    report = json.loads(outcome.stdout)
    assert report["status"] == "awaiting-independent-review"
    assert report["awaiting_independent_review"] is True
    run = json.loads((tmp_path / "runs" / "external-review" / "run.json").read_text())
    assert run["state"] == "validation"
    assert "profile-package" not in run["gates"]
    assert "global_audit" not in run["gates"]
    assert set(run["task_status"].values()) == {"success"}
    receipt = run["gates"]["plan_audit"]
    assert receipt["actor"]["id"] == "controlled-plan-auditor"
    assert run["plan_ref"] in receipt["evidence"]
    assert len(receipt["evidence"]) == 2
    assert Path(report["integration_workspace"]).is_dir()
    assert report["package_ref"] in run["evidence"]
    complete = subprocess.run(
        [
            sys.executable,
            "-m",
            "codex_orchestrator",
            "--runs-dir",
            str(tmp_path / "runs"),
            "check",
            "external-review",
        ],
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert complete.returncode == 1
