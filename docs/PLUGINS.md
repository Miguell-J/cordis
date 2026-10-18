# Cordis plugins for Codex and Claude Code

One package at [`plugins/cordis`](../plugins/cordis) provides the `cordis` skill
and the local Cordis MCP facade to both clients. Separate native manifests and
repository marketplace catalogs point at the same skill and `.mcp.json`.

The package uses the supported Codex compatibility format and Claude Code's
native format. See the primary [OpenAI packaging reference](https://developers.openai.com/plugins/build/plugins),
[Claude manifest reference](https://code.claude.com/docs/en/plugins-reference),
and [Claude marketplace guide](https://code.claude.com/docs/en/plugin-marketplaces).
This is a repository/local plugin package; public directory publication and
workspace administrator distribution are separate operations.

## Automatic setup

Run `python3 install.py` from the repository root to prepare a dedicated runtime
and configure the clients found on this machine. The generated plugin uses absolute
paths, so clients do not need an activated virtual environment. The installer owns
a separate `cordis-setup` marketplace; the manual instructions below keep using
`cordis-local`. See [installation](INSTALLATION.md) for detection, explicit Stack
startup, checks and preservation of existing client settings.

## Prerequisites for manual installation

Install this checkout's Python 3.12+ runtime with its MCP extra and put `cordis`
on the PATH inherited by the client. For example, from the repository root:

```bash
uv tool install '.[mcp]'
cordis --version
cordis mcp serve --help
```

Alternatively use the repository virtual environment created by
`uv sync --locked --extra mcp` and launch the client with `.venv/bin` on its PATH.
The plugin does not install Python packages, authenticate providers, or start a
model turn during installation. Provider execution needs its own credentials and
the user's authority. The default facade enrolls no downstream MCP servers.

## Install from a local checkout

Run these commands from the repository root. They intentionally save the plugin
in the selected client's normal user configuration.

Codex:

```bash
codex plugin marketplace add .
codex plugin add cordis@cordis-local
codex plugin list --marketplace cordis-local
```

Start a new Codex session and invoke `$cordis` to inspect a run or coordinate a
governed workflow. In clients with a plugin directory, select the Cordis source
and install Cordis there. Installation requires a client with local plugins.

Claude Code:

```bash
claude plugin validate plugins/cordis --strict
claude plugin marketplace add .
claude plugin install cordis@cordis-local
claude plugin list
claude plugin details cordis
```

Start a new Claude Code session and invoke `/cordis:cordis`. For a temporary
development session, `claude --plugin-dir ./plugins/cordis` loads the package
directly. Refresh/reinstall local plugin copies after changes as required by the
client; installed caches can differ from the source checkout.

The marketplace paths resolve from the repository root. Copying only a
marketplace JSON file elsewhere does not distribute the plugin; retain the
`plugins/cordis` directory and both native catalogs. After publishing these files
in a Git repository, clients can also register that repository as a marketplace.

## Runtime boundaries

The MCP command is `cordis mcp serve` using stdio. Its run store defaults to
`.runs` relative to the server's working directory. For a different store or
downstream manifest, distribute a reviewed plugin copy whose `.mcp.json` uses
absolute paths, for example:

```json
{"mcpServers":{"cordis":{"command":"cordis","args":["--runs-dir","/work/project/.runs","--manifest","/work/project/cordis.json","mcp","serve"]}}}
```

The facade exposes inspection, plan checks, discovery and explicitly enrolled
read tools. It does not launch providers, mutate run gates, or provide human
approval. Managed provider tasks use `cordis agents execute RUN SPEC` through the
guarded runtime. Downstream managed MCP operations use task capability policy
and operator configuration. The [skill](../plugins/cordis/skills/cordis/SKILL.md)
and its packaged workflow reference explain state, evidence, independent review,
and recovery. Installing the plugin does not satisfy any run gate.

## Reproduce offline installation checks

With both native CLIs installed and an interpreter containing `cordis[mcp]`:

```bash
.venv/bin/python plugins/check_install.py
```

Use `--codex PATH` or `--claude PATH` for a nonstandard executable, and
`--output-dir NEW_DIRECTORY` to retain evidence at a chosen location. The helper
copies the plugin/catalogs outside the checkout, isolates HOME, client and XDG
configuration, installs/lists using both native clients, checks Claude's loaded
component inventory, then connects through each installed MCP definition with
the official SDK and makes a read-only profile call. It records versions, argv,
exit codes, outputs, and MCP results. Existing client credentials/configuration
are not inherited. Local SDK IPC needs sandbox permissions where applicable.

Validated on 2026-10-18 with Codex 0.163.0 and Claude Code 2.1.302: native local
marketplace add/install/list, strict Claude manifest/catalog validation, a shared
skill plus one MCP server in Claude's inventory, and real SDK stdio
initialize/list/call from both installed definitions. Package reference tests
also pass. These checks make no model calls and establish packaging/connectivity;
they do not measure a model's skill adherence, paid provider execution, or GUI
behavior. Native commands and local plugin availability can vary by client
version and surface.
