# Changelog

All notable architectural and contract changes should be recorded here.

## [0.5.0] - Unreleased — Cordis

- Opt-in managed software delivery through bounded structured patches, operator
  verification commands, attempt-bound receipts and independent ingestion checks.
  Explicit source publication requires current reviews, expected branch/HEAD and
  a durable recovery journal. Default read-only proposal behavior is preserved.
- Read-only bounded Cordis metadata export and a shared dashboard snapshot schema
  for the MCP Stack UI. Unknown usage remains null; artifact contents stay local.
  See `docs/DELIVERY_AND_DASHBOARD.md` and ADR 0009.
  Local acceptance evidence: `docs/VALIDATION_DELIVERY_DASHBOARD_2026_10_19.md`.

- One-command local installer with Codex/Claude detection, a locked dedicated MCP
  runtime, native plugin registration and absolute launch/configuration paths.
- Installer-owned marketplace, private configuration backups, repeat-run preservation,
  read-only planning/check modes and explicit optional Stack bootstrap through its
  existing pinned workflow. Gateway tool grants remain explicit; external service
  prerequisites are reported separately. See `docs/VALIDATION_INSTALLER_2026_10_18.md`.

- Explicit managed MCP opt-in with frozen policy and selected task capabilities,
  latest-attempt/context/revision/lease checks, private STDIO/UDS facade and narrowed
  provider environment. Durable admissions precede dispatch; uncertain calls are
  inspectable and never automatically replayed. Proposal metadata links actual audit
  evidence. Default provider MCP suppression and independent gates remain.
- One selected STDIO integration can be served over authenticated loopback HTTP;
  MCP One exports use supported HTTP configuration and default-deny policy.
- Shared installable Codex/Claude Code plugin, native marketplace catalogs, focused
  orchestration skill and existing read-only MCP facade. Runtime installation is
  explicit; plugin installation does not provision the twenty services or approve gates.
  Evidence: `docs/VALIDATION_MANAGED_MCP_PLUGIN_2026_10_18.md`.

- Twenty source-backed MCP integration presets, a 35-entry discovery catalog and
  seven additional science/software integration profiles. Client exports print
  Codex TOML, Claude Code JSON or compatible disabled Cordis HTTP manifests.
- Local prerequisite diagnostics never launch executables or connect to services;
  credential references remain names, unsupported transports/auth are explicit,
  and managed provider MCP suppression remains the default without explicit opt-in.

- Opt-in operational inventory pilot outside the kernel: offline preparation,
  actual review/consumption gates, one explicit provider CLI attempt and offline
  inspection of immutable committed proposal/input bytes and receipt lineage.
- Strict source-derived answer checks and observed usage/cost reporting preserve
  unknown measurements. Controlled test fixtures do not establish live account
  acceptance; provider identity remains an operator-selected CLI declaration.
- Pilot bounds attempts/process time/output, requires a positive provider USD cap
  for Claude and actual quota authorization acknowledging Codex's uncapped mode.
  No automatic review, human consent, retry, fallback or workflow completion.

- Task-bound read-only proposals through `agents execute`, with trusted provider
  specifications, actual attempt/actor/revision context and untrusted output artifacts.
- Reuse existing managed execution, Git evidence, recovery and explicit retry;
  additive agent-task/proposal schemas and ADR 0007. No automatic gate approval.
- Nested provider process-group and lease handling, bounded supervisor pipe cleanup,
  deterministic protocol/lifecycle/recovery tests and an offline executable example.

- Public package/CLI/namespace migration to Cordis, temporary legacy command and
  original import aliases; persisted schema IDs and run versions remain unchanged.
- Separate Codex exec JSONL and Claude print stream-json read-only adapters with
  session continuation, structured output, measured usage, bounded processes,
  cancellation and explicit recursion prevention. No post-launch provider fallback.
- Verified 23-entry offline catalog, eight composable capability profiles and a
  canonical layered-manifest schema with env references and exact per-tool policy.
- Official-SDK stdio/loopback HTTP facade and bounded native gateway client;
  progressive schema loading, native result preservation, no duplicated gateway retries.
- Native SDK and real process regression tests, portable discovery example,
  benchmark protocol, client registration output and ADR 0004.
- Linux/POSIX remains the managed execution boundary. Live model/account trials,
  provider write/interactive approval, automated installation/client mutation and
  comparative model benchmarks remain pending. See the v0.5 validation record.

- Optional `mcp` extra and task-scoped authorization adapter outside the kernel.
- Trusted capability-policy schema v1, expiring per-actor/task/revision grants,
  authenticated UDS facade, current gate checks and mutation fencing.
- Artifact-only Docker isolation, bounded descriptor-relative export and metadata-only
  evidence, with explicit cleanup failure and no automatic task completion/retry.
- Real SDK/UDS and Docker acceptance tests plus ADR 0005. Existing state/task schemas,
  managed executor, v0.4 profiles and MCP Stack pin remain unchanged. Full v0.5 and
  live model-driven task dispatch are not declared complete. The historical CLI
  startup limitation is recorded in docs/CAPABILITY_VALIDATION.md.

## [0.4.0] - Unreleased

### Added

- Canonical versioned software and computational-experiment profile definitions and input schemas, pinned explicitly in immutable plan metadata.
- Automatic profile validation gates, declared reviewer-role enforcement, and guarded profile/specification replanning.
- Result-package schema and CLI preparation, registration and verification; manifests bind current revisions and compare integrated artifact bytes to Git blobs.
- Substantial streaming CSV project and numerical reference fixture using the same managed executor, integration, evidence and report gates.
- Domain-specific regression/tamper tests, profile migration notes and ADR 0003.

### Compatibility and boundaries

RunState/execution schema 0.3 and plan/report schema 0.1 remain supported. Unbound legacy runs keep their behavior. Profile registration is not validation approval; human scientific authorization must be real and reference the pinned input. Linux/trusted-command/declared-identity boundaries remain. No v0.5 capability/MCP/provider integration, deployment or scientific conclusions are added. Executed acceptance and outstanding authority gates are recorded separately in `docs/VALIDATION_V0_4.md`.

### v0.4 acceptance follow-up

- Optional digest-bound external plan review and an explicit pause before package/final approval in the profile example driver; defaults remain illustrative fixtures.
- Regression coverage rejects missing/stale review input and confirms paused runs cannot complete.
- Actual human-approved science acceptance and independent-review evidence are recorded in docs/VALIDATION_V0_4.md; v0.5 is only planned in docs/V0_5_PLAN.md.

## [0.3.0] - Unreleased

### Added

- explicit trusted argv execution specifications, with bounded local subprocess concurrency, timeouts, and 1 MiB captured output outside the provider-neutral core;
- task Git branches/worktrees, conservative write-scope conflict checks, changed-path checks, and dedicated integration worktrees;
- persisted attempts, command outcomes, integration records, failure fingerprints, and explicit classification/retry decisions;
- bounded retry policy requiring changed information, evidence, and independent failure analysis at the repeated-failure threshold;
- recovery through durable receipts, execution leases inherited by child processes, and guarded stale-marker recovery;
- explicit v0.2 RunState migration to v0.3, preserving validated existing evidence and review history.

### Changed

- new RunState snapshots use schema version 0.3 with nullable execution bookkeeping; verified v0.2 snapshots retain compatible manual operation until explicit migration;
- write scopes support exact files, trailing-slash directories, and terminal `/**`; unsupported wildcard syntax fails closed;
- operations, migration notes, ADR 0002, and a disposable parallel execution example describe the local execution boundary and retained report gates.

### Boundaries

Worktrees are not a security sandbox. Commands retain operator authority; no capability registry, MCP integration, model dispatch, or production domain profiles are introduced. Successful commands and merges do not replace independent integration/validation/audit reports. Missing execution receipts remain uncertain and are not automatically rerun. Milestone completion and validation results require separate recorded evidence.

## [0.2.0] - 2026-09-20

### Added

- provider-neutral Python control runtime with a scriptable JSON CLI;
- authoritative validation of all six JSON Schemas, with offline references and timestamp checking;
- deterministic task DAG validation, readiness, dependency blocking and completion evaluation;
- guarded, auditable state transitions and explicit manual repair boundaries;
- baseline and risk/profile/task-derived gates, independent declared actor identities, and human decision receipts;
- current-revision report ingestion with registered evidence lineage and negative-report blocking;
- atomic local RunState snapshots, content-addressed artifacts, per-run locking and recoverable projections;
- regression, integration and CLI tests plus a runnable software example with real command evidence;
- locked uv dependencies, source/wheel packaging, and a Python 3.12/3.14 CI matrix;
- migration instructions and ADR 0001 documenting operational choices and trust limits.

### Breaking operational changes

- RunState schema is now 0.2; incomplete foundation snapshots are not auto-migrated or trusted as past approvals;
- plan/task/report schemas stay 0.1, but runtime ingestion requires current plan/work revision metadata and managed evidence references;
- empty gate lists do not bypass baseline plan audit, integration, validation or final audit.

### Scope

No model/agent execution, worktree manager, automatic retries, authenticated actors, tool capability resolver, MCP-One/MCP-Stack integration, or v0.3 features were added.


### Changed

- refocused the scientific profile from broad autonomous research assistance to **human-led computational experimentation**;
- made scientific ownership explicit: the human owns the question, hypothesis, mathematics, model, interpretation, and final conclusions;
- assigned the system responsibility for experiment planning, implementation, execution, parameter sweeps, metrics, figures, benchmarks, numerical robustness, reproducibility, and computational validation;
- replaced autonomous `problem-formalizer`, `math-reviewer`, and interpretation-oriented defaults with experiment/computation-oriented roles;
- distinguished implementation/numerical validation from validation of the human's scientific theory;
- added scientific failure routing for code bugs, numerical pathologies, experiment-plan defects, and scientific ambiguities;
- documented MCP-One/MCP-Stack as a future capability-routing/infrastructure layer for scientific workers;
- updated the v0.4 roadmap milestone to require a reproducible human-specified computational experiment rather than autonomous scientific reasoning;
- made future cross-provider adapters, including Claude/Claude Code, explicit while keeping Codex as the first plugin runtime.

### Architecture decision

**Human owns the science; the orchestrator owns the computational laboratory.**

The system may report measurements, anomalies, uncertainty, numerical failures, robustness evidence, and observed patterns. It must not silently replace the supplied scientific hypothesis/model or claim ownership of the final scientific interpretation.

---

## [0.1.0-foundation] - 2026-09-16

### Added

- four-plane architecture: Control, Work, Tool, and Evidence;
- workflow state model from intake through final audit;
- independent `orchestrator` and `auditor` roles;
- 11 base agent definitions;
- orchestration-core skill;
- software-engineering and scientific-research profiles;
- failure triage and minimal-loop recovery model;
- human-gate policy;
- risk classification;
- retry budgets;
- least-privilege tool policy;
- evidence-first completion policy;
- JSON schemas for task, plan, agent result, validation report, audit report, and run state;
- architecture, protocol, operations, and roadmap documentation;
- staged roadmap from v0.1 foundation to v1.0 Codex plugin.

### Architecture decisions

- agent TOML files define roles, not the global workflow;
- workflow logic lives primarily in reusable skills, contracts, policies, and run state;
- the orchestrator may supervise tasks but may not serve as its own independent auditor;
- failure feedback loops return to the smallest effective stage;
- human interaction is risk/authority-driven rather than mandatory after every failure;
- software and scientific work share one orchestration kernel;
- MCP/tool access is role- and task-scoped under least privilege;
- parallel direct writes require non-overlapping scopes or explicit isolation/integration.

### Not yet implemented

- machine-enforced state transitions;
- JSON schema runtime validation;
- worktree/branch isolation manager;
- automatic Codex subagent dispatch runtime;
- observability/evaluation backend;
- installer/updater;
- packaged Codex plugin.

These are intentionally deferred to subsequent roadmap milestones.
