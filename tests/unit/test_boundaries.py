"""Guard the kernel's dependency direction and non-executing input boundary."""

import ast
import os
from pathlib import Path

import pytest

from codex_orchestrator.core import contracts
from codex_orchestrator.core.errors import CoreError


def test_core_has_no_provider_execution_or_outer_layer_dependency() -> None:
    forbidden = {"openai", "anthropic", "mcp", "httpx", "requests", "subprocess"}
    outer_layers = {"application", "storage", "cli", "capabilities"}
    for path in Path(contracts.__file__).parent.glob("*.py"):
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            for name in names:
                assert not (set(name.split(".")) & (forbidden | outer_layers)), (path, name)


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="POSIX FIFO boundary")
def test_json_fifo_rejected_without_waiting_for_a_writer(tmp_path: Path) -> None:
    fifo = tmp_path / "document.pipe"
    os.mkfifo(fifo)
    with pytest.raises(CoreError, match="READ_FAILED.*regular"):
        contracts.read_json(fifo)


def test_directory_is_not_a_json_document(tmp_path: Path) -> None:
    with pytest.raises(CoreError, match="READ_FAILED.*regular"):
        contracts.read_json(tmp_path)
