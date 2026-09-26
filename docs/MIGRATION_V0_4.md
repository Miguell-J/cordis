# Adopting v0.4 domain profiles

The package is version 0.4.0. RunState remains schema 0.3, the execution specification remains 0.3, and plan/task/report contracts remain 0.1. Five new schemas use production profile version 0.4. Existing unbound plans/runs retain their behavior; this is explicit adoption, not silent migration.

## Prepare a plan

```bash
uv run codex-orchestrator profiles show software
uv run codex-orchestrator profiles prepare software plan.json specification.json > prepared-plan.json
uv run codex-orchestrator validate plan prepared-plan.json
uv run codex-orchestrator init prepared-plan.json --profile software --orchestrator coordinator
```

Use `science` and an `experiment-spec` document for computational experiments. The selected run profile must match the pinned definition. Preparation emits a plan; it does not create a run or grant approval. Preserve the canonical JSON encoding of the specification as `specification.json` in the committed project so its bytes match the pinned digest.

For an existing run, install a prepared replacement only through the normal planning/repair path. This increments plan revision and invalidates prior task/report/human receipts. A bound profile cannot be removed or replaced with a weaker definition during replanning. Use a separate run for a different profile or goal. Existing v0.2 runs still require v0.3 migration before managed execution.

## Validate and package

Definitions add mandatory checks automatically; empty `required_gates` cannot remove them. Each named check requires its declared reviewer role, independent of workers/orchestrator. Software requires functional, regression, security, quality and CI checks; science requires fidelity, numerical, reproducibility, benchmark and result-integrity checks. Both require `profile-package` and all baseline gates.

After the managed integration succeeds, register actual files using `evidence --kind artifact` and construct a `result-package` manifest using their returned references/digests/sizes. Integrated outputs must match the current Git commit. Review evidence has explicit `origin: evidence`; it must not be presented as committed implementation data.

```bash
uv run codex-orchestrator profiles package RUN package.json \
  --actor-id recorder --actor-role recorder --reason 'Preserve current result package'
uv run codex-orchestrator profiles verify RUN artifacts/PACKAGE_DIGEST.blob
```

`package` requires the validation stage and registers bytes without passing a gate. The artifact reviewer's validation report includes `profile-package`, `metadata.package_ref`, the package/member references and current integration report. Any work repair makes old package revisions unusable; package and review the repaired integration again.

## Human specification and examples

Scientific authorization must be actually obtained. A bound `human:specification` receipt must cite the current `plan_ref`, which contains the exact specification. Actor IDs remain trusted local declarations, not authentication.

```bash
uv run python examples/profiles/run.py software --runs-dir /tmp/software-profile-runs
uv run python examples/profiles/run.py science --runs-dir /tmp/science-profile-runs --approval approval.json
```

The science [README](../examples/profiles/science/README.md) explains its proposed reference computation. The shared driver requires an authorization object with `decision: "approved"`, `actor_id`, `source` and `specification_sha256` (SHA-256 of the runtime's canonical JSON encoding). Recording such an object is permitted only after the human actually approves that content. Do not use a controlled-test authorization as researcher consent.

Both examples materialize reviewed implementations from fixture templates, execute actual commands and validate integrated outputs. They demonstrate control/evidence behavior, not autonomous model reasoning. Their reviewer identities are illustrative declarations; real independent development reviews are recorded separately.

MCP capability enforcement, full provider adapters, remote GitHub orchestration, artifact federation and deployment remain future milestones.
