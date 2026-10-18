# Operating Cordis 0.5

**Cordis — Model-Agnostic Agent Orchestration Platform**

**Coordinate agents. Discover capabilities. Verify results.**

## Installation and compatibility

From this checkout, use `uv sync --locked --extra mcp`. The MCP extra is optional;
the CLI/kernel/catalog require only the existing schema dependencies. Development
checks include the extra so strict typing and native protocol tests are available.
Install the reviewed local wheel with
`pip install './dist/cordis-0.5.0-py3-none-any.whl[mcp]'` when distributing it.
No public package release is claimed.

The `cordis` command and `python -m cordis` are canonical. The temporary
`codex-orchestrator` command and `python -m codex_orchestrator` warn on stderr.
Original Python modules alias their Cordis counterparts, preserving exception and
record identity. Use the Cordis namespace for new provider/capability/MCP APIs.

No persisted schema IDs or record versions changed. Reuse the same explicit
`--runs-dir`; no copies, renames, automatic approval or data migration are needed.
Existing v0.2/v0.3/v0.4 migration commands and instructions remain applicable.
The canonical checkout and GitHub repository are now `cordis`. A local
`codex-orchestrator` symlink may preserve existing absolute paths.

## Providers

For task-bound proposals with managed attempts, gates and explicit recovery, see
[managed agent tasks](AGENT_TASKS.md). The independent invocation below remains
available for direct read-only sessions.

```bash
cordis providers list
cordis doctor
cordis agents run prompt.md --provider codex --cwd /approved/repository --timeout 300
cordis agents run prompt.md --provider claude --cwd /approved/repository --max-budget-usd 1
```

`agents run` is an independent, read-only invocation. It does not mutate task state
or approve a review. It passes the prompt through stdin, normalizes JSONL events,
reports actual usage when supplied by the provider, and never estimates unknown
cost. Resume with `--session UUID`; select a model explicitly with `--model`.
`--output-schema FILE` uses the provider's structured-output interface.

Codex uses `exec --json --sandbox read-only`, ignores user configuration and
explicitly disables project-layer MCP servers and the native plugin feature in
child invocations by default. Managed tasks can opt into
the single [governed facade](AGENT_TASKS.md#governed-mcp-for-a-managed-proposal).
Filesystem sandboxing alone cannot
constrain external tool side effects. Claude uses print/stream-json, `dontAsk`,
explicit Read/Grep/Glob tools, an empty strict MCP configuration and no user/project
setting sources. Native administrative policy still applies to both clients.
Interactive approvals and write-enabled provider sessions are not advertised.
Existing trusted argv/worktree execution remains available through `execution run`
on Linux after the existing plan gates pass. Provider reasoning does not replace
the control kernel or its independent reviewers.

`CORDIS_CURRENT_PROVIDER` and `CORDIS_AGENT_DEPTH` propagate delegation ownership.
Codex/Claude host indicators also detect same-provider recursion. `--delegated`
acknowledges explicit delegation but cannot bypass the inherited depth cap. The
default is one external generation; the API supports a bounded maximum of eight.
The API supports 1–8 concurrent sessions per service instance. Budgets are per
invocation; there is no distributed/global spend accounting yet. Child processes
are terminated on timeout/cancellation and uncertain outcomes are never retried.

Interfaces verified against official sources:
[Codex non-interactive execution](https://learn.chatgpt.com/docs/non-interactive-mode),
[Codex CLI reference](https://developers.openai.com/codex/cli/reference/),
[Claude CLI reference](https://code.claude.com/docs/en/cli-reference),
[Claude programmatic execution](https://code.claude.com/docs/en/headless).
Local `--help` is also inspected; protocol fixtures do not prove live account access.

## Task-scoped capability worker

The optional [artifact-only capability pilot](CAPABILITIES.md) adds per-task,
actor and revision-bound grants plus a Docker worker with disabled network access.
Use `cordis-capabilities` (`codex-capabilities` remains a command alias). Its trusted
policy and task grants are separate from the portable discovery manifest below.
Managed repository execution and provider reasoning remain separate adapters.

## Catalog and profiles

```bash
cordis mcp list --limit 10
cordis mcp search profiling
cordis mcp search --capability sat-smt
cordis mcp show jacobian
cordis profiles list
cordis profiles resolve software-engineering performance-engineering
```

The 35 bundled entries cover all requested projects, filesystem/Git/memory/fetch
references, and additional SQL Server, PostgreSQL, SQLite, Jupyter, Lean, Grafana,
.NET diagnostics and Docker candidates. Each detailed entry records official
sources, checked date, observed repository maintenance, license status, requirements,
installation mechanism and limitations. An unknown/unpinned version is explicit;
`VERSION` strings are review templates, not executable installation commands.
`NOASSERTION` licenses require further review before redistribution. Source/package
versions observed on main do not prove a compatible released binary is installed.

REA, LeanToken, Jacobian, Flameox, GitContribute, Playwright, DevTools, Context7 and
GitHub document native MCP. SmokingGun documents a CLI that imports measurements;
it does not launch benchmarks or advertise MCP. .NET diagnostics, Docker CLI and
Python SQLite remain external tools; no fictional MCP commands were generated.
Reference servers are labeled examples, with no production guarantee.

Jacobian's tested binary installation targets CPython 3.12/3.13 on glibc Linux x64.
Windows and macOS support must not be inferred. Jupyter scientific packages and
solvers must be provisioned in the selected kernel; NumPy/SciPy/SymPy/PyTorch
availability is not inferred from Jupyter installation. Flameox captures runtime
evidence; SmokingGun imports evidence/static findings. They have complementary roles.

Cataloged does not mean installed, enabled or live-tested. No catalog server was
automatically installed in this implementation. The tested native integration is
Cordis's official-SDK facade/client, with real controlled stdio/HTTP fixtures and
the unmodified sibling MCP One routing to a controlled native downstream.

Capability profiles compose through `extends`, `include` and `exclude`. Explicit
manifest `disabled` wins. `preferred_browser` resolves Playwright/DevTools overlap;
choose Playwright for interface tests and DevTools for network/profiling work.
Profile selection grants no execution permission. Domain `software` and `science`
profiles and their mandatory reviews remain separate and unchanged.

[Twenty MCP integration presets](INTEGRATIONS.md) add explicit configuration
exports for Codex, Claude Code and compatible Cordis HTTP endpoints, plus a local
prerequisite doctor. The seven integration profiles select reviewed recipes;
printing configuration neither installs servers nor grants execution permissions.

## Portable manifest and policy

Pass trusted user, project and session files in precedence order:

```bash
cordis --manifest user.json --manifest project.json --manifest session.json profiles resolve
cordis --manifest project.json mcp doctor
cordis --manifest project.json mcp tools gateway
cordis --manifest project.json mcp tools gateway --schema demo.echo
cordis --manifest project.json mcp call gateway demo.echo arguments.json
```

See [the example manifest](../examples/cordis/manifest.json). Only explicitly enabled
HTTP(S) endpoints are connected. Plain HTTP requires loopback. URLs cannot contain
credentials, query strings or fragments. A bearer credential is an environment
variable **name**, never its value. Never synchronize `.env`, OAuth state or tokens.
Whole-server replacement removes obsolete grants when applying a later layer.

`allow_tools` is an exact operator allowlist. `read_only_tools` additionally classifies
operations allowed without a destructive approval. Tool annotations are not grants.
Non-read tools require `mcp call ... --approve-destructive` for that single local
invocation. The MCP facade has no corresponding model-supplied approval flag.
Use least-privilege database credentials and gateway policies as well.

Disable an endpoint with `enabled: false` in a higher layer, then remove the owned
entry. No client files, packages or existing settings are deleted. Sync/update means
reviewing and applying a new declarative layer/package version; executable install,
automatic update and client-file mutation commands are intentionally not implemented.
There is no owned client configuration to back up because configuration is printed.

The native client has no automatic retries or result cache. Tool discovery loads
summaries first and one schema on demand; the model never receives the entire catalog.
Calls preserve `content`, `structuredContent`, `isError` and `_meta`. Call evidence
records server/tool/status/duration and marks downstream content untrusted; payloads
and credentials are not audit logs. Evidence is returned, not automatically promoted
to a persisted task report. Register it through existing evidence/report commands.

## MCP registration

For packaged installation in both clients, see [Cordis plugins](PLUGINS.md).

Run `cordis mcp serve` for stdio or `cordis mcp serve --transport http --port 8770`
for a loopback server. The facade exposes eight tools: diagnose, discover, capability,
profiles, plan check, verify, tool summaries/schema and permitted read calls.
It cannot spawn agents, mutate authoritative run state or bypass human gates.

Print native Claude JSON with `cordis config claude`. Print native Codex TOML inside
the JSON `content` field with `cordis config codex`. Merge the Cordis entry into the
existing file after reviewing a backup; do not overwrite unrelated settings.
Alternatively use official operator commands with the installed executable:

```bash
codex mcp add cordis -- cordis mcp serve
claude mcp add --scope local cordis -- cordis mcp serve
```

Use an absolute executable path when a client cannot resolve the environment's PATH.
To connect HTTP: `codex mcp add cordis --url http://127.0.0.1:8770/mcp` and
`claude mcp add --transport http cordis http://127.0.0.1:8770/mcp`.
Keep HTTP loopback/private; public authentication is not implemented here.

## Examples, benchmark and remaining boundaries

The complete software demonstration remains
`uv run python examples/profiles/run.py software --runs-dir /tmp/cordis-software` on
Linux. It implements a fixture project, builds/tests it, registers integrated code
and actual verification evidence, and exercises independent review gates. Reviewer
labels are fixture declarations, not authenticated independent authors. It does
not use or modify GED/ERP. See the [Cordis discovery example](../examples/cordis/README.md)
for a portable SDK workflow and [benchmark protocol](../benchmarks/README.md) for
equivalent A/B/C trials. No live model benchmark results were fabricated.

Managed kernel mutation/leases remain Linux/POSIX; Windows receives a typed
`PLATFORM_UNSUPPORTED` error instead of import failure. Portable discovery and MCP
paths do not imply portable managed worktrees. OAuth onboarding, installs/updates,
live provider/account tests, global budgets, history-based ranking, distributed
execution and authenticated independent reviews remain explicit follow-up work.

See [ADR 0004](adr/0004-cordis-capability-adapters.md) and the validation record.
