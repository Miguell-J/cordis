# ADR 0005: Optional task authorization boundary outside the kernel

Status: accepted, 2026-10-13. Incremental experiment; not a complete v0.5 release.

The v0.4 executor's allowed_tools are declarations and its worktrees are not an OS
sandbox. Add an explicit, optional `mcp` extra and an outer capabilities adapter.
Existing manual/managed execution, state/task schemas and gates retain their
behavior. The new adapter accepts already-running manual tasks only; managed
attempts require a future integration with the execution lease and are rejected.

A trusted operator binding resolves abstract capability IDs to concrete tool names
on one fixed gateway. MCP One retains registry, routing, circuits, timeouts/retry
policy and downstream administration. The adapter is a task authorization facade,
not a replacement gateway: official SDK discovery/call, no dynamic downstream
registry, no protocol framing, no circuit or retry implementation. It binds schemas
at session creation and rejects changed catalogs instead of silently reassigning
meaning. Output and metadata remain native. Annotations and tool prose never grant
permission. JSON Schema references cannot trigger network retrieval.

Grants bind an actual stored task actor, run/task, session ID, plan/work revisions,
policy digest and bounded expiry. Current state/gates/actor are checked per call,
including direct calls to unlisted concrete names. A run mutation fence is held
through the request, so concurrent state mutation fails RUN_BUSY until the call
ends. Cancellation/revocation and facade shutdown drain requests. No tool retry is
added; uncertain effects require operator inspection, not automatic replay.

Each worker receives only its own authenticated MCP Unix socket and token, exposed
through individual read-only file mounts. It runs in a pinned local Docker image as
UID 10001, without direct network, capabilities, privilege escalation, Docker socket,
host filesystem or host environment credentials. Root filesystem is read-only;
/tmp and an explicit artifacts/ scope are bounded tmpfs. No writable host mount is
provided. This is Linux/Docker artifact-only isolation, not general repository editing
or a claim of protection against Docker/kernel vulnerabilities or privileged hosts.

Container-side export traverses opened directory descriptors without following
links, rejects non-regular files, and bounds bytes/entries. Host validates the
untrusted export and imports explicit artifacts through Runtime. Tool/worker
payloads are absent from the audit by default; operator-collected artifacts are
explicit data, not approvals. Worker exit 0 does not mark task or run successful.
Removal must be confirmed; unknown cleanup is SANDBOX_CLEANUP_FAILED, with the
container name in operator outcome metadata. Broker close is unconditional.

Alternatives: only filter tools/list or prompt the agent to obey allowed_tools;
both leave direct HTTP/shell bypass. Run a model/worker with host credentials and
network; this bypasses task authority. Embed MCP into the kernel; this violates
dependency direction. Extend the existing executor silently; this would falsely
promise safety for arbitrary existing commands. The new mode is opt-in and narrow.

The authenticated Codex CLI was inspected (0.159.2, exec JSON/schema/ephemeral),
but its in-process app-server could not initialize on the current read-only
runtime filesystem. Local sqlite/log overrides did not fix startup. Do not claim
successful model execution or copy credentials/change global configuration to
work around it. A later outer Codex driver must be validated separately.

See ../CAPABILITIES.md for installation, acceptance and operational limitations.
