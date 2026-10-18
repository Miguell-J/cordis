# Tool Access Policy

Tool and MCP access follows least privilege.

## Principles

- grant only tools required by the role and task;
- prefer read-only capabilities for discovery, planning, audit, testing, security, and quality review;
- separate filesystem write, shell execution, network access, database write, deployment, and destructive capabilities;
- never expose credentials broadly for convenience;
- external writes and irreversible operations require explicit policy authorization and, when applicable, human approval;
- record consequential tool calls as evidence.

## Examples

- `explorer`: repository/filesystem read, safe search, optional read-only MCP.
- `worker`: bounded workspace write plus task-specific tools.
- `tester`: read/execute test commands, ideally no production writes.
- `security-reviewer`: read-only source/dependency/config inspection.
- scientific numerical worker: Jupyter/numerical MCP, project artifact write, no unrelated infrastructure tools.
- database worker: schema/query tooling scoped to approved environment; production writes require separate gate.

## Capability conflicts

If a task requires a capability outside its declared contract, the agent must report blocked and request a contract/tool-policy change rather than silently expanding authority.

## v0.3 implementation boundary

The pure kernel never executes commands, creates worktrees, calls a model provider, resolves an MCP capability, or fetches an evidence URL. The outer local execution adapter runs a separate, explicit trusted argv specification and checks resulting Git paths against `Task.write_scope`. The supported scope syntax is an exact repository-relative path, a trailing-slash directory subtree, or terminal `/**`; other globs, traversal, absolute paths, and `.git` paths are rejected.

Worktree isolation separates repository outputs for integration. It is not an OS security sandbox and does not constrain a command's network, credentials, other filesystem writes, or side effects. `Task.allowed_tools` remains declarative. The surrounding operator/provider environment must enforce its own permissions; execution configuration never grants additional authority.

Future adapters depend on provider-neutral task/run/evidence interfaces. Capability resolution and MCP-One/MCP-Stack integration remain deferred to v0.5. No provider SDK belongs in the core. Production software/science profiles remain v0.4.

Run directories and command specifications are trusted local inputs. Evidence hashes detect changed bytes, not forged authorship. Role IDs are declared audit labels, not credentials. Protect directory access and never treat a report or plan as authority for a privileged external action. Independent review is still required after successful subprocess execution and integration.

## Optional artifact capability pilot

The `cordis-capabilities` adapter enforces abstract tool grants for already-running
manual tasks through an authenticated per-task UDS facade and an isolated Docker
worker. See `docs/CAPABILITIES.md` and ADR 0005. It holds the run mutation fence during
dispatch and records bounded audit/evidence; metadata or tool text never authorize
new tools. No worker sees gateway credentials/direct network or host command execution.
This narrow artifacts-only mode does not change `allowed_tools` enforcement in the
legacy v0.3 executor, does not support managed attempts, and does not establish model
reasoning or full v0.5 adoption. Keep those entry points distinct and do not offer
legacy host execution as a fallback for a restricted worker.


## Managed provider MCP opt-in

A trusted `agent-task-spec` may embed an immutable capability policy and an explicit
nonempty capability subset of the actual task grants. Only that subset is exposed
through an invocation-local facade. The managed adapter verifies the latest actual
attempt, actor, task, current revisions/context and held dispatcher lease on every
admission. Provider-selection grants never authorize an MCP capability. Policies
and human gates are operator inputs; model output cannot change them.

Durable admission precedes external dispatch. Unknown, timed-out or interrupted
outcomes require explicit inspection and reconciliation, never automatic replay.
The narrowed child environment prevents accidental credential forwarding; managed
host execution remains trusted local execution, not the Docker pilot's isolation.
See `docs/AGENT_TASKS.md` and ADR 0008. Plugin installation supplies instructions
and read-only discovery; it confers no additional execution or review authority.
