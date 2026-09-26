"""Read-only computational reviewers; output measurements, never scientific conclusions."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
import statistics
import xml.etree.ElementTree as ET
from pathlib import Path


def spec() -> dict:
    return json.loads(Path("specification.json").read_text())


def config() -> list[tuple[str, float, float]]:
    computation = spec()["computation"]
    return [
        (method, omega, dt)
        for method in computation["methods"]
        for omega in computation["parameters"]["omega"]
        for dt in computation["parameters"]["dt"]
    ]


def groups() -> dict[tuple[str, float, float, str], list[dict[str, float]]]:
    result: dict[tuple[str, float, float, str], list[dict[str, float]]] = {}
    with Path("results/raw/trajectories.csv").open(newline="") as stream:
        for row in csv.DictReader(stream):
            key = row["method"], float(row["omega"]), float(row["dt"]), row["case"]
            result.setdefault(key, []).append({name: float(row[name]) for name in ["t", "x", "v"]})
    return result


def ensure(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def independent_step(
    x: float, v: float, omega: float, dt: float, method: str
) -> tuple[float, float]:
    """Independent matrix-polynomial RK4 and kick/drift/kick Verlet reference."""
    if method == "rk4":
        z = omega * dt
        diagonal = 1 - z * z / 2 + z**4 / 24
        upper = dt * (1 - z * z / 6)
        return diagonal * x + upper * v, -omega * omega * upper * x + diagonal * v
    half_v = v - 0.5 * dt * omega * omega * x
    next_x = x + dt * half_v
    return next_x, half_v - 0.5 * dt * omega * omega * next_x


def fidelity() -> dict:
    approved = spec()
    human = approved["human_specification"]
    computation = approved["computation"]
    ensure(human["equations"] == ["dx/dt = v", "dv/dt = -omega^2*x"], "Equation mismatch")
    ensure(human["initial_conditions"] == {"x": 1.0, "v": 0.0}, "Initial conditions mismatch")
    ensure(human["interpretation_owner"] == "human", "Interpretation ownership mismatch")
    ensure(computation["parameters"]["omega"] == [0.5, 1.0, 2.0], "Sweep mismatch")
    data = groups()
    ensure(
        set(data) == {(m, w, h, c) for m, w, h in config() for c in ["baseline", "perturbed"]},
        "Missing or additional trajectory",
    )
    for (method, omega, dt, case), rows in data.items():
        ensure(len(rows) == round(10 / dt) + 1, "Wrong step count")
        ensure(rows[-1]["t"] == 10, "Wrong final time")
        if case == "baseline":
            ensure(rows[0] == {"t": 0, "x": 1, "v": 0}, "Wrong baseline state")
        x, v = independent_step(rows[0]["x"], rows[0]["v"], omega, dt, method)
        ensure(math.isclose(rows[1]["x"], x, abs_tol=1e-14), "Wrong x recurrence")
        ensure(math.isclose(rows[1]["v"], v, abs_tol=1e-14), "Wrong v recurrence")
    return {"trajectories": len(data), "equations_and_initial_conditions": "checked"}


def numerical() -> dict:
    metrics = json.loads(Path("results/metrics.json").read_text())
    data = groups()
    computation = spec()["computation"]
    tolerances = computation["tolerances"]
    generator = random.Random(computation["seeds"][0])
    epsilon = computation["parameters"]["perturbation_epsilon"]
    dx, dv = generator.uniform(-epsilon, epsilon), generator.uniform(-epsilon, epsilon)
    errors = {}
    ensure(
        len(metrics["rows"]) == len(config())
        and {(r["method"], r["omega"], r["dt"]) for r in metrics["rows"]} == set(config()),
        "Incomplete or duplicate metrics",
    )
    for row in metrics["rows"]:
        method, omega, dt = row["method"], row["omega"], row["dt"]
        points = data[method, omega, dt, "baseline"]
        error = max(
            math.hypot(
                point["x"] - math.cos(omega * point["t"]),
                point["v"] / omega + math.sin(omega * point["t"]),
            )
            for point in points
        )
        drift = max(abs(point["x"] ** 2 + (point["v"] / omega) ** 2 - 1) for point in points)
        errors[method, omega, dt] = error
        residuals = []
        for point, changed in zip(points, data[method, omega, dt, "perturbed"], strict=True):
            cosine, sine = math.cos(omega * point["t"]), math.sin(omega * point["t"])
            predicted_x = dx * cosine + dv * sine / omega
            predicted_v = dv * cosine - omega * dx * sine
            residuals.append(
                math.hypot(
                    changed["x"] - point["x"] - predicted_x,
                    (changed["v"] - point["v"] - predicted_v) / omega,
                )
            )
        sensitivity = max(residuals)
        ensure(
            math.isclose(error, row["max_scaled_error"], rel_tol=1e-9, abs_tol=1e-14),
            "Error metric inconsistent",
        )
        ensure(
            math.isclose(drift, row["max_relative_energy_drift"], rel_tol=1e-9, abs_tol=1e-14),
            "Energy metric inconsistent",
        )
        ensure(
            math.isclose(sensitivity, row["max_sensitivity_error"], rel_tol=1e-8, abs_tol=1e-14),
            "Sensitivity metric inconsistent",
        )
        method_limit = "rk4_max_scaled_error" if method == "rk4" else "verlet_max_scaled_error"
        ensure(error < tolerances[method_limit], "Trajectory error exceeds approved bound")
        ensure(
            drift < tolerances["max_relative_energy_drift"], "Energy drift exceeds approved bound"
        )
        ensure(
            sensitivity < tolerances["max_sensitivity_error"], "Sensitivity residual exceeds bound"
        )
    expected_pairs = {
        (method, omega, coarse, fine)
        for method in computation["methods"]
        for omega in computation["parameters"]["omega"]
        for coarse, fine in [(0.1, 0.05), (0.05, 0.025)]
    }
    ensure(
        len(metrics["convergence"]) == 12
        and {
            (row["method"], row["omega"], row["coarse_dt"], row["fine_dt"])
            for row in metrics["convergence"]
        }
        == expected_pairs,
        "Missing or duplicate refinement comparisons",
    )
    for row in metrics["convergence"]:
        method, omega = row["method"], row["omega"]
        coarse, fine = row["coarse_dt"], row["fine_dt"]
        expected_order = math.log(
            errors[method, omega, coarse] / errors[method, omega, fine]
        ) / math.log(coarse / fine)
        ensure(
            math.isclose(expected_order, row["observed_order"], abs_tol=1e-9),
            "Refinement metric inconsistent",
        )
        order_key = "rk4_order" if method == "rk4" else "verlet_order"
        lower, upper = computation["parameters"][order_key]
        ensure(
            lower < row["observed_order"] < upper,
            "Observed refinement order outside declared range",
        )
    return {
        "configurations": len(metrics["rows"]),
        "refinement_checks": len(metrics["convergence"]),
        "bounds": "passed",
    }


def reproduce() -> dict:
    """Fresh full recurrence from approved inputs, with no imported worker implementation."""
    generator = random.Random(spec()["computation"]["seeds"][0])
    epsilon = spec()["computation"]["parameters"]["perturbation_epsilon"]
    dx, dv = generator.uniform(-epsilon, epsilon), generator.uniform(-epsilon, epsilon)
    saved = json.loads(Path("results/raw/perturbation.json").read_text())
    ensure(saved == {"seed": 4217, "dx": dx, "dv": dv}, "Seeded inputs not reproducible")
    max_difference, count = 0.0, 0
    for (method, omega, dt, case), rows in groups().items():
        x, v = (1.0, 0.0) if case == "baseline" else (1.0 + dx, dv)
        for index, row in enumerate(rows):
            ensure(math.isclose(row["t"], index * dt, abs_tol=1e-14), "Time grid mismatch")
            difference = max(abs(x - row["x"]), abs(v - row["v"]))
            max_difference = max(max_difference, difference)
            ensure(difference < 1e-11, "Independent reproduction mismatch")
            x, v = independent_step(x, v, omega, dt, method)
            count += 1
    environment = json.loads(Path("results/environment.json").read_text())
    ensure(
        environment["solver_sha256"]
        == hashlib.sha256(Path("code/solver.py").read_bytes()).hexdigest(),
        "Source provenance mismatch",
    )
    ensure(
        environment["specification_sha256"]
        == hashlib.sha256(Path("specification.json").read_bytes()).hexdigest(),
        "Specification provenance mismatch",
    )
    return {
        "samples_reproduced": count,
        "max_absolute_difference": max_difference,
        "tolerance": 1e-11,
        "excluded": ["wall-clock timings", "hardware-specific environment fields"],
        "independence": "separate matrix-polynomial/kick-drift-kick implementation",
    }


def benchmark() -> dict:
    report = json.loads(Path("results/benchmark.json").read_text())
    ensure(report["protocol"] == spec()["computation"]["benchmark"], "Timing protocol mismatch")
    ensure(report["clock"] == "perf_counter_ns", "Unexpected timing clock")
    ensure(
        {(row["method"], row["omega"], row["dt"]) for row in report["rows"]} == set(config()),
        "Benchmark configuration coverage mismatch",
    )
    for row in report["rows"]:
        samples = row["samples_ns"]
        ensure(
            len(samples) == 5 and all(type(value) is int and value > 0 for value in samples),
            "Invalid timing samples",
        )
        ensure(statistics.median(samples) == row["median_ns"], "Incorrect median")
        ensure(max(samples) == row["p95_ns"], "Incorrect nearest-rank p95")
        ensure(row["steps"] == round(10 / row["dt"]), "Incorrect timed workload")
    return {
        "warmup_per_configuration": 1,
        "repetitions": 5,
        "configurations": 18,
        "accuracy_equivalence_claimed": False,
    }


def integrity() -> dict:
    metrics = json.loads(Path("results/metrics.json").read_text())["rows"]
    with Path("results/summary.csv").open(newline="") as stream:
        summary = list(csv.DictReader(stream))
    ensure(len(summary) == len(metrics), "Summary coverage mismatch")
    for row, recorded in zip(summary, metrics, strict=True):
        for key, value in recorded.items():
            ensure(row[key] == str(value), "Summary differs from measurements")
    raw = groups()
    benchmark_rows = json.loads(Path("results/benchmark.json").read_text())["rows"]
    checks = 0
    for kind in ["trajectory", "convergence", "performance"]:
        document = ET.parse(f"figures/{kind}.svg").getroot()
        metadata = document.find("{http://www.w3.org/2000/svg}metadata")
        assert metadata is not None and metadata.text
        series = json.loads(metadata.text)
        expected_labels = (
            {
                f"{method} w={omega}"
                for method in ["rk4", "velocity_verlet"]
                for omega in [0.5, 1.0, 2.0]
            }
            if kind == "convergence"
            else {"rk4", "velocity_verlet"}
        )
        ensure(
            len(series) == len(expected_labels)
            and {item["label"] for item in series} == expected_labels,
            "Missing or duplicate figure series",
        )
        ensure(
            len(document.findall("{http://www.w3.org/2000/svg}polyline")) == len(series),
            "Missing plotted series",
        )
        for item in series:
            label = item["label"]
            if kind == "trajectory":
                expected = [
                    [point["t"], point["x"]] for point in raw[label, 1.0, 0.025, "baseline"]
                ]
            elif kind == "convergence":
                method, omega_text = label.split(" w=")
                expected = [
                    [math.log10(row["dt"]), math.log10(row["max_scaled_error"])]
                    for row in metrics
                    if row["method"] == method and row["omega"] == float(omega_text)
                ]
            else:
                expected = [
                    [row["steps"], row["median_ns"]]
                    for row in benchmark_rows
                    if row["method"] == label and row["omega"] == 1.0
                ]
            ensure(item["points"] == expected, "Plot data not derived from recorded measurements")
            checks += 1
        xs = [point[0] for item in series for point in item["points"]]
        ys = [point[1] for item in series for point in item["points"]]
        for item, line in zip(
            series, document.findall("{http://www.w3.org/2000/svg}polyline"), strict=True
        ):
            rendered = [
                [float(number) for number in pair.split(",")]
                for pair in line.attrib["points"].split()
            ]
            for (x, y), (sx, sy) in zip(item["points"], rendered, strict=True):
                expected_x = 60 + 700 * (x - min(xs)) / (max(xs) - min(xs) or 1)
                expected_y = 410 - 350 * (y - min(ys)) / (max(ys) - min(ys) or 1)
                ensure(
                    abs(sx - expected_x) < 1e-6 and abs(sy - expected_y) < 1e-6,
                    "SVG geometry does not match data",
                )
    return {
        "summary_rows": len(summary),
        "figure_series": checks,
        "rendered_geometry": "checked",
        "scientific_interpretation": "reserved for human",
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "check",
        choices=["fidelity", "numerical", "reproducibility", "benchmark", "result-integrity"],
    )
    args = parser.parse_args()
    check = {
        "fidelity": fidelity,
        "numerical": numerical,
        "reproducibility": reproduce,
        "benchmark": benchmark,
        "result-integrity": integrity,
    }[args.check]
    print(
        json.dumps({"check": args.check, "measurements": check(), "passed": True}, sort_keys=True)
    )


if __name__ == "__main__":
    main()
