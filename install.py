"""Bootstrap Cordis from a checkout using only Python's standard library."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


def main() -> int:
    if sys.version_info < (3, 12):  # noqa: UP036 -- this is the pre-dependency bootstrap
        print("Cordis requires Python 3.12+; rerun with python3.12 or newer", file=sys.stderr)
        return 1
    sys.dont_write_bytecode = True
    source = Path(__file__).absolute().parent
    spec = importlib.util.spec_from_file_location(
        "cordis_installer", source / "src/cordis/installer.py"
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Cannot load the Cordis installer from this checkout")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return int(module.main(source=source))


if __name__ == "__main__":
    raise SystemExit(main())
