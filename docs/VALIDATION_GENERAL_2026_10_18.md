# General validation before plugin packaging — 2026-10-18

Validated source: `7c79f82b1d8dba2743b71bd0b2bb25c3eb6cb270` on Linux,
Python 3.14.3, MCP SDK 2.2.0, httpx2 2.13.1 and Uvicorn 0.52.4.
This validation changed no implementation, dependency or scientific specification.
This document records the results; it does not publish a package release.

## Results

| Area | Observed result |
| --- | --- |
| Complete pytest suite with all local opt-ins | **454 passed, 0 failed, 0 skipped**, 216.64 seconds |
| Docker isolation acceptance | All 5 cases executed and passed |
| Existing scientific Stack integration | Executed and passed through the isolated worker |
| Independent sibling MCP One integration | Executed and passed against its installed, unmodified checkout |
| Ruff lint and formatting | Passed; 161 Python files already formatted |
| Strict mypy | Passed; 48 source files |
| Registered canonical schemas | All 15 valid; example plan validation passed |
| Offline deterministic evaluation | 15/15 passed; no model calls |
| Synthetic routing evaluation | 6/6 passed; no model calls |
| Executable source examples | Software, parallel recovery, software profile, controlled agent proposals and native MCP discovery passed |
| Packaging and installation | 28 distinct checks passed; wheel, sdist and 3 fresh environments verified |

The Docker, Stack and sibling gateway cases are the seven opt-in tests skipped by
the default local invocation. They are included in the 454 total above; their
counts must not be added to it. The suite also includes 43 operational-pilot cases,
8 provider lifecycle cases and the positive/negative controlled science driver
checks. Passing tests establish the exercised behavior, not exhaustive correctness.

## Full-suite invocation and environment

```bash
CAPABILITY_TEST_IMAGE=sha256:fdcf4f64c89559299a2066558c7e16af56a1238605902de71773c872e5c142c3 \
CAPABILITY_STACK_ENDPOINT=http://127.0.0.1:8765/mcp \
CORDIS_MCP_ONE_PYTHON=/home/miguel/sciproj/mcp-one/.venv/bin/python \
.venv/bin/python -m pytest -q \
  --basetemp=/tmp/cordis-general-validation/suite/tmp \
  -o cache_dir=/tmp/cordis-general-validation/suite/cache \
  --junitxml=/tmp/cordis-general-validation/suite/pytest.xml
```

The worker image was explicitly inspected by immutable ID. The already-running
Stack answered `/ready` with HTTP 200 and one ready server. Its gateway remained
pinned to `4f1b54e563c12cd71f0ca3490d140b2e42b734ad`; the separate sibling checkout
used by the native routing test remained at
`a384dae58149415d193920af2cdd5c6816d6e093`. Stack source remained at
`016e08dd7e35012e6f209e8be1f66edf1cf6fe60`.

No existing service was restarted or reconfigured. Stack container IDs were
preserved across the checks, no capability-test container remained afterward,
and all three source worktrees were unchanged before writing this record.
No pin, credential, global client configuration or model account was changed.

## Substantive behavior exercised

The suite verifies state/DAG/report contracts, current revision and evidence
lineage, role separation, scoped Git changes, integration, classification and
explicit recovery/retry. Provider tests use actual controlled protocol children,
including process failure, timeout, interrupted supervisors, lease exclusion,
untrusted output and absence of automatic gate approval.

The capability cases exercise actual SDK/server/Docker paths: permitted calls,
denial before unauthorized dispatch, malicious tool text, expired/stale/revoked
grants, absent host credentials, disabled worker network, non-root execution,
bounded artifacts, rejection of special files/oversized output and inability to
report success when cleanup is unconfirmed.

The controlled scientific fixture completed four tasks, 18 configurations,
8,436 trajectory samples and three SVG figures. Its validators check numerical
behavior, implementation fidelity, reproduction and result integrity. Human and
reviewer receipts in this test are explicitly fictional fixtures. They do not
constitute fresh researcher consent, independent research acceptance or a
scientific conclusion.

## Fresh-package verification

The current source produced:

| Artifact | SHA-256 |
| --- | --- |
| `cordis-0.5.0-py3-none-any.whl` | `ff01efbd1b927410aaa217c33067ddceaaa3ffd8a0981d9d89ce09838af9efc9` |
| `cordis-0.5.0.tar.gz` | `5cd208ded2105b65651c192e3eaef08137b6f1468bfdb9a9191ef18375cc313c` |

Three fresh environments installed the core-only wheel, wheel with MCP extra,
and sdist respectively. Checks ran from `/tmp` with source `PYTHONPATH` removed
and asserted that imports resolve inside each environment. Verification covered
bundled schemas/catalog/profile/policy data, original namespace class identity,
CLI aliases, task-worker imports and commands. The core-only environment had no
MCP installation; the installed software example still completed. The MCP
environment completed native SDK discovery. Sdist installation performed an
isolated build rather than reusing the source checkout.

The 28 checks have 29 recorded attempts: the initial package build failed because
the restricted sandbox could not resolve the package registry. The same build
passed after normal execution approval. Both attempts remain in the evidence.

## Environment failures retained

The extra source discovery example initially timed out after 300 seconds under
the restricted sandbox. A bounded diagnostic showed an idle AnyIO worker and a
waiting event loop; the same diagnostic outside that sandbox completed all three
MCP calls in 0.614 seconds. This identifies an environment-dependent failure; the
exact low-level wakeup cause was not established.

The original, unchanged example was then run with normal approved permissions:
exit 0 in 0.710 seconds, three results without MCP errors and no completion claim.
The independently installed MCP example also passed in 1.366 seconds. No SDK or
Cordis workaround was added. The initial timeout is retained, not counted as a
passing attempt.

## Inspectable evidence and scope

Local evidence root: `/tmp/cordis-general-validation/`.

- `summary.json`, `evidence-index.json`: consolidated observations and hashes.
- `suite/pytest.xml`: all 454 cases and their results; retained fixture runs under
  `suite/tmp/` include raw scientific outputs and runtime receipts.
- `quality/results.json`, `examples/results.json`: exact commands, exits, durations
  and logs; source discovery's approved result is recorded separately.
- `release/results.json`, `release/artifacts.json`, `release/report.md`: every
  installation/build attempt, log digest and archive manifest.
- `environment/`: source/image/service snapshots and cleanup observations.
- `discovery-diagnosis.md`: failure classification and changed execution context.

The planner, plan auditor, release validator, integrator and final auditor reviewed
this validation in separate assigned roles. These development reviews are
distinct from fixture identities within the executed examples and tests.

No live Codex/Claude provider trial or comparative A/B/C model benchmark ran.
Account/consumption authorization remains pending. Existing model-writing,
managed capability integration, authentication and platform boundaries remain
documented limitations; passing this matrix does not implement those features.
Plugin packaging and installation acceptance are a subsequent task.

These are local observations for the stated implementation commit. GitHub CI
results must be checked separately for any commit publishing this record.
