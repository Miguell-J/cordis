"""Substantive checks for the outer scientific example, never kernel model logic."""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

from codex_orchestrator.core.contracts import Contracts

PROJECT = Path(__file__).resolve().parents[2] / "examples/profiles/science"


def load_validator(path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location("science_project_validator", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def experiment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    repository = tmp_path / "experiment"
    shutil.copytree(PROJECT, repository)
    for command in [
        ["git", "init", "-q"],
        ["git", "config", "user.email", "fixture@example.invalid"],
        ["git", "config", "user.name", "Computational fixture"],
        ["git", "add", "."],
        ["git", "commit", "-qm", "Scientific fixture inputs"],
    ]:
        subprocess.run(command, cwd=repository, check=True, capture_output=True, timeout=30)
    for task in ["implement", "sweep", "benchmark", "analyze"]:
        subprocess.run(
            [sys.executable, "tasks.py", task],
            cwd=repository,
            check=True,
            capture_output=True,
            timeout=30,
        )
    monkeypatch.chdir(repository)
    return load_validator(repository / "validate.py")


def test_science_project_has_schema_valid_specification_and_dag() -> None:
    contracts = Contracts()
    contracts.validate("experiment-spec", json.loads((PROJECT / "specification.json").read_text()))
    plan = json.loads((PROJECT / "plan.json").read_text())
    contracts.validate("plan", plan)
    tasks = {task["id"]: task for task in plan["tasks"]}
    assert tasks["T002"]["dependencies"] == ["T001"]
    assert tasks["T003"]["dependencies"] == ["T001"]
    assert tasks["T004"]["dependencies"] == ["T002", "T003"]
    assert set(tasks["T002"]["write_scope"]).isdisjoint(tasks["T003"]["write_scope"])


def test_science_computation_passes_all_independent_checks(experiment: ModuleType) -> None:
    assert experiment.fidelity()["trajectories"] == 36
    assert experiment.numerical()["refinement_checks"] == 12
    reproduced = experiment.reproduce()
    assert reproduced["samples_reproduced"] == 8436
    assert reproduced["max_absolute_difference"] < 1e-11
    assert experiment.benchmark()["configurations"] == 18
    assert experiment.integrity()["figure_series"] == 10


def test_science_raw_data_tamper_fails_fresh_reproduction(experiment: ModuleType) -> None:
    path = Path("results/raw/trajectories.csv")
    lines = path.read_text().splitlines()
    row = lines[2].split(",")
    row[5] = str(float(row[5]) + 0.1)
    lines[2] = ",".join(row)
    path.write_text("\n".join(lines) + "\n")
    with pytest.raises(ValueError, match="Independent reproduction mismatch"):
        experiment.reproduce()


def test_science_invented_numerical_metrics_fail_validation(experiment: ModuleType) -> None:
    path = Path("results/metrics.json")
    metrics = json.loads(path.read_text())
    metrics["rows"][0]["max_scaled_error"] = 0.0
    path.write_text(json.dumps(metrics))
    with pytest.raises(ValueError, match="Error metric inconsistent"):
        experiment.numerical()


def test_science_invented_sensitivity_fails_validation(experiment: ModuleType) -> None:
    path = Path("results/metrics.json")
    metrics = json.loads(path.read_text())
    metrics["rows"][0]["max_sensitivity_error"] = 0.01
    path.write_text(json.dumps(metrics))
    with pytest.raises(ValueError, match="Sensitivity metric inconsistent"):
        experiment.numerical()


def test_science_invented_refinement_fails_validation(experiment: ModuleType) -> None:
    path = Path("results/metrics.json")
    metrics = json.loads(path.read_text())
    metrics["convergence"][0]["observed_order"] = 4.0
    path.write_text(json.dumps(metrics))
    with pytest.raises(ValueError, match="Refinement metric inconsistent"):
        experiment.numerical()


def test_science_timing_samples_cannot_be_replaced_by_summary(experiment: ModuleType) -> None:
    path = Path("results/benchmark.json")
    report = json.loads(path.read_text())
    report["rows"][0]["samples_ns"] = [1]
    path.write_text(json.dumps(report))
    with pytest.raises(ValueError, match="Invalid timing samples"):
        experiment.benchmark()


def test_science_figures_must_render_the_recorded_data(experiment: ModuleType) -> None:
    path = Path("figures/trajectory.svg")
    data = path.read_text()
    data = data.replace('points="60.000000,', 'points="61.000000,', 1)
    path.write_text(data)
    with pytest.raises(ValueError, match="SVG geometry does not match data"):
        experiment.integrity()


def test_science_source_provenance_tampering_rejected(experiment: ModuleType) -> None:
    path = Path("code/solver.py")
    path.write_text(path.read_text() + "\n# modified after measured execution\n")
    with pytest.raises(ValueError, match="Source provenance mismatch"):
        experiment.reproduce()
