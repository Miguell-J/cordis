# v0.2 validation and Definition of Done

Local validation date: 2026-09-20. Baseline: foundation commit `76b2067`.
Environment: Linux, CPython 3.14.3, uv 0.12.13. No external provider or MCP service
is required for these tests.

## Commands and results

```bash
uv sync --locked
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/mypy src
.venv/bin/pytest -q
.venv/bin/codex-orchestrator schemas
.venv/bin/python examples/software/run.py \
  --runs-dir .runs --run-id v02-validation-20260920
uv build
```

The environment's uv executable was
`/home/miguel/sciproj/mcp-stack/.venv/bin/uv`, with its existing local package cache
passed through `--cache-dir`. That is tooling reuse only: the project/core has no
dependency on MCP-Stack. The commands above are equivalent with uv on PATH.

- Ruff check and format check: passed.
- Strict mypy: passed, **14 source files**, no `type: ignore` suppressions.
- Full pytest suite: **148 passed in 10.41 seconds**, no skipped tests on Linux.
- Six canonical JSON Schemas: valid, including real timestamp-format validation.
- Source distribution and wheel: built successfully.
- Isolated wheel installation outside the checkout: all six bundled schemas
  loaded successfully from `/tmp` through the installed CLI.

The CI workflow repeats lint, strict typing, all tests, schemas, the complete CLI
example and an isolated wheel smoke test on Python **3.12 and 3.14**. Remote CI
status must be checked on GitHub; this local evidence does not assert a remote
run or a published release.

## Real CLI example

The example creates a two-task independent DAG, writes an actual square function
and reference cases, runs a real Python subprocess with three arithmetic checks,
imports its exact command/exit/output evidence, and advances through every stage.
Each CLI command is a separate process loading persisted state.

Observed result:

```json
{
  "run_id": "v02-validation-20260920",
  "status": "completed",
  "tasks": {"T001": "success", "T002": "success"},
  "gates": ["arithmetic", "global_audit", "integration", "plan_audit", "validation"],
  "arithmetic_checks": 3,
  "reload_verified": true,
  "rejected": ["TRANSITION_INVALID", "GATES_BLOCKED", "COMPLETION_BLOCKED"]
}
```

The three deliberate rejections are: START directly to DONE, execution without
plan audit, and DONE without final audit. Rejected mutations leave the accepted
snapshot unchanged. Local artifacts remain in `.runs/v02-validation-20260920/`;
the sibling `v02-validation-20260920-example-report.json` lists actual CLI
arguments and exit codes. These are generated local evidence, not versioned
fixture approvals. Example actor IDs simulate external roles and do not prove
independent human/model reasoning.

The integration suite also executes a branched four-task computation and records
an independent validation command. Science-profile tests require explicit
fixture human approval of the computational specification and do not assign
scientific interpretation to the system.

## Adversarial review and regression evidence

An independent read-only reviewer approved the final v0.2 scope after reproducing
and verifying fixes for:

- suspension bypass of repair/approval invalidation;
- oversized snapshots that could otherwise become unreadable;
- task success without a matching actor/result;
- mixed `needs-human` and blocking findings losing their required human decision;
- I/O failure before snapshot commit and after commit during projection updates.

The reviewer's final targeted run passed 104 tests; its previous targeted run
passed 76. These overlap with each other and the 148-test full suite and must not
be added together.

Other regressions cover missing/corrupt/symlink evidence, lock conflicts,
cross-run reports, stale revisions, task owner mismatch, auditor self-approval,
dependency/cycle errors, custom validation gates, high task risk hidden behind low
plan risk, terminal immutability, repair descendants and plan replacement.
A dependency-boundary test confirms the core does not import provider SDKs,
external process runners or its storage/application/CLI layers.

## Definition of Done: item-by-item

| Roadmap requirement | Implementation | Evidence |
| --- | --- | --- |
| 1. Validate a plan JSON document | `Contracts`, `checked_plan`, CLI `validate plan` | Valid/invalid schemas, local references, malformed JSON and executable example |
| 2. Identify ready tasks | Deterministic `TaskDAG.ready`, `blocked`, status `startable` | Simple, branched, independent and failed-dependency tests |
| 3. Reject invalid dependencies/cycles | Duplicate/missing/cyclic DAG validation | Explicit regression cases and deterministic error codes |
| 4. Record state transitions | Guarded transitions plus authoritative ordered history | Legal/illegal transition, persistence/reload, repair and crash-injection tests |
| 5. Reject completion without mandatory gates | Revision-bound receipts and completion predicate | Empty plan gate list, premature DONE, missing human/custom/final gates and full completion |

All five v0.2 Definition of Done items are implemented and verified. No v0.3
execution/isolation/retry automation is claimed.

## Deliberate limitations

Trusted local actor declarations are not authentication; hashes are not signed
attestations. Operators/reviewers must assess substantive evidence. Snapshot and
artifact size are bounded to 16 MiB; reads verify stored evidence and prioritize
correctness over throughput. Stale locks need manual inspection. An I/O error
after commit requires inspecting state before retrying. No provider dispatch,
worktree manager, automatic retries, tool sandbox, MCP integration, risk waiver,
distributed storage, or historical replay engine is included.
