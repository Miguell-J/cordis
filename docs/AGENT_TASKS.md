# Managed read-only agent proposals

For opt-in structured code patches, frozen verification commands and explicit
gated source publication, see [Delivery and dashboard](DELIVERY_AND_DASHBOARD.md).

`agents execute` connects Codex/Claude reasoning to actual managed task attempts.
Use it for read-only analysis and implementation proposals with independent content
validation. A task succeeds when its proposal file is collected and committed;
that success does not approve an integration, validation, audit or human gate.

## Operator setup

Use a reviewed plan with a task such as:

```json
{
  "schema_version": "0.1",
  "id": "T001",
  "goal": "Propose a correction for the documented boundary case in calculator.py.",
  "owner_role": "worker",
  "dependencies": [],
  "inputs": ["calculator.py"],
  "write_scope": ["proposals/T001.json"],
  "allowed_tools": ["agent:codex"],
  "constraints": ["Inspect only; do not apply code or execute proposed commands."],
  "acceptance_criteria": ["Explain the boundary case and a testable correction."],
  "outputs": ["proposals/T001.json"],
  "risk": "low"
}
```

`agent:codex` or `agent:claude` authorizes that provider in this adapter. These tokens
do not turn every tool in `allowed_tools` into an enforced provider tool policy.
The existing CLIs enforce their documented read mode. Downstream MCP is disabled
by default; the explicit governed opt-in below exposes selected capabilities.
Inputs are context names, not a per-task filesystem read allowlist.

Prepare a trusted operator specification covering exactly all plan tasks:

```json
{
  "schema_version": "1",
  "max_workers": 1,
  "tasks": {
    "T001": {
      "provider": "codex",
      "output": "proposals/T001.json",
      "timeout_seconds": 120,
      "max_output_bytes": 262144,
      "delegated": true
    }
  }
}
```

The output must be an exact member of the task's `outputs`, inside `write_scope`.
Model, timeout, output limit and optional supported dollar budget are operator
choices. Model output cannot change them. One worker runs at a time in this
increment. Session resume is deliberately absent: repair creates a new attempt and
fresh provider session. `delegated` acknowledges same-provider nesting; inherited
recursion/depth limits still apply.

Configure a clean committed repository and advance the run through its actual
required reviews and applicable human gates using the normal runtime commands:

```bash
cordis --runs-dir .runs execution configure RUN --repository /approved/repository \
  --actor-id coordinator --reason 'Bind the reviewed proposal repository'
cordis --runs-dir .runs agents execute RUN agent-tasks.json \
  --actor-id coordinator --reason 'Collect the currently eligible proposals'
cordis --runs-dir .runs status RUN
```

There is no implicit repository configuration, plan review or human approval.
Unavailable/incompatible providers fail preflight; no second provider is launched
as a fallback. The Codex adapter does not enforce a dollar budget and rejects one
when required. Unknown cost stays null. Live or paid evaluation requires separately
authorized account access and budget; offline acceptance does not consume models.

The [opt-in inventory pilot](LIVE_AGENT_PILOT.md) supplies reproducible preparation,
one explicit provider CLI attempt and offline inspection of the committed answer.
It waits at `plan_audit` for actual independent review and a real
`human:live-provider` consumption decision. It creates no approving reviewers or
human receipts. One CLI attempt can include multiple internal model/API calls;
process timeout/output limits do not cap money or tokens. Claude's pilot requires
a positive provider USD cap; Codex requires actual authorization acknowledging its
uncapped account-quota mode. The existing controlled example remains offline.

## Artifacts and evidence

The worker writes one canonical `agent-proposal` JSON file containing opaque model
text, observed provider/session/usage/cost, elapsed time, and the actual run, task,
actor, attempt, revisions and base commit. Preparation/context digests bind the
coordinator inputs. `validated` and `completion_gate_approved` are always false.
Existing files, symlink traversal and output outside the declared scope are refused.

The coordinator, rather than the provider, accepts durable process outcomes and
Git output. Inspect the actual `AgentResult`, attempt receipt and committed proposal
blob when validating lineage; a proposal repeating an ID is not proof of authorship.
Proposal text is an explicit artifact and may contain business data. Routine command
output carries only bounded status metadata, never the whole prompt or model text.

After successful tasks, use normal integration and independent validation/audit
reports. Default proposal mode does not apply suggested patches or execute
suggested tests. The explicit [delivery mode](DELIVERY_AND_DASHBOARD.md) applies
bounded patches and runs operator-defined verification in the managed worktree.
The controlled [example](../examples/agents/README.md) demonstrates the mechanics
without claiming that its reviewer fixture labels are independent reviewers.

## Failure and recovery

Protocol errors, incomplete turns, empty output, cancellation, timeout or stale
context produce no successful proposal. The outer process receipt may report
`PROCESS_EXIT` with a nested stable provider error code in captured output; the
executor does not pretend to classify every provider error automatically.

Use `execution recover` to reconcile existing receipts after interruption. It never
launches a provider. A new attempt requires failure classification, registered
changed information, explicit retry authorization and a named repair transition
through the existing runtime. Successful siblings remain historical successes.

As with `execution run`, a successful dispatch operation can return a run in
`failure_triage`; inspect its returned state, task statuses and failures. Exit 0
does not certify that tasks or completion gates passed. Use the usual `check` and
independent reports to establish completion eligibility.

Provider children share the managed worker group; the outer supervisor cleans
ordinary descendants after exit/timeout. The explicit lease covers the supervisor,
worker and immediate provider CLI. Arbitrary descendants can close descriptors or
detach, and trusted host execution is not credential or network isolation. The
separate Docker capability pilot retains its own stronger artifacts-only boundary.

See [ADR 0007](adr/0007-managed-agent-proposals.md) for compatibility and process
limits. Default proposal mode does not establish live repository editing, portable managed
execution or a completed v0.5 milestone. Governed MCP is an explicit opt-in below.

[Validation evidence](VALIDATION_AGENT_TASKS.md) records the executed acceptance.

## Governed MCP for a managed proposal

Add an explicit capability to the actual task `allowed_tools`, alongside its
`agent:codex` or `agent:claude` grant. Use native-safe IDs such as `echo_read`.
In that task's trusted invocation specification, add:

```json
"mcp": {
  "policy": {
    "schema_version": "1",
    "gateway_url": "http://127.0.0.1:8765/mcp",
    "capabilities": {"echo_read": {"tool": "demo.echo"}},
    "call_seconds": 10,
    "session_seconds": 120
  },
  "capabilities": ["echo_read"]
}
```

The complete policy follows `capability-policy`; use `cordis validate
capability-policy policy.json` to check a standalone policy before embedding it.
An optional `gateway_token_env` names the gateway credential variable. A binding may name
an actual required `human_gate`; a model cannot supply its approval. Never copy
credentials into the specification. The gateway and selected services must already
be configured by the operator. See [integration recipes](INTEGRATIONS.md).

Compilation freezes the inline policy and explicit capability subset in the job.
The task worker checks the actual latest live attempt, task/actor, plan/work
revisions, context bytes, workspace/base and held dispatcher lease. A private UDS
broker exposes only those abstract capabilities. Each list/call repeats current
checks; concrete downstream aliases cannot bypass them. Codex/Claude receive one
invocation-local STDIO bridge with exact tools, rather than the service configs.
Codex child invocations also disable the native plugin feature, whose bundled MCP
configuration is separate from the top-level server map. Absent `mcp`, existing
suppression remains the default.

The model process receives platform/model runtime environment variables, with
known integration and gateway credentials removed. Only the host broker contacts
the gateway. These forwarding controls are not OS isolation: trusted processes
under the same UID can access host files, process information and network resources.
Use separately isolated execution when that stronger boundary is required.

An atomic admission record is written **before** downstream dispatch. Audit events
contain binding IDs/digests, capability, outcome and duration, without arguments,
results or credentials. Finalization imports immutable evidence and adds its
reference as `mcp_audit` in the proposal. It never approves a gate.

After interruption, inspect the attempt's sidecar:

```bash
cordis --runs-dir .runs agents audit RUN ATTEMPT
```

The sidecar is `.runs/RUN/outcomes/ATTEMPT.mcp-audit.json`. SIGKILL can prevent
final registration; inspection preserves evidence and identifies uncertain
admissions. A timeout, cancellation, transport failure or missing confirmed result
is uncertain even if the service may have acted. Inspection never replays calls.
Use the existing `evidence` command to register the inspected sidecar if needed,
and `execution recover` separately to reconcile process receipts. Neither command
proves that an external side effect did or did not occur.

Tests use controlled provider executables and real local SDK transports. They
prove the wiring and denial cases, not live model behavior or all external services.
