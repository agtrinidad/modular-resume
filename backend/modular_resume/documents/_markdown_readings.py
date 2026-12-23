"""Decides whether a returned text still says what the document says.

Models drop escapes, add emphasis and turn addresses into links. None of that is an edit, so a
returned text is compared in each way it could have been meant.
"""

from __future__ import annotations

import html
import re
from collections.abc import Iterator

from .. import markdown_grammar as g

LINK = re.compile(r"\[([^\[\]\n]{1,300})\]\(<?([^()\[\]\s<>]{1,2000})>?\)")


def readings(raw: str) -> Iterator[str]:
    """The likeliest first. `raw` is still escaped."""
    text = g.plain(raw)
    yield text
    yield g.unescape(raw)
    yield raw
    if "&" in text:
        yield html.unescape(text)
    if "](" in raw:
        yield g.plain(LINK.sub(lambda m: m[1], raw))


def squeeze(text: str) -> str:
    return " ".join(text.split())


def same(returned: str, known: str) -> bool:
    if returned == known:
        return True
    # Rewrapping loses line breaks and outer spaces, so those alone are not an edit.
    fragile = "\n" in known or known != known.strip()
    return fragile and squeeze(returned) == squeeze(known)


def reads_as(raw: str, known: str) -> bool:
    return any(same(text, known) for text in readings(raw))


def cut_origin(raw: str) -> str:
    """A bullet without the ' | origin' that names where it is from."""
    parts = g.split_unescaped(raw, "|")
    text = "|".join(parts[:-1]).strip() if len(parts) > 1 else raw
    return "" if text == g.EMPTY else text
