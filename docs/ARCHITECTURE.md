# Architecture

## 1. Purpose

Codex Orchestrator is a reusable control architecture for multi-agent work. Its first runtime is Codex, but the core design is intentionally runtime-agnostic.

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

Every transition should eventually be represented by a machine-checkable rule in later versions.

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

The orchestrator may execute independent nodes concurrently.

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

No agent should assume that passing its own local tests implies the integrated state is valid.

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
