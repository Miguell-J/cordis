# Completion Policy

A run is complete only when every mandatory gate for its risk/profile is satisfied with current evidence.

## Executable v0.2 predicate

```text
DONE = every planned task has status success
   AND current plan_audit passed
   AND current integration passed
   AND current validation and required validation checks passed
   AND independent current global_audit passed
   AND every required human gate passed
   AND no blocking reports remain
   AND the run is at global_audit (or already done)
```

Baseline `plan_audit`, `integration`, `validation`, and `global_audit` gates always apply, even when a plan's `required_gates` is empty or it has one task. The runtime enforces this minimum rather than inferring that integration or audit is unnecessary.

## Required gate set

The effective set is the sorted union of:

- the four baseline gates;
- `plan.required_gates`;
- all task `required_validation` names;
- `human:task:<task-id>` for each `human_gate_before: true` task;
- `human:risk` when any task or the plan has high/critical risk;
- `human:specification` for the science profile;
- explicit human gates subsequently required by the orchestrator, a task's `needs-human` result, or a review/integration report requesting a human decision.

Plain custom identifiers such as `security` mean named global post-integration validation checks. A passing `ValidationReport` must list them in `checks` and reference the current integration evidence. Task `required_validation` does not define an extra task-local execution engine. `human:<identifier>` denotes a recorded human decision; unsupported gate syntax is rejected.

`check` reports required, satisfied, missing, and human gates, DAG completion, and blocking reasons. `done` is accepted only when that predicate is eligible. The command's exit code is `1` when conditions are absent.

## Evidence and lineage

Successful tasks require registered evidence/artifacts. Integration references all current task results; validation references the current integration; final audit references the current plan and current work gate reports. Reports must declare current `plan_revision` and `work_revision` in metadata.

Plan audit/human receipts apply to their plan revision. Work gates also apply to their work revision. Repair/replan invalidates the corresponding receipts and preserves their historical artifacts. No stale validation authorizes changed work.

Negative reports, `needs-human`, blocking issues, or findings marked blocking or high/critical prevent progress. v0.2 deliberately has no risk-waiver command: repair and revalidate through the explicit smallest applicable loop. A later passing report alone does not clear a recorded blocker.

## Minimum substantive evidence

Software work should include relevant commands and outcomes, changed-file/diff evidence, unresolved warnings, required security/quality checks, and an independent audit disposition.

Scientific work should include the approved human specification, computational implementation/results, applicable parameters/tolerances/seeds/environment/provenance, reproduction instructions, numerical/implementation validation, and independent audit. Separate observed results from scientific interpretation. Computational completion does not approve or establish a scientific theory.

The runtime validates structure, lineage, declared roles, and stored bytes. The operator and independent reviewers remain responsible for substantive evidence quality and truth.

## Prohibited shortcuts

Worker self-report, arbitrary gate booleans, validation before integration, stale reports, ignored findings, nonexistent evidence, forged human approval, or manual snapshot editing cannot substitute for the required workflow.
