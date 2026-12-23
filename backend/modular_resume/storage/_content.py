"""Pure document logic: resolving, validating and promoting items. No SQL here."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any, Protocol

from ..interfaces import InvalidInputError
from ..schema import (
    FACT_FIELDS,
    BulletContent,
    DocItem,
    DocSection,
    DocumentInput,
    EntryContent,
    LibraryContent,
    LibraryItem,
    ProfileContent,
    ResolvedBullet,
    ResolvedDocument,
    ResolvedEntry,
    ResolvedSection,
    ResolvedSkill,
    ResolvedText,
    SectionKind,
    SkillContent,
    TextContent,
)

ITEM_KIND = {
    SectionKind.text: "text",
    SectionKind.entries: "entry",
    SectionKind.bullets: "bullet",
    SectionKind.skills: "skill",
}


class Library(Protocol):
    def find(self, item_id: str) -> LibraryItem | None: ...
    def content_at(self, item_id: str, revision: int) -> LibraryContent | None: ...


def all_items(document: DocumentInput) -> Iterator[tuple[DocItem, str]]:
    """Every placed item, hidden ones included, with the library kind it must have."""
    if document.profile is not None:
        yield document.profile, "profile"
    for section in document.sections:
        for item in section.items:
            yield item, ITEM_KIND[section.kind]
            for child in item.children:
                yield child, "bullet"


def library_item(library: Library, item: DocItem, kind: str) -> LibraryItem:
    found = library.find(item.library_id)
    if found is None:
        raise InvalidInputError(
            "This document uses content that is no longer in your library. "
            "Remove that item from the document and try again"
        )
    if found.content.kind != kind:
        raise InvalidInputError(
            f"A {found.content.kind} item was placed where a {kind} item belongs. "
            "Move it to a matching section"
        )
    return found


def shown_text(item: DocItem, content: BulletContent | TextContent) -> str:
    picked = next((p for p in content.phrasings if p.id == item.phrasing_id), None)
    return content.text if picked is None else picked.text


def _content(library: Library, item: DocItem, kind: str) -> LibraryContent:
    found = library_item(library, item, kind)
    if item.mode == "edited" and item.override is not None:
        if item.override.kind != kind:
            raise InvalidInputError("Edited text must be the same kind of item as the original")
        return item.override
    return found.content


def _bullet(library: Library, item: DocItem) -> ResolvedBullet:
    content = _content(library, item, "bullet")
    assert isinstance(content, BulletContent)  # noqa: S101
    text = shown_text(item, content)
    origin = ""
    if item.show_origin:
        bullet = library.find(item.library_id)
        parent = library.find(bullet.parent_id) if bullet and bullet.parent_id else None
        if parent is not None and isinstance(parent.content, EntryContent):
            origin = parent.content.organization
    # Alternate wordings are private working material, so only the chosen one is passed on.
    return ResolvedBullet(
        item_id=item.id,
        library_id=item.library_id,
        content=BulletContent(text=text),
        text=text,
        origin=origin,
    )


def _bullets(library: Library, items: list[DocItem]) -> list[ResolvedBullet]:
    """A cleared bullet would otherwise print as a lone bullet mark."""
    shown = (_bullet(library, item) for item in items if item.visible)
    return [bullet for bullet in shown if bullet.text.strip()]


def _section(library: Library, section: DocSection) -> ResolvedSection:
    result = ResolvedSection(
        id=section.id, kind=section.kind, title=section.title, condensed=section.condensed
    )
    for item in section.items:
        if not item.visible:
            continue
        if section.kind is SectionKind.bullets:
            result.bullets.extend(_bullets(library, [item]))
            continue
        content = _content(library, item, ITEM_KIND[section.kind])
        ids = {"item_id": item.id, "library_id": item.library_id}
        if isinstance(content, EntryContent):
            bullets = _bullets(library, item.children)
            result.entries.append(ResolvedEntry(**ids, content=content, bullets=bullets))
        elif isinstance(content, TextContent):
            text = shown_text(item, content)
            if text.strip():
                result.texts.append(ResolvedText(**ids, content=TextContent(text=text), text=text))
        elif isinstance(content, SkillContent):
            result.skills.append(ResolvedSkill(**ids, content=content))
    return result


def resolve(document: DocumentInput, library: Library) -> ResolvedDocument:
    profile = None
    if document.profile is not None and document.profile.visible:
        content = _content(library, document.profile, "profile")
        assert isinstance(content, ProfileContent)  # noqa: S101
        profile = content
    return ResolvedDocument(
        type=document.type,
        title=document.title,
        template_id=document.template_id,
        layout=document.layout,
        profile=profile,
        sections=[_section(library, s) for s in document.sections if s.visible],
        letter=document.letter,
    )


def printed_content(document: ResolvedDocument) -> Any:
    """What a reader could notice. Ids and the internal title never reach the page."""

    def strip(value: Any) -> Any:
        if isinstance(value, dict):
            return {
                k: strip(v) for k, v in value.items() if k not in {"id", "item_id", "library_id"}
            }
        return [strip(v) for v in value] if isinstance(value, list) else value

    return strip(document.model_dump(mode="json", exclude={"title"}))


def printed_key(content: LibraryContent) -> str:
    """Equal for two library items that print the same. Alternate wordings do not count."""
    if isinstance(content, BulletContent | TextContent):
        return f"{content.kind}:{content.text}"
    return content.model_dump_json()


def validate(document: DocumentInput, library: Library) -> None:
    seen: set[str] = set()
    for item, kind in all_items(document):
        library_item(library, item, kind)
        if item.id in seen:
            raise InvalidInputError("Two items in this document share an id. Reload and try again")
        seen.add(item.id)
        if kind != "entry" and item.children:
            raise InvalidInputError("Only entries can have bullets under them")
        if item.mode == "edited":
            _validate_override(item, kind, library)


def _validate_override(item: DocItem, kind: str, library: Library) -> None:
    if item.override is None or item.override.kind != kind:
        raise InvalidInputError(
            "An edited item is missing its text. Edit it again or return it to Shared"
        )
    source = library.content_at(item.library_id, item.source_revision)
    if source is None:
        raise InvalidInputError(
            "An edited item refers to a library version that does not exist. Reload and try again"
        )
    if item.facts_confirmed or not isinstance(item.override, EntryContent):
        return
    changed = [
        f for f in sorted(FACT_FIELDS) if getattr(item.override, f) != getattr(source, f, None)
    ]
    if changed:
        name = item.override.organization or item.override.title or "this entry"
        raise InvalidInputError(
            f"You changed the {' and '.join(changed)} of {name} in this document only. "
            "Confirm that the new facts are correct, then save again"
        )


def promoted(item: DocItem, latest: LibraryContent, library: Library) -> LibraryContent:
    """The library content after an edited item replaces it. Other wordings survive."""
    override = item.override
    assert override is not None  # noqa: S101
    if not isinstance(override, BulletContent | TextContent) or not isinstance(
        latest, BulletContent | TextContent
    ):
        return override
    source = library.content_at(item.library_id, item.source_revision)
    base = source if isinstance(source, BulletContent | TextContent) else latest
    before = {p.id: p for p in base.phrasings}
    merged = {p.id: p for p in latest.phrasings}
    merged.update({p.id: p for p in override.phrasings if before.get(p.id) != p})
    picked = next((p for p in override.phrasings if p.id == item.phrasing_id), None)
    text = override.text
    if picked is not None:
        # The user looked at the selected wording, so a main text left alone stays the library's.
        merged[picked.id] = picked
        text = override.text if override.text != base.text else latest.text
    return latest.model_copy(update={"text": text, "phrasings": list(merged.values())})
