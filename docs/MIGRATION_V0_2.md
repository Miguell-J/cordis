# Migration to v0.2

v0.1 was a documentary foundation. v0.2 adds a local executable control runtime,
not an automatic Codex adapter. Install with Python 3.12+ and `uv sync --locked`.
The validated filesystem target is Linux with atomic rename and directory fsync.

## Contract versions

| Contract | Version | Change |
| --- | --- | --- |
| Plan | 0.1 | Schema unchanged; runtime checks graph relationships and gate identifiers |
| Task | 0.1 | Schema unchanged; dependencies, owner role and human gates are enforced |
| AgentResult | 0.1 | Schema unchanged; ingestion requires current revision metadata and evidence |
| ValidationReport | 0.1 | Schema unchanged; ingestion checks stage, independent identity and evidence lineage |
| AuditReport | 0.1 | Schema unchanged; independent actor is recorded in the receipt/event |
| RunState | **0.2** | Breaking replacement with explicit profile, timestamps, status, embedded plan, revisions, actors, receipts, evidence registry and event history |

The field `state` is the current state; `status` summarizes it. Task progress lives
in `task_status`, with contracts in the embedded `plan.tasks`. Transition history
is the subset of `history` whose `kind` is `transition`; `status` exposes it directly.

There is deliberately no automatic migration of a foundation-era RunState.
Its missing actor/evidence/history data cannot be reconstructed honestly. Archive
the old state, initialize a new run from the existing plan, and submit actual
evidence and externally obtained reviews. Never infer past approvals from a
`completed_gates` string or an agent's claim.

## Existing plans and reports

An empty `required_gates` does not waive baseline review. Every run requires
`plan_audit`, `integration`, `validation`, and `global_audit`. Other plain gate
identifiers name global post-integration validation checks. Human gates use
`human:<identifier>`. Task `required_validation` contributes plain check names.
Unsupported identifiers fail explicitly.

Every submitted result/review requires the existing metadata extension:

```json
{"metadata":{"plan_revision":1,"work_revision":0}}
```

Use the current values from `status`. A schema-valid v0.1 report without those
fields still passes structural validation but is rejected for runtime ingestion
with `REPORT_STALE`. This is an intentional strengthening of operational policy,
not a silent change to the five document schemas.

Evidence strings now refer to files imported into this run, such as
`evidence/<sha256>.blob`. URLs, arbitrary external paths and unsupported prose
references do not establish a gate. Integration uses an AgentResult with
`task_id: "integration"` and references all current task results. Review the
lineage requirements in [Operations](OPERATIONS.md).

## Scope and authority

Actor IDs are supplied by the trusted local operator. Their separation is checked
but their identity is not authenticated. Obtain real human decisions and
independent reviews externally; fixture actors are not proof of independence.
Existing user authorization can be recorded when it covers the actual decision.

`allowed_tools` remains the provider-neutral capability declaration. v0.2 does not
resolve it or execute tools. Keep existing Codex role definitions outside the
kernel. MCP-One/MCP-Stack, worktrees, automatic retries and agent dispatch remain
outside this migration.
