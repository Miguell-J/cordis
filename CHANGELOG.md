# Changelog

All notable architectural and contract changes should be recorded here.

## [0.1.0-foundation] - 2026-09-16

### Added

- four-plane architecture: Control, Work, Tool, and Evidence;
- workflow state model from intake through final audit;
- independent `orchestrator` and `auditor` roles;
- 11 base agent definitions;
- orchestration-core skill;
- software-engineering and scientific-research profiles;
- failure triage and minimal-loop recovery model;
- human-gate policy;
- risk classification;
- retry budgets;
- least-privilege tool policy;
- evidence-first completion policy;
- JSON schemas for task, plan, agent result, validation report, audit report, and run state;
- architecture, protocol, operations, and roadmap documentation;
- staged roadmap from v0.1 foundation to v1.0 Codex plugin.

### Architecture decisions

- agent TOML files define roles, not the global workflow;
- workflow logic lives primarily in reusable skills, contracts, policies, and run state;
- the orchestrator may supervise tasks but may not serve as its own independent auditor;
- failure feedback loops return to the smallest effective stage;
- human interaction is risk/authority-driven rather than mandatory after every failure;
- software and scientific work share one orchestration kernel;
- MCP/tool access is role- and task-scoped under least privilege;
- parallel direct writes require non-overlapping scopes or explicit isolation/integration.

### Not yet implemented

- machine-enforced state transitions;
- JSON schema runtime validation;
- worktree/branch isolation manager;
- automatic Codex subagent dispatch runtime;
- observability/evaluation backend;
- installer/updater;
- packaged Codex plugin.

These are intentionally deferred to subsequent roadmap milestones.
