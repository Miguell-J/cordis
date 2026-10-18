# Installer validation — 2026-10-18

Scope: one-command checkout installer for Cordis and detected Codex/Claude Code
clients, with optional delegation to the existing scientific Stack bootstrap.
Baseline: `c88499060ae407290b4c09cf81d8426b8e5f8685`; existing main, no feature branch.

## Implementation

`install.py` loads one standard-library installer module without installed Cordis
dependencies. It checks Python 3.12 first. A dedicated non-editable runtime is
synchronized from `uv.lock` with the MCP extra; uv is found locally or bootstrapped
as pinned 0.12.13 in a separate tools environment. Runtime paths stay absolute
without resolving the virtualenv Python symlink.

The generated owned `cordis-setup` marketplace packages the existing shared skill,
absolute MCP launch arguments, selected manifest and run store. Generated skill
instructions also carry the absolute CLI launcher. Native client commands own
client settings; backups precede mutation, same-name foreign sources are rejected,
and an independently failed client does not prevent the other from being configured.

Manifest edits and unrelated entries survive repeated runs. Auto-detected Stack
configuration cannot overwrite an existing/seeded gateway. Explicit endpoint changes
clear old credentials and grants; new read grants require exact explicit arguments.
`--dry-run` and `--check` avoid persistent changes; check uses saved installation
paths and the actual generated MCP definition, inspecting client enablement metadata.
No login, paid turn, global PATH edit or implicit third-party tool grants occur.

## Repository checks

- `.venv/bin/python -m pytest -q`: exit 0, **583 passed, 7 skipped in 275.15s**.
  Skips require an inspected Docker image, running Stack plus image, or explicit
  sibling MCP One integration interpreter. They are not counted as passing.
- Installer tests: **42 passed**; negative cases cover URLs, missing explicit
  clients, malformed native data, owned-directory/symlink protection, endpoint
  grant/auth rebinding, auto Stack preservation and sibling-client independence.
- Ruff check/format: **186 files**, clean. Strict mypy: **53 source files**, clean.
- `cordis schemas`: **16 contracts valid**.
- Offline managed-agent example: exit 0, both task proposals collected, successful
  sibling retained through repair, recovery launched no provider. Review identities
  are fixtures, not actual independent approval receipts.

After the full suite, two small installer refinements were verified again with
all 42 installer tests and static checks: intentionally disabled manifest servers
do not make readiness fail; `--reinstall-package cordis` rebuilds local source on
repeat runs even when its package version/pyproject metadata has not changed.
This refresh behavior follows [uv caching semantics](https://docs.astral.sh/uv/concepts/cache/).

## Independent native installation

Evidence directory: `/tmp/cordis-installer-validation/native/`. A separate auditor
used isolated HOME, CODEX_HOME, CLAUDE_CONFIG_DIR and XDG directories. The actual
installer created a fresh runtime and configured both clients:

- Codex **0.163.0**, Claude Code **2.1.302**.
- Initial and repeated native registration succeeded; unrelated client configuration
  sentinels and explicit operator manifest entries survived.
- The actual existing Stack gateway connected at `http://127.0.0.1:8765/mcp`, with
  **zero permitted downstream tools** by default.
- Each installed MCP definition initialized, listed eight facade tools and completed
  a read-only profile call from an unrelated working directory with PATH restricted
  to `/usr/bin:/bin`; Cordis was not on PATH.
- Directory hashes were unchanged after `--dry-run` and `--check`.
- **Zero model calls**. Real account authentication was not claimed.

An initial restricted-sandbox dependency acquisition failed; it was rerun with
approved network access. A temporary validation harness initially expected Claude's
MCP inventory as a list rather than a mapping; that harness assertion was corrected
using the already successful install evidence. No production workaround was added.

The existing Stack was observed through read-only configuration and actual MCP
connectivity. Optional `--with-stack` command delegation/prerequisite handling is
covered by controlled tests; this increment does not claim a fresh real Docker
bootstrap/build. Existing Stack source, dependency pin and scientific services
were not changed.

## Packaging and handoff

The wheel and source archive are built from the integrated checkout. The source
archive must include root `install.py`, installer module, both marketplace catalogs,
shared plugin, lock and installation documentation. The installer is a checkout
entrypoint; a wheel alone does not supply those source assets or a promised setup CLI.

The tool was created and tested; regular user client configuration is left for the
operator's deliberate invocation of the documented installer. Installation records
are separate from orchestration runs and never approve runtime gates. External
services retain their credential/provisioning requirements; provider login, paid
model behavior, and live model benchmarks remain outside this installer validation.
