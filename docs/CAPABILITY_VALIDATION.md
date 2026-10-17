# Capability pilot validation — 2026-10-13

For the combined Cordis namespace, providers and capability adapter, see the
[2026-10-17 Linux integration checks](VALIDATION_MERGE_2026_10_17.md).

Scope: optional artifact-only execution adapter, not complete v0.5 or a working
Codex reasoning driver. No kernel state transition semantics changed. Independent
plan and security/integration/global reviews found no remaining blocking issue
within this scope. Fixture actors are not production human approvals.

## Executed locally

| Check | Result |
| --- | --- |
| Full suite with MCP extra, without explicit Docker/Stack opt-ins | 323 passed, 6 skipped |
| Adapter acceptance with dedicated Docker image and running MCP One/scientific Stack | 27 passed, 0 skipped |
| Selected core checks in a separate installation without MCP SDK | 9 passed, 4 optional modules skipped |
| Ruff lint/format and strict mypy core/adapter | Passed |
| Canonical core schema command | 12 schemas valid |
| Deterministic offline agent/routing baselines | 15/15 and 6/6; no model calls |
| Wheel build and optional module/policy schema packaging | Passed |
| Existing executable software example | Exit 0; its reviewer identities are fixtures |
| Dedicated worker Docker build | Passed |

Dedicated acceptance image:
`sha256:7913d61fc45b4365fb974ed18e91f8d11e0e94215229d3c4afb8cd71ed8d4668`.
The local build used an external Dockerfile override to mount the cloud CA and
resolve the proxy; TLS validation stayed enabled. The repository Dockerfile retains
normal installation commands for CI. Remote GitHub Actions has not been checked.

Acceptance exercised authenticated discovery/call, alias allowlisting and denied
concrete-name bypass, unchanged MCP schemas/metadata, catalog drift, cancellation,
revision/actor/gate checks, mutation fencing, malicious tool text, absent host and
sibling credentials, disabled network, bounded artifacts, rejection of special
files/oversized output and unconfirmed-cleanup failure. The container-name export
regression assertion passed with the dedicated image after its correction.

## Remaining limits

The live Codex CLI probe failed during startup with a read-only filesystem error;
it produced no model result. See CAPABILITIES.md. General repository editing,
managed execution leases/recovery and a full model-driven workflow are deferred.

Upstream protocol and transport failures currently share the stable
CAPABILITY_DOWNSTREAM_ERROR classification. This adapter does not yet provide an
exhaustive infrastructure/protocol/domain error taxonomy. Add explicit regressions
for call timeout, domain error, invalid output schema and policy-specific human
binding before extending this pilot into the general execution path.

No paid model calls, secret changes, production deployments or automatic merges
were performed. GitHub publication and local validation are separate from CI and
release acceptance.
