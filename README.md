# Codex Orchestrator

A small, provider-neutral control system for auditable multi-agent work. **v0.4 — Production Domain Profiles** adds pinned software and computational-experiment specifications, reviewer requirements and verifiable artifact packages to the isolated v0.3 runtime.

Codex remains responsible for agent reasoning. The provider-neutral core validates state and evidence; a separate local execution adapter launches trusted argv commands from an explicit execution specification. It does not infer commands from plans or call a model provider. MCP integration remains deferred.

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

See [Operations](docs/OPERATIONS.md) for report ingestion, human gates, repair transitions, and persistence. [v0.4 validation evidence](docs/VALIDATION_V0_4.md) records current milestone checks; [v0.3 evidence](docs/VALIDATION_V0_3.md) and [v0.2 evidence](docs/VALIDATION_V0_2.md) remains historical. This README does not imply a release or green remote CI.

For managed execution, bind a clean committed Git repository before tasks start, then supply a separate trusted command specification after the normal execution gates pass:

```bash
uv run codex-orchestrator execution configure RUN --repository /path/to/repository \
  --actor-id coordinator --reason 'Bind the approved repository'
uv run codex-orchestrator execution scopes RUN
uv run codex-orchestrator execution run RUN execution.json \
  --actor-id coordinator --reason 'Run eligible isolated tasks'
```

The specification maps exactly the plan's task IDs to `{argv, timeout_seconds}` and sets `max_workers`. These commands do not obtain plan approval or independent reviews. See [Operations](docs/OPERATIONS.md#managed-local-execution) for integration, classification, retry, and recovery.

The [parallel example](examples/parallel/README.md) creates a disposable committed repository and exercises three isolated tasks, a deliberate failure, scoped retry, integration, and report gates:

```bash
uv run python examples/parallel/run.py --runs-dir /tmp/parallel-demo-runs
```

Its reviewer IDs are fixture declarations. Inspect its emitted paths and evidence; the example description is not a milestone validation claim.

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

**The orchestrator is not the auditor.** The orchestrator coordinates and checks task contracts. An independent auditor assesses plan alignment, evidence sufficiency, risks, and completion. The runtime checks declared role/identity separation; the local operator remains responsible for the truth of those declarations.

## What the runtime enforces

- The canonical JSON Schemas are loaded locally with JSON Schema 2020-12 validation.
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
  execution/             local process and Git worktree adapters
  profiles/              pinned domain specification and artifact package adapters
  application.py         small command service
  storage.py             local persistence and immutable artifacts
  cli.py                 JSON command interface
contracts/               canonical schemas, also bundled into the wheel
policies/                completion, risk, human gates, retries, tool boundaries
.codex/agents/           provider-specific role definitions, outside the kernel
.agents/skills/          orchestration procedure for agents
examples/software/      runnable CLI demonstration
examples/parallel/      isolated local execution and recovery demonstration
examples/profiles/      substantial software/science fixtures through one shared CLI driver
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

v0.3 targets Linux and a local filesystem, with trusted operators and serialized state mutations. Actor IDs are not authentication, hashes are not signatures, and recorded evidence is not proof that an untrusted author ran the claimed command. Keep the run directory private and review evidence independently.

Managed execution uses isolated worktrees, a bounded concurrent wave, changed-path checks, durable attempt receipts, and explicit retry/recovery decisions. Worktrees are not a security sandbox: commands retain the operator’s filesystem, network, and credential authority. Capability resolution, tool enforcement, and MCP integrations for managed execution remain future work; see the separate opt-in artifact-only pilot below. No external tools are executed by the core.

[Roadmap](docs/ROADMAP.md) keeps v0.5 and later separate. [v0.4 migration](docs/MIGRATION_V0_4.md) explains explicit profile adoption. [v0.3 migration](docs/MIGRATION_V0_3.md) explains explicit migration from v0.2; plan/task/report documents remain v0.1. [ADR 0002](docs/adr/0002-isolated-execution.md) records execution and recovery boundaries. Milestone validation must be established by actual evidence, not this feature description.

## Production domain profiles

Profiles add versioned input contracts, required checks assigned to reviewer roles, human obligations and artifact categories. The entire definition and specification are pinned in the immutable plan; replanning cannot silently remove the profile. Packages verify actual registered bytes against the current integrated Git commit. Package registration does not approve results.

```bash
uv run codex-orchestrator profiles show software
uv run codex-orchestrator profiles prepare software plan.json specification.json > prepared-plan.json
uv run codex-orchestrator init prepared-plan.json --profile software --orchestrator coordinator
uv run python examples/profiles/run.py software --runs-dir /tmp/software-profile-runs
```

The [science fixture](examples/profiles/science/README.md) compares two numerical implementations with raw data, refinement, sensitivity, SVG figures, timing distributions and independent reproduction. It requires actual digest-bound human authorization before execution. Controlled test approvals and example reviewer labels are fixtures, not researcher consent or authenticated reviews.

See [ADR 0003](docs/adr/0003-production-domain-profiles.md), [migration](docs/MIGRATION_V0_4.md) and [Operations](docs/OPERATIONS.md). Domain computation remains outside the kernel; MCP integration is deferred to v0.5.

## Evaluation experiments and local skills

[Offline evaluation](docs/EVALUATIONS.md) adds versioned golden fixtures and
`make eval-offline`, with no model calls or provider dependencies. Promptfoo was
trialed through an optional external adapter; unpatched transitive advisories
prevent default adoption. Langfuse and TypeSafe/Jev remain evaluated alternatives.
The provider-neutral kernel and execution/gate policies are unchanged.

Opt-in repository skills in `.agents/skills/`: `agent-evaluation`, `model-routing`
and `agent-security`. They reuse existing validation and document the difference
between fixture outcomes and live agent evidence.

## Task capability pilot

[Task-scoped MCP capabilities](docs/CAPABILITIES.md) provides an opt-in authorization
and artifact-worker isolation boundary outside the kernel. Install the `mcp` extra
and use the dedicated checks. This is a first v0.5 increment, not a completed release;
legacy managed execution is unchanged and live Codex dispatch remains unverified.
