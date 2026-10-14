# Cordis — Repository Operating Rules

This repository implements Cordis, a provider-neutral orchestration control core.
Provider-specific role instructions remain outside the kernel. Codex and Claude
perform reasoning; the Python runtime validates and persists control state.

## Prime directive

Do not treat agent prompts as the source of truth for workflow state. The source of truth is the combination of:

1. explicit run state;
2. task contracts;
3. policies;
4. evidence artifacts;
5. audited transitions.

## Separation of responsibilities

- `orchestrator` owns scheduling, delegation, state transitions, routing, concurrency, and escalation.
- `auditor` independently reviews plans, decisions, evidence, and completion claims.
- planning agents do not silently implement.
- validation agents should be read-only whenever possible.
- execution agents receive bounded write scopes.
- the integrator is responsible for combining concurrent execution results.
- the failure analyst classifies failure before deciding where the loop should return.

## Required workflow

For non-trivial work, use:

`intake -> discovery -> planning -> plan audit -> execution -> integration -> validation -> global audit -> completion`

For runs managed by v0.2 or v0.3, the executable baseline stages and gates are mandatory. Do not skip them by editing state or by treating a worker result as approval. Proportionality may reduce the size of a review, not remove an enforced gate.

## Failure routing

Do not automatically restart the full workflow.

- local implementation defect -> return to execution;
- interface/integration defect -> return to integration or affected execution tasks;
- architecture/contract defect -> return to planning;
- ambiguous requirement or normative trade-off -> human gate;
- repeated failure beyond retry budget -> escalate according to `policies/RETRIES.md`.

## Evidence

Never accept unsupported claims such as "tests passed", "secure", or "done".

Require evidence appropriate to the claim: commands, exit codes, test counts, diffs, benchmarks, static-analysis findings, reproduction steps, citations, experiment parameters, seeds, artifacts, or equivalent inspectable proof.

## Human gates

Human approval is required when policy marks a transition as risky, ambiguous, irreversible, business-normative, scientifically interpretive, or production-impacting. See `policies/HUMAN_GATES.md`.

## Concurrency

Parallelize only independent tasks. If two tasks may modify overlapping write scopes, serialize them or isolate them in separate branches/worktrees and integrate explicitly.

## Tool access

Use least privilege. Do not expose all MCP servers to every agent. Grant only the tools needed for the task and role. See `policies/TOOL_ACCESS.md`.

## Completion

A run is not complete because an execution agent says it is complete. Completion requires all configured gates in `policies/COMPLETION.md`.

## Change discipline

Changes to orchestration semantics must update the relevant docs, schemas, policies, and changelog together. Preserve backwards compatibility when reasonable; when not, document migration requirements.


## Executable core discipline

- Keep the kernel provider-neutral. Adapters depend on core; core never imports Codex, Claude, MCP-One/MCP-Stack, or agent TOML configuration.
- Canonical JSON Schemas define document structure. Validate through `Contracts`; graph, revision, authority, evidence lineage, and gate rules belong to explicit code.
- Use runtime commands for mutations. `run.json` is authoritative; `plan.json` and `events.jsonl` are rebuildable projections. Never hand-edit completion receipts or task statuses.
- `ready` is dependency readiness. Only `status.startable` includes execution-state and gate eligibility; neither launches a task.
- Reports must carry current `metadata.plan_revision` and `metadata.work_revision` and reference actual registered evidence. Never relabel old evidence as new validation after repair.
- Actor IDs/roles are trusted local declarations, not authentication or cryptographic independence. Obtain real independent reviews and human decisions outside the runtime. Existing user authorization can be recorded when applicable; never fabricate it.
- Scientific specification approval concerns the human-supplied computational experiment. The human owns hypotheses, mathematics, models, interpretation, and conclusions; the system implements and validates computation.
- v0.3 execution uses a separate trusted argv specification and outer local process/Git adapters. Keep core provider-neutral. Worktree checks are not an OS sandbox; capability enforcement/MCP remain v0.5, and production profiles are explicit v0.4 adoption.
- Recover managed attempts explicitly, preserve successful siblings, and never automatically rerun an uncertain command outcome. Retry requires recorded changed information, evidence, classification, and policy budget. Drain live work before triage or revision changes.
- Any critical graph/transition/gate/persistence change needs meaningful regression tests. Run the full suite, schema checks, static checks, and the executable example before claiming a milestone complete. Record the actual evidence; do not claim CI success without checking it.

See `docs/OPERATIONS.md`, `docs/MIGRATION_V0_3.md`, and `docs/adr/0002-isolated-execution.md` for the implemented boundaries.


## v0.4 profile discipline

- Adopt canonical profile definitions/specifications explicitly; preserve the immutable plan snapshot and required reviewer roles. Do not weaken the profile during replan.
- Register actual integrated code/data/specification and review evidence separately. Package registration is not approval; cite the package and all children in the independent artifact validation.
- Scientific input changes require fresh actual human approval of the current plan/specification; test fixture declarations cannot stand in for researcher consent. Never insert solvers, product algorithms, provider SDKs or MCP dispatch into the generic kernel.
- Validate integrated outputs with substantive commands and domain checks, then obtain actual independent final review. Record local vs remote CI/handoff honestly. v0.5 capabilities remain deferred.
