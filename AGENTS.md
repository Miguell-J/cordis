# Codex Orchestrator — Repository Operating Rules

This repository defines a reusable multi-agent orchestration system for Codex.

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

A stage may be skipped only when its contract is demonstrably unnecessary for the task risk level.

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
