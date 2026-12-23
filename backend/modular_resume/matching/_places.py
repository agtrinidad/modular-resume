"""The texts a reader of the document sees, and the texts of library items."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from ..schema import (
    BulletContent,
    EntryContent,
    LibraryItem,
    ResolvedDocument,
    SkillContent,
    StudyKind,
    TextContent,
)
from ._words import Text

_CONTEXT = 50


@dataclass(frozen=True)
class Place:
    text: Text
    section_id: str | None = None
    item_id: str | None = None


def _skill_line(content: SkillContent) -> Text:
    items = ", ".join(content.items)
    return Text(f"{content.label}: {items}" if content.label else items, listed=True)


def _entry_fields(content: EntryContent, *, condensed: bool = False) -> Iterator[str]:
    # The organization is left out: working at "Python Freight" does not show Python.
    yield content.title
    yield content.descriptor
    if not condensed:
        yield content.scope_line
        # A GPA or an honor is not a skill a posting could name.
        yield from (
            p.text for p in content.study if p.kind not in (StudyKind.gpa, StudyKind.honors)
        )
        yield from content.details


def document_places(document: ResolvedDocument) -> Iterator[Place]:
    if document.profile and document.profile.headline:
        yield Place(Text(document.profile.headline), item_id="profile")
    for section in document.sections:
        for entry in section.entries:
            for field in _entry_fields(entry.content, condensed=section.condensed):
                yield Place(Text(field), section.id, entry.item_id)
            if not section.condensed:  # Condensed entries print on one line, without bullets.
                for bullet in entry.bullets:
                    yield Place(Text(bullet.text), section.id, bullet.item_id)
        if not section.condensed:
            for bullet in section.bullets:
                yield Place(Text(bullet.text), section.id, bullet.item_id)
        for text in section.texts:
            yield Place(Text(text.text), section.id, text.item_id)
        for skill in section.skills:
            yield Place(_skill_line(skill.content), section.id, skill.item_id)
    if document.letter:
        for paragraph in document.letter.paragraphs:
            yield Place(Text(paragraph))


def library_texts(item: LibraryItem) -> Iterator[Text]:
    """Content only. Tags and evidence notes are private and must never be searched or shown."""
    match item.content:
        case BulletContent() | TextContent() as content:
            yield Text(content.text)
            for phrasing in content.phrasings:
                yield Text(phrasing.text)
        case SkillContent() as content:
            yield _skill_line(content)
        case EntryContent() as content:
            yield from map(Text, _entry_fields(content))
        case _:
            return


def excerpt(text: Text, start: int, end: int) -> str:
    """The words around a match, cut between words."""
    raw = text.raw
    left, right = text.words[start].start, text.words[end - 1].end
    first, last = max(0, left - _CONTEXT), min(len(raw), right + _CONTEXT)
    if first:
        space = raw.find(" ", first, left)
        first = space + 1 if space >= 0 else left
    if last < len(raw):
        space = raw.rfind(" ", right, last)
        last = space if space >= 0 else right
    shown = " ".join(raw[first:last].split())
    return f"{'...' if first else ''}{shown}{'...' if last < len(raw) else ''}"
