# Software Engineering Profile

This profile specializes the generic orchestration kernel for professional software engineering.

## Typical workflow

```text
intake
 -> repository discovery
 -> requirements/constraints
 -> solution alternatives
 -> human gate when needed
 -> architecture decision
 -> task DAG
 -> plan audit
 -> isolated implementation
 -> integration
 -> test/security/quality validation
 -> final audit
 -> PR/release handoff
```

## Discovery should inspect

- repository/module topology;
- build and runtime entry points;
- dependency graph;
- public APIs/contracts;
- database/schema/migrations;
- configuration/secrets boundaries;
- tests and CI;
- deployment topology;
- observability;
- relevant Git history when available;
- known technical debt around the change surface.

## Planning requirements

Plans should explicitly identify:

- files/modules/services affected;
- interface contracts;
- migration/backward compatibility implications;
- test strategy;
- security implications;
- rollout/rollback implications where relevant;
- write scopes for parallel workers;
- integration order.

## Execution

Prefer bounded tasks and independent workspaces for parallel writers.

Do not create technology-specific permanent roles unless recurring workloads justify them. A generic `worker` may be specialized dynamically into backend/database/frontend/infra responsibility through task context.

## Validation matrix

### Tester
- acceptance criteria;
- unit/integration/regression behavior;
- edge cases;
- concurrency/race behavior when relevant;
- performance/load when relevant.

### Security reviewer
- trust boundaries;
- auth/authz;
- injection;
- secret handling;
- network exposure;
- dependency risks;
- privilege;
- data handling.

### Quality reviewer
- architecture and coupling;
- compatibility;
- maintainability;
- observability;
- failure modes;
- unnecessary complexity;
- operational readiness.

## Human gates commonly required

- public API break;
- destructive migration;
- production deployment;
- new infrastructure/vendor dependency;
- significant operational cost;
- broad permission change;
- unresolved security finding;
- business/product trade-off.

## Evidence examples

- exact test commands and exit codes;
- test reports;
- build output;
- diff/commit references;
- static-analysis output;
- benchmark before/after;
- migration dry-run;
- CI run;
- rollout/rollback plan.

## Completion

Software completion means the integrated result—not merely isolated worker branches—has passed configured validation and audit gates.
