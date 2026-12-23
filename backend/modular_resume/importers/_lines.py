"""Lines with layout cues: the common ground between file formats and `_structure`."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

BULLET_GLYPHS = "•●○▪■◦‣\u2043∙◆❖➢➤►▶✓✔\uf0b7\uf0a7\uf076\uf0d8\uf0fc\uf0a8\uf06e\uf071"
# These also occur in ordinary text, so they count only when followed by a space.
TYPED_BULLETS = "-\u2013\u2014*·o§"
_PRIVATE = re.compile("[\ue000-\uf8ff]")


@dataclass(frozen=True)
class Run:
    text: str
    bold: bool = False
    italic: bool = False
    underline: bool = False


@dataclass(frozen=True)
class Cell:
    """Text separated from its neighbours by a tab, a table border or a wide gap."""

    runs: tuple[Run, ...]

    @property
    def text(self) -> str:
        return clean("".join(r.text for r in self.runs))

    @property
    def bold(self) -> bool:
        return _mostly(self.runs, "bold")

    @property
    def italic(self) -> bool:
        return _mostly(self.runs, "italic")


@dataclass
class Line:
    cells: list[Cell]
    page: int | None = None
    size: float = 0
    bullet: bool = False
    heading: bool = False  # a heading style, not only the look of one
    break_before: bool = False
    wrapped: bool = False  # the line above had no room for this line's first word
    hanging: bool = False  # starts where the text of the bullet above starts
    stream_start: bool = False  # first line of a column or region
    skip: bool = False  # page numbers, running headers, text boxes: listed, never parsed
    links: list[tuple[str, str]] = field(default_factory=list)
    number: int = 0

    @property
    def text(self) -> str:
        return "  ".join(c.text for c in self.cells if c.text)

    @property
    def source_text(self) -> str:
        return ("• " if self.bullet else "") + self.text

    @property
    def runs(self) -> tuple[Run, ...]:
        return tuple(r for c in self.cells for r in c.runs)

    @property
    def style(self) -> tuple[bool, bool]:
        """Bold and italic of the first cell."""
        return (self.cells[0].bold, self.cells[0].italic) if self.cells else (False, False)

    @property
    def lead(self) -> tuple[bool, bool]:
        """Bold and italic of the first words."""
        first = next((r for r in self.runs if r.text.strip()), Run(""))
        return first.bold, first.italic

    @property
    def signature(self) -> tuple[float, bool, bool, bool, bool]:
        """What headings of one document have in common."""
        text = self.text
        return (
            round(self.size * 2) / 2,
            _mostly(self.runs, "bold"),
            text.isupper(),
            _mostly(self.runs, "underline"),
            self.heading,
        )


def _mostly(runs: tuple[Run, ...], flag: str) -> bool:
    total = sum(len(r.text.strip()) for r in runs)
    return total > 0 and sum(len(r.text.strip()) for r in runs if getattr(r, flag)) > total * 0.6


def clean(text: str) -> str:
    """Joins ligatures, drops icon glyphs and invisible characters, tidies spaces."""
    if text.isascii() and text.isprintable():
        # A hostile table has millions of tiny cells, and plain text needs none of the steps below.
        return " ".join(text.split())
    text = _PRIVATE.sub(" ", text.translate(_LIGATURES))
    text = "".join(c for c in text if c.isspace() or unicodedata.category(c) not in ("Cc", "Cf"))
    return " ".join(unicodedata.normalize("NFC", text).split())


_LIGATURES = {
    0xFB00: "ff",
    0xFB01: "fi",
    0xFB02: "fl",
    0xFB03: "ffi",
    0xFB04: "ffl",
    0xFB05: "st",
    0xFB06: "st",
}


def take_marker(text: str) -> tuple[bool, str]:
    """(is a bullet, text without its marker)"""
    stripped = text.lstrip()
    if stripped[:1] and stripped[0] in BULLET_GLYPHS:
        return True, stripped.lstrip(BULLET_GLYPHS).lstrip()
    if stripped[:1] and stripped[0] in TYPED_BULLETS and stripped[1:2].isspace():
        return True, stripped[1:].lstrip()
    return False, text
