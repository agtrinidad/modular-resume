"""Turns a reviewed import draft into library items and a document outline."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from ..schema import (
    BulletContent,
    DocItem,
    DocSection,
    DocumentInput,
    ImportDraft,
    ImportSection,
    LibraryContent,
    ProfileContent,
    SectionKind,
    TextContent,
)

# (content, parent_id) -> library id
AddItem = Callable[[LibraryContent, str | None], str]


def _placed(library_id: str, children: Sequence[DocItem] = ()) -> DocItem:
    return DocItem(library_id=library_id, source_revision=1, children=list(children))


def _sections(section: ImportSection, add: AddItem) -> list[DocSection]:
    """A document section holds one kind, so mixed content continues in untitled sections."""
    groups: dict[SectionKind, list[DocItem]] = {section.kind: []}
    texts = [t for t in section.texts if t.strip()]
    if section.kind is SectionKind.bullets:
        groups[SectionKind.bullets] = [
            _placed(add(BulletContent(text=text), None)) for text in texts
        ]
    elif texts:
        groups[SectionKind.text] = [_placed(add(TextContent(text=text), None)) for text in texts]
    for entry in section.entries:
        entry_id = add(entry.content, None)
        children = [
            _placed(add(BulletContent(text=text), entry_id))
            for text in entry.bullets
            if text.strip()
        ]
        groups.setdefault(SectionKind.entries, []).append(_placed(entry_id, children))
    for skill in section.skills:
        groups.setdefault(SectionKind.skills, []).append(_placed(add(skill, None)))

    filled = {kind: items for kind, items in groups.items() if items} or {section.kind: []}
    return [
        DocSection(kind=kind, title=section.title if index == 0 else "", items=items)
        for index, (kind, items) in enumerate(filled.items())
    ]


def build_document(
    draft: ImportDraft, title: str, add: AddItem, find_profile: Callable[[ProfileContent], str]
) -> DocumentInput:
    has_profile = draft.profile != ProfileContent(name="")
    return DocumentInput(
        title=title,
        profile=_placed(find_profile(draft.profile)) if has_profile else None,
        sections=[made for section in draft.sections for made in _sections(section, add)],
    )
