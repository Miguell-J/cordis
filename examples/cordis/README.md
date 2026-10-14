# Cordis discovery workflow

Run `uv run --extra mcp python examples/cordis/run.py` from the checkout.
The example uses the real SDK facade and canonical software plan. It searches
capabilities, resolves a profile and validates the plan/DAG without granting access
or installing any server. It is a discovery demonstration, not a completed task run.

For the full evidence/gate/implementation workflow on Linux use
`uv run python examples/profiles/run.py software --runs-dir /tmp/cordis-software`.

`manifest.json` declares the existing MCP Stack gateway, disabled by default.
Enable it only after running Stack and reviewing the actual tool catalog and exact
grants. `mcp doctor` performs a native connection test; it does not provision services.
