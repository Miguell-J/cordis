# Completion Policy

A run is complete only when every mandatory gate for its risk/profile is satisfied.

## Canonical predicate

```text
DONE = goal/plan satisfied
   AND required execution tasks complete
   AND integration complete when applicable
   AND validation gates passed
   AND independent audit passed
   AND mandatory human gates satisfied
   AND blocking risks resolved or explicitly accepted
```

## Minimum completion evidence

Software work should normally include:
- changed-file/diff evidence;
- relevant test commands and outcomes;
- unresolved warning/risk list;
- security/quality evidence when required;
- audit disposition.

Scientific work should normally include:
- exact method/derivation/experiment artifact;
- parameters, tolerances, seeds, environment, and data provenance as applicable;
- reproduction instructions;
- validation of numerical/mathematical assumptions;
- explicit distinction between observed result and scientific interpretation;
- audit disposition.

## Prohibited shortcuts

The following are not sufficient for completion:
- a worker saying "done";
- one successful local test when broader validation is required;
- validation before integration of parallel outputs;
- unresolved mandatory human gates;
- ignored high/critical findings;
- missing evidence for a claimed property.
