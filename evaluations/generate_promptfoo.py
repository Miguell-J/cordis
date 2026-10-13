"""Project the versioned golden dataset into Promptfoo test variables."""

import json
from pathlib import Path

from codex_orchestrator.core.contracts import read_json

ROOT = Path(__file__).resolve().parent


def main():
    dataset = read_json(ROOT / "cases.v1.json")
    tests = [
        {
            "description": case["id"],
            "vars": {
                "case": json.dumps(case["input"], sort_keys=True, separators=(",", ":")),
                "expected": json.dumps(case["expected"], sort_keys=True, separators=(",", ":")),
            },
        }
        for case in dataset["cases"]
    ]
    destination = ROOT / "results/cases.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(tests, indent=2) + "\n")


if __name__ == "__main__":
    main()
