"""Prepares user text for a template and refuses text its fonts cannot draw."""

from __future__ import annotations

import unicodedata
from collections.abc import Iterator
from typing import Any

from ..interfaces import InvalidInputError
from ..schema import ResolvedDocument
from .fonts import missing_characters, script_names

# Invisible characters that only suggest line breaks, and would end up in copied text.
_INVISIBLE = "\u00ad\u200b\u2060\ufeff"

# Same look, but many fonts only have the character on the right.
_LOOKALIKES = str.maketrans(
    {
        "\r": "\n",
        "\t": " ",
        "\u2028": "\n",
        "\u2029": "\n",
        "\u2010": "-",
        "\u2012": "\u2013",
        "\u2015": "\u2014",
    }
)


def clean(value: Any) -> Any:
    """Composes accents, so copied names stay whole, and drops control and invisible characters."""
    if isinstance(value, str):
        text = unicodedata.normalize("NFC", value.replace("\r\n", "\n")).translate(_LOOKALIKES)
        return "".join(
            c
            for c in text
            if c == "\n" or (c not in _INVISIBLE and unicodedata.category(c) != "Cc")
        )
    if isinstance(value, list):
        return [clean(item) for item in value]
    if isinstance(value, dict):
        return {key: clean(item) for key, item in value.items()}
    return value


def _printed(document: ResolvedDocument) -> Iterator[tuple[str, str]]:
    """(where, text) for everything that can appear on the page."""
    if p := document.profile:
        yield "your name", p.name
        contact = (p.headline, p.email, p.phone, p.location, *(k.label or k.url for k in p.links))
        yield from (("the contact details", text) for text in contact)
    for s in document.sections:
        where = f"the {s.title} section" if s.title else "a section without a title"
        yield where, s.title
        for e in s.entries:
            c = e.content
            said = (e.printed.title, *e.printed.lines, e.printed.before_date, e.printed.after_date)
            fields = (c.organization, *said, c.location, c.scope_line, *c.details)
            yield from ((where, text) for text in fields)
        for b in (*s.bullets, *(b for e in s.entries for b in e.bullets)):
            yield from ((where, b.text), (where, b.origin))
        yield from ((where, t.text) for t in s.texts)
        for k in s.skills:
            yield from ((where, text) for text in (k.content.label, *k.content.items))
    if m := document.letter:
        lines = (*m.recipient_lines, m.date_text, m.salutation, *m.paragraphs, m.closing)
        yield from (("the letter", text) for text in lines)


def require_drawable(document: ResolvedDocument, covered: frozenset[int]) -> None:
    for where, raw in _printed(document):
        text = clean(raw)
        missing = missing_characters(text, covered)
        if not missing:
            continue
        shown = " ".join(missing[:5])
        scripts = script_names(missing)
        if scripts and scripts != ["Latin"]:
            what = f"{' or '.join(scripts)} characters ({shown})"
        else:
            what = f"the character{'s' if len(missing) > 1 else ''} {shown}"
        raise InvalidInputError(
            f"This template's fonts cannot print {what}, found in {where}. "
            "Replace them with characters it has, such as a romanized spelling or a plain bullet."
        )
