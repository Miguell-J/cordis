# Task-scoped MCP capability pilot

This first governed execution mode is optional and artifact-only. It does not
change the existing executor, dispatch Codex/model reasoning, or complete v0.5.

## Install and verify

```bash
uv sync --locked --extra mcp
make lint-capabilities test-capabilities
```

The extra pins mcp 2.2.0, httpx2 2.13.1 and uvicorn 0.52.4; all resolved dependencies
are in uv.lock. Core-only installations retain no MCP runtime dependency. Full
static checking includes the adapter and requires the MCP extra, as installed by
CI. `lint-capabilities` also checks it explicitly with strict mypy. Tests requiring
the extra skip when it is absent.

Docker acceptance needs an explicitly inspected local image containing the SDK:

```bash
docker build -f examples/capabilities/Dockerfile -t capability-worker:local .
docker image inspect capability-worker:local --format '{{.Id}}'
CAPABILITY_TEST_IMAGE=sha256:<the-inspected-image-ID> make test-capability-sandbox
```

Use the exact sha256 ID, never a moving tag in an execution request. The Dockerfile
pins the base digest and uv and uses the committed lock. The build context whitelist
excludes credentials, Git metadata, .runs, virtualenvs and evaluation results. In the
cloud instance use the Docker/proxy/CA startup guidance prepared during onboarding;
never disable TLS. Acceptance was run with the dedicated worker image and also with the existing inspected scientific
Stack image, which already supplies the required SDK; this is not a production
dependency on mcp-stack.

## Operator workflow

`examples/capabilities/plan.json` defines one low-risk worker with exactly
`artifacts/` write scope and `echo.read` capability. `policy.json` binds that ID to
`demo.echo` on a running scientific Stack. Inspect/change that trusted policy as
an operator; do not let model output provide URLs, credentials, gates or bindings.
Only HTTPS or loopback /mcp endpoints without embedded credentials are accepted.
Optional gateway authentication is an environment-variable name reference.

Initialize and advance the run using the existing CLI and **real** independent
plan audit before starting T001. No example inserts fabricated approval. The
capability command requires the task to be running under its exact stored actor;
it does not bypass startability, missing gates, task ownership or evidence rules.

```bash
cordis-capabilities --runs-dir .runs --run-id capability-demo --task-id T001 \
  --actor-id worker-id --actor-role worker \
  --policy examples/capabilities/policy.json \
  --program examples/capabilities/worker.py \
  --image sha256:<inspected-local-image-ID> --session-dir /tmp/capability-sessions
```

The sample worker verifies permitted echo, denied concrete-name bypass, absent
host/sibling environment credentials, no direct host gateway, non-root execution,
read-only root and removed capabilities. It emits an independently inspectable
proof artifact. Tool results are data, never new permissions or human receipts.
After execution, inspect the registered outcome/audit/artifact references and use
substantive validation plus the normal task/integration/validation/audit commands.
Nothing in this adapter marks a task or workflow complete from a worker's claim.

API users can construct Broker with a Runtime, actual Actor, run/task and loaded
Policy, then use Sandbox.run. Broker.revoke denies later calls; close drains requests
and closes HTTP pools. A call holds the run writer fence, so mutators can return
RUN_BUSY. Retry the *state operation* only after draining; never repeat an uncertain
tool mutation. Sessions are bound to old revisions and stop authorizing after task
completion, gate changes, expiry or revision change. New sessions need fresh checks.

## Security and evidence boundaries

- Authentication covers the entire facade. tools/call enforces the allowlist even
  if the caller ignores discovery. Resources/prompts are not advertised.
- SDK owns MCP negotiation/framing. No implicit high-level tool rounds or transport
  retries are used. Catalog/schema changes require an explicit fresh session.
- The UDS parent is private on the host. Individual socket/token/program/launcher
  leaves are mounted read-only; never mount a common session parent or Docker socket.
- Facade concurrency is bounded to eight, backlog to 32, keepalive to two seconds;
  each session has expiry, request/audit limits and bounded bodies/catalogs.
- Worker network is disabled. Host credentials are not injected. Its writable
  artifacts are a 1 MiB tmpfs, /tmp is 16 MiB, and memory/PID/CPU/time are bounded.
- Descriptor-relative artifact export rejects symlinks, FIFOs and changed file types;
  host checks paths, duplicates, bytes and literal task-token disclosure. It does
  not treat arbitrary worker bytes as truthful or approve their scientific meaning.
- Audit records IDs, revisions, policy digest, stable outcome and duration; no input,
  output, prompt, token or raw exception messages. Collected artifacts are explicit
  outputs and can contain business data; operator access policy still applies.
- If container removal cannot be confirmed, status is SANDBOX_CLEANUP_FAILED.
  Inspect `container_name` from the registered outcome and reconcile the owned
  container with operator Docker access. Never blindly rerun an unknown outcome.

The Docker daemon and operator are trusted. This is not multi-user authentication,
remote/distributed orchestration, general filesystem editing, a model prompt
injection guarantee, or protection against a compromised kernel/daemon. The legacy
executor keeps its documented broader host authority. Do not expose that mode as
an alternative escape route to a restricted worker. Managed attempts are rejected
by this pilot until their lease/recovery integration is designed and tested.

## Historical Codex driver probe — 2026-10-13

The CLI in that validation environment reported 0.159.2 and ChatGPT login. `exec` supports JSON events,
output schemas, ephemeral sessions and per-invocation config. A live invocation was
attempted with read-only sandbox and local SQLite/log paths; startup failed with
`failed to initialize in-process app-server client: Read-only file system`.
No proposal/model execution was obtained, no credentials copied, no global config
changed. A working CLI runtime filesystem remains a prerequisite for a real outer
Codex driver. This pilot provides a tested execution boundary for such a driver;
it does not claim that connection already works.
