# Scientific profile fixture

This is a bounded computational demonstration, not a new research claim. The proposed
specification is a dimensionless harmonic oscillator with an analytic reference. It requires
an actual human specification approval receipt before execution. The researcher owns the
model, hypothesis, meaning and conclusions. No script creates that approval.

The managed DAG generates reviewed RK4/velocity-Verlet source, then records trajectories
and development timings in independent worktrees, then derives tables, metrics and SVG
figures from those records. There are 18 configurations and 36 baseline/seeded-perturbed
trajectories. Each timed configuration has one warmup and five measurements.

The validators independently check the recurrence, analytic-reference error, energy drift,
refinement order, sensitivity, provenance, timing sample summaries, table contents, and the
actual rendered SVG coordinates. Fresh reproduction uses a separate matrix-polynomial
RK4 and kick/drift/kick Verlet implementation and checks every time sample. Timing values
and hardware metadata are deliberately excluded from reproducibility equality.

Use the common profile runner described in the repository's profile operations guide.
`scenario.json` specifies exact trusted commands, scopes and required reviewers; it is not
an intelligent adapter. Reviewer role labels are local declarations. Actual independent
review is still required for milestone acceptance and research use.

All computation uses Python's standard library. The source and parameter hashes are
recorded, along with the task checkout commit and environment. The profile results package
adds final integrated commit, immutable evidence and run lineage. Keep raw CSV, JSON
measurements and SVGs together: each SVG embeds the exact plotted data as metadata.

Timings describe one development environment, include allocation and numerical steps,
and exclude data/plot I/O. These methods have different error orders, so the timing table
does not claim equivalent accuracy or scientific/production performance superiority.

Direct `tasks.py` calls are fixture internals intended for tests and managed worktrees;
they are not a substitute for runtime gates, lineage or human approval.

To inspect the immutable specification digest from the repository checkout:

```bash
uv run python -c 'import hashlib; from pathlib import Path; from codex_orchestrator.core.contracts import canonical_json, read_json; print(hashlib.sha256(canonical_json(read_json(Path("examples/profiles/science/specification.json")))).hexdigest())'
```

After actual approval of that exact content, the external authorization packet has
`decision: "approved"`, the human's `actor_id`, an inspectable `source`, and that
`specification_sha256`. An agent-written test packet is not researcher consent.

```bash
uv run python examples/profiles/run.py science --runs-dir /tmp/science-profile-runs --approval approval.json
```

The driver rejects absent or mismatched authorization before creating/executing a run.
Its illustrative reviewer IDs demonstrate protocol enforcement; actual independent
reviews are still needed for research use. See [migration](../../../docs/MIGRATION_V0_4.md).

For actual acceptance with external reviews, use `--plan-review plan-review.json --await-independent-review` in addition to the real human authorization. The plan packet binds the canonical checked-in plan/specification template and identifies the actual auditor/source; it does not authenticate that identity. The driver stops in validation before profile-package/final audit/completion. Record actual current role-specific review reports through the CLI before resuming; see [Operations](../../../docs/OPERATIONS.md#actual-review-boundary-in-profile-examples).
