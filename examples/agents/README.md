# Controlled provider proposals

Run this Linux example from the repository with the locked development environment:

```bash
uv run --locked python examples/agents/run.py --runs-dir /tmp/cordis-agent-proposals
```

The example creates a small Git repository and a private executable named `codex`
at the front of its own PATH. This executable emits deterministic Codex protocol
events; no installed provider CLI, account, network or paid model is used. Each
invocation is a real child process managed through `AgentTasks` and `Executor`.
Every run uses a fresh identifier; retained run directories contain receipts,
contexts, task worktrees and committed proposal artifacts.

T001 produces a read-only proposal. T002 deliberately exits unsuccessfully.
Explicit recovery ingests existing receipts without launching another provider.
After a labeled fixture failure analysis, new changed-environment evidence and
explicit retry authorization, only T002 runs again. Assertions verify three total
launches, preservation of the successful sibling, valid bound proposal schemas and
absence of completion approval. Proposal usage values are controlled fixture data.

The plan auditor and failure analyst are demonstration fixtures, not actual
independent reviewers or human consent. The run stops in execution after both
proposal artifacts succeed. Integration, substantive independent validation and
global audit are still required before workflow completion. Model text remains
untrusted data; producing a proposal does not establish its correctness.

## Opt-in account pilot

[`pilot.py`](pilot.py) provides separate `prepare`, `execute` and `inspect` commands
for a reproducible inventory-reading task. Preparation and inspection never probe
or launch a provider. Preparation stops at `plan_audit`; actual independent review
and a real user consumption decision are recorded through the normal runtime CLI
before an explicit execution. It refuses a second historical provider attempt.

Follow the [live pilot instructions](../../docs/LIVE_AGENT_PILOT.md) for exact
commands, pinned input/specification, account and model selection, consumption
limits and objective committed-artifact checks. One CLI attempt can make multiple
model/API calls. Unknown cost stays null; timeout/output limits do not establish a
financial cap. The fixture reviewer declarations used by `run.py` must never be
used as real authorization for that pilot.

## General managed proposals

For an actual authorized run, use the normal plan/review gates and configure its
clean repository. A trusted specification maps every plan task to an explicit
provider, output and limits:

```json
{
  "schema_version": "1",
  "max_workers": 1,
  "tasks": {
    "T001": {
      "provider": "codex",
      "output": "proposals/T001.json",
      "timeout_seconds": 300,
      "delegated": true
    }
  }
}
```

The task must grant `agent:codex`, declare that exact output and permit its path in
`write_scope`. Then explicitly dispatch with the recorded orchestrator:

```bash
cordis --runs-dir .runs agents execute RUN provider-tasks.json \
  --actor-id coordinator --reason 'Collect reviewed task proposals'
```

Existing provider read-only restrictions apply. Worktrees do not isolate host
credentials or grant OS sandboxing. The managed supervisor, worker and immediate
CLI hold the execution lease; arbitrary vendor grandchildren may close inherited
descriptors. The live supervisor kills ordinary non-detached descendants in its
owned process group. Controlled tests do not establish complete descendant cleanup
after every lease-holding process has disappeared. MCP capability grants and
write-enabled model execution are separate work.
