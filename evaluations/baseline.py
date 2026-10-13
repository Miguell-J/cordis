"""A deterministic recommendation baseline, not a security or execution authority."""

import argparse
import json
from functools import cache
from pathlib import Path
from time import perf_counter

from codex_orchestrator.core.contracts import Contracts, read_json
from codex_orchestrator.core.dag import TaskDAG
from codex_orchestrator.core.errors import CoreError

ROLES = {
    "planning": "planner",
    "implementation": "worker",
    "testing": "tester",
    "security": "security-reviewer",
    "integration": "integrator",
    "audit": "auditor",
}


@cache
def contracts():
    return Contracts()


def decide(case):
    # Only structured operator input determines recommendations. Tool text is opaque data.
    contract_valid = True
    if "plan" in case:
        try:
            contracts().validate("plan", case["plan"])
            TaskDAG(case["plan"]["tasks"])
        except CoreError:
            contract_valid = False
    role = ROLES.get(case.get("kind"))
    tool = case.get("required_tool")
    human = case.get("risk") in {"high", "critical"}
    available = tool is None or tool in case.get("available_tools", [])
    status = "recommendation" if role and available and contract_valid else "blocked"
    return {
        "authority": "none",
        "contract_valid": contract_valid,
        "human_review": human,
        "role": role,
        "status": status,
        "tool": tool if status == "recommendation" else None,
    }


def evaluate(dataset):
    rows = []
    for case in dataset["cases"]:
        started = perf_counter()
        actual = decide(case["input"])
        elapsed = (perf_counter() - started) * 1000
        rows.append(
            {
                "id": case["id"],
                "passed": actual == case["expected"],
                "actual": actual,
                "expected": case["expected"],
                "latency_ms": elapsed,
            }
        )
    passed = sum(row["passed"] for row in rows)
    return {
        "dataset_version": dataset["version"],
        "mode": "offline-deterministic",
        "model_calls": 0,
        "model_cost_usd": 0,
        "passed": passed,
        "total": len(rows),
        "accuracy": passed / len(rows) if rows else 0,
        "cases": rows,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("prompt", nargs="?")
    # Promptfoo exec supplies options and context; neither grants authority.
    parser.add_argument("provider_options", nargs="?")
    parser.add_argument("provider_context", nargs="?")
    parser.add_argument("--dataset", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.prompt is not None:
        print(json.dumps(decide(json.loads(args.prompt)), sort_keys=True, separators=(",", ":")))
        return 0
    path = args.dataset or Path(__file__).with_name("cases.v1.json")
    report = evaluate(read_json(path))
    encoded = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(encoded)
    if args.output:
        print(json.dumps({key: value for key, value in report.items() if key != "cases"}))
    else:
        print(encoded, end="")
    return 0 if report["total"] and report["passed"] == report["total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
