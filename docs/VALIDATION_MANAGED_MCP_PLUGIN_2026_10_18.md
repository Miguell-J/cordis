# Managed MCP and native plugin validation — 2026-10-18

Scope authorized by the user: items 1 (governed managed MCP) and 3 (installable
Codex/Claude Code plugin). Item 2, real model trials/comparative benchmarks,
was explicitly removed from this increment. Work stays on existing `main`.
Baseline: `cce911e58ec2ba42ecc68996334443c6e4eaceda`.

## Implemented and integrated

- Frozen inline task policy and explicit capability subset, additive invocation
  and proposal contracts, separate latest-attempt/context/actor/revision/lease-bound
  managed broker, private SDK STDIO/UDS bridge and exact native provider config.
- Credential forwarding controls, durable admission before effect, metadata-only
  audit with immutable evidence references, read-only bound crash-sidecar inspection
  and explicit manual registration/recovery. No tool effect is automatically replayed.
- One selected STDIO recipe to authenticated loopback HTTP, exact operator tools,
  bounded SDK process lifetime and disabled/default-deny MCP One exports.
- One shared plugin with native manifests/marketplaces for Codex and Claude Code,
  packaged operational skill/reference, prerequisite/runtime instructions and
  a reproducible isolated native installation/MCP smoke helper.

Architecture and operation: [ADR 0008](adr/0008-managed-governed-mcp.md),
[managed tasks](AGENT_TASKS.md), [integrations](INTEGRATIONS.md),
[plugin installation](PLUGINS.md). Schemas remain additive; existing no-MCP
provider behavior and the separate Docker pilot remain compatible.

## Independent review and controlled checks

The repository's orchestration workflow was applied with separate planning,
independent plan audits, bounded implementation workers, root integration and
independent implementation/security review. Evidence is retained under
`/tmp/cordis-managed-mcp-validation/`; temporary paths are local evidence, not
portable dependencies or runtime approval receipts.

- Independent focused managed/preset/provider tests: **45 passed in 70.94s**.
- Independent real broker-process SIGKILL after an observed external effect:
  **1 passed in 2.55s**. The admitted-only sidecar survived byte-identical;
  bound inspection reported uncertainty; explicit executor recovery marked the
  attempt interrupted; downstream calls stayed at one. This killed the broker
  child, not the outer supervisor.
- Additional integration command/packaging tests: **18 passed in 15.71s**.
- Actual controlled managed-worker audit CLI tests: **11 passed in 16.19s**,
  including frozen-policy digest tampering rejection and read-only inspection.
- Ruff checks/format and strict mypy: **52 source files**, no issues.
- `cordis schemas`: **16 canonical contracts valid**.
- Offline evaluation: **15/15 deterministic baseline**, **6/6 synthetic routing**;
  zero model calls. These are regression checks, not model benchmarks.
- Executable software and agent examples exited 0. Agent example collected both
  proposals, preserved a successful sibling through repair and showed recovery
  did not launch another provider. Its reviewer labels are fixtures.

## Native clients and gateway configuration

Codex **0.163.0** and Claude Code **2.1.302** installed the copied standalone
`cordis@cordis-local` plugin using their actual native marketplace commands.
Claude strict plugin/catalog validation passed; native component inventory showed
one skill and one MCP server. Each installed MCP definition initialized, listed
the eight facade tools and completed a read-only profile call through the SDK.
HOME, XDG and both client configuration roots were isolated in temporary folders;
no model turn, account login or regular user configuration change was performed.
The helper is `plugins/check_install.py`; native evidence is in
`native-plugin-approved/` and the fresh-wheel check in `native-wheel-plugin/`.

Gateway export documents were validated against the actual sibling MCP One schema
(SHA-256 `92b1093d54f90354bde4ddaace598124ee3759a9e944364b7ee58d248e7ef1a2`):
five compatible native HTTP entries, fifteen explicit unsupported/setup cases;
twenty disabled entries when actual endpoint overrides are supplied. Those
endpoints were configuration fixtures, not twenty running services. Export does
not start processes/connect or change the existing MCP Stack installation.

## Repository-wide final checks

Stable final command: `.venv/bin/python -m pytest -q`, exit **0**:
**541 passed, 7 skipped in 274.56s**. Five skipped cases require an explicitly
inspected Docker image, one requires running Stack plus image, and one requires
an explicitly configured sibling MCP One interpreter. These optional live gates
are not reported as passing. Log: `full-suite-final.log`.

`uv build` produced wheel and source distribution. A fresh temporary environment
installed the wheel with its MCP extra; all sixteen bundled contracts validated
outside the checkout. The native plugin helper also passed against that installed
runtime with zero model calls. Final packaged managed adapters and canonical
schema bytes were compared to source and matched; the sdist includes both native
marketplaces, shared plugin assets and installation documentation.
An earlier suite overlapped CLI integration edits and failed one test because
Python retained the old `IntegrationPresets.export` signature while loading the
updated CLI dispatch; 511 other tests passed and 7 skipped. That run is not claimed
as acceptance. The final suite is run after implementation files stabilize.

## Final native configuration hardening

After the full suite, independent review confirmed that plugin-bundled MCP uses
an additional native Codex configuration surface. The Codex child command now
explicitly sets `features.plugins=false`, for both ordinary and governed provider
invocations. A command regression assertion and focused provider/managed CLI
checks validate this final adjustment: **50 passed in 25.77s**. Ruff/format and strict
mypy also passed after this adjustment. The installed Codex CLI confirms the feature
is disabled with this override. The host client's Cordis plugin remains available;
this setting applies to the child provider invocation. No actual bypass was claimed.
Sources: [OpenAI plugin packaging](https://developers.openai.com/plugins/build/plugins)
and [managed configuration](https://learn.chatgpt.com/docs/enterprise/managed-configuration).

## Practical limits

Managed execution remains Linux/POSIX trusted host execution. Environment filtering
and task worktrees are not OS isolation from a same-UID process. Actor labels are
not authentication. Real external service/accounts, paid provider behavior,
GUI plugin behavior and comparative model benchmarks were not exercised. Native
installation checks establish packaging and MCP connectivity, not skill adherence.
SIGKILL can prevent audit registration: operator inspection, explicit evidence
import and separate process recovery are required; unknown effects remain uncertain.
No plugin installation or successful worker output replaces independent review,
human decisions or completion gates. No public package/directory release is claimed.
