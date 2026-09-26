# v0.3 validation and Definition of Done

Local acceptance was completed on 2026-09-26 with Python 3.14.3 and Git on Linux. This document records executed checks, not a release announcement. CI also targets Python 3.12 and 3.14; a remote CI result must be inspected separately before claiming it passed.

## Architecture delivered

The provider-neutral kernel retains contracts, DAGs, transitions, gates and evidence. New pure modules define write scopes, failure fingerprints, retry policy and persisted execution records. The outer local adapter executes explicitly authorized argv commands in isolated Git worktrees, drains waves before triage, journals integration and reconciles interrupted attempts. Core imports no Codex/Claude/MCP provider implementation.

Principal new modules are `core/execution.py`, `core/isolation.py`, `core/recovery.py`, `execution/service.py`, `execution/process.py`, `execution/worktrees.py`, `execution/integration.py`, and `locking.py`. Application, CLI, storage and RunState contracts were extended without replacing existing independent review gates. Runtime dependencies are unchanged; the project and lockfile agree on version 0.3.0.

## Commands and results

The checkout used `.venv` created from the locked project. The available uv binary was `/home/miguel/sciproj/mcp-stack/.venv/bin/uv`; its use as a local development tool creates no runtime dependency on MCP-Stack. Its cache was `/home/miguel/sciproj/mcp-stack/.uv-cache`.

```bash
uv sync --locked --offline --cache-dir /home/miguel/sciproj/mcp-stack/.uv-cache
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/mypy
.venv/bin/pytest -q --junitxml=.runs/v03-validation-20260926/pytest.xml
.venv/bin/codex-orchestrator schemas
.venv/bin/codex-orchestrator --version
```

Results: Ruff and formatting passed; strict mypy passed for 23 source files; **213 tests passed in 35.78 seconds**, with no skips; all seven canonical schemas passed; the CLI reported `0.3.0`. The local JUnit report records 213 tests, zero failures and zero errors.

Earlier validation found real defects, including descendant retry bypass, integration retry routing bypass, unjournaled dependency merge, surviving Git-child ownership, special-file output omission, classification normalization and numeric-leading failure gate IDs. Each was corrected before the final green suite and has targeted regression coverage. Earlier failing reports do not establish acceptance.

## Real CLI acceptance

```bash
.venv/bin/python examples/parallel/run.py \
  --runs-dir .runs/v03-acceptance-20260926 --run-id v03-acceptance
.venv/bin/python examples/software/run.py \
  --runs-dir .runs/v03-manual-regression-20260926 --run-id v03-manual-regression
```

The parallel run reached `done` with 42 events and all required gates. Its three first-attempt process intervals overlapped. T001 and T002 succeeded, T003 deliberately failed, classification routed the defect to execution, and only T003 was retried: four attempts total, with both successful siblings' attempt IDs and result references preserved. Recovery and fresh-process reload were verified. A separate validation subprocess made three assertions against the integrated files.

Integration produced commit `bf61d68ff49d995e5db95e038d6faff41530447d` in a dedicated worktree. The original source checkout was unchanged. The generated report is `.runs/v03-acceptance-20260926/v03-acceptance-example-report.json`; the authoritative state and immutable evidence are in the corresponding run directory. These local artifacts are ignored development evidence, not committed fixtures.

The manual workflow example also reached `done`, with two tasks and three arithmetic checks. It deliberately rejected an illegal transition, execution without required gates, and premature completion. Thus the v0.2 manual workflow remains usable in v0.3.

Example review actors are illustrative labels, not actual independent human/model reviews. Independent development plan, integration, validation and adversarial reviews were conducted separately; the runtime checks declared identity separation and evidence lineage, not authenticated authorship.

## Distribution verification

```bash
uv build --offline --cache-dir /home/miguel/sciproj/mcp-stack/.uv-cache
uv venv /tmp/codex-orchestrator-wheel-v03-20260926 --python python3 --offline
uv pip install --offline --python /tmp/codex-orchestrator-wheel-v03-20260926/bin/python \
  dist/codex_orchestrator-0.3.0-py3-none-any.whl
cd /tmp
/tmp/codex-orchestrator-wheel-v03-20260926/bin/codex-orchestrator schemas
/tmp/codex-orchestrator-wheel-v03-20260926/bin/python \
  /home/miguel/sciproj/codex-orchestrator/examples/parallel/run.py \
  --runs-dir /home/miguel/sciproj/codex-orchestrator/.runs/v03-wheel-acceptance-20260926 \
  --run-id v03-wheel-acceptance
```

Wheel and source distribution built. The standalone wheel loaded its bundled schemas from outside the source checkout. Its real parallel CLI example completed with four attempts, overlap, retained siblings, recovery/reload and three integration assertions. The source suite separately covers the final human-gate correction; no claim is made that the example exercises every fault.

## Definition of Done

| v0.3 requirement | Evidence |
| --- | --- |
| Detect write-scope conflicts | Pure deterministic overlap/path tests; real renamed, deleted, ignored and special-file checks |
| Isolate task writes through branches/worktrees | Three real worker processes at a barrier in distinct worktrees; source checkout unchanged |
| Integrate results | Journaled Git integration, explicit current integration report, separate validation and final audit gates |
| Retry budgets and fingerprints | Real repeated-failure tests require analyst after two similar failures and replan after three; identical plan reinstall cannot reset the obligation |
| Route failure to the smallest loop | One deliberately failed task repaired while successful siblings remain; dependency and integration conflicts have separate recorded routes |
| Resume without restarting the run | Real dispatcher SIGKILL with surviving worker lease; durable outcome ingested after effects stop without command replay |
| Recover stale operational state | Kernel lock crash/PID-reuse tests, conservative legacy recovery, explicit version migration |
| Detect an induced conflict | Real Git merge conflict retained for inspection, resolved and resumed through authorized integration repair |
| Preserve completion safeguards | Existing and new tests reject missing gates, stale reports, unapproved repairs and managed manual execution bypasses |

The documented v0.3 Definition of Done is satisfied by the local execution and test evidence. Remote publication status is reported separately.

The first remote matrix exposed eagerly evaluated type annotations on Python 3.12 in two modules; Python 3.14 had masked this import failure. Both modules now postpone annotation evaluation while retaining conditional imports to avoid circular dependencies. The corrected remote matrix must pass before delivery is considered validated.

## Known boundaries and deferred work

Managed execution/recovery targets Linux and local filesystems. Worktrees are not OS security sandboxes; commands retain the operator's filesystem, network and credential authority, and tool lists remain declarative. Actors are local trusted declarations. Arbitrary external side effects have no exactly-once guarantee; uncertain outcomes never cause automatic retries. Worktrees and evidence are retained rather than automatically pruned.

Backups must preserve both the complete run directory and the configured Git repository, including its common Git objects: linked worktrees depend on that repository. Repository and workspace paths are absolute; relocating a run is a manual operation, not an automatic restore feature.

Provider reasoning adapters, production domain profiles, MCP capability governance, distributed execution, authenticated/signed evidence and Windows recovery remain future milestones. No v0.4 or v0.5 integration was implemented.
