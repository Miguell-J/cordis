# ADR 0007: Task-bound read-only proposals through managed execution

Status: accepted, 2026-10-17. Incremental v0.5 implementation.

## Decision

Connect provider reasoning to the existing managed Executor through a trusted argv
worker. A trusted `agent-task-spec` chooses one read-only provider and one exact
declared proposal output for every plan task. The adapter compiles that specification
to existing execution commands. Executor remains responsible for readiness, actors,
attempt reservations, revisions, durable receipts, Git outputs, integration,
failure classification, recovery and retry authorization.

Provider output is opaque proposal text. The worker constructs the `agent-proposal`
envelope from coordinator context and measured provider results. Text cannot select
the output path, actor, revisions, tool grants, commands, result status or gate
approval. Process success means proposal collection; independent validation still
decides whether the content meets the task's acceptance criteria. The facade does
not expose this mutating operation as a model-callable MCP tool.

The generic execution coordinator exports the actual reservation as canonical
`outcomes/<attempt>.context.json`: version, run/task/attempt IDs, stored actor,
plan reference, plan/work revisions, base commit, workspace and task contract.
It creates the file once and checks the current reservation before launch. The
supervisor supplies its path and actual lease descriptor through overwritten
internal environment values. Generic commands ignore these optional values.

The worker reads no RunStore. It compares that context with a private canonical
preparation document whose digest is pinned in the trusted argv. It checks task
and revision correspondence, actual workspace, provider eligibility, output scope
and the inherited dispatch-lock inode. This ties artifacts to the coordinator's
attempt; hashes and local IDs do not authenticate a hostile operator. Actual
receipt/Git lineage must be checked separately from IDs repeated in a proposal.

The provider CLI stays read-only with existing project-MCP suppression and
delegation guards. Each repaired attempt starts a fresh provider session. Provider
data is structurally bounded; a completed nonempty response is published as one
exclusive file with descriptor-relative parent traversal. No proposed command,
patch or arbitrary model-selected path is applied by this worker.

## Process lifetime

An independent provider invocation owns its process group as before. Inside a
managed worker, the provider inherits the worker's group and the validated lease
descriptor. Cleanup never sends a group signal from that worker to its own group.
The outer supervisor kills the group on wrapper exit or timeout and bounds pipe
draining so surviving pipe holders cannot hang receipt generation.

The explicit lease chain covers supervisor, trusted worker and immediate provider
CLI. Arbitrary vendor grandchildren may close inherited descriptors. Group cleanup
covers ordinary non-detached descendants while the supervisor is alive. A controlled
descendant that retains a descriptor proves that fixture only. This mechanism does
not protect against simultaneous loss of all lease holders or deliberately detached
host processes; worktrees and trusted argv are not an OS security sandbox.

## Alternatives and compatibility

A manual start/result wrapper would require another durable attempt and retry
engine. A write-enabled model worker would require a broader filesystem/tool
boundary. Both are larger changes than this first proposal increment. Reuse the
existing executor and keep the artifact-only Docker/MCP pilot separate.

RunState, task, report and execution-spec versions stay unchanged. The two new
contracts are additive; optional internal supervisor context preserves old process
invocations. `agents run` remains independent. No model/provider import enters the
kernel, and no automatic approval, fallback provider or uncertain-operation replay
is introduced. Full v0.5 and live model-driven repository edits remain pending.

The Codex interface uses stdin and JSONL through the existing adapter. Official
[non-interactive documentation](https://learn.chatgpt.com/docs/non-interactive-mode)
and local CLI 0.163.0 help were checked. This confirms the interface, not account
access or a successful paid/live model trial.
