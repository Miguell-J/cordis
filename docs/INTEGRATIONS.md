# MCP integration presets

Cordis bundles 20 reviewed configuration recipes alongside its 35-entry discovery
catalog. Recipes print client configuration and required external setup. They do
not install packages, write client files, launch servers, sign in, grant tools or
prove that an integration is live.

```bash
cordis integrations list
cordis integrations show jupyter
cordis integrations doctor --all --project-dir /approved/project
cordis integrations export codex github context7
cordis integrations export claude --profile research-literature --project-dir /approved/project
cordis integrations export cordis drawio
```

IDs and profiles are explicit selections. Use `--all` deliberately when reviewing
every recipe. `--project-dir` must name an existing project directory for recipes
that interpolate local paths. It selects arXiv storage beneath `.cordis/papers`,
Lean's project root and Serena's project; export does not create those directories,
download papers, build Lean or index the repository.

## The 20 integrations

| Area | IDs | Operator setup to review |
| --- | --- | --- |
| Literature | `arxiv`, `semantic-scholar`, `mcp-science`, `zotero`, `markitdown` | Paper storage, local Zotero/API configuration, source/network permissions |
| Science and diagrams | `lean`, `wolfram`, `jupyter`, `hugging-face`, `drawio` | Lean project/toolchain, service authentication, Jupyter backend/kernel, permitted data |
| Software | `context7`, `github`, `serena` | Documentation/API credentials, repository scope, project/index permissions |
| Browser | `playwright`, `chrome-devtools` | Browser installation, profile/session access and permitted sites |
| Quality | `semgrep`, `sonarqube` | Scanner installation, project access and configured service credentials |
| Operations | `postgres`, `sentry`, `grafana` | Restricted database/service credentials, deployment and tool permissions |

Ownership is recorded per recipe. A community Semantic Scholar implementation is
not an official Semantic Scholar service, and a recipe is not an endorsement of
all permissions a server advertises. Jupyter executes code; browsers manipulate
sessions; repository, research and service tools can write data. Read the selected
recipe's `setup`/external requirements and upstream documentation before use.

The existing catalog also retains metadata-only candidates such as Docker CLI,
.NET diagnostics and SQLite. They are not invented MCP servers. Legacy capability
profiles remain available, but profiles mixing such entries cannot be exported as
an all-MCP recipe set. Use the integration profiles below.

## Profiles

| Profile | Selection |
| --- | --- |
| `software-development` | GitHub, Context7, Serena |
| `web-testing` | Playwright |
| `web-debugging` | Chrome DevTools |
| `code-quality` | Semgrep, SonarQube |
| `backend-operations` | PostgreSQL, Sentry, Grafana |
| `research-literature` | arXiv, Semantic Scholar, Zotero, MarkItDown, mcp.science |
| `science-toolkit` | Literature profile plus Lean, Wolfram, Jupyter, Hugging Face, draw.io |

Profiles select recipes. They do not enable a Manifest server, populate an
`allow_tools` list, approve a task or change either production domain profile.

## Client formats and activation

`export codex` returns TOML in its JSON response's `content` field. Entries use
documented stdio command/argv or Streamable HTTP URL fields. They are disabled by
default; `--activate` prints enabled entries. It still does not modify Codex's
configuration or start anything. Review the TOML before merging selected entries
into your own client configuration. Secret forwarding uses environment **names**
(`env_vars`, `bearer_token_env_var` or supported environment header references),
never values read from your shell. See the
[official OpenAI MCP configuration documentation](https://learn.chatgpt.com/docs/extend/mcp?surface=cli).

`export claude` returns a JSON response whose `configuration.mcpServers` is a
Claude Code `.mcp.json` configuration. There is no invented per-server `enabled`
field: loading it into the client can start or connect to the selected servers,
subject to that client's trust and approval settings. Export only what you intend
to review and load. Environment references use Claude Code's documented `${NAME}`
syntax; they are not resolved during export. This does not establish environment
substitution compatibility with Claude Desktop. See
[Claude Code's MCP documentation](https://code.claude.com/docs/en/mcp).

`export cordis` returns a native HTTP(S) Manifest under `configuration`. Each
included server starts with `enabled:false`, `allow_tools:[]` and
`read_only_tools:[]`. `--activate` is rejected for this format. Unsupported stdio,
OAuth or custom-auth recipes appear in `unsupported` with a reason; they are not
translated into fictional HTTP endpoints or bearer credentials. Review and enroll
only an actual compatible endpoint, then separately grant exact tools through
the existing [manifest/policy workflow](CORDIS.md#portable-manifest-and-policy).

Exports only print structured configuration. They never merge into
`~/.codex/config.toml`, `.mcp.json`, Claude settings, account files or service
configuration. Keep `.env`, tokens, OAuth state and secrets out of generated
artifacts and version control. Client-specific environment references do not
authenticate a server or constrain its filesystem/network access.

## Local doctor

```bash
cordis integrations doctor github hugging-face
cordis integrations doctor --profile science-toolkit --project-dir /approved/project
```

Doctor checks recipe completeness, required executable lookup, project-directory
availability and environment-name presence. It does not run `--version`, `uvx`,
`npx`, a scanner/browser/kernel, an installer, a login or a network probe. Secret
values are not printed. `configuration_ready:true` means the local prerequisites
for that configuration were found; every result retains `live_verified:false`.
OAuth presets also report `client_login_unchecked:true` and remain not ready:
this command does not inspect or authenticate a native client's OAuth session.

The existing `cordis doctor` remains a local diagnostic. The separately requested
`cordis --manifest manifest.json mcp doctor` connects to explicitly enrolled
endpoints; it is a different operation from this offline recipe check.

## Reviewed scientific package coordinates

The recipes record checked source URLs, verification dates, versions when known
and explicit unresolved setup. These reviewed coordinates are not local install
results or a guarantee that later upstream releases preserve the same interface.

| Server | Reviewed coordinate/interface | Primary reference |
| --- | --- | --- |
| Datalayer Jupyter | `jupyter-mcp-server==2.2.4`; `jupyter-mcp-server` entrypoint; `JUPYTER_URL`/`JUPYTER_TOKEN` | [Version source](https://github.com/datalayer/jupyter-mcp-server/blob/main/jupyter_mcp_server/__version__.py), [client setup](https://github.com/datalayer/jupyter-mcp-server#-getting-started) |
| arXiv, blazickjp | `arxiv-mcp-server==0.8.2`; explicit `--storage-path`; stdio or HTTP via `TRANSPORT` | [Package/entrypoint](https://github.com/blazickjp/arxiv-mcp-server/blob/main/pyproject.toml), [configuration](https://github.com/blazickjp/arxiv-mcp-server#configuration) |
| Lean LSP | `lean-lsp-mcp==0.31.0`; Lean project/toolchain configured separately | [Versioned package definition](https://github.com/oOo0oOo/lean-lsp-mcp/blob/v0.31.0/pyproject.toml), [transport/setup](https://github.com/oOo0oOo/lean-lsp-mcp#transport-methods) |
| Semantic Scholar, smaniches | `s2-mcp-server==1.7.9`; `SEMANTIC_SCHOLAR_API_KEY` optional; HTTP flag requires at least 1.5 | [Release](https://github.com/smaniches/semantic-scholar-mcp/releases), [setup](https://github.com/smaniches/semantic-scholar-mcp#installation) |

Use the recipe's isolated launcher rather than adding these packages to Cordis's
environment: current arXiv/Semantic Scholar packages require MCP SDK 1.x, while
Lean pins 2.0.0 and Cordis uses 2.2.0. Jupyter's current package requires compatible
`code-sandboxes` dependencies; its server does not provision NumPy/SciPy/PyTorch
or approve scientific execution in the selected kernel.

Semgrep's old standalone MCP repository is archived. Current recipes use
`semgrep mcp` from the main CLI, following its
[upstream migration guidance](https://github.com/semgrep/mcp/blob/main/CHANGELOG.md).

## Managed provider boundary

Native client recipes do not grant tools to Cordis-managed provider runs.
Managed sessions suppress downstream MCP by default. An explicit frozen task
policy can expose selected capabilities through the separate
[managed facade](AGENT_TASKS.md#governed-mcp-for-a-managed-proposal). The Docker
pilot and completion/review gates retain their existing boundaries. Generated external client configuration is not a task
capability grant or an OS sandbox.

Offline tests cover data/profile integrity, serialization, omitted unsupported
transports, credential canaries, denied process/network calls and the unchanged
default managed-provider restrictions. Installed-package checks establish that recipes
ship in the artifact. Running all 20 real external servers, services and accounts
requires their actual prerequisites and separate operator setup.

See the [executed validation record](VALIDATION_INTEGRATIONS_2026_10_18.md) and
[prepared examples](../examples/integrations/README.md).


## Serve one STDIO recipe for a governed gateway

MCP One accepts Streamable HTTP. For a selected STDIO recipe, provision its stated
prerequisites and set a private `CORDIS_INTEGRATION_TOKEN` of 32–256 printable
characters in the operator environment. Launch exactly one service, choosing
actual concrete names from that service's documentation/catalog:

```bash
cordis integrations doctor arxiv --project-dir /approved/project
cordis integrations serve arxiv --project-dir /approved/project \
  --allow-tool search_papers --port 8790
cordis integrations export mcp-one arxiv \
  --endpoint arxiv=http://127.0.0.1:8790/mcp
```

`serve` launches the reviewed pinned command. Its `uvx`/`npx` launcher may download
packages; provisioning requires the operator's existing authority and network.
Only platform variables and the selected recipe's service variables reach the
STDIO child. The local adapter requires bearer authentication and exposes only
explicit concrete tools, with bounds and schema/catalog drift checks. It does not
route multiple services, retry effects or start all recipes. Its call limit is
per process lifetime; restart deliberately after inspecting outcomes.

The export returns a JSON envelope; extract `configuration` for MCP One. Entries
are disabled, policy denies calls, and tool retries are disabled. Review and merge
into the operator's gateway configuration, configure hub authentication, enable
only the selected endpoint and grant exact gateway tools separately. No running
MCP Stack configuration is rewritten. Native HTTP recipes need no STDIO adapter;
OAuth services require an operator-provisioned authenticated HTTP path and are
otherwise reported unsupported. `--adapter-token-env NAME` changes the credential
reference for explicit endpoint overrides; it never prints a credential value.

Finally bind the gateway's actual namespaced concrete tool to an abstract task
capability in the managed policy. Gateway enrollment and plugin installation do
not themselves authorize a task. The twenty recipes have configuration coverage;
real service connectivity still depends on external accounts and local setup.
