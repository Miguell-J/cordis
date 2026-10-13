"""Offline budget policy over supplied measurements; never calls or authorizes models."""

import json
import math
from pathlib import Path

from codex_orchestrator.core.contracts import read_json


def select_model(case):
    if case.get("risk") in {"high", "critical"}:
        return {"model": None, "reason": "human-review", "authority": "none"}
    candidates = case["models"]
    if len(candidates) > 1000:
        raise ValueError("Too many candidates")
    names = set()
    for candidate in candidates:
        if candidate["id"] in names:
            raise ValueError("Duplicate candidate")
        names.add(candidate["id"])
        for key in ("quality", "cost_usd", "latency_ms"):
            value = candidate[key]
            if isinstance(value, bool) or not isinstance(value, (float, int)):
                raise ValueError("Metrics must be numbers")
            if not math.isfinite(value) or value < 0 or (key == "quality" and value > 1):
                raise ValueError("Invalid metric")
    for key in ("min_quality", "max_cost_usd", "max_latency_ms"):
        value = case[key]
        if isinstance(value, bool) or not isinstance(value, (float, int)):
            raise ValueError("Budgets must be numbers")
        if not math.isfinite(value) or value < 0 or (key == "min_quality" and value > 1):
            raise ValueError("Invalid budget")
    eligible = [
        model
        for model in candidates
        if model["available"] is True
        and model["quality"] >= case["min_quality"]
        and model["cost_usd"] <= case["max_cost_usd"]
        and model["latency_ms"] <= case["max_latency_ms"]
    ]
    chosen = min(eligible, key=lambda m: (m["cost_usd"], m["latency_ms"], m["id"]), default=None)
    return {
        "model": chosen["id"] if chosen else None,
        "reason": "eligible" if chosen else "no-eligible-model",
        "authority": "none",
    }


def main():
    dataset = read_json(Path(__file__).with_name("routing.v1.json"))
    rows = [
        {"id": case["id"], "actual": select_model(case["input"]), "expected": case["expected"]}
        for case in dataset["cases"]
    ]
    passed = sum(row["actual"] == row["expected"] for row in rows)
    report = {
        "mode": "synthetic-offline",
        "model_calls": 0,
        "total": len(rows),
        "passed": passed,
        "cases": rows,
    }
    destination = Path(__file__).with_name("results") / "routing.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({key: value for key, value in report.items() if key != "cases"}))
    return 0 if rows and passed == len(rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
