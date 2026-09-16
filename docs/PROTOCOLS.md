# Agent Protocols

This document defines how agents communicate and how work moves through the orchestration system.

## 1. Contract-first communication

Agents should exchange structured artifacts instead of relying on free-form conversational memory.

Canonical artifacts:

- `Plan`
- `Task`
- `AgentResult`
- `ValidationReport`
- `AuditReport`
- `RunState`

Schemas live in `contracts/`.

## 2. Context packet

Every delegated task should receive a minimal context packet containing:

- task ID and run ID;
- goal;
- required inputs;
- relevant prior artifacts;
- constraints;
- allowed tools;
- write scope;
- acceptance criteria;
- risk level;
- expected output shape.

Do not dump the entire run history into every subagent. Context should be sufficient, scoped, and role-specific.

## 3. Agent result protocol

Every agent result should state:

1. status: `success`, `blocked`, `failed`, or `needs-human`;
2. concise summary;
3. outputs/artifacts produced;
4. evidence references;
5. assumptions;
6. unresolved questions;
7. files/resources changed;
8. recommended next action.

A success result does not itself authorize a workflow transition. Gates decide transitions.

## 4. Orchestrator supervision

After each delegated task, the orchestrator checks:

- was the task contract followed?
- were write/tool boundaries respected?
- are expected outputs present?
- is evidence sufficient for the local claim?
- did the task discover new dependencies or risks?

The orchestrator may request bounded correction before escalating to failure triage.

## 5. Independent audit protocol

The auditor receives:

- original goal;
- approved requirements/problem statement;
- selected architecture/approach;
- plan;
- relevant decisions;
- validation evidence;
- unresolved risks.

The auditor should not merely ask whether the plan was executed. It must check whether:

- the plan remained aligned with the goal;
- unnecessary scope/complexity was introduced;
- important alternatives or risks were ignored;
- evidence supports the conclusions;
- required human gates were honored;
- completion criteria are actually satisfied.

## 6. Human gate protocol

When escalation is required, the system should not ask an open-ended question if the decision can be structured.

Provide:

- decision required;
- why autonomy stopped;
- options;
- trade-offs;
- recommendation only when policy allows and the decision is non-normative;
- impact of deferring the decision;
- exact workflow state that will resume after approval.

The human response becomes a versioned decision artifact.

## 7. Failure triage protocol

Classify failures into one of:

- `local_implementation`
- `integration`
- `plan_or_contract`
- `requirements_or_goal`
- `tool_or_environment`
- `security_or_safety`
- `scientific_validity`
- `unknown`

Then route to the smallest loop that can resolve the failure.

## 8. Retry protocol

Retries must include a changed hypothesis, changed input, changed implementation, or changed plan. Repeating the same failed attempt without new information is prohibited.

See `policies/RETRIES.md`.

## 9. Parallel task protocol

Parallel tasks must have:

- no unmet dependencies between them;
- compatible tool/resource use;
- non-conflicting direct write scopes, or isolated workspaces;
- explicit integration ownership.

## 10. Integration protocol

The integrator receives successful task outputs and must verify cross-task assumptions. Integration output is a new artifact; it is not simply the concatenation of worker outputs.

## 11. Evidence protocol

Evidence should be reproducible where practical. Examples:

Software:
- command and exit code;
- test report;
- lint/static analysis;
- diff/commit;
- benchmark;
- runtime trace.

Science:
- derivation/notebook;
- data source;
- parameter set;
- seed;
- environment/package versions;
- numerical tolerance;
- plots/tables;
- reproduction instructions.

## 12. Versioning

Contracts carry schema versions. Breaking changes require migration notes and should be introduced deliberately rather than by silently changing agent prose.
