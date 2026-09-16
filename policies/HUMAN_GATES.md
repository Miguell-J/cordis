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
