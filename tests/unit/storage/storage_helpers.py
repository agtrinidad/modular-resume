"""Small builders so each test states only what it is about."""

from datetime import UTC, datetime

from modular_resume.interfaces import Store
from modular_resume.schema import (
    BulletContent,
    DateRange,
    DocItem,
    Document,
    DocumentInput,
    EntryContent,
    ExportFormat,
    LibraryContent,
    LibraryItem,
    LibraryItemInput,
    PartialDate,
    ProfileContent,
    RenderInput,
    SnapshotInfo,
    new_id,
)
from modular_resume.schema.document import DocSection, SectionKind


def add(store: Store, content: LibraryContent, **extra: object) -> LibraryItem:
    return store.create_item(LibraryItemInput.model_validate({"content": content, **extra}))


def bullet(store: Store, text: str = "Planned 12 bus routes", **extra: object) -> LibraryItem:
    return add(store, BulletContent(text=text), **extra)


def entry(store: Store, organization: str = "Fernhill Trust") -> LibraryItem:
    dates = DateRange(start=PartialDate(year=2021, month=3), end=PartialDate(year=2023, month=4))
    return add(store, EntryContent(organization=organization, title="Analyst", dates=dates))


def use(item: LibraryItem, **extra: object) -> DocItem:
    return DocItem.model_validate(
        {"library_id": item.id, "source_revision": item.revision, **extra}
    )


def bullets_document(*items: DocItem, title: str = "Draft") -> DocumentInput:
    section = DocSection(kind=SectionKind.bullets, title="Highlights", items=list(items))
    return DocumentInput(title=title, sections=[section])


def full_document(store: Store) -> Document:
    profile = add(store, ProfileContent(name="Rowan Lind", email="rowan@example.com"))
    job = entry(store)
    child = bullet(store, parent_id=job.id)
    section = DocSection(
        kind=SectionKind.entries, title="Experience", items=[use(job, children=[use(child)])]
    )
    return store.create_document(
        DocumentInput(title="Main", profile=use(profile), sections=[section])
    )


def export(store: Store, document: Document, template: bytes = b"template") -> SnapshotInfo:
    info = SnapshotInfo(
        id=new_id(),
        document_id=document.id,
        format=ExportFormat.pdf,
        filename="Rowan-Lind-Resume.pdf",
        sha256="0" * 64,
        renderer="fake 1",
        template_id="classic",
        template_version="1",
        ruleset_version="1",
        created_at=datetime.now(UTC),
    )
    source = RenderInput(document=store.resolve(document), timestamp=0).model_dump_json()
    return store.add_snapshot(info, b"%PDF fake", source, template)


def edit(store: Store, item: LibraryItem, content: LibraryContent) -> LibraryItem:
    return store.update_item(item.id, LibraryItemInput(content=content), item.revision)
