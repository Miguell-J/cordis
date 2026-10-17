# Cordis branch integration — 2026-10-17

The integration combines main `d06c022`, task-capability head `79bb584`
(which already contains offline evaluation `bf46c51`) and local v0.4 acceptance
`8d1a957`. Merge commits `f380758` and `99e0a01` preserve all three histories.
All pending branch heads are ancestors of the tested source commit `99e0a01`.
Subsequent changes in this consolidation only correct documentation and record
the verification below. Package version remains 0.5.0, unreleased.

## Reconciliation

- The capability broker, policy, sandbox and CLI use `cordis.capabilities`, alongside
  the existing catalog/configuration. Providers and native MCP remain intact.
- `cordis-capabilities` is canonical; `codex-capabilities` remains a command alias.
  Existing core import aliases and the deprecated orchestration CLI remain usable.
- MCP extras preserve the current HTTP client pin, `httpx2==2.13.1`. Async tests
  add `pytest-asyncio==1.4.0`; `uv.lock` was regenerated and locked sync passed.
- CI retains the Python 3.12/3.14 matrix and adds offline evaluation and dedicated
  Docker capability acceptance. Full strict typing includes the new adapter.
- The external-review example now retains its pause-before-approval options with
  canonical Cordis imports. Historical scientific approval remains historical.
- The evaluation ADR is numbered 0006; the native adapter ADR remains 0004 and
  the task capability ADR remains 0005. Their links were reconciled.

## Checks executed on Linux

Host Python: 3.14.3. Worker image Python: 3.12.12. Commands ran from the checkout
with the MCP extra installed; packaging smoke checks ran outside the source tree.

| Check | Actual result |
| --- | --- |
| `uv sync --locked --extra mcp` | Passed, 47 resolved packages |
| Ruff lint and format | Passed; 146 Python files formatted |
| `mypy src` | Passed; 46 source files |
| `cordis schemas` | All 13 registered canonical schemas valid |
| `make eval-offline` | 15/15 control cases and 6/6 synthetic routing cases; no model calls |
| Full pytest suite | 359 passed, 7 skipped, zero failures/errors |
| Capability suite with inspected Docker image, plus sibling MCP One integration | 21 passed, 1 skipped, zero failures/errors |
| Software, parallel/recovery and software-profile executable examples | All exited 0 |
| Wheel and sdist build | Passed |
| Isolated core-only wheel install | Schemas, catalog, profile, CLI aliases, core type identity and packaged policy schema passed; MCP absent |
| Isolated wheel with MCP extra | Capability broker, native facade and provider imports passed |

The two pytest counts overlap and must not be added. The default suite skips five
Docker tests, the running-Stack test and the opt-in sibling-MCP-One test. The
additional invocation executes Docker and sibling MCP One; only the running-Stack
test remains skipped. Docker acceptance uses real official-SDK fixtures; the
sibling test launches the unmodified local MCP One and a controlled downstream.

The worker image was built from the repository Dockerfile and committed lock:
`sha256:fdcf4f64c89559299a2066558c7e16af56a1238605902de71773c872e5c142c3`.
Acceptance includes allowed/denied tool calls, no inherited sibling credentials,
disabled worker network, bounded export, rejected special files and cleanup failure.

Local inspectable artifacts are `/tmp/cordis-merge-pytest.xml`,
`/tmp/cordis-merge-adapter-pytest.xml` and
`/tmp/cordis-merge-release-evidence/results.json` plus its per-command logs.
These temporary files are local evidence, not shipped package contents.

## Review and publication boundaries

Separate read-only agents reviewed the plan, namespace/API integration and final
source for security and quality. No blocking merge regression was found; the
identified static-check documentation mismatch was corrected. Their actual review
records are `/tmp/cordis-merge-plan-audit.md` and
`/tmp/cordis-merge-source-review.md`.

The previous main commit `d06c022` had successful
[GitHub CI](https://github.com/Miguell-J/cordis/actions/runs/38609894252).
Integrated-commit CI is checked after publication; the local results above do not
claim its outcome in advance. The user explicitly authorized merging and updating
GitHub main. Publication uses a normal push and preserves the source histories.

This consolidation does not establish live model-driven task execution, paid model
benchmarks, a newly deployed Stack, portable managed leases or completion of all
v0.5 requirements. Existing example reviewer labels remain fixtures.
