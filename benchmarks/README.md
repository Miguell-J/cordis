# Equivalent Cordis A/B/C trials

This protocol measures agent outcomes, not catalog search microbenchmarks.
No model comparison has been run or claimed by this repository.

Use three arms: A = the same Codex/Claude without Cordis or extra MCPs;
B = the same agent with directly registered, reviewed MCPs;
C = the same agent with Cordis progressive discovery. Pin the provider CLI/model,
repository commit, task/acceptance specification, tools/package versions, data,
network permissions, time/cost/context budgets and machine image. Match enabled
capabilities in B and C; only the discovery interface changes. Randomize arm order
and use fresh equivalent isolated workspaces and independent repeated trials.

Require objective hidden acceptance checks plus a separate review. Capture actual
agent exit, verification exit, regression counts, monotonic elapsed time, native
token usage/cost where available, tool calls, human interventions, failure class,
and recovery outcome. Save stdout/stderr and verifier artifacts as immutable evidence
with SHA-256 digests. A model's success claim is not correctness evidence. Do not
retry uncertain mutating operations automatically just to improve a benchmark score.

Enter the measured per-trial fields in `results.json` and run
`uv run python benchmarks/score.py results.json`. The scorer checks matching task,
replicate and conditions across A/B/C and verifies each local evidence digest.
It reports success rates and observed averages with sample counts. Missing usage/cost
remain null and are never filled with estimates or zero. Human/scientific judgment,
evidence authorship and experimental fairness still require actual independent review.

Each record has `arm`, `task_id`, `replicate`, `conditions_hash`, `agent_exit_code`,
`verification_exit_code`, `regressions`, `elapsed_seconds`, `evidence_file` and
`evidence_sha256`. Optional nonnegative measured fields are `input_tokens`,
`output_tokens`, `cost_usd`, `tool_calls`, `human_interventions`; an optional boolean
`recovered` records actual recovery. `conditions_hash` should cover all the pins and
budgets above. Store records/evidence under a private experiment directory; never
include credentials or raw secrets. Results require matching A/B/C trials, not a
made-up sample report. The tests use synthetic records only to verify scorer logic.
