# Codex Orchestrator

A small, provider-neutral control system for auditable multi-agent work. **v0.2 — Executable Orchestration Core** turns the documented workflow into a Python runtime with contract validation, task dependencies, guarded transitions, evidence-backed gates, and persisted runs.

Codex remains responsible for agent reasoning and execution. The runtime records and checks the work performed outside it. It does not call models, launch agents, run shell commands from plans, or connect to MCP-One/MCP-Stack.

## Quick start

Requires Python 3.12+ and `uv`. Run from the repository root:

```bash
uv sync --locked
uv run codex-orchestrator schemas
uv run codex-orchestrator validate plan examples/software/plan.json
uv run codex-orchestrator init examples/software/plan.json --orchestrator coordinator
uv run codex-orchestrator status demo-v02
uv run codex-orchestrator ready demo-v02
uv run codex-orchestrator check demo-v02
```

`check` exits `1` while completion conditions are missing. Invalid input or an illegal operation exits `2` with a JSON error on stderr. Successful commands emit JSON on stdout and exit `0`. Global options such as `--runs-dir` precede the subcommand.

For a separate complete demonstration, including actual implementation/test commands outside the core, run:

```bash
.venv/bin/python examples/software/run.py --runs-dir .runs --run-id demo-v02-complete
uv run codex-orchestrator status demo-v02-complete
uv run codex-orchestrator check demo-v02-complete
```

Use a fresh run ID each time; existing runs are never silently overwritten. The example exercises the real CLI, records its evidence, and reloads persisted state between commands. Its local role identities are demonstration labels, not authenticated independent agents.

See [Operations](docs/OPERATIONS.md) for report ingestion, human gates, repair transitions, and persistence. [Validation evidence](docs/VALIDATION_V0_2.md) records the milestone's actual checks; this README does not imply a release or green remote CI.

## Control model

```text
Codex / human operator / future provider adapter
                       |
                       v
             CLI / application commands
                       |
                       v
       contracts -> DAG -> transitions -> gates
                       |
                       v
       local run state + evidence + event history
```

The workflow is:

```text
start -> intake -> discovery -> requirements -> options -> plan
      -> plan_audit -> execution -> integration -> validation
      -> global_audit -> done
```

Human waiting, blocking, failure triage, and explicit repair branches are documented in [Architecture](docs/ARCHITECTURE.md). The runtime preserves orchestration state; it does not choose the plan or decide whether the science is correct.

**The orchestrator is not the auditor.** The orchestrator coordinates and checks task contracts. An independent auditor assesses plan alignment, evidence sufficiency, risks, and completion. v0.2 checks declared role/identity separation; the local operator remains responsible for the truth of those declarations.

## What v0.2 enforces

- The six canonical JSON Schemas are loaded locally with JSON Schema 2020-12 validation.
- Task IDs are unique, dependencies exist, and DAGs are acyclic. Ready/blocked results are sorted and deterministic.
- Only legal state transitions are recorded, with actor, reason, timestamp, previous/next state, and evidence references.
- Baseline plan audit, integration, validation, and global audit gates always apply. Additional validation and human gates follow the plan, task risk, and profile.
- Reports must match the current plan/work revisions and reference registered evidence from the relevant preceding stage.
- `done` requires successful tasks, all required current gates, and no blocking reports.
- Each run has an atomic authoritative `run.json`, rebuildable projections, and content-addressed SHA-256 evidence checked on reload.

`ready` means dependencies permit the task. `status.startable` additionally requires the execution stage and its gates. Neither command dispatches a worker.

## Scientific ownership

The same kernel serves software and computational experimentation. In science, **the human owns the question, hypothesis, mathematics, model, interpretation, and conclusions**. The system translates an approved specification into code, runs experiments, and produces measurements, figures, benchmarks, and reproducibility evidence.

The `science` profile requires `human:specification`: approval of the computational specification, not an automated scientific interpretation gate. See [Science profile](docs/SCIENCE_PROFILE.md) and [Software profile](docs/SOFTWARE_PROFILE.md).

## Repository layout

```text
src/codex_orchestrator/
  core/                  typed state, schemas, DAG, transitions, gates, reports, evidence
  application.py         small command service
  storage.py             local persistence and immutable artifacts
  cli.py                 JSON command interface
contracts/               canonical schemas, also bundled into the wheel
policies/                completion, risk, human gates, retries, tool boundaries
.codex/agents/           provider-specific role definitions, outside the kernel
.agents/skills/          orchestration procedure for agents
examples/software/      runnable CLI demonstration
tests/                   unit and integration verification
docs/                    architecture, operations, migration, ADR, validation
```

## Development

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest
uv run codex-orchestrator schemas
```

Runtime dependencies are `jsonschema`, `referencing`, and the small `rfc3339-validator` timestamp validator; `uv.lock` fixes their resolved versions. The Python types describe the records; canonical schemas remain authoritative for their structure. Gate, graph, revision, authority, and evidence-lineage rules belong to the executable kernel.

## Boundaries and next milestones

v0.2 is a local, trusted-operator, single-writer runtime. Actor IDs are not authentication, hashes are not signatures, and recorded evidence is not proof that an untrusted author ran the claimed command. Keep the run directory private and review evidence independently.

Automatic agent dispatch, worktree isolation, execution concurrency, retry budgets, failure fingerprints, and stale-lock recovery are not implemented. Capability resolution, tool enforcement, and MCP integrations remain future work. No external tools are executed by the core.

[Roadmap](docs/ROADMAP.md) retains v0.3+ as separate milestones. [Migration](docs/MIGRATION_V0_2.md) explains the breaking `RunState` v0.2 contract and unchanged v0.1 plan/task/report schemas. [ADR 0001](docs/adr/0001-executable-core.md) records the implementation choices.
