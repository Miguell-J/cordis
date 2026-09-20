from pathlib import Path

import pytest

from tests.helpers import RunHarness


@pytest.fixture
def harness(tmp_path: Path) -> RunHarness:
    return RunHarness(tmp_path)
