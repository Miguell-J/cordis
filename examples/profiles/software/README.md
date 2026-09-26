# Nontrivial software-profile fixture

This disposable project implements a bounded streaming CSV aggregation CLI with a
separate parser, statistics module and transport interface. Four tasks carry explicit
write scopes: parser, accumulator and tests/docs can run concurrently; the CLI depends
on parser and accumulator. Integration is a real Git merge into the common kernel's
integration workspace. Validation executes that integrated product.

`initial/` is the repository baseline. `fixture_worker.py` copies pre-reviewed templates
into assigned scopes. It is a deterministic acceptance fixture, not an agent that reasons
or an implementation of a Codex adapter. `plan.json`, `specification.json` and
`scenario.json` are inputs to the shared profile driver. Reviewer role labels in demo
receipts are illustrative local declarations; development reviewers remain independent.

The product performs grouped count, compensated sum/mean and Welford population
variance. It handles quoted CSV, singletons and empty input, rejects malformed input,
nonfinite numbers, excess magnitude and resource-limit violations, and emits safe JSON
errors. Rows, groups, fields, physical lines and total characters are bounded. Numeric
accuracy is tested for concrete offset and cancellation regressions, not universally
guaranteed. Input is a regular local file; POSIX FIFOs cannot block the CLI open.

The integrated package includes repository discovery, architecture decision, test
strategy, trust-boundary/security review, local CI instructions and PR handoff documents.
Actual local commands and outputs become run evidence. It does not fabricate remote CI,
an external pull request, authenticated reviewer independence or production deployment.
No third-party dependency, database migration, network request or secret is needed.

Run from the repository root using the shared driver described in
`examples/profiles/README.md`. For product-only debugging, copy `initial/` to a disposable
directory and execute `python fixture_worker.py T001` through `T004`, followed by
`python validate.py ci`. Those direct debugging commands do not constitute a completed
orchestration run; only the shared driver enforces plan, integration and audit gates.
