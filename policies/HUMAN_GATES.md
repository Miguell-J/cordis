# Human Gate Policy

Human gates are required when autonomous continuation would cross a normative, ambiguous, high-impact, irreversible, or authority-sensitive boundary.

## Mandatory human-gate triggers

- ambiguous or contradictory requirements;
- business/product trade-offs not encoded in policy;
- public API/contract changes with downstream impact;
- destructive data operations;
- production deployment or irreversible external actions;
- material credential/permission changes;
- introduction of major infrastructure or vendor dependencies;
- repeated architectural failure beyond retry budget;
- unresolved high/critical security findings;
- scientific hypothesis selection, interpretation changes, or claims that exceed the available evidence;
- actions whose cost/blast radius exceeds configured autonomy limits.

## Gate packet

A human gate should present:

1. decision required;
2. why autonomy stopped;
3. relevant evidence;
4. options and trade-offs;
5. consequences of deferring;
6. exact state that resumes after the decision.

Human decisions should be recorded as evidence artifacts.

## Avoid unnecessary interruption

Do not escalate ordinary local implementation defects, routine test fixes, or reversible low-risk corrections unless retry or risk policy requires it.

## Executable v0.2 mapping

The runtime automatically requires `human:risk` for the maximum risk across the plan and all tasks when that risk is high/critical. The science profile requires `human:specification`, meaning approval of the computational specification supplied/extracted from the researcher's instructions. It does not delegate scientific interpretation to the runtime or require the system to invent a conclusion for human approval.

A task with `human_gate_before: true` requires `human:task:<task-id>` before that task can start. Additional plan gates use `human:<identifier>`; the orchestrator can add an explicit gate with `gate require` and evidence. Run-wide human gates block execution; task-specific gates block the affected task. All required human gates block completion while missing or denied.

The runtime does not infer ambiguity, cost, scientific meaning, or permission boundaries from prose. The real orchestrator must identify those triggers, encode the gate, and obtain the decision externally. `waiting_for_human` records which gates are pending and where to resume.

`gate human` records the actual externally obtained response and evidence under a human identity distinct from the orchestrator and contributors. These local identities are not authentication. Never fabricate approval or assume that elapsed time, a tool's availability, or an agent-written file represents consent. Prior user authorization may be recorded if it covers the current scope and plan revision.

Human receipts apply to the current plan revision. Replacing a plan requires new applicable decisions; work-only repair within the unchanged approved plan does not itself invalidate them. Unresolved high/critical findings still require repair/revalidation; v0.2 has no human risk-waiver command.

A gate report with `needs-human` creates `human:report:r<digest-prefix>`. The obligation survives repair and requires an explicit human receipt. Task results with `needs-human` similarly require their task-specific human gate.
