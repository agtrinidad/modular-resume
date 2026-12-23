"""Renders documents with Typst. The preview and the PDF share one layout."""

from __future__ import annotations

import json
import logging
import math
import tempfile
from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path
from threading import Lock
from typing import Any, Literal

import typst

from ..interfaces import InvalidInputError, repo_or_package_dir
from ..schema import (
    FitResult,
    LayoutSettings,
    PageSpot,
    Preview,
    RenderInput,
    ResolvedDocument,
    TemplateInfo,
)
from ._fit import fit
from ._svg import safe_page
from ._templates import SOURCE, pack, scan, unpack
from ._text import clean, require_drawable
from .fonts import covered_characters

PAGE_HEIGHT_PT = {"us-letter": 792.0, "a4": 841.89}
NATURAL_LINE_EM = 1.325  # PT Serif; other fonts are close enough for a line count
_log = logging.getLogger(__name__)


@dataclass(frozen=True)
class _Layout:
    """Where the content ends, with y measured from the top edge of its page."""

    pages: list[bytes]
    end_page: int
    end_y: float
    spots: list[dict[str, Any]]


class _Engine:
    """One Typst compiler bound to one template folder.

    A compiler keeps state between calls and fails when two threads enter it, so every use
    holds the lock. Text outside `folder` cannot be read, and system fonts are ignored, so
    the same input looks the same on every computer.
    """

    def __init__(self, folder: Path) -> None:
        fonts = typst.Fonts(
            include_system_fonts=False,
            include_embedded_fonts=False,
            font_paths=[folder / "fonts"],
        )
        self._compiler = typst.Compiler(
            folder / SOURCE, root=folder, font_paths=fonts, ignore_system_fonts=True
        )
        self._lock = Lock()
        # A character must exist in every style of a family. Any family may supply it.
        styles: dict[str, frozenset[int]] = {}
        for font in fonts.fonts():
            if font.path:
                covered = covered_characters(Path(font.path))
                styles[font.family] = styles.get(font.family, covered) & covered
        self.covered = frozenset().union(*styles.values())

    def _compile(
        self,
        document: ResolvedDocument,
        format: Literal["pdf", "svg"],
        timestamp: int,
    ) -> list[bytes]:
        data = clean(RenderInput(document=document, timestamp=timestamp).model_dump(mode="json"))
        try:
            result = self._compiler.compile(
                format=format,
                sys_inputs={"data": json.dumps(data, ensure_ascii=False)},
                timestamp=timestamp,
                pdf_tags=True,
            )
        except typst.TypstError as error:
            # The diagnostic can quote the document, so it stays out of the message and log.
            _log.warning("Typst could not lay out template %s", document.template_id)
            raise InvalidInputError(
                "This document could not be laid out. Undo the last change, or shorten very "
                "long text, then try again."
            ) from error
        pages = result if isinstance(result, list) else [result]
        return [page for page in pages if page is not None]

    def pdf(self, document: ResolvedDocument, timestamp: int) -> bytes:
        with self._lock:
            return self._compile(document, "pdf", timestamp)[0]

    def layout(self, document: ResolvedDocument) -> _Layout:
        with self._lock:
            pages = self._compile(document, "svg", 0)
            # Queries take no inputs of their own: they reuse those of the last compile.
            found: list[dict[str, Any]] = json.loads(self._compiler.query("<document-end>"))
        if not found:
            raise InvalidInputError(
                f"The {document.template_id} template does not mark where the document ends. "
                "See docs/templates.md."
            )
        end = found[-1]["value"]
        return _Layout(pages, int(end["page"]), float(end["y"]), end.get("spots", []))


class TypstRenderer:
    name_version = f"typst {version('typst')}"

    def __init__(self, templates_dir: Path | None = None) -> None:
        self._root = templates_dir or repo_or_package_dir("templates", "_templates")
        self._engines: dict[Path, _Engine] = {}
        self._engines_lock = Lock()

    def templates(self) -> list[TemplateInfo]:
        return [info for _, info in scan(self._root)]

    def _find(self, template_id: str) -> tuple[Path, TemplateInfo]:
        """Compares ids instead of building a path from one."""
        for folder, info in scan(self._root):
            if info.id == template_id:
                return folder, info
        raise InvalidInputError(f"The template '{template_id}' is not installed. Choose another.")

    def _engine_for(self, document: ResolvedDocument) -> tuple[_Engine, TemplateInfo]:
        folder, info = self._find(document.template_id)
        with self._engines_lock:
            engine = self._engines.get(folder)
            if engine is None:
                engine = self._engines[folder] = _Engine(folder)
        # The folder can hold more fonts than the manifest offers: those only fill gaps.
        if document.layout.font not in info.fonts:
            choices = " or ".join(info.fonts)
            raise InvalidInputError(
                f"The {info.name} template does not include the font "
                f"{document.layout.font}. Choose {choices}."
            )
        require_drawable(document, engine.covered)
        return engine, info

    def preview(self, document: ResolvedDocument) -> Preview:
        engine, _ = self._engine_for(document)
        found = engine.layout(document)
        layout = document.layout
        top = layout.margin_y_in * 72
        room = PAGE_HEIGHT_PT[layout.paper] - 2 * top
        used = min(max(found.end_y - top, 0), room)
        count = len(found.pages)
        overflow = 0
        if layout.page_limit is not None and count > layout.page_limit:
            past = (found.end_page - layout.page_limit - 1) * room + used
            overflow = max(1, math.ceil(past / _line_height(layout) - 0.01))
        return Preview(
            pages=[safe_page(page.decode(), n) for n, page in enumerate(found.pages, 1)],
            page_count=count,
            page_limit=layout.page_limit,
            overflow_lines=overflow,
            fill_percent=round(100 * used / room, 1),
            spots=_spots(found.spots, document, _line_height(layout)),
        )

    def pdf(self, document: ResolvedDocument, *, timestamp: int) -> bytes:
        engine, _ = self._engine_for(document)
        return engine.pdf(document, timestamp)

    def fit(self, document: ResolvedDocument) -> FitResult:
        engine, info = self._engine_for(document)

        def fits(layout: LayoutSettings) -> bool:
            limit = layout.page_limit
            pages = engine.layout(document.model_copy(update={"layout": layout})).pages
            return limit is None or len(pages) <= limit

        room = PAGE_HEIGHT_PT[document.layout.paper] - 144 * document.layout.margin_y_in

        def height(probe: ResolvedDocument) -> float:
            found = engine.layout(probe)
            return (found.end_page - 1) * room + found.end_y

        return fit(document, info.layout_minimums, fits, height, _line_height(document.layout))

    def template_archive(self, template_id: str) -> bytes:
        return pack(self._find(template_id)[0])

    def pdf_from_archive(
        self, document: ResolvedDocument, template_archive: bytes, *, timestamp: int
    ) -> bytes:
        # Windows keeps font files open for a moment, which must not fail a finished render.
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as name:
            folder = Path(name)
            unpack(template_archive, folder)
            return _Engine(folder).pdf(document, timestamp)


def _spots(marks: list[dict[str, Any]], document: ResolvedDocument, line: float) -> list[PageSpot]:
    """A mark reports the top of its line at the start of one, and the baseline further along."""
    found: list[PageSpot] = []
    for mark in marks:
        page, x, y = int(mark["page"]), float(mark["x"]), float(mark["y"])
        last = found[-1] if found else None
        if last and last.page == page and x > last.x and 0 < y - last.y < line:
            y = last.y
        found.append(
            PageSpot(
                page=page,
                x=round(x, 1),
                y=round(y, 1),
                item_id=mark["item"],
                section_id=mark["section"],
                field=mark["field"],
            )
        )
    return found


def _line_height(layout: LayoutSettings) -> float:
    return layout.font_size_pt * NATURAL_LINE_EM * layout.line_spacing
