"""Finds text that a template's fonts cannot draw.

Typst prints an empty box for a missing character and says nothing, so the character
tables are read here and the text is checked first.
"""

from __future__ import annotations

import struct
import unicodedata
from collections.abc import Iterable, Iterator
from pathlib import Path

# First word of a character's Unicode name, for scripts people are likely to use in names.
_SCRIPTS = {
    "CJK": "Chinese, Japanese or Korean",
    "HIRAGANA": "Japanese",
    "KATAKANA": "Japanese",
    "HANGUL": "Korean",
}
_NOT_SCRIPTS = {"MODIFIER", "COMBINING", "FULLWIDTH", "HALFWIDTH", "MATHEMATICAL"}


def covered_characters(font: Path) -> frozenset[int]:
    """Code points with a glyph, from the font's cmap table (formats 4 and 12)."""
    data = font.read_bytes()
    (table_count,) = struct.unpack_from(">H", data, 4)
    for index in range(table_count):
        tag, _, cmap, _ = struct.unpack_from(">4sLLL", data, 12 + 16 * index)
        if tag == b"cmap":
            break
    else:
        return frozenset()
    found: set[int] = set()
    (subtable_count,) = struct.unpack_from(">H", data, cmap + 2)
    for index in range(subtable_count):
        platform, encoding, offset = struct.unpack_from(">HHL", data, cmap + 4 + 8 * index)
        if platform == 0 or (platform == 3 and encoding in (1, 10)):
            found.update(_subtable(data, cmap + offset))
    return frozenset(found)


def _subtable(data: bytes, at: int) -> Iterator[int]:
    (kind,) = struct.unpack_from(">H", data, at)
    if kind == 12:
        (groups,) = struct.unpack_from(">L", data, at + 12)
        for index in range(groups):
            first, last, glyph = struct.unpack_from(">LLL", data, at + 16 + 12 * index)
            yield from range(first if glyph else first + 1, last + 1)
    elif kind == 4:
        (double,) = struct.unpack_from(">H", data, at + 6)
        count = double // 2
        ends = struct.unpack_from(f">{count}H", data, at + 14)
        starts = struct.unpack_from(f">{count}H", data, at + 16 + double)
        deltas = struct.unpack_from(f">{count}H", data, at + 16 + 2 * double)
        offsets_at = at + 16 + 3 * double
        offsets = struct.unpack_from(f">{count}H", data, offsets_at)
        for i in range(count):
            for code in range(starts[i], min(ends[i], 0xFFFE) + 1):
                glyph = code
                if offsets[i]:
                    place = offsets_at + 2 * i + offsets[i] + 2 * (code - starts[i])
                    (glyph,) = struct.unpack_from(">H", data, place)
                    if not glyph:
                        continue
                if (glyph + deltas[i]) & 0xFFFF:
                    yield code


def missing_characters(text: str, covered: frozenset[int]) -> list[str]:
    """Characters in reading order, without repeats. Invisible ones never count."""
    return [
        c
        for c in dict.fromkeys(text)
        if ord(c) not in covered
        and unicodedata.category(c) not in ("Cc", "Cf", "Zs", "Zl", "Zp")
        # Variation selectors only choose a style for the character before them.
        and not 0xFE00 <= ord(c) <= 0xFE0F
    ]


def script_names(characters: Iterable[str]) -> list[str]:
    """Names such as 'Arabic' for letters. Symbols and emoji have no script."""
    names: dict[str, None] = {}
    for c in characters:
        if unicodedata.category(c)[0] in "LM":
            word = unicodedata.name(c, "").split(" ")[0].split("-")[0]
            if word and word not in _NOT_SCRIPTS:
                names[_SCRIPTS.get(word, word.capitalize())] = None
    return list(names)
