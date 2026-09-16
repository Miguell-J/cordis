# Scientific Research Profile

This profile specializes the same orchestration kernel for mathematical, computational, and experimental research.

## Principle

Scientific orchestration must distinguish:

1. an implementation working;
2. an experiment being reproducible;
3. the numerical/mathematical method being valid;
4. the scientific interpretation being justified.

Passing one level does not imply the next.

## Typical workflow

```text
question / idea
 -> problem formalization
 -> assumptions and definitions
 -> literature/context review when needed
 -> method alternatives
 -> human hypothesis/method gate when normative
 -> experiment/derivation plan
 -> plan audit
 -> symbolic/numerical/simulation work
 -> result integration
 -> mathematical/numerical/reproducibility validation
 -> interpretation gate when needed
 -> final audit
```

## Suggested dynamic specialist roles

These do not all need permanent TOML files in v0.1. They can be instantiated from the generic roles until repeated use justifies dedicated definitions.

- `problem-formalizer`
- `literature-researcher`
- `math-reviewer`
- `experiment-designer`
- `symbolic-worker`
- `numerical-worker`
- `simulation-worker`
- `notebook-worker`
- `reproducibility-reviewer`
- `statistical-reviewer`
- `numerical-validator`

## Tool plane examples

- Jupyter;
- Python/Julia/C++ scientific toolchains;
- SymPy or CAS tooling;
- PDE/ODE solvers;
- simulation runtimes;
- GPU/HPC resources;
- literature/document retrieval;
- datasets;
- Git/GitHub;
- MCP-Stack/One capabilities.

Tool access remains least-privilege and task-specific.

## Scientific task contract additions

Where applicable, include:

- mathematical assumptions;
- units/dimensions;
- equations/model version;
- boundary/initial conditions;
- discretization;
- tolerances;
- parameter ranges;
- random seeds;
- data provenance;
- expected invariants/conservation laws;
- benchmark/reference cases;
- falsification criteria.

## Validation layers

### Reproducibility
Can another worker reproduce the result from recorded artifacts?

### Numerical validity
Are convergence, stability, conditioning, discretization error, and tolerances adequate?

### Mathematical validity
Are derivations, assumptions, domains, regularity conditions, and theorem hypotheses respected?

### Statistical validity
When relevant, are sample size, uncertainty, bias, leakage, multiple comparisons, and inference handled correctly?

### Source validity
Are external claims traceable to appropriate sources rather than repeated from model memory?

### Interpretation validity
Does the evidence support the scientific conclusion actually stated?

## Human gates commonly required

- choosing among scientifically meaningful hypotheses when evidence does not decide;
- changing the interpretation of a result;
- discarding anomalous data;
- changing a model to fit desired results;
- making strong claims beyond validated evidence;
- committing expensive compute/resources beyond configured budget.

## Evidence examples

```yaml
experiment:
  commit: <sha>
  environment: <lockfile/container>
  seed: 4217
  parameters:
    dt: 0.001
    samples: 100000
  data_source: <provenance>
  tolerances:
    atol: 1e-9
    rtol: 1e-7
  outputs:
    - notebook
    - raw results
    - figures
    - validation report
```

## Relationship to software engineering

Scientific projects still use software engineering validation for code quality and reproducibility. Scientific validation is an additional layer, not a replacement.
