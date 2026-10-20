# Roadmap

Cordis 0.5 implements a bounded subset of the capability/provider milestone:
separate read-only Codex/Claude adapters, verified catalog/profiles, native MCP facade
explicit enrollment and an opt-in task-scoped artifact worker. See
[Cordis](CORDIS.md) and [capability boundaries](CAPABILITIES.md) for implemented scope. Historical milestone lists below are planning context,
not claims that all v0.5 requirements are complete.

[Managed proposals](AGENT_TASKS.md) connect providers to actual task attempts and
recovery, with explicit governed MCP opt-in. [Software delivery and observation](DELIVERY_AND_DASHBOARD.md)
add bounded code patches, frozen tests, explicit gated source publication and a
read-only dashboard in MCP Stack. Native Codex/Claude plugins and the automatic
installer are implemented increments; live acceptance and release criteria remain
separate. The milestones below describe target scope, not current version numbers.

This roadmap evolves Cordis from a documented multi-agent architecture into a reusable, observable, installable orchestration product. Codex and Claude use separate adapters over the same provider-neutral core.

Each milestone has a concrete **Definition of Done**. Do not advance versions based only on feature count.

---

## v0.1 — Foundation

### Goal
Establish a coherent architecture, vocabulary, contracts, policies, and base agent team.

### Deliverables
- architecture documentation;
- control/work/tool/evidence plane model;
- base agent definitions;
- orchestration core skill;
- task, plan, result, validation, audit, and run-state schemas;
- human-gate, risk, retry, tool-access, and completion policies;
- software/scientific-experiment profile documentation;
- documented plugin migration path.

### Definition of Done
A new contributor can answer, using repository docs alone:

- what every base agent does;
- who owns workflow state;
- when parallel work is legal;
- how failures are routed;
- when a human is required;
- what evidence is required for completion;
- how software and scientific experimentation reuse the same kernel;
- where scientific ownership ends and computational automation begins.

No production-grade runtime enforcement is required yet.

---

## v0.2 — Executable Orchestration Core

Implementation: local executable core. See [validation and Definition of Done evidence](VALIDATION_V0_2.md). v0.3 implementation is described below; v0.4 implementation/validation status is recorded in [its evidence report](VALIDATION_V0_4.md); v0.5 has implemented increments described above; later milestone acceptance remains separate.

### Goal
Move orchestration semantics from convention toward machine-enforced execution.

### Deliverables
- executable run-state model;
- schema validation for all contracts;
- task-DAG loader and validator;
- transition validator;
- run directory/artifact convention;
- stable run IDs and task IDs;
- deterministic stage/gate logging;
- CLI/bootstrap command for initializing a run.

### Suggested runtime components
A small implementation may use Python or TypeScript, but the orchestration model must remain language-neutral and provider-neutral.

### Definition of Done
Given a plan JSON document, the runtime can:

1. validate it;
2. identify ready tasks;
3. reject invalid dependencies/cycles;
4. record state transitions;
5. reject completion when mandatory gates are missing.

---

## v0.3 — Isolation, Parallelism, and Recovery

Implementation scope: local trusted-command adapter, isolated Git worktrees, explicit integration, bounded retries, and resumable attempt records. See [ADR 0002](adr/0002-isolated-execution.md) and [Operations](OPERATIONS.md). [Validation and Definition of Done evidence](VALIDATION_V0_3.md) records the executed acceptance checks. v0.4 implementation/validation status is recorded in [its evidence report](VALIDATION_V0_4.md); v0.5 has implemented increments described above; later milestone acceptance remains separate.

### Goal
Make concurrent multi-agent work safe enough for real repository and experiment work.

### Deliverables
- write-scope conflict detection;
- task isolation through Git branches/worktrees;
- integrator workflow;
- retry budgets;
- failure fingerprints;
- failure triage routing;
- idempotent/resumable task execution where possible;
- stale-run recovery.

### Definition of Done
The runtime can execute at least three independent tasks concurrently, isolate writes, integrate results, detect one induced conflict/failure, route it correctly, and resume without restarting the full run.

---

## v0.4 — Production Domain Profiles

Implementation: pinned canonical definitions/specifications, role-specific validation and current integrated result packages. Local acceptance completed with actual human approval and independent result/final reviews on 2026-09-27. See [ADR 0003](adr/0003-production-domain-profiles.md), [migration](MIGRATION_V0_4.md) and [validation evidence](VALIDATION_V0_4.md). Remote CI and release status are separate.

### Goal
Prove that the orchestration kernel is genuinely domain-generic.

### Software profile
Add production-ready conventions for:

- repository discovery;
- architecture change planning;
- implementation;
- test strategy;
- security review;
- CI evidence;
- PR integration.

### Scientific computational-experiment profile

The human researcher owns the scientific question, hypothesis, mathematics, model, interpretation, and final conclusions. The orchestrator acts as a computational laboratory operator.

Add production-ready conventions for:

- extracting an experiment specification from human-supplied equations/assumptions;
- computational experiment planning;
- numerical-method selection within approved scientific meaning;
- symbolic preprocessing when needed for implementation;
- numerical experiments and simulations;
- parameter sweeps;
- data collection;
- metrics;
- figures;
- benchmark protocols;
- convergence and sensitivity analysis;
- seeds/environments/hardware metadata;
- implementation-fidelity validation;
- numerical validation;
- reproducibility;
- result artifact packaging.

Explicitly exclude autonomous ownership of:

- scientific hypothesis selection;
- mathematical-model replacement;
- physical/mathematical interpretation;
- final scientific conclusions.

### Definition of Done
One non-trivial software project and one non-trivial human-specified computational experiment complete through the same orchestration kernel with domain-specific profiles only. The scientific run must produce reproducible code, raw/summary results, figures, metrics, benchmarks, and validation evidence without the orchestrator taking ownership of the scientific hypothesis or interpretation.

---

## v0.5 — MCP and Capability Governance

Status: partially implemented. Cordis providers/catalog/native MCP and the optional
[task-scoped capability pilot](CAPABILITIES.md) are integrated. The
[incremental implementation plan](V0_5_PLAN.md) records the original design;
managed leases and task-bound execution are implemented. General host containment,
authenticated multiuser policy and broad live acceptance remain pending.

### Goal
Turn MCP/tool access into an explicit governed capability system, with MCP-One/MCP-Stack able to serve as a capability routing/infrastructure layer.

### Deliverables
- capability registry;
- per-agent tool allowlists;
- MCP server profiles;
- abstract capability requests decoupled from concrete MCP providers where practical;
- network-access policy;
- credential boundary rules;
- dangerous action classification;
- approval requirements for external side effects;
- tool-call evidence capture.

### Definition of Done
A run can demonstrate that agents receive only their declared capabilities, that unauthorized tool use is blocked or escalated, and that at least one abstract capability can be resolved to a concrete MCP provider without changing the task contract.

---

## v0.6 — Observability, Evaluation, and Cost Control

Current increment: bounded metadata export and integrated read-only Stack dashboard,
offline evaluation baseline and observed usage/cost when provided. Comparative
live benchmarks, full tracing/replay and enforceable cross-provider budgets remain
pending; this does not declare the milestone complete.

### Goal
Make the orchestrator measurable instead of anecdotal.

### Metrics
Track at least:

- run success rate;
- first-pass validation rate;
- replan rate;
- local-repair rate;
- human-intervention rate;
- task latency;
- end-to-end latency;
- model/token/tool cost where available;
- validation defect escape rate;
- audit rejection rate;
- concurrency utilization;
- retry counts.

For scientific runs, additionally track where applicable:

- experiment execution time;
- reproducibility pass rate;
- failed-run rate;
- numerical-validation pass rate;
- artifact completeness;
- benchmark variance.

### Deliverables
- structured traces;
- run replay;
- event schema;
- baseline evaluation suite;
- golden tasks;
- regression evaluation;
- cost/latency budgets;
- dashboard/report output.

### Definition of Done
A release can be compared to the previous release using repeatable evals instead of subjective impressions.

---

## v0.7 — CI/CD and Organizational Operation

### Goal
Integrate orchestration into professional engineering workflows.

### Deliverables
- GitHub issue/PR adapters;
- PR review and validation gates;
- CI evidence ingestion;
- deployment approval policy;
- organization/project profiles;
- environment-specific risk policies;
- audit artifacts attached to change workflows;
- branch protection recommendations.

### Definition of Done
A feature can move from issue/specification to reviewed PR using the orchestrator while preserving human approval at configured organizational gates.

---

## v0.8 — Packaging and Installation

Current increment: [automatic local installer](INSTALLATION.md), locked dedicated
runtime, native client detection/registration, backups and diagnostics. Tagged
release lifecycle, platform coverage and complete milestone acceptance remain
separate work.

### Goal
Remove manual repository copying and make upgrades controlled.

### Deliverables
- bootstrap installer;
- Windows and Unix installation path;
- global vs project-local install modes;
- configuration migration mechanism;
- version command;
- doctor/diagnostics command;
- update and rollback path;
- profile installer;
- example projects.

### Definition of Done
A fresh machine can install a tagged release, initialize a repository, run diagnostics, and remove/rollback the installation predictably.

---

## v0.9 — Codex Plugin Candidate

Current increment: [shared native Codex/Claude plugin](PLUGINS.md) with supported
client validation and installer. This does not declare a stable v1.0 release.

### Goal
Package the mature orchestration primitives in the native Codex plugin distribution model available at that time.

### Deliverables
- plugin manifest/metadata required by current Codex plugin APIs;
- packaged skills;
- agent/profile installation behavior;
- MCP dependencies/capabilities declared explicitly;
- integration tests against supported Codex versions;
- plugin-specific upgrade and compatibility documentation.

### Important rule
Do not freeze plugin details early. Codex plugin APIs may evolve. The stable orchestration kernel should remain separate from the runtime adapter.

### Definition of Done
The plugin can be installed into a clean supported Codex environment and pass the complete acceptance suite without manual file copying.

---

## v1.0 — Stable Codex Plugin

### Goal
A stable, documented, tested orchestration product suitable for professional software engineering and human-led computational research.

### Requirements
- stable contract schema versioning;
- migration policy;
- backward compatibility policy;
- documented threat model;
- complete test/eval suite;
- production software profile;
- computational-experiment profile;
- MCP least-privilege/capability policy;
- observability;
- recovery/resume;
- installation/update/rollback;
- examples and tutorials;
- release process.

### Definition of Done
`v1.0` should be boring to operate. New power should not come at the cost of unpredictable control semantics.

---

# Post-v1 candidates

Potential future work:

- additional Claude/Claude Code capabilities beyond the current read-only adapter;
- other provider adapters;
- distributed/remote agent execution;
- budget-aware model routing;
- learned task routing based on eval data;
- organization-wide policy server;
- signed evidence/provenance;
- reproducible containerized scientific workers;
- experiment registry;
- long-running project memory/state store;
- multi-repository planning;
- formal policy verification;
- UI interventions beyond the implemented read-only workflow dashboard.

These are intentionally deferred until the kernel is stable and measurable.

### v0.5 implementation note — capability pilot

An optional task-scoped MCP facade and artifact-only Docker boundary now implement
one governed execution path; see [Capabilities](CAPABILITIES.md) and ADR 0005.
Current gates/actor/revisions are checked per dispatch, direct concrete-name calls
are denied, and worker outputs are evidence data. The legacy managed executor is
unchanged by that pilot. Subsequent increments add managed leases, task-bound
provider dispatch and bounded text-patch delivery. Full host containment and broad
live acceptance remain future work; no version milestone is inferred from this pilot.
