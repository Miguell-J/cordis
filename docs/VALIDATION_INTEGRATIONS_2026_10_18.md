# Integration preset validation — 2026-10-18

## Scope and result

The user approved twenty science/software MCP integrations and requested changes
on `main`, without new branches. This increment adds reviewed recipes, native
client exports and local prerequisite diagnostics. It does not represent acceptance
of twenty running external services or a complete v0.5 release.

The registry contains 20 presets: 14 stdio recipes with reviewed package/image
versions and 6 hosted HTTP endpoints. The discovery catalog contains 35 entries.
Seven new integration profiles join eight preserved legacy capability profiles.
See [integration setup](INTEGRATIONS.md) and the checked sources embedded in
`src/cordis/capabilities/data/integrations.json`.

## Executed checks

| Check | Observed result |
| --- | --- |
| Focused preset and catalog tests | 31 passed in 15.57 seconds |
| Full pytest suite, Python 3.14.3 | 466 passed, 7 skipped in 194.52 seconds |
| Ruff lint | Passed |
| Ruff format | 166 files formatted |
| Strict mypy | 49 source files passed |
| Existing canonical contracts | All 15 valid |
| New recipe schema | Loaded and enforced independently by the outer adapter; malformed recipes rejected in regression tests |
| `git diff --check` | Passed |
| Wheel and source distribution | Built successfully, wheel built from the sdist |
| Fresh temporary wheel installation | Dependencies installed from local cache; import resolved inside the installed prefix, outside the checkout |
| Installed client exports | 20 Codex entries and 20 Claude Code entries serialized successfully |
| Installed Cordis export | 5 compatible HTTP endpoints; 15 unsupported recipes reported explicitly; Manifest validation passed |
| Installed CLI doctor | Passed; every row retains `live_verified:false` |

The seven skipped checks require explicit opt-in: five Docker worker cases, one
running Stack case and one sibling MCP One case. Their previous acceptance is
recorded in [general validation](VALIDATION_GENERAL_2026_10_18.md); it is not
reported as a rerun in this increment.

The initial sandboxed suite could not create its local MCP fixture socket
(`PermissionError`); a focused reproduction confirmed the environment restriction.
That run was interrupted and the full suite rerun with authorized local socket
access. The first offline build was also blocked from writing the uv cache; the
same build succeeded with authorized cache access. No implementation change or
gate weakening was used to hide either failure.

The tested wheel SHA-256 is
`73bb4531596324d714caaf1542ec5661c00e7c44cbea98761be04b83c97f430e`.
This identifies the locally tested artifact, not a public package release.

## Configuration and authority

- Codex exports start disabled; `--activate` explicitly prints enabled entries.
- Claude Code exports contain documented environment references. Loading selected
  entries can start their servers; no unsupported `enabled` field is invented.
- Cordis exports retain disabled endpoints and empty exact tool grants. Stdio and
  Sentry's native OAuth flow are reported as unsupported in that HTTP-only format.
- Environment values never appear in exports. Canary tests deny process/network
  execution while exercising all three formats and the local doctor.
- OAuth login remains unchecked by the local doctor and is not reported ready.
- Managed provider restrictions, task grants, broker, execution, state, recovery
  and approval semantics were not broadened.

The mcp.science recipe uses its published `mcp-web-fetch==0.3.0` subserver directly,
avoiding a launcher that prints a status line to MCP stdout. Semgrep uses the
current CLI's MCP command. Python servers are provisioned through separate uvx
environments to avoid incompatible MCP SDK requirements in Cordis's environment.

Versioned examples are in `examples/integrations/`. Local exports and setup reports
were also prepared under `.cordis/integrations/`, which is ignored by Git. They
contain credential names, never credential values. No client account settings,
sibling repository pins or running services were changed.

## Review and evidence

The work used separate discovery/planning, plan audit, data execution, adapter
execution, test/document execution, integration review and independent final audit.
The integrator disclosed authorship of the data files; the final auditor did not
author the implementation. The final code/data/format/packaging review approved
the increment, subject to recording the completed suite result above.

Detailed local logs, JUnit, exports, installation results and review records are
under `/tmp/cordis-toolkit-validation/`. That temporary directory supplements this
durable summary. Remote publication and CI status must be checked for the actual
commit; a local pass does not establish remote CI success.

## Remaining setup and project boundaries

Actual use requires the selected executable on the client's PATH, appropriate
Python/browser/toolchain dependencies, backend services and scoped credentials or
OAuth login. The local shell currently lacks `uvx` on PATH and several required
service variables. Lean requires an actual built Lean project; Jupyter requires
its running backend and scientific/plotting libraries in the chosen kernel.

Live provider/account trials, comparative model benchmarks, governed MCP access
inside managed agent tasks and a distributable Cordis plugin for Codex/Claude
remain separate work. Configuration export does not establish any of those.
