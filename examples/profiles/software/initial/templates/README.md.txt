# CSV Stats

Dependency-free bounded streaming CSV statistics.

```sh
python -m csvstats.cli --input input.csv
python validate.py ci
```

CSV header must be `group,value`. Returns JSON `schema_version: 1` and sorted group statistics (`count`, `sum`, `mean`, population `variance`). Limits and trust boundary are in docs/security.md; validation and local CI in docs/test-strategy.md and docs/ci.md. Invalid input exits 2 with safe JSON stderr. No file writes, network, external PR or deployment. Population variance is descriptive computation, not a scientific inference. Floating arithmetic is approximate; no universal numerical-accuracy claim.
