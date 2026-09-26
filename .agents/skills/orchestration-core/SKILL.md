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

Inspect DAG-ready tasks and verify state/gate eligibility before scheduling. `status.startable` is the eligible subset. v0.3 managed execution launches only an explicitly configured trusted argv specification through an outer adapter, in task worktrees.

Use concurrent execution only when dependencies and isolation permit it.

Workers must follow task contracts. They may not silently widen scope.

### 7. Integration

Delegate integration to `integrator` before global validation. The runtime requires an explicit integration report even for a one-task plan; scale the review to the work while preserving its evidence lineage.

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
- requirements -> extract a computational specification from human-supplied hypotheses, equations, models, and assumptions without changing their meaning;
- architect -> compare computational methods and experiment implementations within that approved meaning;
- worker -> implement symbolic/numerical/simulation/notebook tasks;
- validation -> implementation fidelity, numerical reliability, applicable statistical procedure, provenance, and reproducibility checks.

The human owns the scientific question, hypothesis, mathematics, model, interpretation, and conclusions. Record actual approval of the computational specification (`human:specification`); do not create an autonomous scientific interpretation stage. Escalate a meaningful scientific ambiguity to the human instead of resolving it by silently substituting a different model.

Do not conflate an experiment running successfully with a scientific conclusion being valid.


## Runtime use

Use the CLI described in `docs/OPERATIONS.md` to initialize a run from a schema-valid plan, inspect eligibility, import evidence, record transitions, ingest results/reports, and check completion. A report's schema validity alone is insufficient: current plan/work revision, actor separation, stage, and evidence lineage must also pass.

Capture real commands and their outputs outside the core. Register the files before citing their immutable references. Keep the orchestrator and independent reviewers separate. Local role IDs are declarations, not authentication; do not impersonate a human to satisfy a gate. Prior user consent may be recorded when it actually authorizes the current decision.

Failures return through explicit `failure_triage` and the smallest repair scope. The runtime invalidates stale work gates and descendants. Managed retries require classification, changed information, registered evidence, and remaining budget; repeated similar failures require an actual failure analyst review. Drain live attempts before repair changes stage/revision. Use explicit recovery to reconcile completed receipts; an uncertain missing receipt must not trigger an automatic rerun.

The v0.3 adapter runs bounded concurrent tasks in Git worktrees and integrates separately. Use `execution configure RUN --repository PATH` before tasks start; dispatch with `execution run RUN SPEC` only after stage/gate eligibility. Configuration does not take a specification. Commands are trusted argv vectors with timeouts and bounded captured output; do not infer them from task prose. Scopes are exact files, directory paths ending in `/`, or terminal `/**`.

Worktrees are not a security sandbox and confer no new network/credential authority. Capability/MCP governance is deferred to v0.5; production domain profiles are explicit v0.4 adoption. No provider-specific execution details belong in the kernel. Verified v0.2 manual runs remain compatible; managed execution requires explicit `migrate RUN`, which preserves prior evidence without inventing attempts.


## v0.4 profile discipline

- Adopt canonical profile definitions/specifications explicitly; preserve the immutable plan snapshot and required reviewer roles. Do not weaken the profile during replan.
- Register actual integrated code/data/specification and review evidence separately. Package registration is not approval; cite the package and all children in the independent artifact validation.
- Scientific input changes require fresh actual human approval of the current plan/specification; test fixture declarations cannot stand in for researcher consent. Never insert solvers, product algorithms, provider SDKs or MCP dispatch into the generic kernel.
- Validate integrated outputs with substantive commands and domain checks, then obtain actual independent final review. Record local vs remote CI/handoff honestly. v0.5 capabilities remain deferred.
