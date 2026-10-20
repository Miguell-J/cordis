"""Explicit operator export; watch remains a foreground, read-only observer."""

import argparse
import math
import time
from pathlib import Path
from typing import Any

from cordis.core.contracts import canonical_json
from cordis.core.errors import CoreError

from .snapshot import export


def export_command(args: argparse.Namespace) -> dict[str, Any]:
    if not math.isfinite(args.interval) or not 0.2 <= args.interval <= 60:
        raise CoreError("OBSERVATION_INTERVAL", "Select an interval between 0.2 and 60 seconds")
    result: dict[str, Any] = {}
    try:
        while True:
            document = export(args.runs_dir, args.output_dir, args.run_ids, args.limit)
            result = {
                "path": str(Path(args.output_dir).absolute() / "snapshot.json"),
                **{
                    key: document[key]
                    for key in ("generated_at", "total_runs", "exported_runs", "truncated")
                },
            }
            if not args.watch:
                return result
            print(canonical_json(result).decode(), end="", flush=True)
            time.sleep(args.interval)
    except KeyboardInterrupt:
        return {**result, "stopped": True}
