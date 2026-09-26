"""Bounded computational fixture tasks, launched only after actual human approval."""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import math
import platform
import random
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path
from types import ModuleType
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent


def specification() -> dict:
    return json.loads(Path("specification.json").read_text())


def write_json(path: str, value: object) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def solver() -> ModuleType:
    spec = importlib.util.spec_from_file_location("experiment_solver", Path("code/solver.py"))
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    # Reading the dependency must not create an out-of-scope code/__pycache__ write.
    previous = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module


def configurations() -> list[tuple[str, float, float]]:
    computation = specification()["computation"]
    return [
        (method, omega, dt)
        for method in computation["methods"]
        for omega in computation["parameters"]["omega"]
        for dt in computation["parameters"]["dt"]
    ]


def perturbation() -> tuple[float, float]:
    computation = specification()["computation"]
    generator = random.Random(computation["seeds"][0])
    epsilon = computation["parameters"]["perturbation_epsilon"]
    return generator.uniform(-epsilon, epsilon), generator.uniform(-epsilon, epsilon)


def implement() -> None:
    Path("code").mkdir()
    shutil.copyfile(ROOT / "templates/solver.py", "code/solver.py")


def sweep() -> None:
    engine = solver()
    end = specification()["computation"]["parameters"]["end_time"]
    dx, dv = perturbation()
    Path("results/raw").mkdir(parents=True)
    with Path("results/raw/trajectories.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["method", "omega", "dt", "case", "t", "x", "v"])
        for method, omega, dt in configurations():
            for name, x0, v0 in [("baseline", 1.0, 0.0), ("perturbed", 1.0 + dx, dv)]:
                for t, x, v in engine.trajectory(method, omega, dt, end, x0, v0):
                    writer.writerow([method, omega, dt, name, t, x, v])
    write_json("results/raw/perturbation.json", {"seed": 4217, "dx": dx, "dv": dv})


def benchmark() -> None:
    engine = solver()
    spec = specification()
    protocol = spec["computation"]["benchmark"]
    end = spec["computation"]["parameters"]["end_time"]
    rows = []
    for method, omega, dt in configurations():
        for _ in range(protocol["warmup"]):
            engine.trajectory(method, omega, dt, end)
        samples = []
        for _ in range(protocol["repetitions"]):
            start = time.perf_counter_ns()
            engine.trajectory(method, omega, dt, end)
            samples.append(time.perf_counter_ns() - start)
        ordered = sorted(samples)
        rows.append(
            {
                "method": method,
                "omega": omega,
                "dt": dt,
                "samples_ns": samples,
                "median_ns": statistics.median(samples),
                "p95_ns": ordered[math.ceil(0.95 * len(ordered)) - 1],
                "steps": round(end / dt),
            }
        )
    write_json(
        "results/benchmark.json",
        {
            "protocol": protocol,
            "clock": "perf_counter_ns",
            "scope": "trajectory allocation and solver steps; excludes CSV/plot I/O",
            "claim": "Development timing observations only; methods have different accuracy.",
            "rows": rows,
        },
    )
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], check=True, capture_output=True, text=True
    ).stdout.strip()
    write_json(
        "results/environment.json",
        {
            "python": sys.version,
            "implementation": platform.python_implementation(),
            "platform": platform.platform(),
            "machine": platform.machine(),
            "processor": platform.processor() or "not reported by platform",
            "cpu_count": __import__("os").cpu_count(),
            "execution_checkout_commit": commit,
            "dependencies": "Python standard library only",
            "precision": "IEEE-754 binary64 Python float",
            "solver_sha256": hashlib.sha256(Path("code/solver.py").read_bytes()).hexdigest(),
            "specification_sha256": hashlib.sha256(
                Path("specification.json").read_bytes()
            ).hexdigest(),
            "command": [sys.executable, str(ROOT / "tasks.py"), "benchmark"],
        },
    )


def raw_groups() -> dict[tuple[str, float, float, str], list[dict[str, float]]]:
    groups: dict[tuple[str, float, float, str], list[dict[str, float]]] = {}
    with Path("results/raw/trajectories.csv").open(newline="") as stream:
        for row in csv.DictReader(stream):
            key = row["method"], float(row["omega"]), float(row["dt"]), row["case"]
            groups.setdefault(key, []).append({name: float(row[name]) for name in ["t", "x", "v"]})
    return groups


def svg(path: str, title: str, series: list[dict]) -> None:
    """Store the precise plotted data in SVG metadata, making figures inspectable."""
    width, height = 800, 480
    xs = [point[0] for item in series for point in item["points"]]
    ys = [point[1] for item in series for point in item["points"]]
    xmin, xmax, ymin, ymax = min(xs), max(xs), min(ys), max(ys)
    xspan, yspan = xmax - xmin or 1, ymax - ymin or 1
    pieces = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">',
        f"<metadata>{escape(json.dumps(series, sort_keys=True))}</metadata>",
        '<rect width="100%" height="100%" fill="white"/>',
        f'<text x="60" y="28" font-size="18">{escape(title)}</text>',
        '<path d="M60 50 V410 H760" fill="none" stroke="black"/>',
        f'<text x="60" y="450">x range: {xmin:.5g} to {xmax:.5g}; '
        f"y range: {ymin:.5g} to {ymax:.5g}</text>",
    ]
    colors = ["#1261a0", "#d1495b", "#248232", "#8a4fff", "#ad6a00", "#555555"]
    for index, item in enumerate(series):
        points = " ".join(
            f"{60 + 700 * (x - xmin) / xspan:.6f},{410 - 350 * (y - ymin) / yspan:.6f}"
            for x, y in item["points"]
        )
        color = colors[index % len(colors)]
        pieces.append(f'<polyline points="{points}" stroke="{color}" fill="none"/>')
        pieces.append(
            f'<text x="{65 + index * 115}" y="475" font-size="10" '
            f'fill="{color}">{escape(item["label"])}</text>'
        )
    pieces.append("</svg>")
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text("\n".join(pieces) + "\n")


def analyze() -> None:
    engine = solver()
    groups = raw_groups()
    dx, dv = perturbation()
    rows = []
    for method, omega, dt in configurations():
        baseline = groups[method, omega, dt, "baseline"]
        changed = groups[method, omega, dt, "perturbed"]
        errors, energy, sensitivity = [], [], []
        for point, perturbed in zip(baseline, changed, strict=True):
            refx, refv = engine.analytic(point["t"], omega, 1.0, 0.0)
            errors.append(math.hypot(point["x"] - refx, (point["v"] - refv) / omega))
            energy.append(abs((point["v"] ** 2 + omega**2 * point["x"] ** 2) / omega**2 - 1))
            refdx, refdv = engine.analytic(point["t"], omega, dx, dv)
            sensitivity.append(
                math.hypot(
                    perturbed["x"] - point["x"] - refdx,
                    (perturbed["v"] - point["v"] - refdv) / omega,
                )
            )
        rows.append(
            {
                "method": method,
                "omega": omega,
                "dt": dt,
                "max_scaled_error": max(errors),
                "max_relative_energy_drift": max(energy),
                "max_sensitivity_error": max(sensitivity),
            }
        )
    convergence = []
    for method in specification()["computation"]["methods"]:
        for omega in specification()["computation"]["parameters"]["omega"]:
            selected = [row for row in rows if row["method"] == method and row["omega"] == omega]
            selected.sort(key=lambda item: item["dt"], reverse=True)
            for coarse, fine in zip(selected, selected[1:], strict=False):
                convergence.append(
                    {
                        "method": method,
                        "omega": omega,
                        "coarse_dt": coarse["dt"],
                        "fine_dt": fine["dt"],
                        "observed_order": math.log(
                            coarse["max_scaled_error"] / fine["max_scaled_error"]
                        )
                        / math.log(coarse["dt"] / fine["dt"]),
                    }
                )
    write_json("results/metrics.json", {"rows": rows, "convergence": convergence})
    with Path("results/summary.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    svg(
        "figures/trajectory.svg",
        "Position x versus dimensionless time; omega=1, dt=0.025",
        [
            {
                "label": method,
                "points": [
                    [point["t"], point["x"]] for point in groups[method, 1.0, 0.025, "baseline"]
                ],
            }
            for method in ["rk4", "velocity_verlet"]
        ],
    )
    svg(
        "figures/convergence.svg",
        "Maximum scaled trajectory error versus dt; logarithmic coordinates",
        [
            {
                "label": f"{method} w={omega}",
                "points": [
                    [math.log10(row["dt"]), math.log10(row["max_scaled_error"])]
                    for row in rows
                    if row["method"] == method and row["omega"] == omega
                ],
            }
            for method in ["rk4", "velocity_verlet"]
            for omega in [0.5, 1.0, 2.0]
        ],
    )
    timings = json.loads(Path("results/benchmark.json").read_text())["rows"]
    svg(
        "figures/performance.svg",
        "Median development timing (ns) versus step count; omega=1",
        [
            {
                "label": method,
                "points": [
                    [row["steps"], row["median_ns"]]
                    for row in timings
                    if row["method"] == method and row["omega"] == 1.0
                ],
            }
            for method in ["rk4", "velocity_verlet"]
        ],
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("task", choices=["implement", "sweep", "benchmark", "analyze"])
    args = parser.parse_args()
    {"implement": implement, "sweep": sweep, "benchmark": benchmark, "analyze": analyze}[
        args.task
    ]()


if __name__ == "__main__":
    main()
