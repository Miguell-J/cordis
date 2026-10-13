"""Operator command for an artifact-only MCP worker. Never marks a workflow complete."""

import argparse
import asyncio
import json
from dataclasses import asdict
from pathlib import Path

from ..application import Runtime
from ..core.errors import CoreError
from ..core.state import Actor
from ..storage import RunStore
from .policy import Policy


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs-dir", type=Path, required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--actor-id", required=True)
    parser.add_argument("--actor-role", required=True)
    parser.add_argument("--policy", type=Path, required=True)
    parser.add_argument("--image", required=True)
    parser.add_argument("--program", type=Path, required=True)
    parser.add_argument("--session-dir", type=Path, required=True)
    parser.add_argument("--timeout", type=float, default=60)
    args = parser.parse_args()
    try:
        from .broker import Broker
        from .sandbox import Sandbox

        policy = Policy.load(args.policy)
        runtime = Runtime(RunStore(args.runs_dir))
        actor = Actor(id=args.actor_id, role=args.actor_role)
        args.session_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        broker = Broker(runtime, args.run_id, args.task_id, actor, policy)
        outcome = asyncio.run(
            Sandbox(args.image, args.timeout).run(broker, args.program, args.session_dir)
        )
        print(json.dumps(asdict(outcome)))
        return 0 if outcome.code == "success" else 1
    except CoreError as error:
        print(json.dumps({"error": {"code": error.code}}))
        return 2
    except ImportError:
        print(json.dumps({"error": {"code": "MCP_EXTRA_REQUIRED"}}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
