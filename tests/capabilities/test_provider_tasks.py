"""Actual managed children use the native MCP bridge; CLIs here are protocol fixtures."""

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from cordis.core.errors import CoreError
from cordis.execution.service import Executor, execution
from cordis.providers.tasks import AgentTasks
from tests.helpers import ORCHESTRATOR, RunHarness, plan, task

pytestmark = pytest.mark.skipif(os.name != "posix", reason="Managed POSIX execution")

CLI = r"""
import asyncio,json,os,sys,tomllib
from pathlib import Path
from mcp import Client,MCPError
from mcp.client.stdio import StdioServerParameters

prompt=sys.stdin.read()
assert 'GATEWAY_SECRET' not in os.environ
assert 'HF_TOKEN' not in os.environ
assert 'DATABASE_URI' not in os.environ
assert 'CORDIS_TASK_CONTEXT_FILE' not in os.environ
assert 'CORDIS_EXECUTION_LEASE_FD' not in os.environ
provider=Path(sys.argv[0]).name
if provider=='codex':
    config=next(tomllib.loads(a) for a in sys.argv if a.startswith('mcp_servers={'))
    assert set(config['mcp_servers'])=={'cordis_task'}
    config=config['mcp_servers']['cordis_task']
    assert config['enabled_tools']==['echo_read']
else:
    assert '--strict-mcp-config' in sys.argv
    config=json.loads(sys.argv[sys.argv.index('--mcp-config')+1])
    assert set(config['mcpServers'])=={'cordis_task'}
    config=config['mcpServers']['cordis_task']
    assert sys.argv[sys.argv.index('--allowedTools')+1]=='mcp__cordis_task__echo_read'

async def run():
    params=StdioServerParameters(command=config['command'],args=config['args'])
    async with Client(params,cache=None) as client:
        tools=await client.list_tools()
        assert [t.name for t in tools.tools]==['echo_read']
        try:
            await client.call_tool('demo.denied',{'message':'cannot call'})
        except MCPError:
            pass
        else:
            raise AssertionError('Unpermitted alias was not denied')
        result=await client.call_tool('echo_read',{'message':'bound-tool-call'})
        assert not result.is_error
        return result.structured_content['message']
answer=asyncio.run(run())
if provider=='codex':
    events=[{'type':'thread.started','thread_id':'00000000-0000-4000-8000-000000000002'},
            {'type':'item.completed','item':{'type':'agent_message','text':answer}},
            {'type':'turn.completed','usage':{'input_tokens':12,'output_tokens':3}}]
else:
    events=[{'type':'result','subtype':'success','is_error':False,'result':answer,
             'usage':{'input_tokens':12,'output_tokens':3}}]
for event in events: print(json.dumps(event),flush=True)
"""


def prepare(tmp_path, monkeypatch):
    repository = tmp_path / "repository"
    repository.mkdir()
    (repository / "README.md").write_text("Managed MCP fixture\n")
    for args in (["init", "-q"], ["add", "."], ["commit", "-qm", "fixture"]):
        subprocess.run(
            [
                "git",
                "-C",
                str(repository),
                "-c",
                "user.name=Fixture",
                "-c",
                "user.email=fixture@localhost",
                "-c",
                "commit.gpgSign=false",
                *args,
            ],
            check=True,
        )
    contract = task("T001")
    contract["allowed_tools"] = ["agent:codex", "agent:claude", "echo_read"]
    contract["write_scope"] = contract["outputs"] = ["proposals/T001.json"]
    harness = RunHarness(tmp_path, plan(tasks=[contract]))
    executor = Executor(harness.runtime)
    executor.configure(harness.run_id, repository, ORCHESTRATOR, "Bind managed MCP fixture")
    harness.to_execution()
    directory = tmp_path / "bin"
    directory.mkdir()
    for provider in ("codex", "claude"):
        executable = directory / provider
        executable.write_text(f"#!{sys.executable}\n" + CLI)
        executable.chmod(0o700)
    monkeypatch.setenv("PATH", str(directory) + os.pathsep + os.environ.get("PATH", ""))
    monkeypatch.setenv("CORDIS_AGENT_DEPTH", "0")
    return harness, executor


def specification(url, provider):
    return {
        "schema_version": "1",
        "max_workers": 1,
        "tasks": {
            "T001": {
                "provider": provider,
                "output": "proposals/T001.json",
                "timeout_seconds": 30,
                "delegated": True,
                "mcp": {
                    "capabilities": ["echo_read"],
                    "policy": {
                        "schema_version": "1",
                        "gateway_url": url,
                        "gateway_token_env": "GATEWAY_SECRET",
                        "call_seconds": 5,
                        "session_seconds": 60,
                        "capabilities": {"echo_read": {"tool": "demo.echo"}},
                    },
                },
            }
        },
    }


@pytest.mark.parametrize("provider", ["codex", "claude"])
async def test_managed_provider_uses_only_task_facade_and_registers_actual_audit(
    tmp_path,
    monkeypatch,
    upstream,
    provider,
):
    url, state = upstream
    harness, _ = prepare(tmp_path, monkeypatch)
    canary = "secret-never-in-provider-or-audit"
    for name in ("GATEWAY_SECRET", "HF_TOKEN", "DATABASE_URI"):
        monkeypatch.setenv(name, canary)
    result = await asyncio.to_thread(
        AgentTasks(harness.runtime).run,
        harness.run_id,
        specification(url, provider),
        ORCHESTRATOR,
        "Collect granted MCP proposal from controlled native CLI",
    )
    managed = execution(result)
    attempt = managed["attempts"][managed["latest"]["T001"]]
    receipt = json.loads(harness.store.path(harness.run_id, attempt["outcome_ref"]).read_text())
    assert result["task_status"]["T001"] == "success", receipt["output"]
    proposal = json.loads((Path(attempt["workspace"]) / "proposals/T001.json").read_text())
    assert proposal["output"] == "bound-tool-call"
    assert proposal["validated"] is False and proposal["completion_gate_approved"] is False
    assert state["calls"] == ["demo.echo"]
    metadata = proposal["mcp_audit"]
    assert metadata["attempt_id"] == attempt["id"]
    audit = json.loads(harness.store.path(harness.run_id, metadata["reference"]).read_text())
    assert audit["binding"]["attempt_id"] == attempt["id"]
    assert audit["binding"]["policy_sha256"] == metadata["policy_sha256"]
    assert audit["capabilities"] == ["echo_read"]
    assert [event["outcome"] for event in audit["events"]] == ["admitted", "success"]
    assert canary not in json.dumps([proposal, receipt, audit])
    assert result["state"] == "execution" and set(result["gates"]) == {"plan_audit"}


@pytest.mark.parametrize("defect", ["ungranted", "unbound", "provider-grant", "unsafe-url"])
def test_invalid_managed_mcp_configuration_is_denied_before_launch(
    tmp_path,
    monkeypatch,
    defect,
):
    harness, _ = prepare(tmp_path, monkeypatch)
    spec = specification("http://127.0.0.1:9999/mcp", "codex")
    mcp = spec["tasks"]["T001"]["mcp"]
    if defect == "ungranted":
        mcp["capabilities"] = ["not_granted"]
    elif defect == "unbound":
        mcp["policy"]["capabilities"] = {"other": {"tool": "demo.echo"}}
    elif defect == "provider-grant":
        mcp["capabilities"] = ["agent:codex"]
    else:
        mcp["policy"]["gateway_url"] = "https://user:secret@example.com/mcp"
    with pytest.raises(CoreError):
        AgentTasks(harness.runtime).compile(harness.run_id, spec, ORCHESTRATOR, "Deny fixture")
    assert execution(harness.run)["attempts"] == {}


async def test_compiled_inline_policy_is_frozen_without_mutable_authority(
    tmp_path,
    monkeypatch,
    upstream,
):
    url, state = upstream
    harness, executor = prepare(tmp_path, monkeypatch)
    monkeypatch.setenv("GATEWAY_SECRET", "frozen-policy-secret")
    spec = specification(url, "codex")
    compiled = AgentTasks(harness.runtime).compile(
        harness.run_id,
        spec,
        ORCHESTRATOR,
        "Freeze trusted inline MCP binding",
    )
    spec["tasks"]["T001"]["mcp"]["policy"]["capabilities"]["echo_read"]["tool"] = "demo.denied"
    result = await asyncio.to_thread(
        executor.run,
        harness.run_id,
        compiled,
        ORCHESTRATOR,
        "Run frozen specification",
    )
    assert result["task_status"]["T001"] == "success"
    assert state["calls"] == ["demo.echo"]
