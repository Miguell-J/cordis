# Opt-in managed provider pilot

The [pilot harness](../examples/agents/pilot.py) prepares one inventory-reading task,
executes one explicitly authorized provider CLI attempt and inspects its committed
proposal. Preparation and inspection work offline and never invoke a provider.
Run it from the repository on Linux with the locked environment.

This is an incremental v0.5 operational scenario using the existing runtime and
schemas. Implementation tests use controlled executable fixtures. A successful
live account/model trial must have its own actual authorization and evidence;
neither the harness nor the offline tests establish that result.

## Prepare the review packet

Choose the provider, model, account description and permitted consumption before
preparation. Replace uppercase argument placeholders below with your choices.
Account labels and consumption notes are nonsecret descriptions stored in plan
metadata. They do not grant account access or record user consent.

For Codex:

```bash
uv run --locked python examples/agents/pilot.py prepare \
  --runs-dir .runs/live-pilot --run-id codex-pilot-01 \
  --provider codex --model MODEL \
  --account-label NONSECRET_ACCOUNT_LABEL \
  --consumption-note REQUESTED_QUOTA_DESCRIPTION \
  --seed 42 --timeout-seconds 120
```

For Claude, a positive provider USD cap is mandatory:

```bash
uv run --locked python examples/agents/pilot.py prepare \
  --runs-dir .runs/live-pilot --run-id claude-pilot-01 \
  --provider claude --model MODEL \
  --account-label NONSECRET_ACCOUNT_LABEL \
  --consumption-note REQUESTED_CONSUMPTION_DESCRIPTION \
  --max-budget-usd USD_CAP --seed 42 --timeout-seconds 120
```

`MODEL` and `USD_CAP` are placeholders, not suggested model names or budgets. Add
`--delegated` only when intentionally launching from the same provider. Existing
delegation depth/recursion guards still apply; the pilot does not reset them.
The default orchestrator ID is `pilot-orchestrator`; `--actor-id` can choose another
ID during preparation, and subsequent commands must use that recorded ID.

Preparation creates a clean Git repository containing a seeded `inventory.json`,
the plan/specification files and the run. It pins the source hash/base commit,
provider/model, specification hash and consumption descriptions in the reviewed
plan. Existing resources are refused; use a fresh run ID for another scenario.
Identical seeds reproduce the source inventory, while Git/run identifiers remain
specific to the created run.

The result reports `status: awaiting-review`, paths, `plan_ref`, both revision
numbers and zero provider launches. The run is at `plan_audit` with no passing
review or human receipt. Preparation does not probe provider availability, account
authentication or model access.

## Obtain actual review and consumption authorization

Use the printed plan/specification and source repository for an actual independent
plan review. The reviewer supplies a report following the existing
[audit-report schema](../contracts/audit-report.schema.json). It must name the
current run, `stage: plan`, its actual disposition, findings and blocking issues;
`metadata.plan_revision` and `metadata.work_revision` must match preparation.
Its `evidence_reviewed` must include the current plan reference and the registered
review evidence. An approving report must reflect a review actually performed.

The commands below are a recording workflow **after** that review and the user's
consumption decision exist. Replace `RUN`, file paths, actor IDs and immutable
references with the actual values. There is no generated approval template to
copy as if a review had occurred.

```bash
cordis --runs-dir .runs/live-pilot evidence RUN actual-plan-review.txt \
  --actor-id ACTUAL_AUDITOR_ID --actor-role auditor \
  --reason 'Register the independently authored plan review'
cordis --runs-dir .runs/live-pilot gate report RUN plan_audit actual-plan-audit.json \
  --actor-id ACTUAL_AUDITOR_ID --actor-role auditor \
  --reason 'Record the actual current plan-review disposition'
```

The human decision must cover the selected provider/account/model, **one provider
CLI attempt**, and the reviewed consumption limits. One CLI invocation may make
multiple internal model/API calls, turns and tool reads; their count is unknown
unless the provider reports it.

Codex has no provider-enforced USD/token cap in this adapter and rejects
`--max-budget-usd`. Actual authorization must explicitly accept consumption of the
named account's quota without that cap. The timeout of at most 120 seconds and
256 KiB output limit bound the process and captured output; they do not cap money
or tokens. Claude receives the positive `--max-budget-usd` through its existing
provider budget interface. Account labels do not attest the account actually used.

Register the actual user decision and include both its returned evidence reference
and the current plan reference when recording `human:live-provider`:

```bash
cordis --runs-dir .runs/live-pilot evidence RUN actual-user-consumption-decision.txt \
  --actor-id pilot-orchestrator --actor-role orchestrator \
  --reason 'Register the actual user decision for the pinned pilot'
cordis --runs-dir .runs/live-pilot gate human RUN human:live-provider \
  --actor-id ACTUAL_HUMAN_ID \
  --evidence ACTUAL_CONSENT_REF --evidence PLAN_REF \
  --reason 'Record the actual user authorization of the reviewed consumption scope'
```

Use `--deny` if that is the actual decision. Neither a description of intended
consumption nor a command-line flag substitutes for consent. Actor IDs and evidence
hashes are local declarations and byte checks, not identity authentication; the
operator is responsible for recording truthful sources and real independence.

## Dispatch the one reviewed attempt

After the actual required gates pass, the recorded orchestrator explicitly moves
the run to execution:

```bash
cordis --runs-dir .runs/live-pilot transition RUN execution \
  --actor-id pilot-orchestrator --reason 'Execute the reviewed authorized pilot' \
  --evidence PLAN_REF --evidence ACTUAL_CONSENT_REF
uv run --locked python examples/agents/pilot.py execute \
  --runs-dir .runs/live-pilot --run-id RUN --spec PRINTED_SPEC_PATH \
  --actor-id pilot-orchestrator --reason 'Consume the single authorized CLI attempt'
```

`execute` checks current eligibility, the reviewed specification/source/base,
orchestrator identity and clean baseline. It delegates to the existing managed
adapter. The pilot refuses any second historical attempt, including after failure
or interruption. It never changes reviews, records consent, advances stages,
retries, resumes sessions or switches providers automatically.

Successful collection means the proposal file was produced and committed. Inspect
the returned state and task status even when a dispatch command exits successfully.
If execution fails, preserve the run and inspect its receipts. Existing runtime
recovery can reconcile established outcomes without relaunching a provider; the
pilot helper continues to refuse a second attempt. Any further live trial requires
a fresh reviewed scenario and applicable actual authorization.

## Inspect the committed answer offline

```bash
uv run --locked python examples/agents/pilot.py inspect \
  --runs-dir .runs/live-pilot --run-id RUN --output inspection.json
```

The optional report path must be new; an existing file is not overwritten.
Inspection never launches a provider or mutates task/gate state. It reads the
proposal blob from the accepted attempt commit and inventory from the pinned base,
then checks actual task results, actor/revisions, preparation/context digests,
process receipt, Git-output evidence and commit ancestry. Workspace file edits do
not replace those accepted Git bytes.

The objective content check requires one strict JSON answer with exactly `marker`,
`active_skus`, `total_active_quantity` and `least_stock_sku`. It derives the sorted
active SKUs, integer quantity sum, least-stock active item and source marker from
the baseline inventory. Markdown, duplicate properties, nonfinite values and
incorrect/extra answer fields fail. This measures the bounded inventory task;
it does not establish broader coding ability or benchmark superiority.

The report includes pass/fail checks, actual attempt/commit/evidence references,
hashes, provider/session, reported usage, observed cost and elapsed time. Missing
cost stays `null`, and missing usage stays unknown/empty. No API-call count or
price estimate is inferred. `provider_identity: operator-selected-cli-not-attested`
means the local executable selection is recorded without authenticating a vendor,
model or account. Controlled executable fixtures can satisfy this same protocol.

Inspection returns exit 0 for `pass` and exit 1 for `fail`/`incomplete`, including
unreadable or invalid inspected evidence. Errors at the command boundary, such as
failure to create the requested output file, return exit 2.
`completion_gate_approved` remains false even on a pass.
An actual independent reviewer can register the report and assess it after normal
integration, recording a validation report including `live-proposal`. A separate
final audit and all existing gates still govern completion. The harness approves
none of those gates.

The host/credential/network and descendant-process limits in
[ADR 0007](adr/0007-managed-agent-proposals.md) continue to apply. This scenario adds
no provider write permissions, MCP dispatch, OS sandbox or production deployment.
