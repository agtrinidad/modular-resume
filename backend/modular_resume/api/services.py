"""What the routes work with, chosen once at startup."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request

from ..interfaces import Exporter, Importer, Renderer, Store
from ..schema import ExportFormat


@dataclass
class Services:
    store: Store
    renderer: Renderer
    importers: list[Importer]
    exporters: dict[ExportFormat, Exporter]


def services(request: Request) -> Services:
    found = request.app.state.services
    assert isinstance(found, Services)  # noqa: S101
    return found


S = Annotated[Services, Depends(services)]
