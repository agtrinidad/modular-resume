"""Name, contact details, headline and letter: compared for a warning, never for a change."""

from __future__ import annotations

import re

from .. import markdown_grammar as g
from ..schema import LetterBody, ProfileContent
from ._markdown_items import shorten
from ._markdown_readings import LINK, readings, squeeze

_NAMES = {"Headline": "headline", "Email": "email", "Phone": "phone", "Location": "location",
          "Link": "links"}  # fmt: skip


def profile_warnings(
    aside: list[g.Passage], profiles: list[ProfileContent]
) -> tuple[list[str], list[g.Passage]]:
    """(warnings, lines that are not about the profile)"""
    known = {
        "name": {squeeze(p.name) for p in profiles},
        "headline": {squeeze(p.headline) for p in profiles},
        "email": {squeeze(p.email) for p in profiles},
        "phone": {squeeze(p.phone) for p in profiles},
        "location": {squeeze(p.location) for p in profiles},
        "links": {squeeze(t) for p in profiles for x in p.links for t in (
            x.url, f"{x.label} | {x.url}", f"| {x.url}")},
    }  # fmt: skip
    every = {text for texts in known.values() for text in texts}
    changed: dict[str, str] = {}
    rest = []
    for p in aside:
        if p.kind == "text":
            pieces = re.split(r"[|\u2022\u00b7]", g.plain(p.whole))
            if not all(squeeze(x) in every for x in (*pieces, "")[:-1]):
                rest.append(p)
            continue
        name = "name" if p.kind == "heading" else _NAMES[p.name]
        words = {squeeze(x) for x in readings(p.value)}
        link = LINK.search(p.value)
        if link:
            words |= {link[1], link[2], link[2].removeprefix("mailto:")}
        if words != {""} and not words & known[name]:
            changed.setdefault(name, squeeze(g.plain(p.value)))
    return [
        f"The {name} came back as '{shorten(text)}'. "
        "The name, headline and contact details are not changed from here. Edit them in the document"
        for name, text in changed.items()
    ], rest


def split_letter(
    passages: list[g.Passage], has_letter: bool
) -> tuple[list[g.Passage], list[g.Passage]]:
    """The letter starts at a rule with no headings, bullets or markers after it.

    Models also put rules between sections, so a rule alone does not start a letter.
    """
    last = max(
        (i for i, p in enumerate(passages) if p.markers or p.kind in ("heading", "bullet")),
        default=-1,
    )
    start = next((i for i, p in enumerate(passages) if i > last and p.kind == "rule"), None)
    if not has_letter or start is None:
        return passages, []
    return passages[:start], passages[start + 1 :]


def letter_warnings(returned: list[g.Passage], letters: list[LetterBody]) -> list[str]:
    if not returned or not letters:
        return []
    texts = [
        [x.date_text, *x.recipient_lines, x.salutation, *x.paragraphs, x.closing] for x in letters
    ]
    known = {squeeze(t) for side in texts for t in side}
    found = [{squeeze(x) for raw in (p.value, p.whole) for x in readings(raw)} for p in returned]
    seen = set().union(*found)
    lost = all(any(squeeze(t) not in seen for t in side if t.strip()) for side in texts)
    if all(words & known for words in found) and not lost:
        return []
    return [
        "The cover letter came back changed. It is not reviewed here, so edit it in the document"
    ]
