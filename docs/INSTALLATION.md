# Install and configure Cordis

From a Cordis checkout with Python 3.12 or newer:

```bash
python3 install.py
```

The installer detects existing Codex and Claude Code executables, installs a
separate Cordis runtime with the MCP extra from the committed dependency lock,
and registers the plugin in each detected client through its native commands.
If both clients are found, both are configured. Installed Python/client/Docker
prerequisites and external account authentication are reported explicitly.

The generated plugin uses an absolute runtime Python, manifest and run-store
path. Clients can start its MCP server without activating a virtual environment
or putting Cordis on PATH. The repository development environment is preserved.

## Select the project and clients

Run from the project that should own `.runs`, or select it explicitly:

```bash
python3 /path/to/cordis/install.py --project-dir /path/to/project
python3 install.py --client codex
python3 install.py --client claude --claude /absolute/path/to/claude
python3 install.py --client both
```

The installation binds the generated plugin to the selected project and its
`.runs` directory. Rerun with `--project-dir PATH` to point this installation at a
different project.

Detection checks PATH and bounded standard/local installation locations. Explicit
`--codex` and `--claude` paths take precedence. A missing optional client is
reported; an explicitly requested missing client fails setup. The installer does
not authenticate providers or start a paid model turn.

Before making changes, inspect the intended setup:

```bash
python3 install.py --dry-run
```

After installation, inspect the saved installation and check connectivity:

```bash
python3 install.py --check
```

These modes do not install packages, register plugins, or write setup state.
`--check` uses the saved project paths and generated MCP definition, inspects the
clients' local enablement metadata, and checks the enrolled gateway separately.

## Include the scientific Stack

If a sibling `mcp-stack` checkout is available, the installer can locate its gateway
configuration. To explicitly prepare and start it using its existing bootstrap
and Compose workflow:

```bash
python3 install.py --with-stack
```

Use `--stack-dir /path/to/mcp-stack` for a different checkout. This operation
requires the Stack's supported Python version, Git, Make and working Docker Compose;
it can download/build dependencies and containers. It delegates to `make bootstrap`
and `make up`, preserving the Stack's dependency pin and dirty-checkout safeguards.
Normal installation does not restart a shared running Stack.

Gateway enrollment starts with no tool grants. For the known mock scientific
service, explicitly allow its read-only echo when setting up:

```bash
python3 install.py --with-stack --allow-tool demo.echo
```

For a different operator-owned gateway, use `--gateway-url URL` and optionally
`--gateway-token-env VARIABLE_NAME`. Credential values stay in the environment;
they are not written into plugin files or setup reports. Only HTTPS or loopback
HTTP endpoints without embedded credentials/query/fragment are accepted.
Select real tool names and read permissions deliberately; downstream annotations
are not authorization.

## Preservation and updates

The installer creates a dedicated runtime and its own `cordis-setup` marketplace.
It uses native registration commands rather than replacing complete client files.
Existing client metadata is backed up before changes; backups can contain existing
private configuration and are stored privately. Same-name marketplace conflicts
are reported rather than silently repointed. Repeating the command updates the
owned installation and preserves existing manifest choices. Explicitly changing
the gateway URL clears the old endpoint's credential reference and tool grants;
add the new endpoint's intended tools explicitly with `--allow-tool`.

Use `--install-dir PATH` for an explicit owned installation location. Setup status
records the runtime, manifest, run store, backups, each client result and pending
requirements. Inspect actual per-client outcomes: installing one client does not
prove that the other succeeded. A requested setup failure returns a nonzero exit.
A CLI being present does not prove it is logged in or has model quota.

After installation, start a new client session:

- Codex: invoke `$cordis`.
- Claude Code: invoke `/cordis:cordis`.

The shared skill and read-only MCP facade are described in [Plugins](PLUGINS.md).
[Integration recipes](INTEGRATIONS.md) expose twenty configuration presets, with
local diagnostics for missing launchers, project paths and credentials. Those
external services still require their own provisioning and accounts. The base
installer configures Cordis and the selected gateway; it does not activate every
third-party integration or grant every tool.

To detach the installed plugin later, use `codex plugin remove cordis@cordis-setup`
or `claude plugin uninstall cordis@cordis-setup`, then remove the `cordis-setup`
marketplace through that client's native marketplace command. Keep private backups
until you have checked the result; restoring a backup should be a deliberate
operator action so newer client settings are not overwritten.

## Installation proof

The implementation is checked with isolated native client configuration and
separate installation directories, including repeated runs, unrelated configuration
preservation and a real SDK MCP read-only call. It does not need a model login.
Actual commands and results for this increment are recorded separately in the
[installer validation record](VALIDATION_INSTALLER_2026_10_18.md).
