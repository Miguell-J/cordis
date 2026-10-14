"""Synthetic scorer tests are never reported as live agent benchmark results."""

import hashlib
import json
from pathlib import Path

import pytest

from benchmarks.score import score
from cordis.core.errors import CoreError


def records(tmp_path: Path) -> tuple[Path, list[dict[str, object]]]:
    evidence = tmp_path / "evidence.log"
    evidence.write_bytes(b"synthetic verifier fixture")
    digest = hashlib.sha256(evidence.read_bytes()).hexdigest()
    trials = [
        {
            "arm": arm,
            "task_id": "fixture",
            "replicate": 0,
            "conditions_hash": "a" * 64,
            "agent_exit_code": 0,
            "verification_exit_code": 0,
            "regressions": 0,
            "elapsed_seconds": 1,
            "evidence_file": "evidence.log",
            "evidence_sha256": digest,
        }
        for arm in ("A", "B", "C")
    ]
    path = tmp_path / "results.json"
    path.write_text(json.dumps(trials))
    return path, trials


def test_missing_cost_and_tokens_remain_unknown(tmp_path: Path) -> None:
    path, _ = records(tmp_path)
    result = score(path)
    assert result["paired_trials"] == 1
    assert result["arms"]["C"]["cost_usd"] == {"observed_count": 0, "mean": None}


@pytest.mark.parametrize(
    "change,code",
    [
        ({"conditions_hash": "b" * 64}, "BENCHMARK_CONDITIONS"),
        ({"evidence_sha256": "b" * 64}, "BENCHMARK_EVIDENCE"),
        ({"evidence_file": "../outside.log"}, "BENCHMARK_EVIDENCE"),
        ({"elapsed_seconds": -1}, "BENCHMARK_INPUT"),
    ],
)
def test_unfair_or_invalid_evidence_is_rejected(
    tmp_path: Path, change: dict[str, object], code: str
) -> None:
    path, trials = records(tmp_path)
    trials[0].update(change)
    path.write_text(json.dumps(trials))
    with pytest.raises(CoreError, match=code):
        score(path)
