"""The software-profile fixture must execute real algorithms and trust-boundary tests."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

FIXTURE = Path(__file__).resolve().parents[2] / "examples" / "profiles" / "software"


@pytest.fixture
def project(tmp_path: Path) -> Path:
    root = tmp_path / "csv-project"
    shutil.copytree(FIXTURE / "initial", root)
    for task in ("T001", "T002", "T003", "T004"):
        result = subprocess.run(
            [sys.executable, "fixture_worker.py", task],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert result.returncode == 0, result.stderr
        assert json.loads(result.stdout)["task"] == task
    return root


@pytest.mark.parametrize("check", ["functional", "regression", "security", "quality", "ci"])
def test_integrated_product_check(project: Path, check: str) -> None:
    result = subprocess.run(
        [sys.executable, "validate.py", check],
        cwd=project,
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    report = json.loads(result.stdout)
    assert report["status"] == "pass"
    if check != "quality":
        assert report["tests"] >= {"functional": 3, "regression": 4, "security": 7, "ci": 14}[check]
        assert report["failures"] == report["errors"] == 0


def test_product_validation_detects_wrong_variance(project: Path) -> None:
    source = project / "csvstats" / "statistics.py"
    source.write_text(
        source.read_text().replace("self.m2 / self.count", "self.m2 / (self.count + 1)")
    )
    result = subprocess.run(
        [sys.executable, "validate.py", "functional"],
        cwd=project,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 1
    report = json.loads(result.stdout)
    assert report["status"] == "fail"
    assert report["failures"] > 0


def test_product_regression_detects_cancellation_mean_defect(project: Path) -> None:
    source = project / "csvstats" / "statistics.py"
    source.write_text(
        source.read_text().replace(
            '"mean": (self.total + self.correction) / self.count if self.count else 0.0',
            '"mean": self.mean',
        )
    )
    result = subprocess.run(
        [sys.executable, "validate.py", "regression"],
        cwd=project,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 1
    report = json.loads(result.stdout)
    assert report["status"] == "fail"
    assert report["failures"] > 0
