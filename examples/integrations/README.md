# Prepared science and software integrations

The packaged [20 recipes](../../docs/INTEGRATIONS.md) supply pinned stdio commands
and hosted MCP endpoints. This directory supplies a disabled HTTP manifest and
an [environment template](.env.example). It contains no real credentials.

From the repository root:

```bash
.venv/bin/cordis integrations list
.venv/bin/cordis integrations doctor --all --project-dir /absolute/project
.venv/bin/cordis integrations export codex --profile software-development --project-dir /absolute/project
.venv/bin/cordis integrations export claude --profile science-toolkit --project-dir /absolute/project
.venv/bin/cordis --manifest examples/integrations/cordis.json profiles resolve
```

The export response is JSON. Save `content` for Codex TOML, or `configuration` for
Claude Code `.mcp.json`. Review the selected entries before merging them into the
client's configuration. Codex entries are disabled unless the export explicitly
uses `--activate`; loading a Claude Code configuration can start its selected
servers. No client settings are overwritten by Cordis.

`uvx` and supported Python versions provision each Python server independently;
Node servers require `npx`/Node and browser prerequisites. If `uvx` is installed
outside the client's PATH, replace that recipe's `command` with its absolute path.
The local doctor reports executable and required variable presence without
installing, starting or connecting anything. Follow each recipe's external setup
instructions for Lean, Zotero, Jupyter and service accounts.

Use Matplotlib/Plotly for scientific plots in the selected Jupyter kernel. Those
kernel libraries are separate from installing the Jupyter MCP server. draw.io
handles editable diagrams. Penrose is not included in this prepared selection.

The [Cordis HTTP manifest](cordis.json) includes the five compatible hosted
endpoints. All are disabled, with empty tool grants. The other 15 recipes are
stdio or require native OAuth; `integrations export cordis --all` reports them as
unsupported. Enroll actual endpoints and exact tools through the existing policy
workflow. These configurations do not grant tools to managed agent tasks.
