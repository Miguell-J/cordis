"""Deprecated import compatibility; aliases preserve class and module identity."""

import importlib
import pkgutil
import sys

import cordis
from cordis import __version__ as __version__

for _module in pkgutil.walk_packages(cordis.__path__, prefix="cordis."):
    if _module.name.endswith(".__main__") or _module.name.split(".")[1] in {
        "capabilities",
        "providers",
        "mcp",
        "extensions",
    }:
        continue
    sys.modules[_module.name.replace("cordis", __name__, 1)] = importlib.import_module(_module.name)
