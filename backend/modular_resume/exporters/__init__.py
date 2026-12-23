"""Exporters. Each public module exposes PLUGIN. `make_snapshot` is the only export path."""

from ._snapshot import make_snapshot

__all__ = ["make_snapshot"]
