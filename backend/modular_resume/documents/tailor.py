"""Aims a copy of a document at one application."""

from __future__ import annotations

import re

from ..schema import (
    ApplicationInput,
    BulletContent,
    Direction,
    DocItem,
    DocSection,
    DocumentInput,
    DocumentType,
    LibraryItem,
    SectionKind,
    TextContent,
)

_SUMMARY = re.compile(r"\b(summary|profile|objective|about)\b", re.IGNORECASE)


def tailored_copy(
    base: DocumentInput,
    application: ApplicationInput,
    direction: Direction | None,
    library: list[LibraryItem],
) -> DocumentInput:
    """A new document. The base stays as it is, and only what the direction names is changed."""
    copy = DocumentInput.model_validate(base.model_dump(include=set(DocumentInput.model_fields)))
    copy.title = ", ".join(x for x in (application.company, application.role) if x)
    if direction is not None:
        copy.direction_id = direction.id
        _aim(copy, direction, {item.id: item for item in library})
    return copy


def _aim(document: DocumentInput, direction: Direction, library: dict[str, LibraryItem]) -> None:
    for section in document.sections:
        for item in section.items:
            for placed in (item, *item.children):
                _pick_wording(placed, direction.id, library)
    if document.type is DocumentType.resume or document.type is DocumentType.cv:
        _summarize(document, direction, library)
    wanted = [title.strip().casefold() for title in direction.section_order]
    # Sections the direction does not name keep their order after the ones it does.
    document.sections.sort(
        key=lambda s: (
            wanted.index(t) if (t := s.title.strip().casefold()) in wanted else len(wanted)
        )
    )


def _summarize(
    document: DocumentInput, direction: Direction, library: dict[str, LibraryItem]
) -> None:
    summary = library.get(direction.summary_id or "")
    if summary is not None and isinstance(summary.content, TextContent):
        placed = DocItem(library_id=summary.id, source_revision=summary.revision)
        _pick_wording(placed, direction.id, library)
        _use_summary(document, placed)


def _pick_wording(item: DocItem, direction_id: str, library: dict[str, LibraryItem]) -> None:
    found = library.get(item.library_id)
    # Text edited in this document was chosen by hand, so it is left alone.
    if item.mode != "shared" or found is None:
        return
    if isinstance(found.content, BulletContent | TextContent):
        for phrasing in found.content.phrasings:
            if phrasing.direction_id == direction_id:
                item.phrasing_id = phrasing.id
                return


def _use_summary(document: DocumentInput, placed: DocItem) -> None:
    for section in document.sections:
        if section.kind is SectionKind.text and _SUMMARY.search(section.title):
            section.items, section.visible = [placed], True
            return
    document.sections.insert(0, DocSection(kind=SectionKind.text, title="Summary", items=[placed]))
