"""The parts of a document that a returned text can change, with their places and names."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from .. import markdown_grammar as g
from ..schema import (
    DateRange,
    EntryContent,
    EntryStatus,
    ResolvedBullet,
    ResolvedDocument,
    ResolvedText,
    StudyPart,
)
from ._markdown_study import described

Kind = Literal["s", "e", "b", "t", "k"]  # as in the markers
Key = tuple[bool, str]  # (is a section, id): sections and items number themselves apart
Value = str | list[str] | list[StudyPart] | DateRange

ENTRY_FIELDS = {
    "Category": "category",
    "Dates": "dates",
    "Descriptor": "descriptor",
    "Location": "location",
    "URL": "url",
    "Scope": "scope_line",
    "Detail": "details",
    "Status": "status",
    "Unfinished wording": "unfinished_wording",
    **dict.fromkeys(g.STUDY_FIELDS, "study"),
}


@dataclass
class Item:
    kind: Kind
    id: str
    section_id: str
    label: str  # what it belongs to, or its own name for sections and entries
    values: dict[str, Value]
    entry_id: str | None = None
    origin: str = ""
    # Of an entry: its study parts with the ones this document hides, which `values` leaves out.
    all_study: list[StudyPart] = field(default_factory=list)
    hidden: set[str] = field(default_factory=set)

    @property
    def key(self) -> Key:
        return (self.kind == "s", self.id)

    @property
    def parent(self) -> Key:
        return (False, self.entry_id) if self.entry_id else (True, self.section_id)

    @property
    def text(self) -> str:
        """The words that tell it apart from its neighbours."""
        v = self.values
        if self.kind == "e":
            return f"{v['title']} {v['organization']}"
        if self.kind == "k":
            return f"{v['label'] or g.SKILLS_FIELD}: {show(v['items'])}"
        return str(v["section_title" if self.kind == "s" else "text"])

    @property
    def described(self) -> str:
        """For lists of what is missing."""
        kinds = {"s": "Section", "e": "Entry", "b": "Bullet", "t": "Paragraph", "k": "Skill line"}
        if self.kind in ("s", "e"):
            return f"{kinds[self.kind]} '{self.label}'"
        return f"{kinds[self.kind]} '{shorten(self.text)}' in '{self.label}'"


def index(
    document: ResolvedDocument, with_hidden: ResolvedDocument | None = None
) -> dict[Key, Item]:
    """Every item, in document order. `with_hidden` is the same document with nothing hidden."""
    found: dict[Key, Item] = {}
    whole = {
        entry.item_id: entry.content.study
        for section in (with_hidden or document).sections
        for entry in section.entries
    }

    def add(item: Item) -> None:
        found[item.key] = item

    def words(
        kind: Kind, x: ResolvedBullet | ResolvedText, label: str, entry_id: str | None = None
    ) -> None:
        origin = x.origin if isinstance(x, ResolvedBullet) else ""
        add(Item(kind, x.item_id, section.id, label, {"text": x.text}, entry_id, origin))

    for section in document.sections:
        title = shorten(section.title) or "Untitled section"
        add(Item("s", section.id, section.id, title, {"section_title": section.title}))
        for entry in section.entries:
            label = entry_label(entry.content)
            shown = entry.content.study
            study = whole.get(entry.item_id, shown)
            item = Item("e", entry.item_id, section.id, label, _entry_values(entry.content))
            item.all_study = study
            item.hidden = {p.id for p in study} - {p.id for p in shown}
            add(item)
            for bullet in entry.bullets:
                words("b", bullet, label, entry.item_id)
        for bullet in section.bullets:
            words("b", bullet, title)
        for text in section.texts:
            words("t", text, title)
        for skill in section.skills:
            values: dict[str, Value] = {
                "label": skill.content.label,
                "items": list(skill.content.items),
            }
            add(Item("k", skill.item_id, section.id, title, values))
    return found


def entry_label(content: EntryContent) -> str:
    named = [shorten(x) for x in (content.title, content.organization)]
    return ", ".join(x for x in named if x) or "Untitled entry"


def _entry_values(c: EntryContent) -> dict[str, Value]:
    return {
        "title": c.title,
        "organization": c.organization,
        "category": c.category.value,
        "dates": c.dates,
        "descriptor": c.descriptor,
        "location": c.location,
        "url": c.url,
        "scope_line": c.scope_line,
        "details": list(c.details),
        "status": "" if c.status is EntryStatus.not_stated else c.status.value,
        "unfinished_wording": c.unfinished_wording if c.status is EntryStatus.not_completed else "",
        "study": list(c.study),
    }


def shorten(text: str, longest: int = 60) -> str:
    text = " ".join(text.split())
    return text if len(text) <= longest else text[:longest].rsplit(" ", 1)[0] + "..."


def show(value: Value, separator: str = ", ") -> str:
    """A value as people read it."""
    if isinstance(value, DateRange):
        return g.show_dates(value)
    if isinstance(value, str):
        return value
    return separator.join(described(x) if isinstance(x, StudyPart) else x for x in value)
