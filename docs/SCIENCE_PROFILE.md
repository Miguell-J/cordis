# Scientific Experimentation Profile

This profile specializes the orchestration kernel for **computational experimentation**.

It is intentionally not a tutoring system, an autonomous scientist, or a replacement for the human researcher. The human supplies the scientific idea, mathematical formulation, hypotheses, assumptions, interpretation, and final scientific judgment. The orchestrator turns that specification into reproducible computational experiments, implementations, metrics, figures, benchmarks, and validation artifacts.

## Core principle

The scientific profile exists to implement and test a human-defined idea computationally.

```text
HUMAN OWNS
├── scientific question
├── hypothesis
├── mathematical model
├── equations and assumptions
├── physical interpretation
├── scientific judgment
└── final conclusions

SYSTEM OWNS
├── experiment specification
├── computational design
├── implementation
├── execution
├── parameter sweeps
├── data collection
├── metrics
├── plots and figures
├── benchmarks
├── numerical robustness checks
├── reproducibility artifacts
└── computational validation
```

The system may detect implementation inconsistencies, numerical pathologies, missing experimental controls, or ambiguities in the supplied specification. It must not silently replace the user's hypothesis, mathematical model, or scientific interpretation with its own.

---

## What this profile is not

This profile should not default to:

- teaching the underlying mathematics;
- choosing the research question;
- inventing the central hypothesis;
- deciding the physical interpretation of results;
- rewriting the mathematical model because another model appears preferable;
- presenting numerical agreement as proof of a theory;
- turning exploratory correlations into scientific conclusions.

If the supplied mathematical specification is incomplete or contradictory enough to prevent implementation, the system should surface the exact ambiguity and request a human decision when required by policy.

---

## Canonical workflow

```text
human idea / equations / hypothesis
        ↓
experiment intake
        ↓
specification extraction
        ↓
computational experiment design
        ↓
plan audit
        ↓
implementation DAG
        ↓
execution / simulation / sweeps
        ↓
metrics + benchmarks + figures
        ↓
computational validation
        ↓
reproducibility audit
        ↓
results package
        ↓
human scientific interpretation
```

A typical run does **not** contain an autonomous "scientific interpretation" stage before completion. The system reports measurements, uncertainties, robustness evidence, failures, anomalies, and observed patterns. The human decides what they mean scientifically.

---

## Scientific orchestration layers

### 1. Experiment intake

Translate the human-provided scientific specification into explicit computational inputs without changing its meaning.

Capture, where applicable:

- equations and model version;
- assumptions;
- parameters;
- units and dimensions;
- initial conditions;
- boundary conditions;
- domains;
- invariants or conservation laws supplied by the researcher;
- desired observables;
- desired comparisons;
- target figures;
- requested metrics;
- falsification or comparison criteria supplied by the researcher.

The output is an experiment specification, not a new theory.

### 2. Computational experiment design

Choose how to test the supplied idea computationally.

Typical decisions include:

- solver families;
- discretization strategy;
- precision;
- tolerances;
- parameter sweep ranges;
- random seeds;
- baseline/reference implementations;
- benchmark protocol;
- sampling strategy;
- data capture;
- checkpointing;
- CPU/GPU/HPC execution strategy;
- convergence and sensitivity tests.

When multiple computational methods are reasonable, the system may compare them. If changing the computational method would materially change the scientific meaning of the experiment, escalate to the human.

### 3. Implementation

Implement the experiment in bounded workers.

Common dynamic roles:

- `experiment-planner`
- `numerical-methods-planner`
- `symbolic-worker`
- `numerical-worker`
- `simulation-worker`
- `data-worker`
- `benchmark-worker`
- `figure-worker`
- `notebook-worker`

These roles do not all need permanent TOML files. Generic workers can instantiate them until repeated use justifies dedicated agent definitions.

### 4. Execution

Execute the experiment while recording provenance.

Examples:

- integrate an ODE/PDE system;
- run Monte Carlo experiments;
- execute parameter sweeps;
- run optimization experiments;
- compare numerical schemes;
- simulate a mechanical or geometric system;
- run GPU kernels;
- execute symbolic preprocessing required by the supplied model;
- generate datasets derived from the experiment.

### 5. Metrics and benchmarking

Scientific computation must produce inspectable measurements, not only attractive plots.

Depending on the problem, capture:

- wall-clock time;
- CPU/GPU utilization;
- memory usage;
- convergence rates;
- residuals;
- constraint violations;
- invariant/conservation drift;
- discretization error estimates;
- sensitivity to timestep/grid resolution;
- sensitivity to solver tolerances;
- sensitivity to initial perturbations;
- variance/uncertainty;
- throughput;
- numerical stability indicators;
- comparison against analytic/reference cases supplied or approved by the human.

### 6. Figures and result artifacts

Plots are generated from recorded experiment data and must remain traceable to the configuration that produced them.

Typical outputs:

- time-series figures;
- phase portraits;
- parameter heatmaps;
- convergence plots;
- residual/error plots;
- performance plots;
- benchmark tables;
- CSV/Parquet/JSON result data;
- notebooks;
- machine-readable metadata.

### 7. Computational validation

Validation asks:

> Did the implementation faithfully and robustly execute the experiment that the human specified?

It does **not** ask:

> Is the human's theory ultimately correct?

Validation categories are described below.

---

## Validation layers

### Implementation fidelity

Check that code matches the supplied experiment specification:

- equations were transcribed correctly;
- signs, indices, units, parameter values, and conventions are preserved;
- boundary and initial conditions are implemented as supplied;
- the requested observable is the one actually measured;
- parameter sweeps cover the declared domain;
- data transformations are documented.

### Numerical validity

Check computational reliability:

- convergence under refinement;
- stability where applicable;
- conditioning;
- discretization error;
- tolerance sensitivity;
- floating-point sensitivity;
- solver agreement where useful;
- invariant/conservation drift where applicable;
- benchmark/reference consistency where available.

### Reproducibility

Check whether another worker can reproduce the result from recorded artifacts.

Require, where applicable:

- source commit;
- environment/lockfile/container;
- random seeds;
- hardware metadata;
- input data provenance;
- parameter configuration;
- solver versions;
- tolerances;
- command or notebook entry point;
- generated artifact manifest.

### Statistical validity

When relevant to the experiment, check:

- sample size;
- uncertainty estimates;
- variance;
- train/test leakage for ML experiments;
- repeated trials;
- multiple-comparison issues;
- robustness across seeds;
- confidence/credible intervals when requested.

This validates the computation and analysis procedure, not the scientific meaning assigned to the result.

### Benchmark validity

Check that comparisons are fair:

- same hardware/environment when required;
- warmup policy recorded;
- comparable accuracy targets;
- comparable precision;
- identical datasets/initial conditions where appropriate;
- enough repetitions;
- timing methodology documented.

### Result integrity

Check that reported tables and figures correspond to actual recorded data and that no unsupported result is fabricated or inferred from missing runs.

---

## Human gates

Human approval is required when the workflow would change the scientific content rather than merely the computational implementation.

Common gates include:

- changing the hypothesis;
- changing governing equations or mathematical model;
- changing assumptions with scientific significance;
- changing the definition of the measured quantity;
- discarding anomalous data for scientific reasons;
- selecting among scientifically distinct interpretations;
- changing the experiment specifically to obtain a desired conclusion;
- extrapolating beyond the validated computational regime;
- committing expensive compute/resources beyond configured budget;
- choosing between computational alternatives that alter the scientific question.

Routine choices such as file layout, plotting library, parallelization strategy, implementation language, or solver tuning within the approved experimental meaning normally do not require human interruption.

---

## Failure routing

Failures should return to the smallest effective stage.

```text
validation failure
      │
      ▼
failure triage
  ┌────────────┬──────────────┬────────────────┐
  ▼            ▼              ▼                ▼
code bug   numerical issue  experiment-plan  scientific ambiguity
  │            │              │                │
  ▼            ▼              ▼                ▼
repair      redesign       replan          HUMAN
implementation computation experiment
```

Examples:

- wrong array indexing -> implementation repair;
- unstable timestep -> numerical-method redesign;
- missing baseline -> experiment replan;
- ambiguous definition of the observable -> human gate.

---

## Tool plane and MCP-One/MCP-Stack

The scientific profile is designed to pair naturally with capability-routed MCP infrastructure.

The orchestrator requests capabilities rather than hard-coding specific servers whenever possible.

Example:

```yaml
capability: numerical_compute
requirements:
  python: true
  gpu: optional
  filesystem: workspace
  network: false
```

MCP-One may resolve that request to an available provider such as Jupyter, a remote numerical service, or another MCP server. MCP-Stack provides the underlying integration/runtime infrastructure.

Typical capabilities include:

- `symbolic_compute`
- `numerical_compute`
- `simulation`
- `data_processing`
- `benchmarking`
- `plotting`
- `gpu_compute`
- `hpc_compute`
- `artifact_storage`
- `source_control`

Tool access remains least-privilege and task-specific.

---

## Scientific task contract additions

Where applicable, extend the generic task contract with:

- model/equation identifier;
- exact equations supplied by the human;
- assumptions;
- units/dimensions;
- domain;
- initial/boundary conditions;
- discretization;
- precision;
- tolerances;
- parameter ranges;
- random seeds;
- required observables;
- expected invariants;
- benchmark/reference cases;
- requested plots;
- requested metrics;
- output data format;
- compute budget;
- reproducibility requirements.

---

## Example experiment contract

```yaml
experiment_id: EXP-001
objective: Measure perturbation growth for the supplied dynamical system.

human_specification:
  model: jacobi_metric_system_v1
  equations_source: notes/equations.md
  hypothesis: supplied-by-researcher

parameters:
  energy: [1.0, 2.0, 5.0]
  epsilon: [1e-8]

methods:
  integrators:
    - DOP853
    - RK45
  rtol: 1e-9
  atol: 1e-11

metrics:
  - trajectory_separation
  - energy_drift
  - estimated_growth_rate
  - wall_time

validation:
  - tolerance_sensitivity
  - timestep_or_solver_comparison
  - reproducibility

outputs:
  - raw_results
  - summary_table
  - separation_vs_time_figure
  - convergence_figure
  - benchmark_report
```

---

## Recommended experiment artifact layout

```text
experiment-001/
├── README.md
├── specification.yaml
├── src/
│   ├── model.py
│   ├── experiment.py
│   └── metrics.py
├── notebooks/
│   └── analysis.ipynb
├── configs/
│   └── baseline.yaml
├── results/
│   ├── raw/
│   ├── summary.csv
│   └── metadata.json
├── figures/
│   ├── primary.png
│   ├── convergence.png
│   └── benchmark.png
└── reports/
    ├── validation.md
    └── benchmark.md
```

---

## Evidence example

```yaml
experiment:
  commit: <sha>
  environment: <lockfile/container>
  hardware:
    cpu: <model>
    gpu: <model-or-null>
  seed: 4217
  parameters:
    dt: 0.001
    samples: 100000
  tolerances:
    atol: 1e-11
    rtol: 1e-9
  execution:
    command: python -m experiments.exp001
    exit_code: 0
  validation:
    convergence: pass
    reproducibility: pass
    invariant_drift_max: <value>
  outputs:
    - results/summary.csv
    - figures/primary.png
    - reports/benchmark.md
```

---

## Relationship to software engineering

Scientific experiments are still software and therefore inherit core engineering requirements such as version control, bounded writes, tests, dependency management, error handling, artifact integrity, and reproducibility.

The scientific profile adds experiment-specific requirements such as numerical robustness, benchmark fairness, configuration provenance, and result traceability.

The orchestrator is therefore best understood as a **computational laboratory operator**: it converts the researcher's mathematical specification into reliable experimental evidence while leaving the science itself under human ownership.

## Executable v0.4 contract

Adopt `profiles prepare science PLAN SPEC` using an `experiment-spec` document. Preserve the supplied equations/model/assumptions/initial conditions and record methods, precision, parameters, seeds, tolerances, validation and a benchmark protocol. The canonical definition and input are fixed in plan evidence; scientific changes require replan and fresh real human authorization. A bound `human:specification` receipt must cite the current immutable plan/specification.

Mandatory checks: `fidelity` by `implementation-validator`, `numerical` by `numerical-validator`, `reproducibility` by `reproducibility-validator`, `benchmark` by `benchmark-validator`, and `result-integrity`/`profile-package` by `artifact-reviewer`. Check labels do not substitute for actual independent numerical/code review.

The result package requires integrated code, canonical specification, raw data, summaries, figures, metrics and benchmark artifacts; environment, validation and reproduction commands/results are explicit registered evidence. Integrated bytes are compared with current Git objects. SVG is an accepted figure format; figures must be traceable to recorded data. Reproduction compares deterministic numerical outputs using declared tolerances, excluding volatile timing and hardware fields.

The [reference fixture](../examples/profiles/science/README.md) proposes an oscillator computation for human approval. Its controlled tests do not establish researcher consent or theoretical validity. The shared example refuses real execution without digest-bound authorization. Scientific interpretation remains outside the kernel and outside computational completion. MCP capability resolution described above remains future v0.5 work.
