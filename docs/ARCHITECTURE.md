# Architecture

## 1. Purpose

Cordis is a reusable control architecture for multi-agent work. The Python control
kernel remains provider-neutral; the v0.3 outer adapter executes explicit command
specifications in Git worktrees. Cordis 0.5 adds separate provider/capability/MCP
adapters described in [ADR 0004](adr/0004-cordis-capability-adapters.md).

Managed delivery applies bounded provider-proposed text patches, runs trusted
verification commands and requires current independent gates before explicit
source publication. A separate metadata exporter feeds the existing MCP Stack
dashboard without exposing run artifacts or adding workflow mutation routes.
See [ADR 0009](adr/0009-managed-delivery-and-observation.md).

The system is designed for two primary domains:

- large-scale software engineering;
- scientific computational experimentation.

The same orchestration kernel serves both. Domain profiles replace specialist roles, evidence requirements, and tool capabilities without changing the global control model.

For scientific use, the architecture deliberately separates **scientific ownership** from **computational execution**: the human researcher owns the hypothesis, mathematics, model, interpretation, and final scientific conclusions; the system owns implementation, execution, metrics, figures, benchmarks, reproducibility, and computational validation.

---

## 2. Architectural planes

### 2.1 Control Plane

Owns coordination, state, policy enforcement, escalation, and audit.

Primary roles:

- **Orchestrator**: schedules tasks, chooses patterns, manages dependencies and concurrency, routes failures, and maintains workflow state.
- **Auditor**: independently evaluates whether plans, transitions, and completion claims are justified.

The control plane should not become a hidden implementation layer. It coordinates work; bounded workers perform it.

### 2.2 Work Plane

Contains the domain work stages:

1. intake;
2. discovery;
3. requirements/problem specification;
4. option generation;
5. planning;
6. plan audit;
7. execution;
8. integration;
9. validation;
10. final audit;
11. completion.

In scientific mode, "problem specification" means extracting a computational experiment from human-supplied scientific content, not autonomously reformulating the research question.

### 2.3 Tool Plane

Contains external capabilities such as:

- filesystem and shell;
- Git and GitHub;
- databases;
- browser/search;
- Jupyter and scientific runtimes;
- MCP servers;
- deployment and infrastructure systems.

Tool access is capability-based and follows least privilege.

### 2.4 Evidence Plane

Stores inspectable proof of work:

- plans;
- task contracts;
- diffs and commits;
- test outputs;
- security findings;
- benchmarks;
- logs;
- experiment configurations;
- seeds;
- provenance;
- audit reports;
- human approvals.

A claim without evidence is not enough to pass a gate.

---

## 3. State machine

Canonical high-level state progression:

```text
START
  ↓
INTAKE
  ↓
DISCOVERY
  ↓
REQUIREMENTS
  ↓
OPTIONS
  ↓
HUMAN_GATE? ── yes ──> WAITING_FOR_HUMAN
  │                         │
  no                        └────> PLAN
  │
  ▼
PLAN
  ↓
PLAN_AUDIT
  ↓
EXECUTION
  ↓
INTEGRATION
  ↓
VALIDATION
  ├── PASS ──> GLOBAL_AUDIT ──> DONE
  └── FAIL ──> FAILURE_TRIAGE
                    ├── LOCAL ──> EXECUTION
                    ├── INTEGRATION ──> INTEGRATION
                    ├── DESIGN ──> PLAN
                    └── AMBIGUOUS/RISKY ──> HUMAN_GATE
```

The runtime implements these stages as lowercase state identifiers. It enforces the full baseline path; no successful run skips plan audit, integration, validation, or global audit. The optional `HUMAN_GATE` label is a policy decision, not a persisted state: the actual suspension state is `waiting_for_human`.

Additional legal edges are `plan_audit -> plan` for revision and `plan_audit|execution|integration|validation|global_audit -> failure_triage`. Triage can return to `execution`, `integration`, or `plan`. Local repair names affected tasks and invalidates their descendants. A work revision invalidates integration and downstream receipts; a plan replacement invalidates all task/gate progress. Managed retries additionally require a recorded failure classification, changed information, evidence, and remaining budget. Classification is an explicit operator/analyst decision.

Active stages may suspend as `blocked` or `waiting_for_human`, storing the resume destination and selected human gates. `blocked` resumes at the suspended stage; human waiting can resume there or at a legal next stage, with normal guards still enforced. Nested suspension is rejected. Waiting from `plan_audit` or `failure_triage` must resume at that exact stage, followed by an explicit normal transition; it cannot skip repair invalidation. `failed` requires evidence and is terminal, as is `done`.

Only the recorded orchestrator identity may transition the run. Each accepted transition records a sequence number, UTC timestamp, actor, reason, previous/next state, and evidence references. Readiness and gates are deterministic functions of persisted state; wall-clock timestamps describe events and do not decide gate eligibility.

---

## 4. Orchestration patterns

The orchestrator composes five patterns.

### Sequential

Use when task B depends on output from task A.

```text
A -> B -> C
```

Typical use: discovery -> architecture -> implementation.

### Concurrent

Use when tasks are independent.

```text
      -> A -\
Task -> B ---> aggregate
      -> C -/
```

Typical use: parallel security, testing, and quality review.

### Mediated group discussion

Use when specialists need iterative critique. The orchestrator mediates context between them rather than assuming globally shared history.

### Handoff

Use when discovery determines which specialist should own the next stage.

Example: a bug is routed to database, backend, frontend, or infrastructure based on evidence.

### Dynamic manager-driven planning

Use when the complete route cannot be known before execution. The orchestrator keeps a living plan, checks progress, and replans when evidence changes.

---

## 5. Roles and boundaries

### Orchestrator

Owns:

- workflow state;
- task graph;
- role selection;
- scheduling;
- concurrency;
- context packaging;
- task contract dispatch;
- stage transitions;
- failure routing;
- human escalation.

Should not:

- silently implement major changes;
- approve its own high-risk decisions without audit;
- bypass evidence requirements.

### Auditor

Owns:

- plan coherence;
- requirement alignment;
- decision quality;
- evidence sufficiency;
- completion audit;
- detection of unjustified complexity or scope drift.

Prefer read-only access.

### Explorer

Read-only discovery. Produces a map of the current state, unknowns, risks, and relevant surfaces.

### Architect

Produces alternatives and explicit trade-offs. Does not assume one option is preferable when the choice is normative or business-driven.

### Planner

Transforms an approved approach into a task DAG with contracts, dependencies, risk levels, write scopes, validation requirements, and gates.

### Worker

Implements one bounded task. It must respect write scope and acceptance criteria.

### Integrator

Combines independently correct work into a coherent system and resolves interface conflicts.

### Tester

Produces functional and regression evidence.

### Security Reviewer

Reviews trust boundaries, auth/authz, secrets, injection, unsafe deserialization, dependency exposure, network access, privileges, and related risks.

### Quality Reviewer

Reviews architecture, maintainability, compatibility, requirements, observability, operational quality, and scope discipline.

### Failure Analyst

Classifies a failed gate and recommends the minimum necessary feedback loop.

---

## 6. Task DAGs

Plans should be graphs, not prose checklists.

Each task has:

- stable ID;
- goal;
- dependencies;
- assigned role;
- inputs;
- write scope;
- allowed tools;
- constraints;
- acceptance criteria;
- risk level;
- expected outputs;
- validation requirements.

The DAG evaluator identifies independent ready nodes. In v0.3, the execution adapter may launch eligible tasks from a separate trusted command specification; the pure core never launches them. `ready` is a dependency view, while `status.startable` also checks the execution stage, human/plan gates, and blocking reports.

---

## 7. Concurrency and isolation

For two direct-writing tasks A and B, concurrent execution is safe only if policy allows it and their write sets do not conflict:

```text
W_A ∩ W_B = ∅
```

When write scopes overlap or are uncertain:

1. serialize; or
2. isolate with branches/worktrees; then
3. integrate explicitly.

No agent should assume that passing its own local tests implies the integrated state is valid. The v0.3 adapter gives each attempt a separate Git worktree and branch. Exact files, trailing-slash subtrees, and terminal `/**` form the supported write-scope language; other globs are rejected. Changed paths are checked before accepting work. An integrator combines outputs in a dedicated worktree and supplies an integration report before independent validation.

The scheduler drains a running wave before failure triage changes stage or revision. This preserves valid sibling results. Attempt records and durable process receipts allow reconciliation after interruption; missing receipts mean uncertain execution, not permission to run the command again. Worktrees isolate repository changes operationally, not hostile process capabilities.

---

## 8. Human-in-the-loop

Human gates exist for decisions that are normative, ambiguous, risky, irreversible, or externally consequential.

Examples:

- public API changes;
- destructive migrations;
- production deployment;
- major dependency/infrastructure introduction;
- budget/cost trade-offs;
- conflicting business requirements;
- repeated failure beyond policy thresholds.

For scientific experimentation, the following remain explicitly human-owned:

- the scientific question;
- the hypothesis;
- the mathematical model and governing equations;
- scientifically meaningful assumptions;
- the definition of the scientific quantity being investigated;
- physical or mathematical interpretation;
- decisions to discard anomalous data for scientific reasons;
- final scientific conclusions.

The system may autonomously make bounded computational decisions such as implementation language, plotting library, parallelization strategy, ordinary solver tuning, file layout, and benchmark mechanics when those choices do not alter the scientific meaning of the experiment.

The system should avoid unnecessary human interruption for local implementation defects.

---

## 9. Failure routing

Failure handling minimizes loop size.

### Local repair loop

```text
execution -> validation -> execution
```

Use for bounded implementation defects.

### Integration repair loop

```text
integration -> validation -> integration
```

Use for interface or merge-level failures.

### Design loop

```text
planning -> execution -> validation -> planning
```

Use when the plan or contract is structurally wrong.

### Human loop

```text
human -> planning -> execution -> validation
```

Use when the system lacks authority or information to resolve the decision.

For scientific runs, distinguish computational failure from scientific ambiguity:

```text
code bug            -> implementation repair
numerical pathology -> computational-method redesign
missing control      -> experiment replan
scientific ambiguity -> human gate
```

---

## 10. Domain profiles

### Software engineering

The kernel stays the same, but common specialists include:

- repository explorer;
- requirements analyst;
- software architect;
- backend/frontend/database/infra workers when justified;
- integration worker;
- test engineer;
- security reviewer;
- quality reviewer.

### Scientific computational experimentation

The human provides the scientific idea and mathematical specification. The system operationalizes and tests it computationally.

Common dynamic specialists include:

- experiment planner;
- numerical-methods planner;
- symbolic worker;
- numerical worker;
- simulation worker;
- data worker;
- benchmark worker;
- figure worker;
- notebook worker;
- reproducibility reviewer;
- numerical validator;
- implementation-fidelity reviewer.

The profile emphasizes:

- faithful transcription of the supplied model;
- reproducible execution;
- parameter sweeps;
- metrics and benchmarks;
- convergence and robustness checks;
- provenance;
- traceable figures and result data;
- implementation validation rather than autonomous scientific interpretation.

Science requires stronger provenance and reproducibility metadata than ordinary software work, but scientific judgment remains with the researcher.

---

## 11. Extensibility model

The architecture has a small stable kernel and replaceable adapters.

Stable core:

- run state;
- task contracts;
- plan graph;
- evidence model;
- policies;
- transition semantics;
- audit semantics.

Adapters:

- Codex subagent definitions;
- MCP tool bindings;
- GitHub integration;
- Jupyter/scientific runtime;
- CI/CD systems;
- future plugin packaging;
- future Claude/other-provider adapters.

This separation is what allows the project to evolve without turning its initial Codex implementation into the architecture itself.


---

## 12. Executable modules

```text
cli.py                  JSON transport and command parsing
   |
application.py          command orchestration, report/evidence ingestion
   |                 \
core/                   storage.py
state.py                RunStore: local files and per-run locking
contracts.py            atomic authoritative run.json
dag.py                 content-addressed immutable evidence
transitions.py          rebuildable plan.json / events.jsonl
gates.py
reports.py
evidence.py
errors.py
```

The kernel imports no provider SDK, Codex configuration, MCP implementation, HTTP framework, or external execution client. `state.py` uses typed JSON records; `contracts.py` uses the existing JSON Schema 2020-12 documents with a local-only reference registry. `dag.py`, `transitions.py`, and `gates.py` contain explicit operational rules. `reports.py` checks authority, revision, and evidence lineage; `evidence.py` checks references and declared role separation. Filesystem mutation belongs to `RunStore`, with a small application service connecting commands to the kernel.

The `execution/` adapter owns subprocesses and Git operations; core isolation and recovery modules contain pure scope, fingerprint, and retry rules. Adapters depend on provider-neutral contracts and application operations. Task `allowed_tools` remains declarative; v0.3 does not implement a capability resolver, MCP binding, or model adapter.

## 13. Gate and evidence model

All plans require `plan_audit`, `integration`, `validation`, and `global_audit`. The runtime unions these with plan gates, task validation checks, and policy-derived human gates. Task risk cannot be hidden behind a lower plan risk. See [Completion policy](../policies/COMPLETION.md) for exact rules.

An accepted gate is a receipt pointing to an immutable report and registered evidence, with its actor and plan/work revision. A passing boolean, worker status, or arbitrary path is insufficient. Integration reviews current task result references; validation reviews current integration; global audit reviews the current plan and work gate reports. Old artifacts remain available as history, but stale revisions cannot authorize new work or completion.

Review identities must differ from the orchestrator and contributors. These checks make declared responsibilities explicit; they do not authenticate a person or prove independent reasoning. The trusted local operator must obtain actual review and human approval.

## 14. Persistence and trust boundary

`run.json` is the authoritative snapshot and contains the accepted plan, tasks, gate receipts, evidence registry, revisions, and full ordered history. `plan.json` and `events.jsonl` are projections rebuilt after verified reload. This keeps one commit point instead of relying on multiple independent files being updated transactionally.

Managed artifacts use SHA-256 names and are verified on reload. Files are written atomically with fsync. A persistent `.writer-lock` inode carries the kernel flock; `.lock` is transient diagnostic ownership metadata. Explicit stale-marker recovery obtains the kernel lock and checks dead ownership before clearing the marker. A separate execution lease is inherited by command processes so a surviving worker prevents concurrent dispatch/recovery. An interrupted projection update is repairable from the authoritative snapshot.

The storage model targets Linux and a trusted local filesystem supporting flock, atomic rename, and directory fsync. It is not a multi-user service, distributed database, sandbox, or signed evidence ledger. Actor declarations and locally supplied evidence are trusted inputs. The runtime detects structural errors, invalid transitions, missing/stale evidence, and accidental byte corruption; it cannot certify the truth of a fabricated test report or prevent an authorized local operator from replacing all files.

[ADR 0001](adr/0001-executable-core.md) records the original core; [ADR 0002](adr/0002-isolated-execution.md) records v0.3 execution. [Migration](MIGRATION_V0_3.md) describes the versioned `RunState` change. Full replay, authenticated adapters, production domain profiles, and capability governance remain later milestones.

## v0.4 domain adapters

`profiles/` compiles canonical specification/definition snapshots into plan metadata and verifies immutable result manifests. Generic `core/packages.py` handles pinned check roles, identity/revision/digest/category rules; it contains no equations, solvers or provider dispatch. Schemas are the single authority for canonical profile definitions.

The existing state machine/DAG/executor remains shared. Software and numerical algorithms live in external projects/examples. Result packaging requires current successful integration and ordinary Git blob equality for integrated outputs, separating external review evidence. Registration grants no gate; independent validation and final audit still govern completion. See [ADR 0003](adr/0003-production-domain-profiles.md).
