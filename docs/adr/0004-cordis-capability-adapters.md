# ADR 0004 — Cordis provider and capability boundaries

Status: implemented subset, pending Linux milestone validation and live-provider evaluation.

The v0.4 kernel already validates DAGs, revisions, evidence lineage, gates, retries,
checkpoints and isolated task execution. Those semantics are preserved. Cordis adds
outer adapters rather than replacing the planner/executor/reviewer/verifier workflow.

Actual responsibility boundaries differ from the initial conceptual drawing:

```text
Codex / Claude / operator
          |
Cordis CLI / small MCP facade
          |
application + existing control kernel + evidence store
          |
optional HTTP capability client
          |
MCP One: native transport, registry, router, policy, circuits, telemetry
          |
independently enrolled downstreams

MCP Stack: pinned deployment composition, manifests and scientific adapters
```

The kernel never imports provider or MCP packages. Codex exec JSONL and Claude print
stream-json have separate command construction and normalization. Initial adapters
are explicitly read-only and do not synthesize approval conversations. A provider
completion event never becomes a Cordis gate approval. Dollar-budget enforcement is
advertised only for Claude's documented CLI flag; Codex cost remains unknown.

Provider selection happens before launching a process, considering actual executable
availability, adapter capabilities, explicit preference, permitted providers and
supported budget constraints. No fallback occurs after execution starts. Reliability
ranking based on historical measurements is deferred until comparable data exists.

Catalog entries are verified metadata, not runnable grants. Native MCP, reference
MCP and external CLI tools have distinct support states. Eight capability profiles
are separate from the pinned `software`/`science` production domain profiles. Explicit
manifest layers compose selections without enabling servers. Last-layer server
replacement drops stale grants. Explicit disable wins. One browser is selected.

The MCP facade exposes eight high-level tools. It does not spawn agents, mutate run
state, obtain human approvals, or install packages. Calls require operator enrollment
and exact per-tool grants. Only operator-classified read tools are callable through
the facade. One-shot destructive approval is available only on the local CLI and is
not inferred from downstream annotations or model arguments.

HTTP response streams, arguments, schema pages and process outputs are bounded.
SDK framing, negotiation, cancellation and native result semantics remain official.
No result cache, circuit breaker or retry loop is duplicated in Cordis. Discovery is
fresh (`cache=None`); the bundled offline catalog changes on package update. Remote
schema references are rejected; all remote results remain untrusted evidence.

The existing managed execution adapter remains Linux/POSIX. New discovery/provider
and MCP paths are tested on Windows; managed mutations return a typed platform error.
Worktrees, MCP and CLI tool lists do not provide OS isolation. Use the client sandbox
and operator-managed containment for execution. Full Windows managed leases and a
bidirectional approval adapter require a separate implementation and review.

Public distribution is `cordis`, with the temporary `codex-orchestrator` command and
old Python import identity preserved. Existing schema IDs, hashes, run directories
and stored document versions are unchanged. The local checkout directory and Git
remote are preserved; historical validation records are not relabeled.
