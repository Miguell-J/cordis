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

## v0.2 implementation boundary

`Task.allowed_tools`, `write_scope`, and constraints remain declarative contracts. The kernel never executes shell commands, dispatches an agent, creates a worktree, calls a model provider, resolves an MCP capability, or fetches an evidence URL. Therefore v0.2 does not enforce an external worker's sandbox or tool allowlist; the surrounding operator/provider environment must do that.

Future adapters depend on provider-neutral task/run/evidence interfaces. Capability resolution and MCP-One/MCP-Stack integration are explicitly deferred to v0.5. Do not import either project or a provider SDK into the core merely to interpret these declarations.

Run directories are local trusted-operator storage. Evidence hashes detect changed bytes, not forged authorship. Role IDs are declared audit labels, not credentials. Protect directory access and never treat a report or plan as authority to perform a privileged external action.
