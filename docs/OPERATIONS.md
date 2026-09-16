# Operations Guide

This document explains how to use the repository in its current `v0.1-foundation` state.

## 1. Current maturity

v0.1 provides:
- project-local Codex agent definitions;
- repository operating rules;
- reusable orchestration skill;
- policies;
- JSON contracts;
- architecture and domain profiles.

It does **not yet** provide a standalone state-machine runtime, automatic schema enforcement, worktree manager, observability backend, or packaged plugin. Those arrive in later roadmap milestones.

## 2. Clone

```bash
git clone git@github.com:Miguell-J/codex-orchestrator.git
cd codex-orchestrator
```

Because the repository is private, use an authenticated GitHub method available to your machine.

## 3. Using the project directly

Start Codex from the repository root so it can discover repository instructions/configuration according to the currently supported Codex behavior:

```bash
codex
```

Ask it to use the orchestration core for a non-trivial task. A useful first smoke test is:

```text
Use the orchestration-core skill.
Analyze this repository itself as a v0.1 architecture review.
Run discovery first, then have architect and quality-reviewer analyze the design,
then ask auditor for an independent conclusion. Do not modify files.
```

## 4. Reusing the architecture in another repository

Until v0.8 provides a formal installer, prefer one of two approaches.

### Project-local copy
Copy selected `.codex/`, `.agents/`, contracts, and policies into the target repository and adapt its `AGENTS.md`.

This is the safest method when project-specific configuration should be versioned with the codebase.

### Global personal installation
For personal reusable agents/skills, install or link them into the locations supported by the current Codex version. Treat this repository as the source of truth and document local adaptations.

Do not blindly overwrite an existing project's `AGENTS.md` or `.codex/config.toml`; merge policies deliberately.

## 5. Starting a software-engineering run

Recommended sequence:

1. state the goal and hard constraints;
2. choose software profile;
3. run `explorer` read-only;
4. use `architect` if alternatives/trade-offs exist;
5. use a human gate for business/risky choices;
6. use `planner` to produce a task DAG;
7. use `auditor` for plan audit;
8. execute ready tasks with bounded `worker` scopes;
9. use `integrator` for concurrent outputs;
10. run `tester`, `security-reviewer`, and `quality-reviewer` as required;
11. route failures through `failure-analyst`;
12. run final `auditor` review;
13. declare completion only under completion policy.

## 6. Starting a scientific run

Recommended sequence:

1. formalize the question and assumptions;
2. choose scientific profile;
3. gather source/context evidence as required;
4. compare method/experiment alternatives;
5. explicitly record human scientific decisions;
6. build a task DAG for derivations/experiments;
7. execute symbolic/numerical/simulation tasks with task-specific tools;
8. capture environment, parameters, seeds, provenance, and outputs;
9. validate reproducibility and numerical/mathematical correctness;
10. distinguish observations from interpretation;
11. run final audit.

## 7. Concurrency rules

Before parallel workers write:

- verify dependencies are satisfied;
- compare declared write scopes;
- if scopes may overlap, serialize or isolate in worktrees/branches;
- designate `integrator` ownership.

v0.3 is planned to automate these checks.

## 8. MCP use

Do not configure every MCP server globally for every agent.

Map capabilities to roles/tasks. Examples:

- explorer -> read-only repository/search tools;
- database task -> database tooling scoped to the approved environment;
- scientific numerical task -> Jupyter/scientific tools;
- GitHub/PR workflow -> GitHub capabilities;
- deployment -> privileged tools only behind explicit gate.

## 9. Updating the architecture

When changing orchestration semantics:

1. update relevant documentation;
2. update policies;
3. update affected JSON schemas;
4. update agent definitions/skills;
5. add an entry to `CHANGELOG.md`;
6. add migration notes for breaking contract changes.

## 10. Debugging a bad run

Ask in this order:

1. Was the goal/requirement wrong or ambiguous?
2. Was discovery incomplete?
3. Was the plan/contract wrong?
4. Did a worker violate scope?
5. Did concurrent outputs conflict?
6. Did validation miss the actual risk?
7. Did the orchestrator route a failure incorrectly?
8. Did the auditor have enough independent evidence?

Do not solve every bad run by adding more agents. Fix the control failure first.

## 11. Recommended next implementation work

The best next coding milestone is v0.2:

- choose a small runtime language (Python or TypeScript are natural options);
- implement JSON Schema validation;
- implement a DAG validator;
- implement `RunState` persistence;
- implement legal state transitions;
- create a run artifact directory convention;
- add unit tests around transitions and completion gates.

That work should be intentionally thin: Codex remains the agent runtime; this project provides control semantics around it.
