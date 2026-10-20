# v0.5 implementation plan — MCP and capability governance

Status: historical incremental design, partially implemented in Cordis 0.5.0
(unreleased). Capability adapters, task-bound provider execution, managed MCP,
plugins and installation have separate implementation/validation records. See
[capabilities](CAPABILITIES.md), [agent tasks](AGENT_TASKS.md) and
[delivery/dashboard](DELIVERY_AND_DASHBOARD.md) for current boundaries. Full host
containment and authenticated multiuser authority are not implemented.

## Existing foundation

Task contracts already declare allowed_tools, write_scope and risk. The kernel validates immutable plans, graph readiness, revisions, report lineage and gates. Local argv/worktree execution is a separate trusted adapter. Neither allowed_tools nor a worktree currently enforces MCP access, network access or credential boundaries.

## Target boundary

```text
agent/operator -> capability request -> application admission
                                  -> grant + policy + consent check
                                  -> pinned provider/tool binding
                                  -> outer MCP adapter
                                  -> bounded response + evidence receipt
                                  -> current run event/evidence store
```

Keep contracts, grants and admission decisions provider-neutral in core; transport, server configuration, credentials and provider errors belong outside core. Never resolve a tool from model-generated shell text or grant all servers to every role.

## First vertical slice

1. A versioned local capability registry maps a narrow abstract read-only capability to one explicitly configured MCP provider/tool with typed input and output limits.
2. Pin registry identity/digest and grants to a run. A request binds run/task, actor/role, current revisions, capability and structured arguments. Effective permission is the intersection of task declaration, role grant, run policy and provider restrictions. Deny wins; unknown or stale inputs fail closed.
3. Use one real harmless local MCP fixture server for end-to-end verification. Negotiate supported protocol/capabilities using primary MCP documentation at implementation time. No model provider SDK in the kernel.
4. Route every MCP dispatch through the same application admission path. Disallow ineligible task/stage, unsupported capability/provider, excess input/response size, expired/revoked grant and implicit retries with uncertain side effects.
5. Capture request/decision/provider/tool/version, timings, outcome and redacted bounded evidence. Credentials are supplied out of band; token/password fields and sensitive output cannot be persisted in plaintext. Neither URLs nor tool annotations alone establish trust or permission.
6. Demonstrate success, unauthorized denial, changed provider mapping without task-contract edits, server failure, timeout/cancellation and explicit process cleanup. Keep existing workflows and 0.4 contracts compatible where feasible; document any migration.

## Subsequent slices within v0.5

- Allowlisted network destinations and egress policy using canonical validation, explicit redirect/DNS handling and credentials scoped to provider. Enforcement must sit in a trusted adapter or an actual isolation boundary; a descriptive grant is not an OS sandbox.
- Classify external reads/uploads/writes, destructive actions and deployments separately. Sensitive requests become digest/revision-bound, expiring proposals; actual consent precedes dispatch. Local actor IDs remain declarations until authentication is implemented.
- Optional MCP-One/MCP-Stack adapters reuse the abstract request contract. Availability never implies permission, and their repositories remain independent dependencies.

## Acceptance and operating limits

Use real MCP calls and inspectable evidence, not a mock resolver labeled as integration. Negative tests must demonstrate that denied requests never reach the fixture server. Request generation is not execution; registration and proposal creation are not consent. Evidence from MCP is untrusted content, not instruction to the orchestrator. A revoked or stale grant cannot be silently widened by replan or retries.

No claim of arbitrary-agent containment: clients with direct access to the operator's shell/filesystem can bypass a library. Report exactly which calls the trusted dispatcher governs and which isolation/authentication boundaries remain. Do not add arbitrary remote servers, production credentials, deployment automation or a broad plugin framework to the first slice.

Before implementation: architecture/contract audit, agreed negative tests, role/write-scope DAG and compatibility review. Before completion: full regression/static/schema checks, real fixture dispatch and independent security/final audit. v0.6 observability/cost metrics and v0.7 GitHub/deployment orchestration remain separate milestones.
