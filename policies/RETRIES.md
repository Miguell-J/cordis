# Retry Policy

Retries exist to recover from bounded failures without creating infinite agent loops.

## Rules

1. Never repeat the same failed attempt without changed information, changed implementation, changed hypothesis, changed environment, or changed plan.
2. Prefer the smallest effective repair loop.
3. Track a failure fingerprint so repeated failures are recognized even if wording changes.
4. After two materially similar local failures, invoke `failure-analyst` before another attempt.
5. After three failed attempts on the same architectural assumption, require replan or human escalation.
6. High/critical-risk failures may have stricter limits.
7. Tool/environment failures should be distinguished from logic/design failures.

## Suggested default budgets

- local execution repair: 2 direct retries;
- integration repair: 2 retries;
- plan-level redesign: 2 alternatives before human review when high-impact;
- external/destructive action: no blind retry; inspect outcome first.

Budgets are defaults, not guarantees of autonomy.

## Retry artifact

Each retry records:
- prior failure fingerprint;
- what changed;
- why the next attempt is expected to differ;
- attempt number;
- result.

## Executable v0.3 behavior

The core recognizes explicit categories: `local`, `tool`, and `environment` route to execution; `integration` and `interface` route to integration; `architecture` and `contract` route to planning; `ambiguous`, `security`, and `safety` route to a human decision. Unknown categories are rejected. This is routing of a supplied diagnosis, not automatic reasoning about the failure.

Fingerprints hash normalized category, stable error code, and architectural assumption. Reclassification retains the original fingerprint so it cannot erase repeated failures. Volatile log wording is not the failure identity. Preserve the original diagnostic evidence separately. Counters and failure records remain in authoritative run state across restarts; restarting a dispatcher does not replenish the budget.

For low/medium risk, one prior failure permits the first retry, and two prior failures permit the second only when other conditions pass. Two similar failures require an actual failure-analyst review before another attempt. Three failures on the same assumption require replan. High/critical risk permits only one retry before human review. Changed information and registered evidence are mandatory even when budget remains; an analyst cannot override an exhausted budget merely by approving it.

`execution retry RUN FAILURE --change TEXT` requires a nonempty change description and at least one registered evidence reference not already attached to that failure. Classification uses a distinct `failure-analyst` identity; retry authorization uses the recorded orchestrator. Authorization is a receipt, not dispatch or a replacement for the repair transition.

Managed execution drains live attempts before entering `failure_triage`. Returning to execution requires authorized named repair tasks and evidence; affected descendants become pending and work-dependent gates are invalidated. Integration-only repair preserves successful task outputs but requires fresh integration/validation/audit. Plan repair requires a new plan audit, and a replaced plan invalidates old approvals/results. Prior reports remain recorded.

Recovery reconciles durable attempt receipts. It does not automatically retry an interrupted process with no reliable receipt: the command may already have produced effects. Inspect and classify uncertain outcomes before authorizing changed work. This is resumable execution where outcomes can be established, not an exactly-once guarantee for arbitrary commands or external effects.
