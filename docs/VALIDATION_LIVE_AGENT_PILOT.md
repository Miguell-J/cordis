# Operational provider pilot — offline implementation acceptance

Date: 2026-10-17. Based on Cordis main `54e641b`. The implementation adds
`examples/agents/pilot.py`, its focused integration tests and usage documentation.
It changes no runtime/provider implementation, canonical schema, dependency or
package version. See [the operating instructions](LIVE_AGENT_PILOT.md).

## Recorded checks

| Check | Observed result |
| --- | --- |
| Full pytest suite | 447 passed, 7 skipped in 173.44 seconds |
| New pilot cases included in that suite | 43 |
| Independent integration selection | 4 passed, 39 deselected |
| Ruff check and format check | Passed; 160 Python files formatted |
| mypy | Passed; 48 source files |
| Canonical schema check | All 15 valid |
| Offline control evaluation | 15/15 passed; no model calls |
| Synthetic routing evaluation | 6/6 passed; no model calls |
| Existing controlled proposal example | Passed; recovery launched no provider and preserved the successful sibling |
| New CLI preparation/inspection smoke | Stopped at plan_audit; unapproved execution refused |

Full-suite command:

```bash
.venv/bin/python -m pytest -q --junitxml=/tmp/cordis-live-pilot-full.xml
```

The seven skips are the existing opt-in checks: five Docker cases, one running
Stack case and one native sibling MCP One case. Those environments were not
enabled for this increment. The new pilot cases all ran.

Additional commands: `ruff check .`, `ruff format --check .`, `mypy src`,
`cordis schemas`, `make eval-offline`, `git diff --check`, and
`python examples/agents/run.py --runs-dir /tmp/cordis-live-pilot-legacy-demo`
using the locked local environment.

## Exercised boundaries

Controlled Codex and Claude protocol executables ran as actual managed children,
read their committed inventory input and produced proposals. Tests checked absent,
denied and stale authorization; consent referencing the current plan; specification,
source, baseline and orchestrator changes; one historical attempt; failure and
timeout without relaunch; strict JSON and objective arithmetic; changed evidence;
and inspection of the accepted Git blob despite a modified workspace copy.

Preparation and inspection invoked no provider. They recorded no approving review,
human consent, validation or completion receipt. Successful collection alone did
not pass the objective answer check. Missing provider measurements remained
unknown, including null Codex cost in controlled results.

The plan audit, security/lineage review, integration review and final audit were
performed by separate delegated roles. The integrator disclosed earlier authorship
of the usage documentation; the final auditor independently reviewed its claims.
These development reviews are separate from the explicitly fictional actors and
consent receipts inside tests. No test fixture establishes real authorization.

## Remaining operational acceptance

Pilot validation invoked no live provider and read no provider credentials. All
protocol outputs and usage/cost values in tests are controlled fixtures. A real
trial still requires actual account/consumption authorization and an independent
current plan review, then one explicit dispatch and substantive artifact review.

One provider CLI attempt can contain multiple internal model/API calls. Process
time/output limits are not monetary or token caps; Codex has no enforced USD cap
in the adapter. Provider/model/account identity remains an operator declaration.
Existing host isolation and process lifecycle limits remain those of ADR 0007.
This record establishes offline implementation acceptance, not live account
acceptance, a comparative benchmark, workflow completion or full v0.5 completion.

GitHub Actions executes the normal offline suite on publication. Its result must
be checked for the published commit separately from these local observations.
