# Codex Orchestrator

A reusable, auditable multi-agent orchestration architecture for **Codex**, designed to scale from large software-engineering work to human-led scientific computational experimentation.

> **Status:** `v0.1-foundation` — architecture, contracts, policies, base agents, and orchestration skill are being established. The project is intentionally layered so it can evolve into an installable Codex plugin without rewriting the core model.

## Why this exists

Using one coding agent for every task works until the task becomes large, ambiguous, risky, or multidisciplinary. At that point, reliability depends less on a single prompt and more on **workflow architecture**:

- who explores the current state;
- who formalizes requirements or experiment specifications;
- who proposes computational/engineering alternatives;
- who turns a decision into a task graph;
- who executes each task;
- who integrates concurrent work;
- who tests and reviews the result;
- who audits the *decision process itself*;
- when work can continue autonomously;
- when a human must decide;
- what evidence is required before declaring completion.

Codex Orchestrator treats those concerns as a first-class control system instead of burying them inside a monolithic prompt.

---

## Core model

The architecture has four planes:

```text
                           HUMAN
                              │
                              ▼
╔══════════════════════════════════════════════════════╗
║                  CONTROL PLANE                       ║
║                                                      ║
║             ┌───────────────┐                        ║
║             │ ORCHESTRATOR  │                        ║
║             └───────┬───────┘                        ║
║                     │                                ║
║             ┌───────▼───────┐                        ║
║             │    AUDITOR    │                        ║
║             └───────────────┘                        ║
╚══════════════════════╪═══════════════════════════════╝
                       │
                       ▼
╔══════════════════════════════════════════════════════╗
║                    WORK PLANE                        ║
║                                                      ║
║ DISCOVERY → PLANNING → EXECUTION → INTEGRATION      ║
║                              ↓                       ║
║                         VALIDATION                   ║
║                              ↓                       ║
║                         FINAL AUDIT                  ║
║                              │                       ║
║                feedback / repair / replan            ║
╚══════════════════════╪═══════════════════════════════╝
                       │
                       ▼
╔══════════════════════════════════════════════════════╗
║                     TOOL PLANE                       ║
║ Git │ Shell │ DB │ Browser │ GitHub │ Jupyter │ MCP ║
╚══════════════════════╪═══════════════════════════════╝
                       │
                       ▼
╔══════════════════════════════════════════════════════╗
║                   EVIDENCE PLANE                     ║
║ plans │ diffs │ tests │ logs │ benchmarks │ reports ║
║ decisions │ experiments │ provenance │ audit trail   ║
╚══════════════════════════════════════════════════════╝
```

The main workflow is:

```text
Goal
 → Discovery
 → Requirements / Experiment Specification
 → Options
 → Human Gate (when required)
 → Plan
 → Plan Audit
 → Task DAG
 → Execution
 → Integration
 → Validation
 → Global Audit
 → Done
```

Failures are routed by type instead of blindly restarting the whole workflow:

```text
Validation failure
      │
      ▼
Failure triage
  ┌───────┼──────────┐
  ▼       ▼          ▼
local   systemic   ambiguous
 bug     design     requirement
  │       │          │
  ▼       ▼          ▼
repair   replan     human
```

---

## The most important architectural rule

**The orchestrator is not the auditor.**

The orchestrator asks:

> Did the delegated task satisfy its contract?

The auditor asks:

> Was the contract itself sensible, aligned with the original goal, adequately evidenced, and safe to approve?

This separation avoids making one agent both decision-maker and judge of its own decisions.

---

## Base agent team — v0.1

The initial system deliberately starts small:

### Control
- `orchestrator` — owns workflow state, DAG scheduling, delegation, routing, concurrency, and escalation.
- `auditor` — independently reviews plans, decisions, evidence, and completion claims.

### Planning
- `explorer` — read-only map of the current system/problem state.
- `architect` — generates and compares solution alternatives and their trade-offs.
- `planner` — converts the selected approach into explicit tasks, dependencies, contracts, and gates.

### Execution
- `worker` — implements bounded tasks under an explicit write scope.
- `integrator` — combines independent work, resolves interface conflicts, and prepares the integrated state for validation.

### Validation
- `tester` — verifies functional behavior and regression risk with evidence.
- `security-reviewer` — reviews security boundaries, unsafe assumptions, privilege, data, dependencies, and attack surface.
- `quality-reviewer` — checks architecture, maintainability, requirements, compatibility, and operational quality.

### Recovery
- `failure-analyst` — classifies failures and routes them to repair, replan, or human escalation.

Specialized agents are added only when recurring work justifies them. The project avoids creating one permanent agent per technology.

---

## Control vs work vs tools

A `.toml` file defines **who an agent is**. It should not contain the entire global workflow.

| Mechanism | Responsibility |
|---|---|
| `.codex/agents/*.toml` | Agent identity, specialization, model/sandbox policy, local instructions |
| `AGENTS.md` | Persistent repository-wide operating rules |
| `.agents/skills/*/SKILL.md` | Reusable workflow logic |
| `contracts/*.schema.json` | Machine-checkable boundaries between stages |
| `policies/*` | Human gates, retries, risk, tool access, completion rules |
| MCP | External tools and systems |
| Orchestrator | Dynamic scheduling and state transitions |
| Evidence artifacts | Proof that work and validation actually happened |

This separation is essential for portability and future plugin packaging.

---

## Orchestration patterns

The system composes the standard multi-agent patterns rather than committing to one:

- **Sequential** — when stage B depends on stage A.
- **Concurrent** — when tasks are independent and can run in parallel.
- **Group / mediated discussion** — when specialists need iterative critique and refinement.
- **Handoff** — when the correct specialist depends on what discovery reveals.
- **Dynamic / manager-driven planning** — when the full path cannot be known before work begins.

Large runs are usually compositions of these patterns.

---

## Human-in-the-loop policy

Human interaction is a **risk/authority gate**, not a mandatory step after every failure.

Typical reasons to stop for a human in software engineering:

- ambiguous or contradictory requirements;
- business/product trade-offs;
- public API or contract changes;
- destructive data operations;
- production deployment or irreversible operations;
- introduction of major infrastructure/dependencies;
- repeated architectural failure;
- safety/security decisions that exceed the configured autonomous risk budget.

In scientific mode, the human additionally owns the scientific question, hypothesis, mathematical model, scientifically meaningful assumptions, interpretation, and final conclusions. The orchestrator is a computational laboratory operator, not an autonomous scientific decision-maker.

Small local bugs should normally loop directly back to execution.

---

## Task contracts

Agents do not receive vague work such as “fix this”. Every meaningful task should have a contract containing at least:

```yaml
id: T042
goal: Implement invoice retry policy.
inputs:
  - architecture-report
  - retry-specification
dependencies:
  - T037
owner_role: worker
allowed_tools:
  - filesystem
  - shell
write_scope:
  - src/Billing/**
  - tests/Billing/**
constraints:
  - do not change public API
  - preserve runtime compatibility
acceptance_criteria:
  - existing tests pass
  - new retry tests pass
  - retries are bounded
risk: medium
outputs:
  - patch
  - test evidence
  - implementation report
```

The canonical JSON schemas live under `contracts/`.

---

## Evidence-first completion

Agents must report **claims plus evidence**.

Bad:

```text
Tests passed.
```

Good:

```yaml
validation:
  command: dotnet test
  exit_code: 0
  tests_run: 348
  passed: 348
  failed: 0
```

A run is complete only when the configured completion predicate is satisfied:

```text
DONE = plan satisfied
   AND validation gates passed
   AND global audit passed
   AND required human gates satisfied
```

---

## Parallel execution and write isolation

Concurrent agents should not silently edit the same files.

If workers have write sets `W_A` and `W_B`, parallel direct editing is safe only when the configured policy permits it and:

```text
W_A ∩ W_B = ∅
```

Otherwise, the orchestrator should serialize the tasks or isolate them using branches/worktrees and merge through the integrator.

---

## Software and scientific experimentation use the same orchestration kernel

The control kernel remains generic. Domain profiles change workers, human-ownership boundaries, tool capabilities, and evidence requirements.

### Software profile

```text
repo exploration
 → requirements
 → architecture
 → task DAG
 → implementation
 → integration
 → tests + security + QA
 → audit
```

### Scientific experimentation profile

```text
human idea / equations / hypothesis
 → experiment specification
 → computational experiment design
 → implementation DAG
 → symbolic/numerical/simulation execution
 → parameter sweeps
 → metrics + benchmarks + figures
 → computational + reproducibility validation
 → result package
 → human scientific interpretation
```

The scientific profile is deliberately **not a tutoring or autonomous-theory profile**. The human does the mathematics and owns the science. The system implements the supplied ideas, executes experiments, generates plots and metrics, benchmarks methods, checks numerical robustness, and packages reproducible evidence.

MCP is the tool plane for both. A database worker may receive database tooling; a numerical worker may receive Jupyter; a simulation worker may receive a specialized runtime. Tools are granted according to least privilege rather than globally. MCP-One/MCP-Stack can serve as the capability routing and infrastructure layer beneath the orchestrator.

See [`docs/SCIENCE_PROFILE.md`](docs/SCIENCE_PROFILE.md) for the full computational-laboratory contract.

---

## Repository layout

```text
codex-orchestrator/
├── README.md
├── AGENTS.md
├── CHANGELOG.md
├── .codex/
│   ├── config.toml
│   └── agents/
│       ├── orchestrator.toml
│       ├── auditor.toml
│       ├── explorer.toml
│       ├── architect.toml
│       ├── planner.toml
│       ├── worker.toml
│       ├── integrator.toml
│       ├── tester.toml
│       ├── security-reviewer.toml
│       ├── quality-reviewer.toml
│       └── failure-analyst.toml
├── .agents/
│   └── skills/
│       └── orchestration-core/
│           └── SKILL.md
├── contracts/
│   ├── task.schema.json
│   ├── plan.schema.json
│   ├── agent-result.schema.json
│   ├── validation-report.schema.json
│   ├── audit-report.schema.json
│   └── run-state.schema.json
├── docs/
│   ├── ARCHITECTURE.md
│   ├── PROTOCOLS.md
│   ├── OPERATIONS.md
│   ├── SOFTWARE_PROFILE.md
│   ├── SCIENCE_PROFILE.md
│   └── ROADMAP.md
└── policies/
    ├── HUMAN_GATES.md
    ├── RISK.md
    ├── RETRIES.md
    ├── TOOL_ACCESS.md
    └── COMPLETION.md
```

---

## Codex integration

Codex currently supports project-level `AGENTS.md`, project-local skills under `.agents/skills`, repository-scoped configuration under `.codex`, and multi-agent configuration under `[agents]`. The project intentionally uses those primitives rather than inventing a second incompatible configuration system.

The repository design keeps provider-specific adapters thin and the orchestration contracts product-agnostic so future Claude/other-provider adapters can reuse the same core.

---

## Version strategy

The planned evolution is:

```text
v0.1  Foundation
      architecture + contracts + policies + base agents

v0.2  Executable orchestration
      state machine + contract validation + run artifacts

v0.3  Isolation and recovery
      worktrees + concurrency control + retries + failure routing

v0.4  Domain profiles
      production-grade software profile + computational-experiment profile

v0.5  MCP/tool governance
      capability registry + least privilege + tool policies

v0.6  Observability and evals
      traces + metrics + run replay + quality/cost/latency evals

v0.7  CI/CD and organizational operation
      GitHub integration + PR gates + deployment policy

v0.8  Portable installer/package
      bootstrap + profile installation + configuration migration

v0.9  Codex Plugin Candidate
      plugin manifest + packaged skills + integration testing

v1.0  Stable Codex Orchestrator Plugin
      installable, versioned, documented, tested
```

See [`docs/ROADMAP.md`](docs/ROADMAP.md) for acceptance criteria for every stage.

---

## Design principles

1. **Contracts over conversational ambiguity.**
2. **Evidence over self-reported success.**
3. **Least privilege for agents and tools.**
4. **Independent audit for high-confidence completion.**
5. **Human judgment at normative/risky boundaries, not every loop.**
6. **Parallelism only when dependencies and write scopes permit it.**
7. **A small generic core before domain-specific agent proliferation.**
8. **Recover locally before globally replanning.**
9. **Everything important is versioned and replayable.**
10. **The orchestration kernel stays portable; Codex is the first runtime.**
11. **In science, human owns the theory; the system owns the computational experiment.**

---

## Current scope

`v0.1` is a foundation, not yet a fully autonomous production control plane. Agent definitions and the orchestration skill provide Codex with a disciplined operating model; later milestones add stronger machine-enforced state, schema validation, isolation, observability, evaluation, and plugin packaging.

For architecture details, start with [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

For the implementation sequence, read [`docs/ROADMAP.md`](docs/ROADMAP.md).
