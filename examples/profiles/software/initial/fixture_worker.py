"""Materialize pre-reviewed fixture changes, not an intelligent agent adapter."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

OUTPUTS = {
    "T001": ["csvstats/__init__.py", "csvstats/reading.py"],
    "T002": ["csvstats/statistics.py"],
    "T003": ["csvstats/cli.py"],
    "T004": [
        "tests/test_project.py",
        "docs/discovery.md",
        "docs/architecture.md",
        "docs/test-strategy.md",
        "docs/security.md",
        "docs/ci.md",
        "docs/pr-handoff.md",
        "README.md",
    ],
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=OUTPUTS)
    options = parser.parse_args()
    root = Path(__file__).resolve().parent
    written = []
    for relative in OUTPUTS[options.task]:
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        source = root / "templates" / (relative.replace("/", "__") + ".txt")
        target.write_bytes(source.read_bytes())
        written.append(relative)
    print(json.dumps({"task": options.task, "written": written}, sort_keys=True))


if __name__ == "__main__":
    main()
