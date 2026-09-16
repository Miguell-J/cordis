# Orchestration Core Skill

Use this skill for non-trivial tasks that benefit from multiple agents, explicit planning, validation, or audit.

## Objective

Coordinate work through a disciplined loop:

`discover -> plan -> audit -> execute -> integrate -> validate -> audit -> complete`

Use the smallest sufficient workflow for the task risk and complexity.

## Operating procedure

### 1. Intake

Restate the goal, identify constraints, and assign an initial risk level.

If the task is trivial and low-risk, a full multi-agent workflow is unnecessary. Otherwise continue.

### 2. Discovery

Delegate read-only exploration to `explorer`.

Expected output:
- current-state map;
- relevant files/systems/resources;
- unknowns;
- risks;
- likely change surface.

### 3. Architecture / options

Use `architect` when the solution is not obvious or when meaningful trade-offs exist.

Require explicit alternatives and trade-offs rather than premature implementation.

Escalate to a human when the choice is normative, business-driven, irreversible, scientifically interpretive, or outside configured risk authority.

### 4. Planning

Delegate to `planner`.

Require:
- task DAG;
- dependencies;
- role owner per task;
- write scopes;
- allowed tools;
- constraints;
- acceptance criteria;
- risk;
- required validation.

### 5. Plan audit

Ask `auditor` to check goal alignment, missing risks, unnecessary complexity, invalid assumptions, and human-gate requirements.

Do not execute a rejected plan.

### 6. Execution

Schedule ready tasks.

Use concurrent execution only when dependencies and isolation permit it.

Workers must follow task contracts. They may not silently widen scope.

### 7. Integration

When multiple execution outputs exist, delegate integration to `integrator` before global validation.

### 8. Validation

Select appropriate independent validators:
- `tester`
- `security-reviewer`
- `quality-reviewer`

Run independent validators concurrently when possible.

Require evidence for every pass/fail claim.

### 9. Failure triage

If any required validation fails, delegate classification to `failure-analyst`.

Route:
- local implementation -> affected worker task;
- integration -> integrator/affected workers;
- plan or contract -> planner/architect;
- ambiguous requirement -> human;
- security/safety -> human or planning according to policy;
- repeated same failure -> escalate according to retry policy.

Never repeat an identical failed attempt without changed information.

### 10. Final audit

Ask `auditor` to independently evaluate:
- original goal;
- approved plan;
- actual changes/results;
- validation evidence;
- remaining risks;
- human decisions.

### 11. Completion

Declare completion only if `policies/COMPLETION.md` is satisfied.

## Dynamic orchestration rules

Use sequential orchestration when outputs are dependencies.

Use concurrent orchestration for independent analyses or isolated work.

Use mediated multi-agent discussion when specialist disagreement improves the decision.

Use handoff when discovery determines ownership.

Use dynamic manager-driven planning when the path is not known in advance. Maintain a living plan and re-evaluate it after major evidence changes.

## Context discipline

Do not broadcast all context to all agents. Provide task-scoped context packets and route only relevant artifacts between roles.

## Tool discipline

Follow least privilege. MCP/tool availability should be role- and task-specific. Never grant destructive or external-write capabilities merely for convenience.

## Evidence discipline

Prefer inspectable outputs over prose assurance. Capture commands, test results, diffs, benchmarks, provenance, seeds, citations, or equivalent evidence as appropriate.

## Scientific mode

For scientific work, reinterpret:
- requirements -> problem statement/hypotheses;
- architect -> method/experiment alternatives;
- worker -> symbolic/numerical/simulation/notebook worker;
- validation -> mathematical, numerical, statistical, source, and reproducibility checks.

Do not conflate an experiment running successfully with a scientific conclusion being valid.
