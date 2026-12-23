"""Can software that reads the PDF find the main facts, in the order a person sees them."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterator

from ...interfaces import CheckContext
from ...schema import (
    CheckCategory,
    Finding,
    ResolvedDocument,
    ResolvedEntry,
    ResolvedSection,
    Severity,
)
from ._shared import PRINTED, CheckRule, comparable, entry_name, quoted, rule_info

# How far apart an entry's facts may be, in characters without spaces, beyond their own length.
NEARBY = 60


def _compact(text: str) -> str:
    """Letters and digits only: extraction adds and drops spaces around columns and line ends."""
    folded = unicodedata.normalize("NFKC", text).casefold()
    return re.sub(r"[\W_]+", "", folded)


def _places(needle: str, text: str, start: int) -> Iterator[int]:
    position = text.find(needle, start)
    while position >= 0:
        yield position
        position = text.find(needle, position + 1)


def _entry_position(
    entry: ResolvedEntry, text: str, start: int, *, location: bool
) -> tuple[int, str | None]:
    """Where the entry is, or the reason it was not found whole."""
    # The printed title: an unfinished degree reads "Coursework toward ...".
    content, title = entry.content, entry.printed.title
    anchor = _compact(content.organization or title)
    years = [str(d.year) for d in (content.dates.start, content.dates.end) if d]
    facts: dict[str, str | list[str]] = {"title": _compact(title), "dates": years}
    if location:
        facts["location"] = _compact(content.location)
    size = sum(len(_compact(f)) for f in (title, content.location))
    reach = len(anchor) + size + NEARBY
    problem: str | None = None
    for position in _places(anchor, text, start):
        window = text[max(0, position - reach) : position + reach]
        missing = [
            name
            for name, wanted in facts.items()
            if not (
                wanted in window if isinstance(wanted, str) else all(y in window for y in wanted)
            )
        ]
        if not missing:
            return position, None
        problem = problem or f"its {' and '.join(missing)} did not come out next to it"
    if problem:
        return start, problem
    return start, "it comes out in a different order" if anchor in text else "it is missing"


def _sections(document: ResolvedDocument, text: str) -> Iterator[Finding]:
    position = 0
    for section in document.sections:
        heading = _compact(section.title)
        if heading:
            found = text.find(heading, position)
            if found < 0:
                yield PLUGIN.finding(
                    f"The heading {quoted(section.title)} was not found where it should be in the "
                    "PDF text.",
                    section=section,
                    excerpt=section.title,
                )
            else:
                position = found + len(heading)
        # On the right, a location can come out in the middle of a long name.
        apart = document.layout.location_place == "right" and not section.condensed
        yield from _entries(section, text, position, location=apart)


def _entries(
    section: ResolvedSection, text: str, position: int, *, location: bool
) -> Iterator[Finding]:
    for entry in section.entries:
        if not comparable(entry.content.organization or entry.content.title):
            continue
        position, problem = _entry_position(entry, text, position, location=location)
        if problem:
            yield PLUGIN.finding(
                f"Software reading this PDF may misplace {entry_name(entry)}: {problem}.",
                section=section,
                item_id=entry.item_id,
                excerpt=entry_name(entry),
            )


def _run(context: CheckContext) -> list[Finding]:
    if context.extracted_text is None:
        return []
    text = _compact(context.extracted_text)
    profile = context.document.profile
    findings = [
        PLUGIN.finding(
            f"Your {label} was not found in the PDF text, so software may miss it.",
            field=f"profile.{label}",
            excerpt=value,
        )
        for label, value in (
            [("name", profile.name), ("email", profile.email)] if profile is not None else []
        )
        if _compact(value) not in text
    ]
    return findings + list(_sections(context.document, text))


PLUGIN = CheckRule(
    rule_info(
        "text_extraction",
        "Readable by software",
        "Reads the finished PDF back as plain text and looks for your name, email, headings and "
        "each entry's organization, title and dates, in order, and for locations placed on the "
        "right. It does not imitate any particular hiring system.",
        CheckCategory.extraction,
        Severity.suggestion,
        PRINTED,
        experimental=True,
    ),
    _run,
    needs_pdf=True,
)
