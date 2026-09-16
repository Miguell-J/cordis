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
