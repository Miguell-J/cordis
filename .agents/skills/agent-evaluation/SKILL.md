---
name: agent-evaluation
description: Build reproducible, quantitative agent/workflow evaluation datasets and separate offline control regressions from actual model evaluations.
---

# agent-evaluation

Run from this repository root. Follow [evaluation design](../../../docs/EVALUATIONS.md).

1. Run `make eval-offline` for versioned golden recommendations and canonical plan/DAG validation; run `make test` for real runtime gates, artifacts and execution.
2. Version independently specified expected outcomes. Include tool unavailability, malicious tool prose, invalid/cyclic plans and forged human approval.
3. Compare candidates against deterministic rules using matched datasets. Capture case IDs, assertions, counts, actual outputs, latency, model calls and measured costs.
4. The optional Promptfoo config can evaluate an explicitly installed executable with `make eval-promptfoo PROMPTFOO_BIN=/absolute/path/to/promptfoo`; inspect its dependency audit first. No automatic install or paid provider exists.
5. Offline reference success does not measure LLM planning quality, injection resistance or artifact quality. Model evaluation requires real candidate outputs and objective artifact/runtime checks; no self-scoring completion claim.

Keep providers/evaluation adapters outside the kernel. Use synthetic fixtures and telemetry disabled; never publish sensitive prompts/results.
