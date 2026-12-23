"""Shows how two documents differ, matched by the library item each line comes from."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Literal

from ..schema import (
    CompareRow,
    CompareStatus,
    Comparison,
    DateRange,
    EntryContent,
    EntryStatus,
    LayoutSettings,
    PartialDate,
    ProfileContent,
    ResolvedBullet,
    ResolvedDocument,
    ResolvedEntry,
    changed_facts,
    with_status,
)
from .worddiff import word_diff

Kind = Literal["profile", "section", "entry", "bullet", "text", "skill", "letter"]

LAYOUT_NAMES = {
    "paper": "Paper",
    "font": "Font",
    "font_size_pt": "Font size",
    "line_spacing": "Line spacing",
    "section_spacing_pt": "Space between sections",
    "entry_spacing_pt": "Space between entries",
    "margin_x_in": "Side margins",
    "margin_y_in": "Top and bottom margins",
    "date_format": "Date format",
    "page_limit": "Page limit",
    "location_place": "Location",
    "study_style": "Majors and minors",
}


@dataclass(frozen=True)
class _Line:
    key: str
    kind: Kind
    text: str
    section: str = ""
    under: str = ""
    # The owner's key, so a bullet that changed employer counts as moved.
    parent: str = ""
    entry: EntryContent | None = None


def compare(
    left: ResolvedDocument, right: ResolvedDocument, left_title: str, right_title: str
) -> Comparison:
    a, b = _lines(left), _lines(right)
    ours, theirs = {x.key: x for x in a}, {x.key: x for x in b}
    moved = _moved(a, b)
    rows = []
    for key in _reading_order(a, b):
        one, two = ours.get(key), theirs.get(key)
        rows.append(_row(one, two, moved=key in moved))
    return Comparison(
        left_title=left_title,
        right_title=right_title,
        rows=rows,
        layout_changes=[*_sections(left, right), *_layout(left.layout, right.layout)],
    )


def _row(one: _Line | None, two: _Line | None, *, moved: bool) -> CompareRow:
    line = two or one
    assert line is not None  # noqa: S101
    before, after = one.text if one else "", two.text if two else ""
    if one is None or two is None:
        status = CompareStatus.right_only if one is None else CompareStatus.left_only
    else:
        status = CompareStatus.same if before == after else CompareStatus.changed
    return CompareRow(
        kind=line.kind,
        status=status,
        moved=moved,
        section=line.section,
        under=line.under,
        left=before,
        right=after,
        parts=word_diff(before, after) if status is CompareStatus.changed else [],
        facts_differ=bool(
            one and two and one.entry and two.entry and _disagree(one.entry, two.entry)
        ),
    )


def _lines(document: ResolvedDocument) -> list[_Line]:
    found: list[_Line] = []
    seen: Counter[str] = Counter()

    def add(name: str, kind: Kind, text: str, **place: str | EntryContent | None) -> str:
        # The same item can be placed twice in one document.
        seen[name] += 1
        key = f"{name}#{seen[name]}"
        found.append(_Line(key, kind, text, **place))  # type: ignore[arg-type]
        return key

    if document.profile is not None:
        add("profile", "profile", _profile(document.profile))
    for section in document.sections:
        title = section.title
        # Section ids survive duplication, but a title is what the reader recognizes.
        owner = add(f"section:{title.strip().casefold()}", "section", title, section=title)
        for entry in section.entries:
            name = ", ".join(x for x in (entry.content.organization, entry.content.title) if x)
            job = add(
                entry.library_id,
                "entry",
                _entry(entry),
                section=title,
                parent=owner,
                entry=entry.content,
            )
            for bullet in () if section.condensed else entry.bullets:
                add(
                    bullet.library_id,
                    "bullet",
                    _bullet(bullet),
                    section=title,
                    under=name,
                    parent=job,
                )
        for bullet in section.bullets:
            add(bullet.library_id, "bullet", _bullet(bullet), section=title, parent=owner)
        for text in section.texts:
            add(text.library_id, "text", text.text, section=title, parent=owner)
        for skill in section.skills:
            items = ", ".join(skill.content.items)
            label = skill.content.label
            shown = f"{label}: {items}" if label else items
            add(skill.library_id, "skill", shown, section=title, parent=owner)
    if document.letter is not None:
        letter = document.letter
        opening = (*letter.recipient_lines, letter.date_text, letter.salutation)
        for paragraph in (" | ".join(x for x in opening if x), *letter.paragraphs, letter.closing):
            add("letter", "letter", paragraph, section="Letter")
    return found


def _reading_order(a: list[_Line], b: list[_Line]) -> list[str]:
    """The right document's order, with lines only the left has beside their old neighbors."""
    order = [x.key for x in b]
    placed = set(order)
    previous = ""
    for line in a:
        if line.key not in placed:
            order.insert(order.index(previous) + 1 if previous else 0, line.key)
            placed.add(line.key)
        previous = line.key
    return order


def _moved(a: list[_Line], b: list[_Line]) -> set[str]:
    parents_a, parents_b = {x.key: x.parent for x in a}, {x.key: x.parent for x in b}
    both = parents_a.keys() & parents_b.keys()
    moved = {key for key in both if parents_a[key] != parents_b[key]}
    # Order is judged among siblings, so moving an entry does not mark all of its bullets.
    for parent in {parents_b[key] for key in both}:
        first, second = (
            [k for k, p in parents.items() if p == parent and k in both and k not in moved]
            for parents in (parents_a, parents_b)
        )
        blocks = SequenceMatcher(None, first, second, autojunk=False).get_matching_blocks()
        steady = {key for block in blocks for key in first[block.a : block.a + block.size]}
        moved |= set(first) - steady
    return moved


def _disagree(one: EntryContent, two: EntryContent) -> bool:
    """One side leaving out a minor is a choice. Naming another one is a contradiction."""
    one, two = _unstated(one), _unstated(two)
    return bool(changed_facts(one, two) and changed_facts(two, one))


def _unstated(content: EntryContent) -> EntryContent:
    """A finished degree prints like one without a status, so a reader sees no difference."""
    if content.status is not EntryStatus.completed:
        return content
    return content.model_copy(update={"status": EntryStatus.not_stated})


def _bullet(bullet: ResolvedBullet) -> str:
    return f"{bullet.text} (at {bullet.origin})" if bullet.origin else bullet.text


def _profile(p: ProfileContent) -> str:
    links = [f"{x.label} {x.url}".strip() for x in p.links]
    return " | ".join(x for x in (p.name, p.headline, p.location, p.email, p.phone, *links) if x)


def _entry(entry: ResolvedEntry) -> str:
    c, printed = entry.content, entry.printed
    parts = (
        c.organization,
        printed.title,
        c.location,
        with_status(_range(c.dates), printed),
        c.url,
        c.scope_line,
        *printed.lines,
        *c.details,
    )
    return " | ".join(x for x in parts if x)


def _range(dates: DateRange) -> str:
    end = "Present" if dates.present else _date(dates.end)
    return " to ".join(x for x in (_date(dates.start), end) if x)


def _date(date: PartialDate | None) -> str:
    if date is None:
        return ""
    return f"{date.year}-{date.month:02}" if date.month else str(date.year)


def _sections(a: ResolvedDocument, b: ResolvedDocument) -> list[str]:
    """Settings that change the page while every line stays the same."""
    found = []
    if a.template_id != b.template_id:
        found.append(f"Template: {a.template_id} to {b.template_id}")
    before = {s.title: s.condensed for s in a.sections}
    for section in b.sections:
        if before.get(section.title, section.condensed) != section.condensed:
            how = "one line per entry" if section.condensed else "full entries"
            found.append(f"{section.title}: now {how}")
    first = {s.title: s.title_first for s in a.sections}
    for section in b.sections:
        if first.get(section.title, section.title_first) != section.title_first:
            how = "title first" if section.title_first else "organization first"
            found.append(f"{section.title}: now {how}")
    places = {s.title: s.condensed and s.condensed_location for s in a.sections}
    for section in b.sections:
        shown = section.condensed and section.condensed_location
        if places.get(section.title, shown) != shown:
            found.append(f"{section.title}: now {'with' if shown else 'without'} locations")
    return found


def _layout(a: LayoutSettings, b: LayoutSettings) -> list[str]:
    def show(value: object) -> str:
        return "none" if value is None else f"{value:g}" if isinstance(value, float) else str(value)

    return [
        f"{name}: {show(getattr(a, field))} to {show(getattr(b, field))}"
        for field, name in LAYOUT_NAMES.items()
        if getattr(a, field) != getattr(b, field)
    ]
