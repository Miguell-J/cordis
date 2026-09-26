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

## Executable v0.4 contract

Adopt the canonical software definition with `profiles prepare software PLAN SPEC`. The `software-spec` schema captures discovery context, interfaces/dependencies, acceptance criteria, tests, security, migration/rollout and CI/PR handoff. Definitions are pinned in immutable plan evidence, not looked up anew from a mutable role prompt.

Mandatory checks: `functional`/`regression`/`ci` by `tester`, `security` by `security-reviewer`, `quality` by `quality-reviewer`, and `profile-package` by `artifact-reviewer`. All reviewers remain independent of contributors. Actual local CI evidence must be labeled local; it does not prove a remote CI run or a published PR. PR integration in v0.4 is a reviewable handoff, not a GitHub workflow adapter.

The package requires integrated code/specification plus registered discovery, architecture, test strategy, security, CI, PR handoff, validation and environment evidence. See [migration](MIGRATION_V0_4.md) and the [CSV project fixture](../examples/profiles/software/README.md). Generic kernel stages and completion gates are unchanged.
