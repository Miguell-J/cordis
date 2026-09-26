"""Actual local integrated-product checks; no independent reviewer impersonation."""

from __future__ import annotations

import argparse
import ast
import io
import json
import unittest
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("check", choices=("functional", "regression", "security", "quality", "ci"))
    check = parser.parse_args().check
    cases = unittest.defaultTestLoader.discover("tests", pattern="test_project.py")
    category = {
        "functional": "FunctionalTests",
        "regression": "RegressionTests",
        "security": "SecurityTests",
    }.get(check)

    def leaves(suite):
        for item in suite:
            if isinstance(item, unittest.TestSuite):
                yield from leaves(item)
            else:
                yield item

    if check in {"quality", "ci"}:
        parsed = []
        for path in sorted(Path("csvstats").glob("*.py")):
            source = path.read_text(encoding="utf-8")
            tree = ast.parse(source, filename=str(path))
            compile(tree, str(path), "exec")
            if check == "quality":
                assert ast.get_docstring(tree), f"Missing module contract in {path}"
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        assert all(
                            n.name.split(".")[0]
                            in {"argparse", "json", "sys", "csv", "math", "os", "stat"}
                            for n in node.names
                        ), f"Unexpected dependency in {path}"
            parsed.append(str(path))
        assert len(parsed) == 4, "Expected four explicitly reviewed product modules"
        if check == "quality":
            print(json.dumps({"check": check, "status": "pass", "parsed": parsed}))
            return
    selected = unittest.TestSuite(
        test for test in leaves(cases) if category is None or category in test.id()
    )
    capture = io.StringIO()
    outcome = unittest.TextTestRunner(stream=capture, verbosity=2).run(selected)
    assert outcome.testsRun > 0
    report = {
        "check": check,
        "status": "pass" if outcome.wasSuccessful() else "fail",
        "tests": outcome.testsRun,
        "failures": len(outcome.failures),
        "errors": len(outcome.errors),
        "output": capture.getvalue(),
    }
    print(json.dumps(report, sort_keys=True))
    if not outcome.wasSuccessful():
        raise SystemExit(1)


if __name__ == "__main__":
    main()
