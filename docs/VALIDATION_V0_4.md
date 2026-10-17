# v0.4 implementation and acceptance evidence

Validation date: 2026-09-26. Local environment: Python 3.14.3, Git, Linux. Package version: 0.4.0. This report distinguishes executable fixture validation from a real researcher-approved experiment and from remote CI/release status.

## Delivered architecture

The existing state machine, DAG, managed executor, Git integration, retry policy and evidence store are shared by both domains. Five new contracts define canonical profile policies, software inputs, experiment inputs, pinned bindings and result packages. `profiles/service.py` prepares plans and validates/registers packages. `core/packages.py` evaluates generic pinned roles, categories, identity/revision/digest rules; it contains no product algorithms, equations, solvers or providers.

Core gates include bound checks and reviewer roles. Scientific approval must cite the current immutable plan/specification. Replanning cannot remove an adopted profile. Integrated package files must be ordinary Git blobs at the current successful integration, match registered bytes/digests/sizes, and use safe relative paths. Registration is not approval: a separate artifact review report must cite the manifest and every member. Existing unbound runs remain compatible.

Principal changes: `contracts/{profile-definition,software-spec,experiment-spec,profile-binding,result-package}.schema.json`, `core/packages.py`, `profiles/service.py`, application/CLI/storage/gate/report guards, two domain fixture projects, shared CLI driver, regression/tamper tests, ADR 0003, migration and operational docs. No runtime dependency was added. RunState/execution schema remains 0.3 and plan/report contracts remain 0.1.

## Executed checks

The local uv binary was `/home/miguel/sciproj/mcp-stack/.venv/bin/uv`, using its existing local cache. This is a development tool path, not a runtime integration with MCP-Stack.

```bash
uv lock --offline --cache-dir /home/miguel/sciproj/mcp-stack/.uv-cache
uv sync --locked --offline --cache-dir /home/miguel/sciproj/mcp-stack/.uv-cache
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/mypy
.venv/bin/codex-orchestrator schemas
.venv/bin/codex-orchestrator --version
.venv/bin/pytest -q --junitxml=.runs/v04-validation-final/pytest.xml
uv build --offline --cache-dir /home/miguel/sciproj/mcp-stack/.uv-cache
```

Results: **287 tests passed in 107.60 seconds**, with no skips; Ruff and formatting passed; strict mypy passed for 26 source files; all 12 canonical schemas passed; CLI version was 0.4.0; wheel and sdist built. The JUnit artifact is local ignored execution evidence, not a committed fixture.

The suite includes current-lineage package rejection after real targeted repair, old bytes relabeled under a new integration, Git symlinks, malformed/traversing/Unicode paths, duplicate references, missing categories, wrong origins, substituted specifications, missing package citations, wrong reviewer roles, forbidden profile downgrade, absent/stale scientific approval and rejected initialization without consuming the run ID. Existing orchestration/recovery tests also passed.

Independent review reproduced three actual defects: rejected profile initialization left a partial directory; a lone Unicode surrogate escaped the CLI's explicit error mapping; and floating-point cancellation produced an incorrect public CSV mean despite a correct compensated sum. All were corrected and regression-tested, including a test that restores the mean defect and requires validation failure. Git path lookup uses literal pathspecs. Independent plan, integration/security and regression reviews were performed; example role labels do not represent those reviews.

## Software end-to-end and standalone wheel

```bash
.venv/bin/python examples/profiles/run.py software \
  --runs-dir .runs/v04-software-acceptance --run-id v04-software-acceptance
uv venv /tmp/codex-orchestrator-wheel-v04
uv pip install --python /tmp/codex-orchestrator-wheel-v04/bin/python \
  dist/codex_orchestrator-0.4.0-py3-none-any.whl --offline
# Executed from /tmp, outside the source checkout:
/tmp/codex-orchestrator-wheel-v04/bin/codex-orchestrator schemas
/tmp/codex-orchestrator-wheel-v04/bin/codex-orchestrator profiles show science
/tmp/codex-orchestrator-wheel-v04/bin/python \
  /home/miguel/sciproj/codex-orchestrator/examples/profiles/run.py software \
  --runs-dir /home/miguel/sciproj/codex-orchestrator/.runs/v04-final-wheel-software \
  --run-id v04-final-wheel-software
```

The non-trivial CSV project implements bounded streaming parsing, grouped compensated sums/means and Welford population variances and an explicit-error CLI. Four isolated tasks complete through the same kernel. Integrated validation runs functional/regression/security checks, AST/compile quality checks and an accurately labeled local CI command. Discovery, architecture, test strategy, security and PR handoff artifacts accompany code and actual command evidence.

The initial source example completed with 18 artifacts. The final standalone-wheel example additionally includes the validator source and completed with **19 artifacts**, five actual validators, all required gates and fresh-process reload/verification. Its integration commit was `558f1b62f1a5869e74d8d2292d3112ae8491321e`; report: `.runs/v04-final-wheel-software/v04-final-wheel-software-report.json`. These are disposable project commits, not commits in this repository. Invalid early completion and missing final audit were rejected. The wheel loaded bundled schemas and canonical definitions without the source package.

## Scientific controlled end-to-end

```bash
.venv/bin/pytest -q tests/unit/test_science_profile_project.py
.venv/bin/pytest -q tests/integration/test_science_profile_controlled.py
```

The proposed fixture preserves a dimensionless harmonic oscillator, initial state `(1,0)`, interval `[0,10]`, frequencies `0.5/1/2`, steps `0.1/0.05/0.025`, RK4 and velocity Verlet, seed 4217, one warmup and five timings per configuration. Numerical algorithms are exclusively outside the kernel.

Controlled tests execute four tasks through the shared CLI, produce 18 configurations, 36 baseline/perturbed trajectories and **8,436 recorded samples**, raw CSV/JSON, summaries, numerical metrics, three data-derived SVG figures, timing distributions, source and environment artifacts. Independent recurrence-based reproduction checks every sample within `1e-11`; fidelity, refinement, energy drift, sensitivity, benchmark and rendered SVG geometry are checked. Timing/hardware fields are deliberately excluded from deterministic reproduction. Comparisons are observations at fixed inputs/steps, not equal-accuracy speed claims or scientific conclusions. Tampering with source, data, numerical metrics, timing samples and rendered figures is detected.

The controlled test authorization is explicitly a fixture, **not actual researcher consent**. The driver rejects missing or mismatched authorization before execution. At the initial validation, real scientific acceptance was pending the human decision. Actual approval and execution were obtained in the follow-up below; controlled receipts remain distinct from that approval.

## Definition of Done and remaining boundary

| Requirement | Current evidence |
| --- | --- |
| Shared domain-generic kernel | Both fixtures execute the same CLI, stages, DAG, executor, integration and completion gates |
| Non-trivial software completion | Source and installed-wheel runs completed; functional/security/quality/local CI/PR handoff evidence preserved |
| Scientific reproducible code/data/figures/metrics/benchmark | Controlled fixture tests and shared-kernel E2E passed; independent numerical/data/figure checks and tamper tests passed |
| Human-owned specification and interpretation | Ownership encoded in schema/docs; exact-plan approval and absence/staleness guards enforced; actual approval of the proposed specification is recorded in the follow-up below |
| Real human-specified experiment completion | Actual approved run completed with independent result review and final audit; all current gates satisfied |

The executable implementation is validated locally. At the initial validation, the complete v0.4 milestone was not claimed fulfilled, because controlled consent cannot substitute for the human-approved experiment requirement. See the later actual-acceptance status below. Remote CI and publication status must be verified separately; no tag/release is implied.

## Known limitations and deferred work

Linux/local filesystem and trusted argv/role declarations remain. Worktrees are not security sandboxes; hashes are not signatures or proof of truthful execution; artifact categories require substantive review. Packages require retained Git objects and bounded local files (16 MiB each), not remote artifact federation. Definitions are canonical closed contracts; a new version needs reviewed schema changes retaining compatibility. Examples materialize reviewed templates rather than reasoning agents. CI/PR handoff is local evidence, not a GitHub workflow adapter. Full provider adapters, MCP/capability governance, signed identity, distributed execution, deployment and scientific interpretation are deferred. No v0.5 implementation was introduced.

The legacy manual CLI example was also executed with `.venv/bin/python examples/software/run.py --runs-dir .runs/v04-legacy --run-id v04-legacy`: completed, two tasks, three arithmetic checks, fresh reload, and deliberate rejection of illegal transition, missing gates and premature completion. The final wheel software run above was repeated after the cancellation-mean correction; prior acceptance does not substitute for this result.


## Actual human-approved acceptance — 2026-09-27

The user explicitly approved the linked computational specification with “confirmo, pode seguir” in the current Codex conversation. The recorded actor is human-user, not a controlled-test human. Canonical specification SHA-256 is `57634ab28a2b906b48872f143b1a9639dfbd860ebf0086a9fbe49ec527efaf35`. Approval is a local external declaration; neither the conversation transcription nor role IDs constitute cryptographic identity.

Independent read-only agent `/root/science_plan_audit` approved the bounded plan/specification and the real-review boundary. The example driver now supports an optional external plan-review packet and pauses at validation before illustrative package/final approval. Default examples keep their documented fixture behavior. Raw plan/spec digests bind the checked-in templates; the actual run receipt cites the current immutable prepared plan and the registered external review. No canonical schema or generic kernel semantics changed.

```bash
.venv/bin/python examples/profiles/run.py science \
  --runs-dir .runs/v04-human-acceptance --run-id science-approved-20260927 \
  --approval .runs/v04-human-acceptance/approval.json \
  --plan-review .runs/v04-human-acceptance/plan-review.json \
  --await-independent-review
```

Actual run: `science-approved-20260927`, plan revision 1 / work revision 0. Four managed tasks succeeded, integrated commit `f2a282fd64dd1c1d8878496fbb316d534ed1f651`, 19 packaged artifacts, 18 configurations, 36 trajectories, 8,436 samples, 90 measured timings and three SVG figures. Package reference: `artifacts/049d690708da1b1160fcf4a594b0b63536b0c2d5fc1b6c040395d518e0baca16.blob`. Integrated Git objects were preserved with a verified local `science-source.bundle`; restoring relocated workspaces still requires explicit path repair, not automatic relocation.

Actual independent reviewer `/root/science_results_review` ran five fresh validators and a separately authored verification program, all exit 0. It checked all 19 package children, current Git blobs, plan/spec/approval binding, complete numerical reproduction, metrics/timing summaries and rendered SVG geometry. Independent recurrence maximum difference was `3.5416114485542494e-14` against the approved `1e-11` tolerance. It checked 826 plotted coordinates and 22 registered-reference hashes/sizes; integration workspace was clean. No scientific interpretation or equal-accuracy speed superiority is inferred.

The reviewer-authored packet is preserved as `evidence/f5494ba30cfa02484f1ec0e377f850741a36dc598cfc685b081d8883904f9c60.blob`; checker source SHA-256 is `014fb93b0f69f62878e49cfb6740b8b1360c5a25b89700efc5403773ba011a04`. Role-specific fidelity, numerical, reproducibility, benchmark, result-integrity and profile-package reports were recorded via CLI citing the actual review, package/members and current integration. One real independent review agent performed all six checks; separate role receipts do not imply six independently authenticated people. A different actual agent performed the final global audit described below.

Follow-up checks: **289 tests passed in 120.78 seconds**, Ruff/format passed (87 files), strict mypy passed (26 source files), all 12 schemas passed. JUnit: `.runs/v04-human-acceptance/pytest.xml`. A separate code reviewer ran the new boundary tests (2 passed), eight negative review-input probes and Ruff, and found no blocking defect or completion bypass. Invalid JSON in the example can still produce a traceback before any run/execution; this is a diagnostic limitation, not authorization.

Fresh software acceptance also completed (`software-resume-20260927`): four tasks, 19 artifacts, five validators and successful fresh reload. It supplements the previously reviewed source/installed-wheel software validation above; illustrative role labels alone do not create independent reviews.

Final auditor `/root/science_plan_audit` approved without blocking findings after checking all 57 then-registered evidence hashes/sizes, current approval/review receipts, task write scopes, integrated Git artifacts, source bundle and the 289-test JUnit report. It reran the independently authored checker successfully. Its actual packet is preserved as `evidence/baa58c9353805946b51ccc44a3643d3c167b6434445b634ba46bdef0211d7d4b.blob`. The current global-audit report cites that packet, the immutable plan and current gate reports. All mutations used CLI commands.

The run reached **done** with four successful tasks, all 11 required gates satisfied, no missing gates/blockers, `check` exit 0 and `completion_eligible: true`. A fresh-process `profiles verify` returned `valid: true`. This completes the bounded local v0.4 acceptance alongside the previously reviewed software acceptance. The original driver report intentionally retains its earlier `awaiting-independent-review` status; the separate `.runs/v04-human-acceptance/acceptance-completed.json` records actual completion, with commands in `actual-completion-commands.json`. It does not rewrite prior history.

Artifacts and command transcripts are retained locally under `.runs/v04-human-acceptance`, which is ignored by Git. Remote CI, GitHub publication and release/tag status are not inferred from these local results. [v0.5 plan](V0_5_PLAN.md) is proposed architecture only; no capability/MCP dispatch is implemented.
