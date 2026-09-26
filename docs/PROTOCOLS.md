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

Schemas live in `contracts/` and are loaded by the runtime, including their local cross-references. They are also bundled in the Python wheel. Validation never fetches remote schemas. Plan/task/result/validation/audit contracts retain version `0.1`; new executable `RunState` documents use version `0.3`. Existing v0.2 snapshots require explicit migration before managed execution. The separate execution specification uses `schema_version: "0.3"`.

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

The human response becomes a versioned decision artifact. The runtime records an externally obtained decision through `gate human`; it neither contacts a human nor authenticates the supplied identity. Preserve the actual source, authority, scope, and evidence. Existing user authorization may be recorded when it applies; no actor may fabricate consent.

## 7. Failure triage protocol

Managed classification accepts `local`, `tool`, or `environment` for execution repair; `integration` or `interface` for integration repair; `architecture` or `contract` for planning; and `ambiguous`, `security`, or `safety` for a human decision. Unknown categories are rejected. Scientific ambiguity belongs to the human decision route. Preserve diagnostic evidence and route to the smallest loop that can resolve the failure.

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
- human-supplied equations/specification and computational notebook;
- data source;
- parameter set;
- seed;
- environment/package versions;
- numerical tolerance;
- plots/tables;
- reproduction instructions.

## 12. Versioning

Contracts carry schema versions. Breaking changes require migration notes and should be introduced deliberately rather than by silently changing agent prose.


## 13. Runtime ingestion rules

Schema validation checks document shape. Runtime ingestion additionally checks the current run, stage, declared role, revisions, and registered evidence. Passing `validate` alone does not authorize a transition or approve a report.

Every `AgentResult`, `ValidationReport`, and `AuditReport` ingested into a run must include integer `metadata.plan_revision` and `metadata.work_revision` matching `status`. These are runtime metadata requirements inside the existing v0.1 extension field. Missing or old values produce `REPORT_STALE`.

- A task result must come from the same actor that recorded its start and must match the task owner role. `success` requires evidence, an artifact, and no unresolved issues.
- Integration uses `AgentResult` with `task_id: "integration"` and `agent_role: "integrator"`. Its evidence must cover every current task result; integration must produce an artifact.
- Validation requires the current integration report in `evidence`. A nonempty `checks` list identifies actual checks. Plain custom gate names match these check IDs after integration; task-level `required_validation` adds to the global post-integration validation set.
- Plan audit requires `AuditReport.stage: "plan"` and the current `plan_ref`. Final audit requires `stage: "final"`, the current plan, and current work gate reports in `evidence_reviewed`.
- All references must name artifacts already registered in this run. Ingested report bytes are themselves stored immutably and referenced by the resulting receipt/event.

Validators and auditors cannot use the orchestrator's or a contributor's ID. This is a declared separation-of-duty check within a trusted local operator boundary, not identity authentication. Agent role TOMLs stay outside the kernel.

Any `blocking_issues`, a finding with `blocking: true`, or severity `high`/`critical` forces a nonpassing result even when a report self-labels as approved. Negative/needs-human reports remain blockers until explicit repair/revalidation; a replacement pass cannot erase them. The runtime has no risk acceptance/waiver mechanism. A `needs-human` gate report creates a persistent `human:report:r<digest-prefix>` obligation; repair alone cannot discard that decision.

## 14. Gate names and revisions

Built-in machine gates are `plan_audit`, `integration`, `validation`, and `global_audit`. A plain identifier such as `security` is a custom validation check; `human:release` is a human decision. Identifier segments start with a letter and contain letters, digits, underscores, dots, or hyphens, with a maximum of 128 characters per segment. Unsupported punctuation or non-human colon namespaces are rejected rather than treated as an unknown policy language.

Plan/task risk `high` or `critical` adds `human:risk`; profile `science` adds `human:specification`; `human_gate_before: true` adds `human:task:Tnnn`. Task `required_validation` must contain plain validation check IDs, not built-in or human gate names. A run-wide human gate blocks execution; a task-specific gate blocks its task and final completion.

Plan-audit and human receipts are scoped to a plan revision. Integration, validation, and final-audit receipts are also scoped to the work revision. Local or integration repair advances work revision and invalidates work receipts; installing a new plan advances plan revision and clears task/gate progress. All prior evidence and events remain auditable.

## 15. Event and persistence protocol

Every successful mutation adds an ordered event with `sequence`, `timestamp`, `kind`, `actor`, `reason`, `from_state`, `to_state`, `evidence`, and `details`. Only transition events change stages. Rejected input/policy operations return structured errors without accepting the requested state change. An I/O failure after atomic snapshot replacement can mean the mutation committed but its projection failed; reload and inspect state before retrying.

The authoritative `run.json` embeds the plan and history. `plan.json` and `events.jsonl` are projections rebuilt from a verified snapshot. Evidence is content-addressed and checked on reload. Identical persisted state yields the same sorted ready/blocked tasks and gate/completion evaluation; event timestamps record when changes happened, not hidden eligibility deadlines.

See [Operations](OPERATIONS.md) for command syntax and [v0.3 migration](MIGRATION_V0_3.md) for snapshot compatibility.


## 16. Managed execution and recovery

The execution specification is separate from the plan. Its `schema_version` is `0.3`; `max_workers` bounds concurrency; `commands` maps task IDs to `{argv, timeout_seconds}`. `argv` is a list of literal command arguments. The runtime does not derive executable code from task prose. Treat the specification as trusted operator input.

Attempt records bind task ID, plan/work revision, command, base commit, branch, worktree, phase, outcome evidence, and resulting commit. A settled outcome is not dispatched again during resume. Live attempts prevent revision-changing transitions; a running wave is drained before triage. An interrupted attempt without a reliable receipt is uncertain and requires explicit classification and repair authority.

Integration records bind the ordered task commits and integration workspace to the current revision. Integration failure keeps task outcomes available for scoped repair. Integration success still requires a report carrying current task-result evidence, then independent validation and final audit.

Failure records carry category, code, assumption, fingerprint, evidence, route, analyst attribution, and changed-information/retry authorization. Actor IDs are declarations: the operator must actually obtain the independent analysis they record. Neither an exit code nor the adapter fabricates an independent reviewer or human decision.

## v0.4 profile and package artifacts

Optional `Plan.metadata.domain_profile` contains schema version 0.4, a complete canonical definition and schema-valid software/experiment specification. The definition adds required checks/roles/category origins/human gates. Existing plan/report versions remain 0.1 and RunState remains 0.3. Profiles are explicit adoption; old snapshots are not relabeled.

A `result-package` manifest identifies the current run/profile version, immutable plan reference/revisions, specification digest, current integration reference/commit and registered members with path/category/origin/reference/digest/size. Paths are relative and nontraversing. Integrated members are ordinary Git blobs, not symlinks or arbitrary URLs. `origin: evidence` explicitly denotes external review/provenance bytes.

The independent artifact reviewer's ValidationReport includes check `profile-package`, `metadata.package_ref`, the package and all member references plus current integration lineage. Package registration alone does not pass validation. Stale packages cannot authorize repaired work. Bound human specification receipts reference the current plan snapshot; real external consent remains an operator responsibility.
