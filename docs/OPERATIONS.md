# Operations Guide

## Scope and installation

v0.2 provides a local orchestration control runtime. An operator or external agent system performs the work, then submits contracts and evidence. No agent, model, shell task, MCP server, or external action is started by the kernel.

Use Python 3.12+ and `uv`:

```bash
git clone git@github.com:Miguell-J/codex-orchestrator.git
cd codex-orchestrator
uv sync --locked
uv run codex-orchestrator --help
uv run codex-orchestrator schemas
```

Do not overwrite another repository's `AGENTS.md` or `.codex/config.toml` when reusing role definitions. The future installer and provider adapters remain separate roadmap work.

## CLI contract

Commands produce JSON on stdout. Errors produce `{"error":{"code":"...","message":"..."}}` on stderr. Exit codes are `0` for success, `1` for an unmet `check` predicate, and `2` for invalid input/operation or I/O failure. `--help` and `--version` are plain-text informational exceptions.

Global `--runs-dir PATH` defaults to `.runs` and precedes the subcommand. States use lowercase names. Mutations require a nonempty `--reason` and an actor ID; report/task/evidence commands also require `--actor-role`.

| Command | Purpose |
| --- | --- |
| `schemas` | Check all six canonical schemas locally |
| `validate KIND FILE` | Validate a contract; plans additionally undergo DAG and gate-name checks |
| `init PLAN --orchestrator ID [--profile software\|science]` | Create a new run at `start` using the plan's run ID |
| `status RUN` | Reload verified state, inspect revisions, gates, history, and ready/startable tasks |
| `ready RUN` | Evaluate dependency-ready and dependency-blocked tasks |
| `check RUN` | Evaluate gates, tasks, blocking reports, and completion eligibility |
| `transition RUN STATE` | Request a guarded transition as the recorded orchestrator |
| `evidence RUN FILE [--kind evidence\|artifact]` | Copy a nonempty file into immutable managed storage |
| `task start RUN TASK` | Record an eligible task start by its declared owner role |
| `task result RUN FILE` | Ingest the executing actor's `AgentResult` |
| `gate report RUN KIND FILE` | Ingest `plan_audit`, `integration`, `validation`, or `global_audit` report |
| `gate require RUN human:NAME` | Add an explicit human gate with evidence and reason |
| `gate human RUN human:NAME [--deny]` | Record a human decision already obtained outside this runtime |
| `plan install RUN FILE` | Install a revised plan at `plan`, invalidating prior task and gate results |

Consult each command's `--help` for its required actor/evidence arguments. There is deliberately no `gate pass` command: machine gates require reports and stage-specific evidence.

## First run

```bash
uv run codex-orchestrator validate plan examples/software/plan.json
uv run codex-orchestrator init examples/software/plan.json --orchestrator coordinator
uv run codex-orchestrator status demo-v02
uv run codex-orchestrator ready demo-v02
uv run codex-orchestrator transition demo-v02 intake \
  --actor-id coordinator --reason 'Goal and constraints recorded'
uv run codex-orchestrator check demo-v02
```

The last command intentionally exits `1`: intake is not completion. A task may already be DAG-ready at intake, but `status.startable` stays empty until execution is authorized. Do not mistake the dependency view for permission to perform work.

A complete self-contained example is:

```bash
.venv/bin/python examples/software/run.py --runs-dir .runs --run-id demo-v02-complete
uv run codex-orchestrator status demo-v02-complete
uv run codex-orchestrator check demo-v02-complete
```

The driver performs the small software task and actual validation commands outside the core, uses the real CLI for state changes, and stores its evidence. Each invocation uses persisted state. Example actor IDs illustrate role separation; they do not turn one script into independent human/agent reviewers. Use a new ID to repeat it.

## Evidence and reports

Import evidence before referencing it:

```bash
uv run codex-orchestrator evidence demo-v02 test-output.txt \
  --actor-id worker-one --actor-role worker --reason 'Capture actual test output'
```

The response contains a reference such as `evidence/<sha256>.blob`. Use that exact reference in report fields. Paths outside the run, URLs, and unregistered filenames do not satisfy evidence requirements. The file should contain the command, exit status, outputs, and relevant context; the runtime verifies the copied bytes and their registration, not the factual truth of prose.

All ingested `AgentResult`, `ValidationReport`, and `AuditReport` documents use their existing `schema_version: "0.1"` and must include runtime lineage metadata:

```json
{"metadata":{"plan_revision":1,"work_revision":0}}
```

Read the actual revisions from `status`; do not reuse these example numbers after repair/replanning. The schemas intentionally allow metadata extensions; the runtime enforces that report revisions match the current run.

Required report lineage:

| Report | Role / stage | Required references |
| --- | --- | --- |
| Plan audit | Independent `auditor` at `plan_audit`, `stage: "plan"` | Current `plan_ref` in `evidence_reviewed` |
| Task result | Actor that started the task, at `execution` | Registered evidence and, for success, at least one artifact |
| Integration | `integrator` at `integration`, `AgentResult.task_id: "integration"` | All current task result refs in `evidence`, plus integration artifact(s) |
| Validation | Independent validator at `validation` | Current integration report ref in `evidence`; named checks actually performed |
| Global audit | Independent `auditor` at `global_audit`, `stage: "final"` | Current plan and current work gate report refs in `evidence_reviewed` |

Validators and auditors must use IDs distinct from the recorded orchestrator and contributors. Worker/integrator/orchestrator/human roles cannot act as validators. A report with `fail`, `reject`, `needs-human`, blocking issues, or high/critical findings does not establish completion. A later passing report alone does not erase a prior blocker: enter an explicit repair/revalidation loop.

## Human decisions

The runtime cannot obtain consent or authenticate a human. First obtain the decision through the real user/organizational channel and preserve the authority, scope, and reason as evidence. An existing user authorization may be recorded when it actually covers the current decision; never manufacture approval to unblock a run.

For a required `human:risk` gate, after importing the approval evidence:

```bash
uv run codex-orchestrator gate human demo-v02 human:risk \
  --actor-id researcher --reason 'Record approval for the current plan' \
  --evidence evidence/ACTUAL_DIGEST.blob
```

Replace the illustrative reference with the import response. This command is valid only if that gate is required. `--deny` records refusal. Actor IDs and role claims are local operator input, not authentication.

To wait explicitly, transition to `waiting_for_human` with `--wait-gate human:NAME` (repeatable) and optionally `--resume STATE`. The recorded resume state must be the current stage or a legal next stage; resumption checks the selected gates and normal target-stage guards. `blocked` resumes at its suspended stage. Nested suspension is rejected. Waiting from `plan_audit` or `failure_triage` must resume at that exact stage, followed by an explicit normal transition; it cannot skip repair invalidation.

## Manual repair and replan

v0.2 validates manual repair boundaries; it does not classify failures, run retries, enforce retry budgets, or recover dead workers automatically.

1. Import evidence describing the observed failure.
2. Transition to `failure_triage` with `--evidence REFERENCE` from an allowed stage.
3. For local repair, transition to `execution` with `--repair-task T001` (repeatable) and evidence. The named tasks and their descendants become pending; work-dependent integration/validation/audit receipts become stale.
4. For an integration-only defect, return to `integration` with evidence. Successful task outputs remain, but integration and downstream gates must run again.
5. For a plan/contract defect, return to `plan`. Use `plan install` if the plan changes, then obtain a new plan audit and human decisions for that revision.

Installing a revised plan preserves run ID and original goal, increases the plan revision, and resets task/gate progress. A changed goal needs a new run. Historical evidence and events remain inspectable. High/critical findings have no risk-waiver command in v0.2.

## Run directory and persistence

```text
.runs/<run-id>/
  run.json              authoritative snapshot, including plan and full event history
  plan.json             replaceable projection of the accepted plan
  events.jsonl          replaceable projection of recorded events
  tasks/                immutable AgentResult documents
  evidence/             imported evidence bytes
  artifacts/            immutable plan and work artifacts
  validation/           integration and validation reports
  audit/                audit reports and human decisions
  .lock                 exists only while a process holds the run lock
```

Every read verifies the schema, invariants, event continuity, and registered evidence digests. A verified reload reconstructs `plan.json` and `events.jsonl` from `run.json`, so a crash between snapshot and projection writes cannot silently change accepted state. The authoritative snapshot is committed through temporary-file write, fsync, atomic rename, and directory fsync. Evidence is immutable by SHA-256 reference; old evidence is retained after repair.

The model is local and single-writer. A `.lock` collision returns `RUN_BUSY`; locks are never stolen. After a crash, inspect the recorded PID and confirm no writer is active before manually removing a stale lock. Back up the whole run directory. Do not edit `run.json`, projections, or managed blobs to bypass a gate.

JSON input, each artifact, and the authoritative snapshot are limited to 16 MiB. Oversized snapshots are rejected before replacing the prior state. A storage failure after snapshot commit can leave projections stale; reload and inspect the latest state before retrying the command. Large experimental outputs should be represented by a bounded, inspectable manifest with hashes/provenance; the manifest is verified, external bytes are not automatically fetched or verified. Evidence files must be regular files, and managed artifact references reject traversal/symlinks. This is not a security boundary against a hostile local user who controls the run directory or impersonates role IDs.

## Software and science operation

For software, use discovery, explicit task contracts, independent plan audit, bounded implementation, integration, validation, and final audit. The integration receipt is mandatory even for a one-task run. PR creation, deployment, and tool execution remain external.

For science, extract the computational specification from human-supplied hypotheses, equations, models, and assumptions. Record the human's specification approval, plan implementation/experiments, then capture environment, parameters, seeds, outputs, and computational validation. Report measurements and anomalies without taking ownership of interpretation or final scientific conclusions. `done` means the computational deliverable satisfied its gates, not that a theory was established.

MCP access, capability selection, write-scope isolation, and external tool authorization remain responsibilities of the enclosing agent/operator environment in v0.2. Task `allowed_tools` and `write_scope` fields are contracts, not an enforced sandbox.

## Verification and troubleshooting

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest
uv run codex-orchestrator schemas
```

Common errors are `SCHEMA_INVALID` (includes contract/property paths), `DAG_MISSING_DEPENDENCY`, `DAG_CYCLE`, `TRANSITION_INVALID`, `GATES_BLOCKED`, `REPORT_STALE`, `EVIDENCE_SCOPE`, `AUDIT_NOT_INDEPENDENT`, `EVIDENCE_CORRUPT`, and `RUN_BUSY`. Preserve the error and inspect the smallest affected stage before changing the plan.

See [v0.2 validation](VALIDATION_V0_2.md) for actual command evidence and [Migration](MIGRATION_V0_2.md) before loading foundation-era run snapshots.
