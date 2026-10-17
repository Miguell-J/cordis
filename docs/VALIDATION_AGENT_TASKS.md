# Managed agent-task proposals — 2026-10-17

Implementation commit: `958164e`, based on consolidated main `7be33a4`.
Environment: Linux, Python 3.14.3, committed dependency lock and MCP extra.
This validates task-bound proposal collection with controlled real child processes.
It does not claim a successful live account/model trial or a full v0.5 milestone.

## Implemented slice

- `agents execute RUN SPEC` compiles explicit operator choices into the existing
  Executor. The provider worker never mutates RunStore or approves a gate.
- Generic coordinator context binds the actual actor, attempt, task, revisions,
  base and workspace. Canonical preparation bytes and exact output/grant checks
  are verified before the provider is launched and before output publication.
- One bounded untrusted proposal file is committed through normal managed Git
  evidence. Suggested commands, paths and approvals stay opaque text.
- Existing recovery, failure analysis, changed-information retry and successful
  sibling preservation are reused. Provider sessions are fresh after repair.
- The nested CLI retains the execution lease and worker process group. Supervisor
  cleanup and pipe draining are bounded. Claims about arbitrary vendor descendants
  remain limited as described in [ADR 0007](adr/0007-managed-agent-proposals.md).

Run/task/execution state schema versions remain unchanged. New `agent-task-spec`
and `agent-proposal` contracts are additive. No runtime dependency or infrastructure
pin changed. Existing independent provider invocation and legacy CLI remain available.

## Actual checks

| Check | Result |
| --- | --- |
| Final complete pytest suite | **404 passed, 7 skipped**, zero failures/errors, 149.18 s |
| Final focused provider/binding/task integration regressions | 45 passed; overlaps the full suite |
| Ruff lint and format | Passed; 156 Python files formatted |
| Strict `mypy src` | Passed; 48 source files |
| `cordis schemas` | All 15 registered canonical schemas valid |
| `make eval-offline` | 15/15 control and 6/6 synthetic routing cases; zero model calls |
| Existing software, parallel/recovery and software-profile examples | Each exited 0 |
| New controlled provider-task example | Exited 0; three fixture launches, no launch during recovery, sibling preserved |
| Wheel and sdist build | Passed |
| Isolated wheel without MCP | New contracts/worker imports, existing schemas/catalog/profile and CLI aliases passed; MCP absent |
| Isolated wheel with MCP extra | Capability broker/native facade/provider imports passed |

The final full suite ran after the actor-ID and malformed-cost corrections. An
earlier full run was superseded; the final count is not the sum of several runs.
Seven skipped tests require explicit Docker image/running-Stack/sibling-MCP-One
opt-ins: five Docker tests, one live Stack test and one sibling gateway test.
Those skips are not counted as current passes. The CI capability job separately
builds the worker image and executes Docker acceptance.

The 18 release checks include four executable examples and isolated package
installation outside the source checkout. The new example reports
`live_model_calls: 0`, `provider_launches: 3`,
`recovery_launched_provider: false`, `successful_sibling_preserved: true`,
`completion_eligible: false` and `reviewers_are_fixtures: true`.

## Boundary and repair evidence

Tests exercise both actual controlled Codex/Claude JSONL processes and the public
CLI against persisted runs. They compare the proposal with its actual worker actor,
task contract, attempt, preparation/context digests and committed Git blob. Malicious
completion/approval/path instructions remain untrusted text and cannot approve gates.
Coverage, grants, scopes, missing reviews/human gates, unavailable providers, invalid
model arguments and unsupported budget requirements produce zero fixture launches.

Focused tests reject changed revisions, task IDs, worker IDs, workspace, preparation
bytes, symlink contexts, wrong lease inode, existing output and unsafe parents.
Real process tests cover provider/wrapper/supervisor termination, ordinary grandchild
cleanup and recovery exclusion while the immediate CLI retains its inherited lease.
Missing receipts are recovered as interrupted outcomes without launching providers.

Independent review identified and verified two narrow corrections: reject a worker
ID changed without its role; normalize malformed/overflowing provider cost into
`AGENT_PROTOCOL` without a proposal or traceback. Model NUL arguments also fail
preflight. No unresolved blocking source or integration finding remained.

Actual local artifacts:

- `/tmp/cordis-agent-tasks-final-pytest.xml`
- `/tmp/cordis-agent-task-focused-final.xml`
- `/tmp/cordis-agent-task-release-evidence/results.json` and per-command logs
- `/tmp/cordis-agent-task-plan-audit.md`
- `/tmp/cordis-agent-task-integration-review.md`
- `/tmp/cordis-agent-task-security-review.md`

These are local temporary evidence, not packaged application files. Fixture reviewer
labels demonstrate mechanics and do not authenticate independent reviewers. Actual
separate read-only agents reviewed this implementation's plan, integration and
security; they did not provide live scientific consent or model benchmark evidence.

GitHub CI for the integrated commit is checked after publication; this local record
does not assume its result. Live model sessions, write-enabled repository changes,
agent-driven MCP calls and broader v0.5 adoption require separate validation.
