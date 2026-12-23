"""Finds plug-in modules. Adding an importer, exporter or rule means adding one file.

A module in `importers`, `exporters` or `checks/rules` exposes `PLUGIN` (one) or
`PLUGINS` (several). Files starting with an underscore are skipped.
"""

from __future__ import annotations

import importlib
import pkgutil
from typing import Any


def discover(package_name: str) -> list[Any]:
    package = importlib.import_module(package_name)
    found: list[Any] = []
    for module in sorted(pkgutil.iter_modules(package.__path__), key=lambda m: m.name):
        if module.name.startswith("_"):
            continue
        loaded = importlib.import_module(f"{package_name}.{module.name}")
        if hasattr(loaded, "PLUGIN"):
            found.append(loaded.PLUGIN)
        found.extend(getattr(loaded, "PLUGINS", []))
    return found
