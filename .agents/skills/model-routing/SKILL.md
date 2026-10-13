---
name: model-routing
description: Experiment offline with model selection by quality, measured cost, latency and availability, including deterministic fallback and human review.
---

# model-routing

Run from this repository root. See [evaluation limits](../../../docs/EVALUATIONS.md).

1. Run `.venv/bin/python -m evaluations.model_routing` and `make eval-offline`.
2. Replace synthetic estimates only with timestamped, comparable measurements from an explicitly authorized experiment; record uncertainty and missing observations.
3. Require availability, quality threshold and budget constraints before considering a model; use stable cost/latency/ID ordering and no selection when none qualifies.
4. Keep high/critical decisions in human review. A routing recommendation has no execution, security or privileged-operation authority.
5. Compare routing accuracy, fallback frequency, measured latency and costs with simple rules before introducing a vendor adapter. Do not infer token usage or real prices from synthetic fixtures.

No live model/provider is configured by this skill. Preserve provider-neutral core and current gate semantics.
