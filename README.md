# Cordis

**Cordis — Model-Agnostic Agent Orchestration Platform**

**Coordinate agents. Discover capabilities. Verify results.**

Cordis 0.5 adds separate Codex/Claude read-only adapters, a verified offline capability catalog, declarative profiles and a small native MCP facade around the existing evidence-driven control kernel. Mandatory workflow gates and the v0.4 production domain profiles are preserved.

[Software delivery and dashboard](docs/DELIVERY_AND_DASHBOARD.md) add opt-in
structured patches, operator-defined tests, gated source publication and read-only
Cordis observations in the MCP Stack dashboard.

[Managed agent tasks](docs/AGENT_TASKS.md) connect read-only proposals to actual
task attempts, artifacts and explicit recovery through `agents execute`.

Agents remain responsible for reasoning. The provider-neutral core validates state and evidence; outer adapters handle provider sessions and native MCP. Existing trusted argv/worktree execution remains Linux/POSIX. Portable discovery and the new MCP paths do not imply portable managed execution.

See [Cordis operations and migration](docs/CORDIS.md) for providers, the 35-entry catalog, capability profiles, manifest layering, security boundaries and client registration. [Twenty MCP integration presets](docs/INTEGRATIONS.md) add reviewed client exports and a local prerequisite doctor. [Installable plugins](docs/PLUGINS.md) connect the same Cordis skill and MCP facade to Codex and Claude Code. [Validation of managed MCP and plugins](docs/VALIDATION_MANAGED_MCP_PLUGIN_2026_10_18.md) records the executed checks. No catalog server is automatically installed or enabled. The temporary `codex-orchestrator` command and original Python imports remain compatible.

[Linux integration validation](docs/VALIDATION_MERGE_2026_10_17.md) records the
combined provider, capability, evaluation and external-review acceptance checks.

```bash
uv sync --locked --extra mcp
uv run cordis doctor
uv run cordis providers list
uv run cordis mcp search profiling
uv run cordis profiles resolve software-engineering
uv run cordis mcp serve
```

## Automatic client setup

From this checkout, run `python3 install.py`. It installs a dedicated Cordis MCP
runtime and configures detected Codex/Claude Code clients. Add `--with-stack` to
explicitly bootstrap/start the sibling scientific Stack. See
[installation and diagnostics](docs/INSTALLATION.md) for prerequisites, tool grants,
repeat runs and existing configuration preservation.

## Quick start

Requires Python 3.12+ and `uv`. Run from the repository root:

```bash
uv sync --locked
uv run cordis schemas
uv run cordis validate plan examples/software/plan.json
uv run cordis init examples/software/plan.json --orchestrator coordinator
uv run cordis status demo-v02
uv run cordis ready demo-v02
uv run cordis check demo-v02
```

`check` exits `1` while completion conditions are missing. Invalid input or an illegal operation exits `2` with a JSON error on stderr. Successful commands emit JSON on stdout and exit `0`. Global options such as `--runs-dir` precede the subcommand.

For a separate complete demonstration, including actual implementation/test commands outside the core, run:

```bash
.venv/bin/python examples/software/run.py --runs-dir .runs --run-id demo-v02-complete
uv run cordis status demo-v02-complete
uv run cordis check demo-v02-complete
```

Use a fresh run ID each time; existing runs are never silently overwritten. The example exercises the real CLI, records its evidence, and reloads persisted state between commands. Its local role identities are demonstration labels, not authenticated independent agents.

See [Operations](docs/OPERATIONS.md) for report ingestion, human gates, repair transitions, and persistence. [v0.4 validation evidence](docs/VALIDATION_V0_4.md) records completed local acceptance, including actual human-approved computation and independent reviews; [v0.3 evidence](docs/VALIDATION_V0_3.md) and [v0.2 evidence](docs/VALIDATION_V0_2.md) remain historical. The [v0.5 plan](docs/V0_5_PLAN.md) tracks the broader milestone beyond the implemented increments above. [Integration validation](docs/VALIDATION_INTEGRATIONS_2026_10_18.md) records the current preset/configuration checks. This README does not imply a public release or green remote CI.

For managed execution, bind a clean committed Git repository before tasks start, then supply a separate trusted command specification after the normal execution gates pass:

```bash
uv run cordis execution configure RUN --repository /path/to/repository \
  --actor-id coordinator --reason 'Bind the approved repository'
uv run cordis execution scopes RUN
uv run cordis execution run RUN execution.json \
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
src/cordis/
  core/                  typed state, schemas, DAG, transitions, gates, reports, evidence
  execution/             local process and Git worktree adapters
  profiles/              pinned domain specification and artifact package adapters
  providers/             separate Codex/Claude structured CLI adapters
  capabilities/          offline catalog, layered manifests and capability profiles
  mcp/                   optional official-SDK facade and enrolled HTTP client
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
uv run cordis schemas
```

Base runtime dependencies are `jsonschema`, `referencing`, and `rfc3339-validator`; the optional `mcp` extra uses the official SDK and Uvicorn. `uv.lock` fixes resolved versions. Canonical schemas remain authoritative for document structure. Gate, graph, revision, authority, and evidence-lineage rules remain in the executable kernel.

## Boundaries and next milestones

v0.3 targets Linux and a local filesystem, with trusted operators and serialized state mutations. Actor IDs are not authentication, hashes are not signatures, and recorded evidence is not proof that an untrusted author ran the claimed command. Keep the run directory private and review evidence independently.

Managed execution uses isolated worktrees, bounded concurrency, changed-path checks, durable attempts and explicit recovery. Worktrees and MCP are not security sandboxes. New outer capability adapters enforce exact operator enrollment and read-tool grants; the core never executes MCP tools or imports providers. The separate opt-in artifact-only pilot adds task-scoped authorization and Docker isolation; it does not restrict the legacy managed executor.

[Roadmap](docs/ROADMAP.md) keeps v0.5 and later separate. [v0.4 migration](docs/MIGRATION_V0_4.md) explains explicit profile adoption. [v0.3 migration](docs/MIGRATION_V0_3.md) explains explicit migration from v0.2; plan/task/report documents remain v0.1. [ADR 0002](docs/adr/0002-isolated-execution.md) records execution and recovery boundaries. Milestone validation must be established by actual evidence, not this feature description.

## Production domain profiles

Profiles add versioned input contracts, required checks assigned to reviewer roles, human obligations and artifact categories. The entire definition and specification are pinned in the immutable plan; replanning cannot silently remove the profile. Packages verify actual registered bytes against the current integrated Git commit. Package registration does not approve results.

```bash
uv run cordis profiles show software
uv run cordis profiles prepare software plan.json specification.json > prepared-plan.json
uv run cordis init prepared-plan.json --profile software --orchestrator coordinator
uv run python examples/profiles/run.py software --runs-dir /tmp/software-profile-runs
```

Actual acceptance can pause for external plan/package/final reviews with `--plan-review` and `--await-independent-review`; see [Operations](docs/OPERATIONS.md#actual-review-boundary-in-profile-examples).

The [science fixture](examples/profiles/science/README.md) compares two numerical implementations with raw data, refinement, sensitivity, SVG figures, timing distributions and independent reproduction. It requires actual digest-bound human authorization before execution. Controlled test approvals and example reviewer labels are fixtures, not researcher consent or authenticated reviews.

See [ADR 0003](docs/adr/0003-production-domain-profiles.md), [migration](docs/MIGRATION_V0_4.md), [Operations](docs/OPERATIONS.md) and [Cordis adapter boundaries](docs/adr/0004-cordis-capability-adapters.md). Domain computation remains outside the kernel.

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
the separate Docker mode retains its boundary. [Managed proposals](docs/AGENT_TASKS.md#governed-mcp-for-a-managed-proposal) now support explicit governed MCP; live model calls remain a separate validation step.
