# Changelog

All notable architectural and contract changes should be recorded here.

## [Unreleased]

### Changed

- refocused the scientific profile from broad autonomous research assistance to **human-led computational experimentation**;
- made scientific ownership explicit: the human owns the question, hypothesis, mathematics, model, interpretation, and final conclusions;
- assigned the system responsibility for experiment planning, implementation, execution, parameter sweeps, metrics, figures, benchmarks, numerical robustness, reproducibility, and computational validation;
- replaced autonomous `problem-formalizer`, `math-reviewer`, and interpretation-oriented defaults with experiment/computation-oriented roles;
- distinguished implementation/numerical validation from validation of the human's scientific theory;
- added scientific failure routing for code bugs, numerical pathologies, experiment-plan defects, and scientific ambiguities;
- documented MCP-One/MCP-Stack as a future capability-routing/infrastructure layer for scientific workers;
- updated the v0.4 roadmap milestone to require a reproducible human-specified computational experiment rather than autonomous scientific reasoning;
- made future cross-provider adapters, including Claude/Claude Code, explicit while keeping Codex as the first plugin runtime.

### Architecture decision

**Human owns the science; the orchestrator owns the computational laboratory.**

The system may report measurements, anomalies, uncertainty, numerical failures, robustness evidence, and observed patterns. It must not silently replace the supplied scientific hypothesis/model or claim ownership of the final scientific interpretation.

---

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
