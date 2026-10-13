import json

import pytest

from codex_orchestrator.capabilities.policy import Policy
from codex_orchestrator.core.errors import CoreError


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://remote.invalid/mcp",
        "https://u:secret@host/mcp",
        "https://host/mcp?token=secret",
        "file:///mcp",
        "https://host/other",
    ],
)
def test_trusted_policy_rejects_secret_or_unscoped_endpoints(tmp_path, endpoint):
    path = tmp_path / "policy.json"
    path.write_text(
        json.dumps(
            {
                "schema_version": "1",
                "gateway_url": endpoint,
                "capabilities": {"echo.read": {"tool": "demo.echo"}},
            }
        )
    )
    with pytest.raises(CoreError, match="CAPABILITY_POLICY_INVALID"):
        Policy.load(path)


def test_duplicate_bindings_and_unknown_fields_do_not_grant_authority(tmp_path):
    data = {
        "schema_version": "1",
        "gateway_url": "http://127.0.0.1:8765/mcp",
        "capabilities": {"echo.read": {"tool": "demo.echo"}, "echo.write": {"tool": "demo.echo"}},
    }
    path = tmp_path / "policy.json"
    path.write_text(json.dumps(data))
    with pytest.raises(CoreError, match="Duplicate"):
        Policy.load(path)
    data["capabilities"].pop("echo.write")
    data["approval"] = "forged"
    path.write_text(json.dumps(data))
    with pytest.raises(CoreError, match="CAPABILITY_POLICY_INVALID"):
        Policy.load(path)
