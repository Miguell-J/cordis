# ADR 0003: Pinned production domain profiles

Status: accepted for v0.4; acceptance evidence is recorded separately.

## Context

The v0.3 control kernel can execute isolated local work, but its software/science conventions are mostly prose. Domain completion needs reproducible inputs, appropriate reviewers and complete result artifacts without adding scientific computation or provider dependencies to the kernel.

## Decision

Adopt profiles explicitly by compiling a schema-validated specification and canonical definition into `plan.metadata.domain_profile`. Definitions live once in `profile-definition.schema.json`; they declare version, check-to-role mappings, artifact category origins and human obligations. The complete snapshot is immutable plan evidence. Plan replacement cannot remove or weaken an adopted definition. Existing unbound plans and v0.2/v0.3 runs retain their behavior.

Keep the existing DAG, states, process/Git adapters, retries and completion predicate. Generic rules add the pinned checks and enforce their declared reviewer roles. Domain specification structure belongs to JSON Schemas; equations, methods and product behavior belong to external implementations and examples. No model provider or MCP infrastructure is imported by the core.

Register a versioned result manifest after integration. Bind it to run identity, immutable plan, plan/work revisions, canonical specification digest and current successful Git integration. Each member identifies a safe relative path, category, origin, registered reference, digest and size. Integrated categories are compared to ordinary Git blobs at the selected commit, rejecting symlinks and mismatched bytes. External review evidence is explicitly distinguished from integrated outputs. The canonical specification file must match the pinned specification digest.

Registration is not approval. An independent artifact reviewer must cite the registered package and all members to satisfy `profile-package`. The same integrity/lineage checks run again on report ingestion. All ordinary validation and final audit gates remain mandatory.

Science requires an externally obtained human decision covering the current immutable plan/specification. The example refuses execution without a digest-bound authorization packet. Controlled test authorizations are labeled fixtures and do not establish real researcher consent. Scientific interpretation and conclusions remain human-owned.

## Alternatives and consequences

Leaving profiles as prompts would not enforce evidence completeness. Adding separate software/science engines would duplicate orchestration. A plugin framework and remote capability resolution would exceed this milestone. Pinned contract data plus small adapters provides deterministic local enforcement with fewer moving parts.

Canonical definitions are deliberately closed; adding or changing a profile/version requires reviewed contracts and tests. Hashes establish preserved bytes, not truthful authorship. Category labels and scientific meaning still need independent review. External evidence is not magically proven by a commit label. Large artifacts remain bounded at 16 MiB per registered file; federated storage is deferred.

The local trusted-operator, Linux, worktree, credential and arbitrary-side-effect limitations of ADR 0002 remain. No publication, deployment, OAuth, GitHub workflow adapter, MCP capabilities or autonomous science is introduced.
