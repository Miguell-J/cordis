# Migration to v0.3

New runs use RunState `schema_version: "0.3"`, with nullable `execution` bookkeeping. Plan, task, agent result, validation report, and audit report documents remain version `0.1`. The separate trusted execution specification is version `0.3`.

Verified v0.2 snapshots remain readable and usable through the compatible manual control workflow. They are not silently upgraded. Managed execution configuration requires explicit migration. Back up the complete run directory before migration; preserve its evidence and history together.

```bash
uv run codex-orchestrator status RUN
uv run codex-orchestrator migrate RUN \
  --actor-id coordinator --reason 'Upgrade the verified snapshot for v0.3 operation'
uv run codex-orchestrator status RUN
```

Use the run's recorded orchestrator ID. Migration verifies the existing snapshot and evidence, changes its version to `0.3`, sets `execution` to `null`, and records an event. It preserves task outcomes, reports, gate receipts, revisions, and historical evidence. It does not invent past command attempts, branches, process receipts, or commits. Repeating migration on a v0.3 snapshot is rejected.

Migration alone does not make an existing run eligible for managed dispatch. Execution configuration is allowed only once and before any task has started. A run with manual task progress can continue its manual workflow after migration; use a new run for a complete managed execution history.

For a migrated run whose tasks are still pending:

```bash
uv run codex-orchestrator execution configure RUN --repository /absolute/path/to/repository \
  --actor-id coordinator --reason 'Bind the approved clean Git repository'
uv run codex-orchestrator execution scopes RUN
```

Configuration binds a committed Git base and validates write scopes. It takes no execution-specification argument. Supply the specification later to `execution run RUN SPEC`, after normal plan audit, human gates, and execution-stage guards pass. See [Operations](OPERATIONS.md) for the specification and command syntax.

v0.3 uses persistent flock inodes and diagnostic ownership markers on Linux/local filesystems. Never remove `.writer-lock` or `.dispatch-lock`. If a stale `.lock` prevents work, use:

```bash
uv run codex-orchestrator recover-lock RUN \
  --actor-id coordinator --reason 'Recover the provably absent writer owner'
```

Recovery fails closed when owner liveness cannot be established. It records an audited recovery event; it does not authorize dispatch or retry. For interrupted managed attempts use `execution recover RUN`, which reconciles receipts and marks missing outcomes uncertain without rerunning commands.

No automatic downgrade to v0.2 is provided. Keep the backup if an older runtime must inspect an original v0.2 run. Historical [v0.2 validation](VALIDATION_V0_2.md) does not establish v0.3 validation or release readiness.
