# ADR 0008: Governed MCP for managed proposals

Status: accepted implementation, 2026-10-18.

## Context

Managed provider proposals previously disabled all downstream MCP. The optional
artifact-only Docker broker rejects managed runs. Native twenty-server client
exports are useful for operators but cannot enforce task authority or preserve
managed attempt lineage. MCP One supports Streamable HTTP, not STDIO or OAuth.

## Decision

Keep the pure kernel provider neutral. Extend the trusted invocation contract with
an inline capability policy and an explicit subset of abstract task grants. Freeze
both into canonical preparation bytes. A separate managed broker binds the actual
latest live attempt, task actor, immutable context, plan/work revisions, base,
workspace and held supervisor lease. Preserve the manual broker's managed-run
rejection.

The worker owns a private authenticated UDS facade. One native SDK STDIO bridge
connects each provider invocation to it; the provider receives exact facade tools
and no downstream configuration or gateway credential. Narrow child environment
forwarding in this opt-in mode. Check authorization on discovery and admission,
hold the existing mutation fence through dispatch, and never retry tool effects.

Persist atomic admission before sending the downstream request, then append its
observed outcome. Failure to persist admission denies dispatch. Finalization
registers immutable audit evidence; after abrupt death the sidecar can be inspected
and explicitly registered. Unconfirmed effects stay uncertain. Recovery never
replays them, and a proposal/audit never constitutes independent gate approval.

For STDIO integrations, an operator may explicitly launch one selected pinned
recipe and exact concrete tool allowlist behind authenticated loopback HTTP. This
adapter converts protocol for MCP One; it does not duplicate routing/retries or
provision credentials. Export only actual supported gateway configurations, with
services disabled and policy denying calls until separately configured.

A shared native client plugin packages the orchestration skill and existing
read-only Cordis facade. Runtime and service installation remain explicit.

## Consequences and limits

Default managed sessions still suppress MCP. Existing manual execution, Docker
pilot, task results and core transitions remain compatible; additive invocation
and proposal fields require updated schema copies in distributed packages.

Environment forwarding and worktrees are not OS isolation. Same-UID host processes
remain trusted; stronger credential/network separation needs separate OS authority.
The writer fence serializes admission with state mutations. Native CLI configuration
and controlled subprocess tests validate transport wiring, not paid model behavior
or external service/account readiness. Real model benchmarks remain a separate step.
