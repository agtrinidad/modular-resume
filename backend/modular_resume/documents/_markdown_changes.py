"""Compares one returned item with the document, field by field."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .. import markdown_grammar as g
from ..schema import (
    FACT_FIELDS,
    DateRange,
    EntryCategory,
    EntryStatus,
    MarkdownChange,
    StudyPart,
)
from ._markdown_facts import changed_facts
from ._markdown_items import ENTRY_FIELDS, Item, Value, shorten, show
from ._markdown_readings import LINK, cut_origin, reads_as, same, squeeze
from ._markdown_study import compare_study, described, is_claim_change
from .worddiff import word_diff

_SEVERAL = ("details", "study")  # one line for each
_NAMES = {field: name for name, field in ENTRY_FIELDS.items()} | {
    "title": "Title", "organization": "Organization", "url": "Web address", "details": "Details",
    "label": "Label", "items": "Skills", "status": "Status",
    "unfinished_wording": "Wording for an unfinished degree",
}  # fmt: skip


@dataclass
class Returned:
    """An item of the document and the line that came back for it."""

    item: Item
    passage: g.Passage
    suspicious: str = ""
    fields: list[g.Passage] = field(default_factory=list)  # the lines below an entry


@dataclass
class Unread:
    text: str
    reason: str


@dataclass
class Comparison:
    edits: list[tuple[str, Value]] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    unread: list[Unread] = field(default_factory=list)
    moved: bool = False


def compare(returned: Returned, current: Item, original: Item | None) -> Comparison:
    if current.kind == "e":
        return compare_entry(returned, current, original)
    known = [x for x in (current, original) if x is not None]
    if current.kind == "k":
        return _compare_skill(returned.passage, known)
    p, found = returned.passage, Comparison()
    name = "section_title" if current.kind == "s" else "text"
    has_origin = any(x.origin for x in known)
    value = cut_origin(p.value) if has_origin else p.value
    for x in known:
        text = str(x.values[name])
        if any(reads_as(raw, text) for raw in (value, p.value, p.whole, p.raw)):
            return found
    if p.kind == "bullet" and _keeps_mark(p, known[-1].text):
        value = p.whole
    text = g.plain(value)
    if text:
        found.edits.append((name, text))
    else:
        found.missing.append(f"The text of {known[0].described}")
    return found


def _keeps_mark(p: g.Passage, text: str) -> bool:
    """The text itself starts with '- ' or '1.', and only lost its escape."""
    mark = p.whole.split(None, 1)[0]
    return text.startswith(mark) and not p.value.startswith(mark)


# Entries


def compare_entry(returned: Returned, current: Item, original: Item | None) -> Comparison:
    known = [x for x in (current, original) if x is not None]
    found = Comparison()
    _compare_heading(returned.passage.value, known, found)
    seen: dict[str, str] = {}
    details: list[str] = []
    study: list[g.Passage] = []
    for p in returned.fields:
        name = ENTRY_FIELDS[p.name]
        if name == "details":
            details.append(p.value)
        elif name == "study":
            study.append(p)
        elif name in seen:
            found.unread.append(
                Unread(g.plain(p.whole), f"The entry came back with more than one {p.name} line")
            )
        else:
            seen[name] = p.value
    _compare_details(details, known, found)
    _compare_study(study, current, original, found)
    for name in ENTRY_FIELDS.values():
        if name in _SEVERAL:
            continue
        if seen.get(name):
            _compare_field(name, seen[name], known, found)
        elif show(known[-1].values[name]) and show(current.values[name]):
            found.missing.append(f"{_NAMES[name]} of '{current.label}'")
    return found


def is_same_heading(raw: str, current: Item, original: Item | None) -> bool:
    found = Comparison()
    _compare_heading(raw, [x for x in (current, original) if x is not None], found)
    return not (found.edits or found.missing)


def _compare_heading(value: str, known: list[Item], found: Comparison) -> None:
    parts = [x.strip() for x in g.split_unescaped(value, "|")]
    pairs = [(str(x.values["title"]), str(x.values["organization"])) for x in known]
    for title, organization in pairs:
        # A lost escape can add a bar, so the heading is also compared as one text.
        if squeeze(g.plain(value)) == squeeze(f"{title} | {organization}".strip()):
            return
    first, second = parts[0], "|".join(parts[1:]).strip()
    if len(parts) == 1 and any(
        o and reads_as(first, o) for t, o in pairs if not reads_as(first, t)
    ):
        first, second = "", first
    for name, raw in (("title", first), ("organization", second)):
        if raw:
            _compare_text(name, raw, known, found)
        elif known[-1].values[name] and known[0].values[name]:
            found.missing.append(f"{_NAMES[name]} of '{known[0].label}'")


def _compare_text(name: str, raw: str, known: list[Item], found: Comparison) -> None:
    if not any(reads_as(raw, str(x.values[name])) for x in known):
        found.edits.append((name, g.plain(raw)))


def _compare_field(name: str, raw: str, known: list[Item], found: Comparison) -> None:
    if name == "dates":
        dates = _read_dates(g.plain(raw))
        if dates is None:
            found.unread.append(
                Unread(
                    f"Dates: {g.plain(raw)}",
                    "These dates were not understood. Write them like 2023-06 to present",
                )
            )
        elif all(dates != x.values[name] for x in known):
            found.edits.append((name, dates))
    elif name == "category":
        category = g.plain(raw).strip().casefold().replace(" ", "_")
        if category not in list(EntryCategory):
            choices = ", ".join(EntryCategory)
            found.unread.append(
                Unread(
                    f"Category: {g.plain(raw)}", f"This is not a category. Use one of: {choices}"
                )
            )
        elif all(category != x.values[name] for x in known):
            found.edits.append((name, category))
    elif name == "status":
        try:
            status = g.read_status(g.plain(raw))
        except ValueError:
            choices = ", ".join(map(g.show_status, list(EntryStatus)[1:]))
            found.unread.append(
                Unread(f"Status: {g.plain(raw)}", f"This is not a status. Use one of: {choices}")
            )
            return
        if all(status != (x.values[name] or EntryStatus.not_stated) for x in known):
            found.edits.append((name, status.value))
    elif name == "url" and not any(reads_as(raw, str(x.values[name])) for x in known):
        address = _address(raw)
        if address is None:
            found.unread.append(
                Unread(
                    f"URL: {g.plain(raw)}",
                    "Web addresses must start with http, https or mailto and have no spaces",
                )
            )
        elif all(not same(address, str(x.values[name])) for x in known):
            found.edits.append((name, address))
    elif name != "url":
        _compare_text(name, raw, known, found)


def _compare_study(
    fields: list[g.Passage], current: Item, original: Item | None, found: Comparison
) -> None:
    result = compare_study(
        fields, current.all_study, current.hidden, original.all_study if original else None
    )
    if result.parts is not None:
        found.edits.append(("study", result.parts))
    found.missing += [f"{described(p)} in '{current.label}'" for p in result.missing]
    found.unread += [Unread(text, reason) for text, reason in result.unread]
    found.moved = result.moved


def _compare_details(raws: list[str], known: list[Item], found: Comparison) -> None:
    lists = [x.values["details"] for x in known]
    if not raws:
        if all(lists):
            found.missing.append(f"Details of '{known[0].label}'")
        return
    for texts in lists:
        assert isinstance(texts, list)  # noqa: S101  details are always a list
        if len(raws) == len(texts) and all(map(reads_as, raws, map(str, texts))):
            return
    details = [text for text in map(g.plain, raws) if text]
    if details:
        found.edits.append(("details", details))
    elif all(map(any, lists)):
        found.missing.append(f"Details of '{known[0].label}'")


def _read_dates(text: str) -> DateRange | None:
    """Accepts a dash or a capital letter, but never works out what a date might mean."""
    text = text.strip().casefold()
    for tried in (text, re.sub(r"(?: - |\s?[\u2013\u2014]\s?)", " to ", text)):
        try:
            return g.read_dates(tried)
        except ValueError:
            continue
    return None


def _address(raw: str) -> str | None:
    """Unwraps '[text](address)' and '<address>'. None for anything that is not a web address."""
    link = LINK.fullmatch(raw)
    address = (link[2] if link else g.plain(raw)).strip().strip("<>")
    if any(c.isspace() or not c.isprintable() for c in address):
        return None
    return address if g.has_safe_scheme(address) else None


# Skills


def _compare_skill(p: g.Passage, known: list[Item]) -> Comparison:
    found = Comparison()
    tries = [raw.replace(g.EMPTY, "") for raw in (p.whole, p.value)]
    if any(reads_as(raw, x.text) for x in known for raw in tries):
        return found
    label, listed = _skill_parts(p, bool(known[-1].values["label"]))
    if label:
        _compare_text("label", label, known, found)
    elif known[0].values["label"] and known[-1].values["label"]:
        found.missing.append(f"Label of {known[0].described}")
    raws = [x.strip() for x in g.split_unescaped(g.drop_strong(listed), ",")]
    items = ["" if x == g.EMPTY else g.unescape(x) for x in raws if x]
    for x in known:
        texts = x.values["items"]
        assert isinstance(texts, list)  # noqa: S101  items are always a list
        if squeeze(", ".join(items)) == squeeze(show(texts)):
            return found
    if items:
        found.edits.append(("items", items))
    else:
        found.missing.append(f"The skills of {known[0].described}")
    return found


def _skill_parts(p: g.Passage, has_label: bool) -> tuple[str, str]:
    """(label, list), also for lines that lost the bold text around the label."""
    if p.kind == "skill" and (p.name or p.whole.startswith(g.SKILLS_FIELD)):
        return p.name, p.value
    line = p.whole if p.kind == "field" else p.value
    head, colon, rest = g.drop_strong(line).partition(":")
    if colon and has_label and "," not in head and not head.endswith("\\"):
        return head.strip(), rest.strip()
    return "", line


# Changes


def to_change(
    name: str, after: Value, current: Item, original: Item | None, suspicious: str
) -> MarkdownChange:
    before = current.values[name]
    exported = original.values[name] if original else before
    stale = exported != before
    is_fact = current.kind == "e" and name in FACT_FIELDS
    separator = "\n" if name in _SEVERAL else ", "
    shown = after
    if name == "status":
        before, shown, exported = (_status(x) for x in (before, after, exported))
    if name == "study":
        parts = _parts(after)
        is_fact = is_claim_change(parts, current.all_study)
        # The new value keeps the hidden parts, but nobody is asked about them.
        shown = [p for p in parts if p.id not in current.hidden]
    old, new = show(before, separator), show(shown, separator)
    if isinstance(after, DateRange):
        highlights, numbers = [x for x in (old, new) if x], True
    else:
        highlights, numbers = changed_facts(
            old, new, every_word=is_fact, listed=isinstance(after, list) and name == "items"
        )
    # A model can invent a distinction that has no name or number in it to point at.
    # Wording changes start ticked. Text where there was none, or one more line, never does.
    longer = isinstance(after, list) and isinstance(before, list) and len(after) > len(before)
    invites = name == "study" or not old or longer
    return MarkdownChange(
        item_id=current.id,
        field=name,
        label=current.label,
        before=old,
        after=new,
        value=_plain_value(after),
        parts=word_diff(old, new),
        highlights=highlights,
        is_fact=is_fact,
        changed_since_export=stale,
        exported=show(exported, separator) if stale else "",
        suspicious=suspicious,
        preselected=not (is_fact or invites or numbers or highlights or stale or suspicious),
    )


def _status(value: Value) -> str:
    return g.show_status(EntryStatus(str(value))) if value else ""


def _parts(value: Value) -> list[StudyPart]:
    return [x for x in value if isinstance(x, StudyPart)] if isinstance(value, list) else []


def _plain_value(value: Value) -> object:
    if isinstance(value, DateRange):
        return value.model_dump(mode="json")
    return [p.model_dump(mode="json") for p in _parts(value)] or value


def quoted(text: str) -> str:
    return f"'{shorten(text)}'"
