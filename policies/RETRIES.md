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
