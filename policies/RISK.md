# Risk Policy

Every non-trivial task and transition should have an explicit risk level.

## Levels

### low
Bounded, reversible, local change with strong automated validation and no external side effects.

Examples:
- add a unit test;
- internal refactor with unchanged public behavior;
- documentation change.

### medium
Meaningful code/data/configuration change with wider regression surface but still reversible and testable.

Examples:
- new internal feature;
- database query change without destructive migration;
- dependency upgrade with compatibility impact.

### high
Change may affect external contracts, security, production availability, persistent data, cost, compliance, or scientific conclusions.

Examples:
- public API change;
- authentication/authorization change;
- schema migration;
- new infrastructure dependency;
- performance-sensitive production path;
- interpretation of scientific results.

### critical
Potentially irreversible or organization-impacting operation, destructive data action, privileged external effect, or major safety/security consequence.

Examples:
- destructive production migration;
- credential/permission policy changes;
- deletion or irreversible external action;
- production deployment with broad blast radius.

## Risk escalation factors

Increase risk when any of these apply:
- requirements are ambiguous;
- rollback is uncertain;
- write scope is broad;
- external systems are modified;
- credentials or privileged tools are required;
- data integrity is involved;
- tests are weak or absent;
- multiple repositories/services are coupled;
- the task changes public contracts;
- scientific conclusions depend on fragile assumptions.

## Consequences

Higher risk should imply stronger planning, stricter evidence, more independent validation, smaller write scopes, and more human gates.

## Executable v0.2 behavior

`RunState.risk` is the maximum declared risk across `Plan.risk` and every task's risk, ordered `low < medium < high < critical`. A lower plan-level label cannot suppress a risky task. High/critical effective risk adds mandatory `human:risk` before execution and completion.

Risk classification is supplied by the operator/planner and reviewed independently; the runtime does not infer risk from code, costs, or natural language. Scientific interpretation remains human-owned rather than an autonomous high-risk task. Additional authority boundaries must be encoded as explicit human gates.

Report findings with severity high/critical or `blocking: true` block progress even if the report says pass/approve. This is separate from declared task risk: approving `human:risk` does not waive a later blocking finding. A deliberate risk-acceptance workflow is deferred; v0.2 requires repair and revalidation.
