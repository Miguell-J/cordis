# ADR 0001: a small local orchestration control core

Date: 2026-09-20. Status: accepted for v0.2.

## Context

The foundation supplied six JSON Schemas and control policies, but no executable
state, transitions or persistence. The runtime must preserve independent audit,
human authority and evidence-first completion without becoming an intelligent
agent or binding the kernel to a model provider.

## Decision

Use Python 3.12+, standard-library argparse and typed JSON records. Use
`jsonschema` Draft 2020-12 with a preloaded `referencing.Registry`; never retrieve
schemas over the network. The optional small RFC 3339 validator makes the
schema's `date-time` format genuinely enforceable. Reference resolution follows
the [official jsonschema documentation](https://python-jsonschema.readthedocs.io/en/stable/referencing/).

Keep canonical contracts in `contracts/` and bundle those files in the wheel.
Keep Plan/Task/Result/Review schemas at 0.1 and evolve RunState explicitly to 0.2.
Python types describe records; schemas validate structure; pure operational
functions validate graph, state, authority, revision and evidence relationships.

One application service joins the core and a filesystem store. CLI commands parse
and serialize JSON without embedding critical policy. Provider adapters may call
these operations later; the kernel imports no provider SDK, HTTP framework or
external process runner. `Task.allowed_tools` preserves an abstract capability
boundary without implementing the v0.5 registry.

`run.json` is the sole authoritative atomic snapshot, containing the accepted plan
and ordered events. `plan.json` and `events.jsonl` are derived projections. Use a
per-run exclusive lock, fsync and atomic rename; fail on an existing lock instead
of stealing it. Store copied artifacts by SHA-256 and verify them on reload.
Limit JSON/snapshot/artifact bytes to 16 MiB and reject an oversized commit before
replacing the prior snapshot. This avoids a database and a multi-file transaction
protocol for a small local runtime.

Enforce baseline plan audit, integration, validation and final audit even for a
single-task run. Derive additional validation and human gates from contracts,
risk and profile. Receipts bind to plan/work revisions and exact upstream artifact
references. Work repair invalidates downstream receipts; replacement plans reset
task outcomes and approvals. Negative reports remain blockers until an explicit
repair cycle. A `needs-human` report also creates a human gate that repair cannot
erase.

Record actor IDs and require reviewer/contributor/orchestrator separation, while
documenting that identities are trusted operator claims. Require human approval
of the scientific computational specification, not machine ownership of its
interpretation or conclusions. Report findings marked high/critical or blocking
fail closed; risk-waiver semantics remain deferred.

## Alternatives and consequences

- A database/event-sourcing service would offer stronger multi-user transactions
  but introduce deployment and replay complexity beyond this milestone.
- Storing the accepted plan/history only in separate mutable files could leave a
  partially committed run; embedding them provides one commit point.
- Custom schema validation would duplicate existing contracts; the maintained
  validator and local reference registry preserve their authority.
- Authenticating actors or signing evidence would strengthen trust but requires
  external identity/key management. This milestone is explicitly local/trusted.
- Automatically executing commands or dispatching Codex would couple state
  control to execution. This is intentionally left to future adapters.

Reads verify registered evidence and rewrite projections; this favors correctness
over large-run throughput. A storage error after atomic snapshot replacement may
mean the mutation committed but its projection did not. Reload and inspect state
before retrying. Stale locks require manual inspection. No distributed storage,
automatic recovery, retry scheduling, write isolation or capability resolver is
implemented by this ADR.
