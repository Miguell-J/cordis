# Cordis 0.5 validation and remaining work

This is the historical Windows implementation record. Subsequent Linux branch
integration and current local verification are recorded in
[the 2026-10-17 integration report](VALIDATION_MERGE_2026_10_17.md).

Local environment: Windows, portable CPython 3.13.15, locked dependencies and
official MCP SDK 2.2.0. This is an unreleased implementation, not a production
milestone or a claim that the entire prompt is complete.

Executed evidence during implementation:

- Focused provider/catalog/contracts/DAG/boundary tests: 94 passed, one POSIX FIFO
  test skipped. Providers used actual controlled child processes, not billed models.
- Native facade tests through the real SDK over memory, stdio and HTTP: 3 passed.
- Final schema/HTTP trust-boundary and native facade battery outside the sandbox:
  6 passed. Loopback calls repeatedly timed out inside the Windows sandbox.
- Opt-in end-to-end test with the unmodified sibling MCP One and a controlled
  native downstream: one passed outside the sandbox. MCP One `--check` passed.
- Ruff checks and strict mypy with the existing Linux kernel target passed
  (`mypy --platform linux src`, 41 modules). Formatting was applied.
- All 13 canonical schemas validated. The portable SDK discovery example ran.
- Wheel and sdist built. An isolated wheel environment loaded all schemas, searched
  the packaged catalog, and ran the legacy namespace with its deprecation warning.

The full Windows suite was attempted: 199 passed, one skipped, 47 failed and 65
setup errors. Managed execution/storage tests require POSIX leases, `/proc` and
Linux filesystem behavior. That run also exposed the old CLI version expectation,
which was corrected and covered by the later selected battery. This does **not**
establish a green full suite. Full Linux checks and the complete software fixture
must still be run. A later selected battery was running when publication was
requested; its result is not assumed here. The user explicitly prioritized push
and deferred remaining tests.

No catalog server was automatically installed/enabled. Catalog status is distinct
from integration: 23 verified metadata entries, eight declarative profiles, the
Cordis native facade/client and the MCP One transport path were implemented.
Compose/Stack deployment, individual server launches, database credentials,
live Codex/Claude account execution and comparative A/B/C trials remain unvalidated.

Prioritized follow-up: full Linux CI and executable examples; actual independent
review; live provider sessions and version compatibility; operator-reviewed server
enrollment; real equivalent benchmark trials; write/approval adapters and portable
managed leases. OAuth/public deployment, automatic installers/client-config writes,
global budgets and measured history-based routing are not implemented.

Files and boundaries are described in [Cordis operations](CORDIS.md),
[ADR 0004](adr/0004-cordis-capability-adapters.md) and the changelog. No GED/ERP
files, Git remote names, gateway code or MCP Stack dependency pins were changed.
