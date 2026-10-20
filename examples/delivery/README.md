# Controlled software delivery example

Run from the Cordis repository with the installed project environment:

```bash
.venv/bin/python examples/delivery/run.py --output-dir /tmp/cordis-delivery-demo
```

Choose a fresh output directory. The example preserves its real local Git fixture,
managed run store, test evidence and sanitized dashboard export for inspection.
It launches a controlled Codex CLI process, with no live model/account calls or
provider charges. The provider command still requests the read-only sandbox.
All reviewer declarations are explicitly named fixtures; this example does not
supply actual independent review or human approval for a real project.

The fixture starts with `VALUE = 0`. Its real assertion fails before execution.
The controlled provider emits a JSON text patch; Cordis checks the file's prior
SHA-256, applies the change in its managed worktree and executes the frozen
operator command. A canonical receipt preserves the raw patch, attempt identity,
actual test result and digests. Source `main` remains at its original HEAD until
the existing isolated integration, fixture validation and fixture final audit
have passed. Explicit publication then fast forwards fixture `main` to the
reviewed integration commit. The final completion check succeeds.

The output directory contains:

- `repository/`: the fixture source checkout, still on `main`.
- `runs/delivery-demo/`: actual managed attempts, evidence and gate records.
- `actual-before-test.json` and `actual-integrated-test.txt`: actual subprocess evidence.
- `export/snapshot.json`: bounded metadata for the MCP Stack dashboard.

Only `export/` should be configured as Stack's `dashboard.cordis_snapshot_dir`.
The run store contains raw provider/test output and is not a dashboard mount.

For real software work, create the plan and obtain genuine independent reviews
through the documented run workflow. An agent task enables delivery with this
additional operator-owned specification:

```json
{
  "delivery": {
    "schema_version": "1",
    "max_files": 4,
    "max_patch_bytes": 4096,
    "verification": [
      {"argv": ["python", "-B", "-m", "pytest", "-q"], "timeout_seconds": 120}
    ]
  }
}
```

The existing `output` must name an exact task output within its write scope;
it receives the delivery receipt. The model cannot change the verification argv
or scope. Providers propose create/update/delete operations for non-executable
UTF-8 text files. Digests, duplicate/prefix paths, symlinks, hardlinks, NUL bytes,
Git metadata and actual workspace changes are checked. Worktrees are an
integration boundary, not an operating system sandbox for trusted test commands.

After actual current validation/final audit and required human gates pass, the
operator explicitly publishes the reviewed commit:

```bash
cordis --runs-dir RUNS delivery publish RUN \
  --repository REPOSITORY --expected-head ORIGINAL_HEAD --expected-branch main \
  --actor-id ORCHESTRATOR --reason 'Publish the independently reviewed change'
```

Publication requires the configured clean repository and exact original HEAD and
operator-selected existing branch. It never pushes or resolves a fresh merge.
An interrupted publication requires inspection and an explicit `--recover`; this
reconciles actual source HEAD and never silently replays an uncertain operation.
Failed verification preserves bounded actual exit/output diagnostics in the
supervisor outcome for failure triage. Success receipts remain unvalidated
proposals until the independent workflow gates accept the integrated work.
