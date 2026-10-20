# Operations Guide

## Scope and installation

v0.3 provides a local orchestration runtime with a separate trusted-command execution adapter. The pure kernel validates control state and evidence. The outer adapter runs explicitly configured argv commands in Git worktrees; model providers and MCP integrations remain outside this milestone. Managed execution and recovery target Linux and a local filesystem.

Use Python 3.12+ and `uv`:

```bash
git clone git@github.com:Miguell-J/cordis.git
cd cordis
uv sync --locked
uv run cordis --help
uv run cordis schemas
```

Do not overwrite another repository's `AGENTS.md` or `.codex/config.toml` when
reusing role definitions. The [installer](INSTALLATION.md) handles supported
client registration explicitly. [Delivery and dashboard](DELIVERY_AND_DASHBOARD.md)
document optional patches, frozen tests, gated source publication and read-only
observation export; the core commands below remain compatible.

## CLI contract

Commands produce JSON on stdout. Errors produce `{"error":{"code":"...","message":"..."}}` on stderr. Exit codes are `0` for success, `1` for an unmet `check` predicate, and `2` for invalid input/operation or I/O failure. `--help` and `--version` are plain-text informational exceptions.

Global `--runs-dir PATH` defaults to `.runs` and precedes the subcommand. States use lowercase names. Mutations require a nonempty `--reason` and an actor ID; report/task/evidence commands also require `--actor-role`.

| Command | Purpose |
| --- | --- |
| `schemas` | Check all canonical schemas locally |
| `validate KIND FILE` | Validate a contract; plans additionally undergo DAG and gate-name checks |
| `init PLAN --orchestrator ID [--profile software\|science]` | Create a new run at `start` using the plan's run ID |
| `status RUN` | Reload verified state, inspect revisions, gates, history, and ready/startable tasks |
| `ready RUN` | Evaluate dependency-ready and dependency-blocked tasks |
| `check RUN` | Evaluate gates, tasks, blocking reports, and completion eligibility |
| `transition RUN STATE` | Request a guarded transition as the recorded orchestrator |
| `evidence RUN FILE [--kind evidence\|artifact]` | Copy a nonempty file into immutable managed storage |
| `task start RUN TASK` | Record an eligible task start by its declared owner role |
| `task result RUN FILE` | Ingest the executing actor's `AgentResult` |
| `gate report RUN KIND FILE` | Ingest `plan_audit`, `integration`, `validation`, or `global_audit` report |
| `gate require RUN human:NAME` | Add an explicit human gate with evidence and reason |
| `gate human RUN human:NAME [--deny]` | Record a human decision already obtained outside this runtime |
| `plan install RUN FILE` | Install a revised plan at `plan`, invalidating prior task and gate results |
| `migrate RUN` | Explicitly convert a verified v0.2 snapshot to v0.3 without inventing execution history |
| `recover-lock RUN` | Recover a provably stale diagnostic owner marker |
| `execution configure RUN --repository PATH` | Bind a clean Git repository and its committed base before tasks start |
| `execution run RUN SPEC` | Run eligible tasks using a separate trusted argv specification |
| `execution recover RUN` | Reconcile attempt receipts without launching commands |
| `execution integrate RUN` | Combine successful task commits in a dedicated worktree |
| `execution classify RUN FAILURE CATEGORY` | Record a distinct failure analyst's diagnosis and evidence |
| `execution retry RUN FAILURE --change TEXT` | Authorize changed work within the retry budget |
| `execution scopes RUN` | Inspect overlapping task scopes without dispatching work |
| `agents execute RUN SPEC` | Collect task-bound read-only proposals with managed attempts and the existing recovery engine |

Consult each command's `--help` for its required actor/evidence arguments. There is deliberately no `gate pass` command: machine gates require reports and stage-specific evidence.

The [agent-task adapter](AGENT_TASKS.md) compiles a separate trusted provider
specification into managed commands. A collected proposal is an untrusted artifact;
independent content validation and completion gates remain required.

## First run

```bash
uv run cordis validate plan examples/software/plan.json
uv run cordis init examples/software/plan.json --orchestrator coordinator
uv run cordis status demo-v02
uv run cordis ready demo-v02
uv run cordis transition demo-v02 intake \
  --actor-id coordinator --reason 'Goal and constraints recorded'
uv run cordis check demo-v02
```

The last command intentionally exits `1`: intake is not completion. A task may already be DAG-ready at intake, but `status.startable` stays empty until execution is authorized. Do not mistake the dependency view for permission to perform work.

A complete self-contained example is:

```bash
.venv/bin/python examples/software/run.py --runs-dir .runs --run-id demo-v02-complete
uv run cordis status demo-v02-complete
uv run cordis check demo-v02-complete
```

The driver performs the small software task and actual validation commands outside the core, uses the real CLI for state changes, and stores its evidence. Each invocation uses persisted state. Example actor IDs illustrate role separation; they do not turn one script into independent human/agent reviewers. Use a new ID to repeat it.

## Evidence and reports

Import evidence before referencing it:

```bash
uv run cordis evidence demo-v02 test-output.txt \
  --actor-id worker-one --actor-role worker --reason 'Capture actual test output'
```

The response contains a reference such as `evidence/<sha256>.blob`. Use that exact reference in report fields. Paths outside the run, URLs, and unregistered filenames do not satisfy evidence requirements. The file should contain the command, exit status, outputs, and relevant context; the runtime verifies the copied bytes and their registration, not the factual truth of prose.

All ingested `AgentResult`, `ValidationReport`, and `AuditReport` documents use their existing `schema_version: "0.1"` and must include runtime lineage metadata:

```json
{"metadata":{"plan_revision":1,"work_revision":0}}
```

Read the actual revisions from `status`; do not reuse these example numbers after repair/replanning. The schemas intentionally allow metadata extensions; the runtime enforces that report revisions match the current run.

Required report lineage:

| Report | Role / stage | Required references |
| --- | --- | --- |
| Plan audit | Independent `auditor` at `plan_audit`, `stage: "plan"` | Current `plan_ref` in `evidence_reviewed` |
| Task result | Actor that started the task, at `execution` | Registered evidence and, for success, at least one artifact |
| Integration | `integrator` at `integration`, `AgentResult.task_id: "integration"` | All current task result refs in `evidence`, plus integration artifact(s) |
| Validation | Independent validator at `validation` | Current integration report ref in `evidence`; named checks actually performed |
| Global audit | Independent `auditor` at `global_audit`, `stage: "final"` | Current plan and current work gate report refs in `evidence_reviewed` |

Validators and auditors must use IDs distinct from the recorded orchestrator and contributors. Worker/integrator/orchestrator/human roles cannot act as validators. A report with `fail`, `reject`, `needs-human`, blocking issues, or high/critical findings does not establish completion. A later passing report alone does not erase a prior blocker: enter an explicit repair/revalidation loop.

## Human decisions

The runtime cannot obtain consent or authenticate a human. First obtain the decision through the real user/organizational channel and preserve the authority, scope, and reason as evidence. An existing user authorization may be recorded when it actually covers the current decision; never manufacture approval to unblock a run.

For a required `human:risk` gate, after importing the approval evidence:

```bash
uv run cordis gate human demo-v02 human:risk \
  --actor-id researcher --reason 'Record approval for the current plan' \
  --evidence evidence/ACTUAL_DIGEST.blob
```

Replace the illustrative reference with the import response. This command is valid only if that gate is required. `--deny` records refusal. Actor IDs and role claims are local operator input, not authentication.

To wait explicitly, transition to `waiting_for_human` with `--wait-gate human:NAME` (repeatable) and optionally `--resume STATE`. The recorded resume state must be the current stage or a legal next stage; resumption checks the selected gates and normal target-stage guards. `blocked` resumes at its suspended stage. Nested suspension is rejected. Waiting from `plan_audit` or `failure_triage` must resume at that exact stage, followed by an explicit normal transition; it cannot skip repair invalidation.

## Manual repair and replan

Manual runs retain explicit repair boundaries. Managed runs additionally require classified failure records and retry authorization before repair; use the managed execution commands below and the retry policy. Do not bypass that authorization with a raw transition.

1. Import evidence describing the observed failure.
2. Transition to `failure_triage` with `--evidence REFERENCE` from an allowed stage.
3. For local repair, transition to `execution` with `--repair-task T001` (repeatable) and evidence. The named tasks and their descendants become pending; work-dependent integration/validation/audit receipts become stale.
4. For an integration-only defect, return to `integration` with evidence. Successful task outputs remain, but integration and downstream gates must run again.
5. For a plan/contract defect, return to `plan`. Use `plan install` if the plan changes, then obtain a new plan audit and human decisions for that revision.

Installing a revised plan preserves run ID and original goal, increases the plan revision, and resets task/gate progress. A changed goal needs a new run. Historical evidence and events remain inspectable. High/critical findings have no risk-waiver command.

## Run directory and persistence

```text
.runs/<run-id>/
  run.json              authoritative snapshot, including plan and full event history
  plan.json             replaceable projection of the accepted plan
  events.jsonl          replaceable projection of recorded events
  tasks/                immutable AgentResult documents
  evidence/             imported evidence bytes
  artifacts/            immutable plan and work artifacts
  validation/           integration and validation reports
  audit/                audit reports and human decisions
  .writer-lock          persistent inode carrying the kernel writer flock
  .lock                 transient diagnostic owner identity; may survive a crash
  .dispatch-lock        persistent execution lease inode, inherited by workers
  workspaces/           retained task, dependency-base, and integration worktrees
  outcomes/             process specifications, logs, and durable receipts
```

Every read verifies the schema, invariants, event continuity, and registered evidence digests. A verified reload reconstructs `plan.json` and `events.jsonl` from `run.json`, so a crash between snapshot and projection writes cannot silently change accepted state. The authoritative snapshot is committed through temporary-file write, fsync, atomic rename, and directory fsync. Evidence is immutable by SHA-256 reference; old evidence is retained after repair.

The model uses short serialized mutations under a kernel flock on `.writer-lock`; never delete or replace that persistent lock inode. `.lock` records diagnostic ownership and may remain after a crash. A live/unknown owner fails closed. Use `recover-lock` for guarded recovery of a stale diagnostic marker; do not manually delete lock files. The execution lease is separate and inherited by command processes, so recovery cannot race a still-running worker after dispatcher death. Back up the whole run directory. Do not edit `run.json`, projections, or managed blobs to bypass a gate.

JSON input, each artifact, and the authoritative snapshot are limited to 16 MiB. Oversized snapshots are rejected before replacing the prior state. A storage failure after snapshot commit can leave projections stale; reload and inspect the latest state before retrying the command. Large experimental outputs should be represented by a bounded, inspectable manifest with hashes/provenance; the manifest is verified, external bytes are not automatically fetched or verified. Evidence files must be regular files, and managed artifact references reject traversal/symlinks. This is not a security boundary against a hostile local user who controls the run directory or impersonates role IDs.

## Software and science operation

For software, use discovery, explicit task contracts, independent plan audit, bounded implementation, integration, validation, and final audit. The integration receipt is mandatory even for a one-task run. PR creation and deployment remain external. Local command execution uses the explicit execution specification.

For science, extract the computational specification from human-supplied hypotheses, equations, models, and assumptions. Record the human's specification approval, plan implementation/experiments, then capture environment, parameters, seeds, outputs, and computational validation. Report measurements and anomalies without taking ownership of interpretation or final scientific conclusions. `done` means the computational deliverable satisfied its gates, not that a theory was established.

MCP access, capability selection, and external tool authorization remain responsibilities of the enclosing agent/operator environment. Managed Git changes are checked against `write_scope`, but worktrees are not a security sandbox. Commands retain the operator’s network, credential, and filesystem authority. Task `allowed_tools` remains declarative.

## Verification and troubleshooting

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest
uv run cordis schemas
```

Common errors are `SCHEMA_INVALID` (includes contract/property paths), `DAG_MISSING_DEPENDENCY`, `DAG_CYCLE`, `TRANSITION_INVALID`, `GATES_BLOCKED`, `REPORT_STALE`, `EVIDENCE_SCOPE`, `AUDIT_NOT_INDEPENDENT`, `EVIDENCE_CORRUPT`, and `RUN_BUSY`. Preserve the error and inspect the smallest affected stage before changing the plan.

See [v0.2 validation](VALIDATION_V0_2.md) for historical command evidence and [v0.3 migration](MIGRATION_V0_3.md) before configuring an existing v0.2 run. Historical validation does not establish v0.3 completion.


## Managed local execution

Prepare a separate trusted execution specification. This illustrative document uses three independent task IDs from the accepted plan:

```json
{
  "schema_version": "0.3",
  "max_workers": 3,
  "commands": {
    "T001": {"argv": ["python3", "task_one.py"], "timeout_seconds": 60},
    "T002": {"argv": ["python3", "task_two.py"], "timeout_seconds": 60},
    "T003": {"argv": ["python3", "task_three.py"], "timeout_seconds": 60}
  }
}
```

Scripts must exist in the selected committed repository base, or use an explicitly authorized absolute executable/script path. Each command runs with its task worktree as its working directory. Commands are argv vectors, not shell strings; their effects must remain within existing operator authorization. The adapter cannot make an untrusted command safe.

After the plan audit and applicable human gates pass, configure and dispatch using the recorded orchestrator identity:

```bash
uv run cordis execution configure RUN --repository /path/to/repository \
  --actor-id coordinator --reason 'Bind approved local execution'
uv run cordis execution run RUN execution.json \
  --actor-id coordinator --reason 'Run eligible isolated tasks'
uv run cordis execution recover RUN \
  --actor-id coordinator --reason 'Reconcile interrupted attempt outcomes'
uv run cordis execution integrate RUN \
  --actor-id integrator-one --reason 'Combine task commits'
```

Use the actual run ID and repository path. `execution run` still requires execution-stage eligibility. `max_workers` caps parallel work; dependencies and gates may permit fewer tasks. Ordinary task readiness/status commands remain read-only and do not dispatch work.

The specification must cover exactly the accepted plan's task IDs. `max_workers` is between 1 and 32; each positive timeout is at most 86400 seconds. Captured combined stdout/stderr is limited to 1 MiB; timeout or excess output fails the attempt. Commands receive no interactive stdin. Configuration binds a committed base once, before any task starts; it does not accept a specification or grant execution-stage eligibility.

`configure`, `run`, `recover`, `retry`, `migrate`, and `recover-lock` use the recorded orchestrator and require `--actor-id` and `--reason`. `integrate` fixes the role to `integrator`; `classify` fixes it to `failure-analyst`. Neither takes `--actor-role`. Classification and retry also require registered `--evidence` references. `execution scopes RUN` is read-only.

Write scopes accept exact files (`README.md`), trailing-slash subtrees (`src/`), or terminal `/**` (`src/**`). Other globs, absolute paths, traversal, and `.git` paths are rejected. Exact file scope does not authorize descendants, and `src/` does not authorize replacing `src` itself. Independent writes receive distinct worktrees; overlapping scopes need explicit integration even when isolation permits concurrency. Git changed-path checks cover tracked, nonignored untracked, deleted, and renamed resources, not arbitrary effects outside the worktree. Symlink and submodule outputs are rejected.

The scheduler settles a wave before routing failure, preserving successful siblings. Integration uses a dedicated worktree; the operator’s checkout is not the integration output. Inspect the resulting commit and evidence. Git integration does not replace the required integration report, independent validation, or global audit.

Run the [parallel fixture](../examples/parallel/README.md) with `uv run python examples/parallel/run.py --runs-dir /tmp/parallel-demo-runs` to inspect a disposable three-task repository, deliberate failure, and scoped recovery/retry workflow. It retains repository and run paths for inspection and uses illustrative reviewer declarations. Consult its output for actual outcomes.

After interruption, recover before dispatching more work. Durable receipts allow completed outcomes to be ingested without rerunning commands. A missing receipt is uncertain even if a file appears correct; classify the outcome and provide changed information and evidence before authorizing another attempt. No exactly-once guarantee applies to arbitrary command side effects. The failure record, fingerprint, and retry budget survive resume. See [Retry policy](../policies/RETRIES.md).

For example, after registering diagnosis and changed-work evidence:

```bash
uv run cordis execution classify RUN FAILURE local \
  --actor-id analyst-one --reason 'Diagnose the observed implementation defect' \
  --evidence evidence/DIAGNOSIS_DIGEST.blob
uv run cordis execution retry RUN FAILURE --change 'Correct the failing input handling' \
  --actor-id coordinator --reason 'Authorize the bounded repair' \
  --evidence evidence/NEW_CHANGE_DIGEST.blob
```

Replace illustrative references with actual import results. Retry requires at least one evidence reference new to the failure record, in addition to a nonempty change description. Authorization does not launch a command: use the guarded repair transition and then dispatch. Supply actual independent analyst attribution; an actor label does not manufacture a review. Keep repair within the smallest affected scope and obtain fresh downstream reports.

Changed output checks include ignored files, symlinks, submodules, FIFOs, sockets, devices, and empty directories that Git cannot preserve. Unchanged baseline symlinks and submodule placeholders remain allowed. Unsupported new outputs fail explicitly; ignored files require an explicit tracking decision instead of silently disappearing from the accepted commit. Git commands inherit execution ownership, so recovery cannot race a surviving Git child after dispatcher death.

Back up the complete run directory together with the configured Git repository, including its common Git objects. Linked worktrees depend on that repository; copying only the run directory is insufficient. Repository and workspace paths are absolute, so relocation requires manual repair rather than automatic restore.

## Versioned domain profiles

Use [v0.4 migration](MIGRATION_V0_4.md) for full preparation/package commands. `profiles show` returns a canonical definition; `profiles prepare PROFILE PLAN SPEC` emits a pinned plan on stdout. Initialize with the matching `--profile`. Preparation does not approve a plan or launch work. Replanning keeps the adopted definition and invalidates old approvals when input changes.

After successful managed integration, validate its worktree through real commands using the profile's reviewer roles. Import bounded result/review files and register a `result-package` manifest with `profiles package RUN MANIFEST --actor-id ID --actor-role recorder --reason TEXT`. This requires the validation stage. `profiles verify RUN REFERENCE` is read-only and checks current lineage and integrated Git bytes. Registration never completes a gate.

An `artifact-reviewer` submits a current ValidationReport naming `profile-package`, the registered `metadata.package_ref`, all package members and the integration report. Generic test success cannot stand in for a security or numerical review role. The runtime checks declared identities/roles and artifacts; it does not authenticate reviewers or infer substantive meaning from category labels.

Scientific runs additionally require actual approval of the pinned computational input. The shared driver accepts an explicit digest-bound authorization packet and otherwise refuses execution. Never fabricate consent or treat a test fixture receipt as a real researcher decision. The human owns the science.

Integrated files are read from immutable Git blobs with per-file 16 MiB bounds; symlink/submodule members and mismatched hashes/bytes fail. External evidence is preserved locally, not fetched from URLs. The whole run and original Git objects must be retained for verification. Large artifact federation, pruning, signed evidence, remote CI/PR adapters and MCP tools remain deferred.

## Actual review boundary in profile examples

The default example driver uses clearly labeled illustrative reviewer declarations. For an actual local acceptance run, supply an externally obtained plan-review record and stop before package/final approval:

```bash
.venv/bin/python examples/profiles/run.py science \
  --runs-dir .runs/acceptance --run-id science-acceptance \
  --approval approval.json --plan-review plan-review.json \
  --await-independent-review
```

The plan-review record contains decision=approved, actor_id, an inspectable source, plan_sha256 and specification_sha256. Both hashes use canonical_json on the checked-in fixture input, before substituting the fresh run ID. These are actual external declarations, not authentication; never invent a reviewer or its decision. The driver binds the current immutable plan plus the registered review record into the plan-audit receipt. Scientific approval remains separately required.

Independent-review mode preserves the workspace, package and commands report but returns status awaiting-independent-review with the run at validation. It does not pass profile-package, enter global_audit or complete. Obtain actual independent reviewers, import their evidence and record current ValidationReports using the appropriate declared roles. The package report cites metadata.package_ref, all member references and the current integration report. Then transition to global_audit, obtain/record the actual independent final audit referencing current plan/gate reports, and transition to done only when check confirms eligibility. Use the CLI for every mutation; never edit run.json or relabel fixture reports as actual independent judgments.
