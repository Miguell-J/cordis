# ADR 0002: Isolated local execution and explicit recovery

Status: accepted design for the v0.3 implementation; validation evidence is recorded separately.

## Context

The v0.2 kernel records task activity performed externally. v0.3 needs bounded parallel execution and restart recovery while preserving provider independence, explicit authority, evidence lineage, and every existing completion gate.

## Decision

Use an outer local executor for trusted argv commands. A separate versioned execution specification maps exactly the plan's task IDs to argv vectors and timeouts, with a bounded worker count. The runtime does not infer commands from task prose, call a model SDK, or dispatch Codex agents automatically. Core modules contain pure scope, retry, and recovery rules; subprocess and Git effects belong to adapters.

Bind a clean Git repository and committed base before tasks start. Each attempt receives a separate branch/worktree; dependent tasks receive the combined dependency output. Supported scopes are exact files, trailing-slash directory subtrees, and terminal `/**`. Unsupported globs, traversal, absolute paths, and `.git` resources are rejected. Check tracked, untracked, deleted, and renamed resources before accepting a commit. Preserve successful siblings when a wave fails.

Integrate task commits in a dedicated worktree without changing the operator's checkout. A successful Git combination is an artifact, not an integration approval. Current integration reports, independent validation, global audit, and applicable human gates still govern completion.

Persist attempt intent before launching commands and record durable process receipts. Commands have explicit timeouts, bounded captured output of 1 MiB, and no interactive stdin. Settle a wave before triage or revision changes. Explicit recovery ingests established outcomes; a missing receipt means uncertain effects and requires diagnosis and changed-work authorization before another attempt. Arbitrary command side effects do not have an exactly-once guarantee.

Use Linux/local filesystem locks: persistent `.writer-lock` serializes short state mutations, `.lock` carries diagnostic owner identity, and `.dispatch-lock` carries an execution lease inherited by command processes. Keep lock inodes stable. Stale-marker recovery acquires the writer lock and proves owner absence; unknown ownership fails closed. A surviving worker prevents dispatch/recovery from racing its effects.

Keep versioned RunState snapshots. New v0.3 state has nullable execution bookkeeping; explicit migration preserves validated v0.2 evidence and control history without fabricating historical attempts. Compatible manual v0.2 workflows remain available until migration.

## Consequences

Worktrees provide repository isolation and reviewable outputs; they are not an OS security sandbox. Commands retain the operator's filesystem, network, credentials, and external side-effect authority. Actor IDs are trusted declarations, not authentication. Task `allowed_tools` remains declarative. Capability/MCP enforcement and production domain profiles remain later milestones.

Retained worktrees, receipts, immutable artifacts, and history make interruption inspectable but consume local disk. The operator must preserve the whole run directory and inspect uncertain effects. Retry policy requires changed information, new registered evidence, classification, and remaining budget; restarting does not replenish counters.

See [Operations](../OPERATIONS.md), [migration](../MIGRATION_V0_3.md), and [retry policy](../../policies/RETRIES.md) for operational details. This decision is not a release or validation claim.
