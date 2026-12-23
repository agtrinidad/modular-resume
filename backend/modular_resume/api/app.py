"""Thin HTTP layer. Logic belongs in the modules behind `Services`."""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Annotated
from urllib.parse import quote, urlsplit

from fastapi import APIRouter, FastAPI, File, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import Field

from ..interfaces import (
    ConflictError,
    InvalidInputError,
    NotFoundError,
)
from ..presets import refuse_built_in, with_built_in
from ..schema import (
    CheckReport,
    Dismissal,
    Document,
    DocumentInput,
    DocumentSummary,
    ExportFormat,
    FitResult,
    FormatPreset,
    ImportDraft,
    ItemStatus,
    ItemUse,
    LibraryItem,
    LibraryItemInput,
    LibraryRevision,
    MarkdownExport,
    MarkdownRecord,
    Model,
    Preview,
    ResolvedDocument,
    RuleInfo,
    SnapshotInfo,
    TemplateInfo,
    VerifyResult,
    new_id,
)
from .lifecycle import CountRequests, L, Lifecycle
from .lifecycle import router as lifecycle_router
from .limits import BodyLimit
from .services import S, Services
from .tailoring import router as tailoring_router

MAX_UPLOAD_BYTES = 15 * 1024 * 1024
MAX_RESTORE_BYTES = 500 * 1024 * 1024
LOCAL_HOSTS = {"127.0.0.1", "localhost", "[::1]", "testserver"}


router = APIRouter(prefix="/api")


class LibraryUpdate(LibraryItemInput):
    base_revision: int = Field(ge=1)


class VersionInput(Model):
    version: int = Field(ge=1, description="The document version the user was looking at")


class TitleInput(Model):
    title: str = Field(min_length=1)


class ArchiveInput(Model):
    archived: bool


class CommitImportInput(Model):
    draft: ImportDraft
    title: str = Field(min_length=1)


class ExportInput(Model):
    format: ExportFormat
    label: str = ""
    company: str = Field(default="", description="Used in the file name when given")


class CheckInput(Model):
    document: DocumentInput
    document_id: str | None = Field(default=None, description="Applies saved dismissals")


class MarkdownInput(Model):
    document: DocumentInput
    document_id: str | None = Field(
        default=None, description="With markers: remembers them, so edits can be brought back"
    )
    markers: bool = Field(description="True for 'Copy for AI', false for a clean file")
    include_contact: bool = False


class EraseInput(Model):
    confirm: str = Field(description="Must be the word ERASE")


class Status(Model):
    version: str
    renderer: str
    has_documents: bool
    instance: str = Field(description="Differs at every start, so a caller can tell copies apart")
    stops_after_seconds: float | None = Field(
        description="How long the app stays without an open tab. Null when it stays until told"
    )


@router.get("/status")
def status(s: S, lifecycle: L) -> Status:
    from importlib.metadata import version

    return Status(
        version=version("modular-resume"),
        renderer=s.renderer.name_version,
        has_documents=bool(s.store.list_documents()),
        instance=lifecycle.instance,
        stops_after_seconds=lifecycle.idle_seconds,
    )


# Library


@router.get("/library")
def list_library(s: S, include_archived: bool = False) -> list[LibraryItem]:
    return s.store.list_items(include_archived=include_archived)


@router.post("/library", status_code=201)
def create_library_item(s: S, body: LibraryItemInput) -> LibraryItem:
    return s.store.create_item(body)


@router.put("/library/{item_id}")
def update_library_item(s: S, item_id: str, body: LibraryUpdate) -> LibraryItem:
    item = LibraryItemInput.model_validate(body.model_dump(exclude={"base_revision"}))
    return s.store.update_item(item_id, item, body.base_revision)


@router.post("/library/{item_id}/archive")
def archive_library_item(s: S, item_id: str, body: ArchiveInput) -> LibraryItem:
    return s.store.archive_item(item_id, body.archived)


@router.delete("/library/{item_id}", status_code=204)
def delete_library_item(s: S, item_id: str) -> None:
    s.store.delete_item(item_id)


@router.get("/library/{item_id}/revisions")
def library_revisions(s: S, item_id: str) -> list[LibraryRevision]:
    return s.store.revisions(item_id)


@router.get("/library/{item_id}/usage")
def library_usage(s: S, item_id: str) -> list[ItemUse]:
    return s.store.usage(item_id)


# Documents


@router.get("/documents")
def list_documents(s: S, include_archived: bool = False) -> list[DocumentSummary]:
    return s.store.list_documents(include_archived=include_archived)


@router.post("/documents", status_code=201)
def create_document(s: S, body: DocumentInput) -> Document:
    return s.store.create_document(body)


@router.get("/documents/{document_id}")
def get_document(s: S, document_id: str) -> Document:
    return s.store.get_document(document_id)


@router.put("/documents/{document_id}")
def save_document(s: S, document_id: str, body: Document) -> Document:
    if body.id != document_id:
        raise InvalidInputError("The document id does not match the address")
    return s.store.save_document(body)


@router.post("/documents/{document_id}/duplicate", status_code=201)
def duplicate_document(s: S, document_id: str, body: TitleInput) -> Document:
    return s.store.duplicate_document(document_id, body.title)


@router.post("/documents/{document_id}/archive", status_code=204)
def archive_document(s: S, document_id: str, body: ArchiveInput) -> None:
    s.store.archive_document(document_id, body.archived)


@router.delete("/documents/{document_id}", status_code=204)
def delete_document(s: S, document_id: str) -> None:
    s.store.delete_document(document_id)


@router.post("/documents/{document_id}/items/{item_id}/update-everywhere")
def update_everywhere(s: S, document_id: str, item_id: str, body: VersionInput) -> Document:
    return s.store.update_everywhere(document_id, item_id, body.version)


# Drafts: these accept unsaved documents so the interface can call them while typing


@router.post("/drafts/resolve")
def resolve_draft(s: S, body: DocumentInput) -> ResolvedDocument:
    return s.store.resolve(body)


@router.post("/drafts/item-statuses")
def draft_item_statuses(s: S, body: DocumentInput) -> list[ItemStatus]:
    return s.store.item_statuses(body)


@router.post("/drafts/preview")
def preview_draft(s: S, body: DocumentInput) -> Preview:
    return s.renderer.preview(s.store.resolve(body))


@router.post("/drafts/fit")
def fit_draft(s: S, body: DocumentInput) -> FitResult:
    return s.renderer.fit(s.store.resolve(body))


@router.post("/drafts/checks")
def check_draft(s: S, body: CheckInput) -> CheckReport:
    from ..checks.engine import run_checks

    resolved = s.store.resolve(body.document)
    presets = {p.id: p for p in with_built_in(s.store.list_presets())}
    return run_checks(
        resolved,
        renderer=s.renderer,
        preset=presets.get(body.document.preset_id or ""),
        dismissals=s.store.list_dismissals(body.document_id) if body.document_id else [],
        jargon=s.store.list_jargon(),
    )


@router.post("/drafts/markdown")
def markdown_draft(s: S, body: MarkdownInput) -> MarkdownExport:
    from ..exporters.markdown import to_markdown_with_map

    resolved = s.store.resolve(body.document)
    export, aliases = to_markdown_with_map(
        resolved, markers=body.markers, include_contact=body.include_contact
    )
    if body.markers and body.document_id:
        s.store.save_markdown_record(
            MarkdownRecord(
                export_id=export.export_id,
                document_id=body.document_id,
                aliases=aliases,
                original=resolved,
            )
        )
    return export


# Checks


@router.get("/rules")
def list_rules() -> list[RuleInfo]:
    from ..checks.engine import rule_infos

    return rule_infos()


@router.post("/dismissals", status_code=204)
def add_dismissal(s: S, body: Dismissal) -> None:
    s.store.add_dismissal(body)


@router.post("/dismissals/remove", status_code=204)
def remove_dismissal(s: S, body: Dismissal) -> None:
    s.store.remove_dismissal(body)


# Templates and presets


@router.get("/templates")
def list_templates(s: S) -> list[TemplateInfo]:
    return s.renderer.templates()


@router.get("/presets")
def list_presets(s: S) -> list[FormatPreset]:
    return with_built_in(s.store.list_presets())


@router.put("/presets/{preset_id}")
def save_preset(s: S, preset_id: str, body: FormatPreset) -> FormatPreset:
    if body.id != preset_id:
        raise InvalidInputError("The preset id does not match the address")
    refuse_built_in(preset_id)
    return s.store.save_preset(body.model_copy(update={"built_in": False}))


@router.delete("/presets/{preset_id}", status_code=204)
def delete_preset(s: S, preset_id: str) -> None:
    refuse_built_in(preset_id)
    s.store.delete_preset(preset_id)


# Import


@router.post("/imports", status_code=201)
def start_import(s: S, file: Annotated[UploadFile, File()]) -> ImportDraft:
    data = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise InvalidInputError("That file is larger than 15 MB")
    name = Path(file.filename or "resume").name
    for importer in s.importers:
        if name.lower().endswith(importer.extensions):
            return s.store.save_import(importer.parse(name, data))
    kinds = ", ".join(sorted({e for i in s.importers for e in i.extensions}))
    raise InvalidInputError(f"This file type cannot be imported. Use one of: {kinds}")


@router.get("/imports/{import_id}")
def get_import(s: S, import_id: str) -> ImportDraft:
    return s.store.get_import(import_id)


@router.post("/imports/{import_id}/commit", status_code=201)
def commit_import(s: S, import_id: str, body: CommitImportInput) -> Document:
    if body.draft.id != import_id:
        raise InvalidInputError("The import id does not match the address")
    return s.store.commit_import(body.draft, body.title)


@router.delete("/imports/{import_id}", status_code=204)
def discard_import(s: S, import_id: str) -> None:
    s.store.discard_import(import_id)


@router.post("/sample", status_code=201)
def create_sample(s: S) -> Document:
    """Loads the fictional sample through the same path as an import."""
    from ..interfaces import repo_or_package_dir

    path = repo_or_package_dir("fixtures/sample", "_sample") / "import-draft.json"
    draft = ImportDraft.model_validate_json(path.read_text(encoding="utf-8"))
    # A new id each time, so the sample can be added again.
    saved = s.store.save_import(draft.model_copy(update={"id": new_id()}))
    return s.store.commit_import(saved, "Sample resume")


# Export and snapshots


@router.post("/documents/{document_id}/export", status_code=201)
def export_document(s: S, document_id: str, body: ExportInput) -> SnapshotInfo:
    from ..exporters import make_snapshot

    document = s.store.get_document(document_id)
    return make_snapshot(
        store=s.store,
        renderer=s.renderer,
        exporters=s.exporters,
        document=document,
        resolved=s.store.resolve(document),
        format=body.format,
        label=body.label,
        company=body.company,
        timestamp=int(time.time()),
    )


@router.get("/documents/{document_id}/snapshots")
def list_snapshots(s: S, document_id: str) -> list[SnapshotInfo]:
    return s.store.list_snapshots(document_id)


@router.get("/snapshots/{snapshot_id}/file", response_class=Response)
def snapshot_file(s: S, snapshot_id: str, inline: Annotated[bool, Query()] = False) -> Response:
    info, data = s.store.snapshot_file(snapshot_id)
    media = {
        ExportFormat.pdf: "application/pdf",
        ExportFormat.docx: (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        ),
        ExportFormat.markdown: "text/markdown; charset=utf-8",
        ExportFormat.text: "text/plain; charset=utf-8",
        ExportFormat.json: "application/json",
    }[info.format]
    where = "inline" if inline and info.format is ExportFormat.pdf else "attachment"
    return Response(
        data,
        media_type=media,
        headers={"Content-Disposition": f"{where}; filename*=UTF-8''{quote(info.filename)}"},
    )


@router.post("/snapshots/{snapshot_id}/verify")
def verify_snapshot(s: S, snapshot_id: str) -> VerifyResult:
    from ..render.verify import verify

    return verify(s.store, s.renderer, snapshot_id)


# Whole-database


@router.get("/backup", response_class=Response)
def backup(s: S) -> Response:
    name = time.strftime("modular-resume-%Y-%m-%d.mrbackup.zip")
    return Response(
        s.store.backup(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@router.post("/restore", status_code=204)
def restore(s: S, file: Annotated[UploadFile, File()]) -> None:
    data = file.file.read(MAX_RESTORE_BYTES + 1)
    if len(data) > MAX_RESTORE_BYTES:
        raise InvalidInputError("That backup is larger than 500 MB")
    s.store.restore(data)


@router.post("/erase", status_code=204)
def erase(s: S, body: EraseInput) -> None:
    if body.confirm != "ERASE":
        raise InvalidInputError("Type ERASE to delete everything")
    s.store.erase_all()


def _host_of(origin: str) -> str | None:
    try:
        return urlsplit(origin).netloc
    except ValueError:
        return None


def create_app(
    found: Services | None = None,
    web_dir: Path | None = None,
    lifecycle: Lifecycle | None = None,
) -> FastAPI:
    app = FastAPI(title="Modular Resume", docs_url=None, redoc_url=None)
    app.state.lifecycle = lifecycle or Lifecycle()
    if found is not None:
        app.state.services = found

    # Added before `local_only`, which therefore runs first and turns strangers away unread.
    app.add_middleware(
        BodyLimit,
        limit=MAX_UPLOAD_BYTES,
        message="That is larger than 15 MB, the most this app accepts",
        larger={"/api/restore": (MAX_RESTORE_BYTES, "That backup is larger than 500 MB")},
    )

    app.add_middleware(CountRequests, lifecycle=app.state.lifecycle)

    @app.middleware("http")
    async def local_only(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        """Stops other websites from reaching the local server through the browser."""
        host = request.headers.get("host", "")
        name = host if host.endswith("]") else host.rsplit(":", 1)[0]
        origin = request.headers.get("origin")
        if name not in LOCAL_HOSTS or (origin is not None and _host_of(origin) != host):
            return JSONResponse({"detail": "This app only accepts local requests"}, 403)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data: blob:; font-src 'self' data:; "
            "style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; "
            "frame-ancestors 'none'; form-action 'self'"
        )
        return response

    for error, code in ((NotFoundError, 404), (ConflictError, 409), (InvalidInputError, 422)):

        def handler(_: Request, exc: Exception, code: int = code) -> Response:
            return JSONResponse({"detail": str(exc)}, code)

        app.add_exception_handler(error, handler)

    app.include_router(router)
    app.include_router(tailoring_router)
    app.include_router(lifecycle_router)

    if web_dir is not None and (web_dir / "index.html").is_file():
        root = web_dir.resolve()

        @app.get("/{path:path}", include_in_schema=False)
        def web(path: str) -> Response:
            if path.startswith("api/"):
                raise NotFoundError("Unknown address")
            wanted = (root / path).resolve()
            inside = wanted.is_relative_to(root) and wanted.is_file()
            return FileResponse(wanted if inside else root / "index.html")

    return app
