"""Pure document logic: resolving, validating and promoting items. No SQL here."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any, Protocol

from ..interfaces import InvalidInputError
from ..schema import (
    BulletContent,
    DocItem,
    DocSection,
    DocumentInput,
    EntryContent,
    EntryStatus,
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
    changed_facts,
)

ITEM_KIND = {
    SectionKind.text: "text",
    SectionKind.entries: "entry",
    SectionKind.bullets: "bullet",
    SectionKind.skills: "skill",
}


FACT_NAMES = {
    "dates": "dates",
    "organization": "organization",
    "title": "title",
    "status": "completion status",
    "study": "field of study, grade or honors",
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


def _shared_part(content: EntryContent, item: DocItem) -> EntryContent:
    """Leaves out what this document hides, and words for leaving early that no longer apply.

    The form stops showing those words once the status changes, so nobody would notice them in an
    export.
    """
    update: dict[str, Any] = {}
    if item.hidden_parts:
        update["study"] = [part for part in content.study if part.id not in item.hidden_parts]
    if content.unfinished_wording and content.status is not EntryStatus.not_completed:
        update["unfinished_wording"] = ""
    return content.model_copy(update=update) if update else content


def _section(library: Library, section: DocSection) -> ResolvedSection:
    result = ResolvedSection(
        id=section.id,
        kind=section.kind,
        title=section.title,
        condensed=section.condensed,
        condensed_location=section.condensed_location,
        title_first=section.title_first,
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
            result.entries.append(
                ResolvedEntry(
                    item_id=item.id,
                    library_id=item.library_id,
                    content=_shared_part(content, item),
                    bullets=_bullets(library, item.children),
                )
            )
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


def _as_printed(key: str, value: Any) -> Any:
    """Saying that a degree is completed adds nothing to the page."""
    return "not_stated" if key == "status" and value == EntryStatus.completed else value


def printed_content(document: ResolvedDocument) -> Any:
    """What a reader could notice. Ids and the internal title never reach the page."""

    def strip(value: Any) -> Any:
        if isinstance(value, dict):
            return {
                # `printed` only repeats the content, and older exports do not have it.
                k: _as_printed(k, strip(v))
                for k, v in value.items()
                if k not in {"id", "item_id", "library_id", "printed"}
            }
        return [strip(v) for v in value] if isinstance(value, list) else value

    return strip(document.model_dump(mode="json", exclude={"title"}))


def printed_key(content: LibraryContent) -> str:
    """Equal for two library items that print the same. Alternate wordings do not count."""
    if isinstance(content, BulletContent | TextContent):
        return f"{content.kind}:{content.text}"
    # Each import gives study parts new ids, which must not make the same degree look new.
    return content.model_dump_json(exclude={"study": {"__all__": {"id"}}})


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
    assert isinstance(source, EntryContent)  # noqa: S101
    changed = changed_facts(item.override, source)
    if changed:
        name = item.override.organization or item.override.title or "this entry"
        raise InvalidInputError(
            f"You changed the {' and '.join(FACT_NAMES[f] for f in changed)} of {name} in this document only. "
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
