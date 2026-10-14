"""Score measured equivalent trials; never launch models or fabricate missing metrics."""

from __future__ import annotations

import hashlib
import math
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

from cordis.core.contracts import canonical_json, read_json
from cordis.core.errors import CoreError


def score(path: Path) -> dict[str, Any]:
    records = read_json(path)
    if not isinstance(records, list) or not records or len(records) > 10000:
        raise CoreError("BENCHMARK_INPUT", "Expected 1–10000 measured records")
    arms: dict[str, list[dict[str, Any]]] = defaultdict(list)
    paired: dict[tuple[str, int], dict[str, str]] = defaultdict(dict)
    root = path.resolve().parent
    metrics = (
        "elapsed_seconds",
        "input_tokens",
        "output_tokens",
        "cost_usd",
        "tool_calls",
        "human_interventions",
    )
    for record in records:
        if not isinstance(record, dict):
            raise CoreError("BENCHMARK_INPUT", "Records must be objects")
        required = (
            "arm",
            "task_id",
            "replicate",
            "conditions_hash",
            "agent_exit_code",
            "verification_exit_code",
            "regressions",
            "elapsed_seconds",
            "evidence_file",
            "evidence_sha256",
        )
        if any(key not in record for key in required) or record["arm"] not in {"A", "B", "C"}:
            raise CoreError("BENCHMARK_INPUT", "Missing fields or invalid trial arm")
        if not isinstance(record["task_id"], str) or not record["task_id"]:
            raise CoreError("BENCHMARK_INPUT", "Task ID must be a nonempty string")
        for key in ("replicate", "agent_exit_code", "verification_exit_code", "regressions"):
            if type(record[key]) is not int or (
                key in {"replicate", "regressions"} and record[key] < 0
            ):
                raise CoreError("BENCHMARK_INPUT", "Counts and exit codes must be integers")
        for key in metrics:
            value = record.get(key)
            if value is not None and (
                type(value) not in {int, float} or not math.isfinite(value) or value < 0
            ):
                raise CoreError(
                    "BENCHMARK_INPUT", "Measured metrics must be finite and nonnegative"
                )
        if record["elapsed_seconds"] is None:
            raise CoreError("BENCHMARK_INPUT", "Elapsed time must be measured")
        if "recovered" in record and type(record["recovered"]) is not bool:
            raise CoreError("BENCHMARK_INPUT", "Recovery status must be a measured boolean")
        for key in ("conditions_hash", "evidence_sha256"):
            value = record[key]
            if (
                not isinstance(value, str)
                or len(value) != 64
                or any(c not in "0123456789abcdef" for c in value)
            ):
                raise CoreError("BENCHMARK_INPUT", "Expected a SHA-256 digest")
        if not isinstance(record["evidence_file"], str):
            raise CoreError("BENCHMARK_INPUT", "Evidence path must be a string")
        evidence = (root / record["evidence_file"]).resolve()
        if (
            not evidence.is_relative_to(root)
            or not evidence.is_file()
            or evidence.stat().st_size > 16 * 1024 * 1024
        ):
            raise CoreError("BENCHMARK_EVIDENCE", "Evidence must be a bounded local file")
        if hashlib.sha256(evidence.read_bytes()).hexdigest() != record["evidence_sha256"]:
            raise CoreError("BENCHMARK_EVIDENCE", "Evidence digest mismatch")
        trial = (record["task_id"], record["replicate"])
        if record["arm"] in paired[trial]:
            raise CoreError("BENCHMARK_DUPLICATE", "Duplicate arm/task/replicate")
        paired[trial][record["arm"]] = record["conditions_hash"]
        arms[record["arm"]].append(record)
    if any(
        set(pair) != {"A", "B", "C"} or len(set(pair.values())) != 1 for pair in paired.values()
    ):
        raise CoreError(
            "BENCHMARK_CONDITIONS", "Every trial requires equivalent conditions in A/B/C"
        )
    result: dict[str, Any] = {
        "paired_trials": len(paired),
        "input_kind": "operator-supplied-observations",
        "authorship_verified": False,
        "arms": {},
    }
    for arm, trials in sorted(arms.items()):
        summary: dict[str, Any] = {
            "trials": len(trials),
            "success_rate": sum(
                trial["agent_exit_code"] == 0
                and trial["verification_exit_code"] == 0
                and trial["regressions"] == 0
                for trial in trials
            )
            / len(trials),
        }
        for metric in metrics:
            observed = [trial[metric] for trial in trials if trial.get(metric) is not None]
            summary[metric] = {
                "observed_count": len(observed),
                "mean": sum(observed) / len(observed) if observed else None,
            }
        recoveries = [trial["recovered"] for trial in trials if "recovered" in trial]
        summary["recovery"] = {
            "observed_count": len(recoveries),
            "success_rate": sum(recoveries) / len(recoveries) if recoveries else None,
        }
        summary["regressions"] = sum(trial["regressions"] for trial in trials)
        result["arms"][arm] = summary
    return result


if __name__ == "__main__":
    try:
        if len(sys.argv) != 2:
            raise CoreError("BENCHMARK_INPUT", "Usage: score.py results.json")
        print(canonical_json(score(Path(sys.argv[1]))).decode(), end="")
    except CoreError as error:
        print(
            canonical_json({"error": {"code": error.code, "message": error.message}}).decode(),
            file=sys.stderr,
            end="",
        )
        raise SystemExit(2) from error
