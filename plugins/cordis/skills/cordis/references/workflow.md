# Runtime workflow

Inspect command help and the current state before acting. Examples below use
`RUN` for the accepted plan's `run_id`, and `PATH` for an operator-chosen local
file. Global options precede subcommands. JSON commands normally exit 0 on
success, 1 for an unmet completion check, and 2 for invalid input/operations.

## Plan and inspect

```bash
cordis schemas
cordis validate plan plan.json
cordis init plan.json --orchestrator coordinator
cordis status RUN
cordis ready RUN
cordis check RUN
```

Create a schema-valid plan with task dependencies, owners, bounded write scopes,
allowed tools, acceptance criteria, risk, and validation. Preserve any adopted
software/science profile and its reviewer roles. Initialization starts at
`start`; use `transition RUN STATE --actor-id ID --reason TEXT` for guarded
transitions. The normal stages include `intake`, `discovery`, `plan`,
`plan_audit`, `execution`, `integration`, `validation`, `global_audit`, and `done`.
Obtain the real independent plan review before recording its report.

## Evidence and gates

```bash
cordis evidence RUN PATH --actor-id ID --actor-role ROLE --reason TEXT
cordis gate report RUN plan_audit review.json --actor-id ID --actor-role auditor --reason TEXT
```

Use the evidence command's returned reference in documents. Check the relevant
canonical contract using `cordis validate KIND FILE`; schema validity alone is
insufficient. Read status for current lineage and references.

Report requirements:

- Plan audit: independent auditor, current plan reference, `stage: "plan"`.
- Task result: executing task actor, registered evidence and success artifact.
- Integration: integrator, all current task result references and integrated
  artifacts; `AgentResult.task_id` is `integration`, even for a single task.
- Validation: independent validator, current integration reference, substantive
  checks performed and results.
- Global audit: independent auditor, current plan and work gate references,
  `stage: "final"`.

All reports carry `metadata.plan_revision` and `metadata.work_revision` matching
status. Use `task result RUN FILE` and `gate report RUN KIND FILE` with the
required actor/reason arguments. `gate human RUN human:NAME` records a decision
already obtained; inspect its help and cite registered approval evidence. It
does not contact or authenticate a human.

## Managed execution and repair

Bind the repository with `execution configure RUN --repository PATH` before
tasks start, using required actor/reason arguments. Review a separate trusted
specification rather than deriving argv from task prose. Dispatch eligible local
commands with `execution run RUN SPEC`; dispatch task-bound provider proposals
with `agents execute RUN SPEC`. Consult command help and the installed runtime's
contracts for the appropriate specification. Integrate successful managed work
through `execution integrate RUN` and register the real integration report.

An uncertain attempt requires explicit `execution recover RUN`, not automatic
re-execution. Drain live attempts before revision changes. Use failure triage and
the smallest affected repair scope; managed retries require classification,
registered evidence, changed information, and remaining policy budget. Repairs
invalidate work gates and descendants: gather fresh validation and audit evidence
for the new revisions. `plan install RUN FILE` changes the plan only at its legal
stage and requires fresh review. Do not weaken profiles or gates to bypass a
failure. Finish only after actual required reviews and `cordis check RUN` pass.
