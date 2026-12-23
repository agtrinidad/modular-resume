"""Routes for directions, applications, job terms, versions, comparison and Markdown edits."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import Field

from ..interfaces import InvalidInputError
from ..schema import (
    Application,
    ApplicationInput,
    CompareSide,
    Comparison,
    Direction,
    DirectionInput,
    Document,
    DocumentInput,
    DocumentVersion,
    ExternalScore,
    JargonWord,
    MarkdownReview,
    Model,
    RenderInput,
    ResolvedDocument,
    SnapshotInfo,
    TermReport,
)
from .services import S, Services

router = APIRouter(prefix="/api")


class DirectionUpdate(DirectionInput):
    base_version: int = Field(ge=1)


class ApplicationUpdate(ApplicationInput):
    base_version: int = Field(ge=1)


class StartApplicationInput(Model):
    application: ApplicationInput
    base_document_id: str | None = Field(
        default=None, description="Copied and aimed at the application. None makes no document"
    )


class StartedApplication(Model):
    application: Application
    document_id: str | None


class BaseDocumentInput(Model):
    base_document_id: str


class ArchiveApplicationInput(Model):
    archived: bool


class VersionNameInput(Model):
    name: str = Field(min_length=1, max_length=200)


class RestoreVersionInput(Model):
    version: int = Field(ge=1, description="The document version the user was looking at")


class CompareInput(Model):
    left: CompareSide
    right: CompareSide


class ScoreInput(Model):
    score: ExternalScore | None = Field(description="None removes it")


class ReviewInput(Model):
    text: str = Field(max_length=1_000_000)
    document: DocumentInput = Field(description="The document as it is now, saved or not")


# Directions


@router.get("/directions")
def list_directions(s: S) -> list[Direction]:
    return s.store.list_directions()


@router.post("/directions", status_code=201)
def create_direction(s: S, body: DirectionInput) -> Direction:
    return s.store.create_direction(body)


@router.put("/directions/{direction_id}")
def update_direction(s: S, direction_id: str, body: DirectionUpdate) -> Direction:
    direction = DirectionInput.model_validate(body.model_dump(exclude={"base_version"}))
    return s.store.update_direction(direction_id, direction, body.base_version)


@router.delete("/directions/{direction_id}", status_code=204)
def delete_direction(s: S, direction_id: str) -> None:
    s.store.delete_direction(direction_id)


# Applications


@router.get("/applications")
def list_applications(s: S, include_archived: bool = False) -> list[Application]:
    return s.store.list_applications(include_archived=include_archived)


@router.post("/applications", status_code=201)
def start_application(s: S, body: StartApplicationInput) -> StartedApplication:
    from ..documents.tailor import tailored_copy

    wanted = body.application
    direction = s.store.get_direction(wanted.direction_id) if wanted.direction_id else None
    copy = None
    if body.base_document_id:
        base = s.store.get_document(body.base_document_id)
        copy = tailored_copy(base, wanted, direction, s.store.list_items())
    application, document = s.store.create_application(wanted, copy)
    return StartedApplication(
        application=application, document_id=document.id if document else None
    )


@router.post("/applications/{application_id}/documents", status_code=201)
def add_application_document(s: S, application_id: str, body: BaseDocumentInput) -> Document:
    from ..documents.tailor import tailored_copy

    application = s.store.get_application(application_id)
    aimed = application.direction_id
    direction = s.store.get_direction(aimed) if aimed else None
    base = s.store.get_document(body.base_document_id)
    copy = tailored_copy(base, application, direction, s.store.list_items())
    copy.application_id = application_id
    return s.store.create_document(copy)


@router.get("/applications/{application_id}")
def get_application(s: S, application_id: str) -> Application:
    return s.store.get_application(application_id)


@router.put("/applications/{application_id}")
def update_application(s: S, application_id: str, body: ApplicationUpdate) -> Application:
    application = ApplicationInput.model_validate(body.model_dump(exclude={"base_version"}))
    return s.store.update_application(application_id, application, body.base_version)


@router.post("/applications/{application_id}/archive")
def archive_application(s: S, application_id: str, body: ArchiveApplicationInput) -> Application:
    return s.store.archive_application(application_id, body.archived)


@router.delete("/applications/{application_id}", status_code=204)
def delete_application(s: S, application_id: str) -> None:
    s.store.delete_application(application_id)


@router.post("/applications/{application_id}/terms")
def job_terms(s: S, application_id: str, body: DocumentInput) -> TermReport:
    """Accepts an unsaved document, so the list follows typing."""
    from ..matching.engine import match_posting

    application = s.store.get_application(application_id)
    known = {d.id: d for d in s.store.list_directions()}
    direction = known.get(application.direction_id or "")
    return match_posting(
        application.posting,
        direction_terms=direction.key_terms if direction else [],
        added_terms=application.added_terms,
        ignored_terms=application.ignored_terms,
        document=s.store.resolve(body),
        library=s.store.list_items(),
    )


# Versions and comparison


@router.get("/documents/{document_id}/versions")
def list_versions(s: S, document_id: str) -> list[DocumentVersion]:
    return s.store.list_versions(document_id)


@router.post("/documents/{document_id}/versions", status_code=201)
def create_version(s: S, document_id: str, body: VersionNameInput) -> DocumentVersion:
    return s.store.create_version(document_id, body.name)


@router.post("/versions/{version_id}/restore")
def restore_version(s: S, version_id: str, body: RestoreVersionInput) -> Document:
    return s.store.restore_version(version_id, body.version)


@router.delete("/versions/{version_id}", status_code=204)
def delete_version(s: S, version_id: str) -> None:
    s.store.delete_version(version_id)


def _side(s: Services, side: CompareSide) -> tuple[str, ResolvedDocument]:
    if side.kind == "document":
        document = s.store.get_document(side.id)
        return document.title, s.store.resolve(document)
    if side.kind == "version":
        info, content = s.store.version_content(side.id)
        return info.name, content
    snapshot, _ = s.store.snapshot_file(side.id)
    source, _ = s.store.snapshot_source(side.id)
    try:
        exported = RenderInput.model_validate_json(source).document
    except ValueError as error:
        raise InvalidInputError(
            "This export was saved in an older form that cannot be compared. "
            "Export the document again, then compare that one"
        ) from error
    return snapshot.label or snapshot.filename, exported


@router.post("/compare")
def compare_documents(s: S, body: CompareInput) -> Comparison:
    from ..documents.compare import compare

    left_title, left = _side(s, body.left)
    right_title, right = _side(s, body.right)
    return compare(left, right, left_title, right_title)


# Markdown edits, scores and jargon


@router.post("/documents/{document_id}/markdown-review")
def review_markdown_edits(s: S, document_id: str, body: ReviewInput) -> MarkdownReview:
    """Changes nothing: the interface applies what the user accepts, so Undo covers it."""
    from ..documents.markdown_review import export_id_of, review_markdown

    export_id = export_id_of(body.text)
    record = s.store.find_markdown_record(export_id) if export_id else None
    if record is not None and record.document_id != document_id:
        name = s.store.get_document(record.document_id).title or "Untitled document"
        raise InvalidInputError(
            f"This text was copied from another document, '{name}'. Open that document and "
            "paste it there"
        )
    whole = body.document.model_copy(deep=True)
    for section in whole.sections:
        for item in section.items:
            item.hidden_parts = []
    return review_markdown(
        body.text,
        record=record,
        current=s.store.resolve(body.document),
        with_hidden=s.store.resolve(whole),
    )


@router.put("/snapshots/{snapshot_id}/score")
def set_score(s: S, snapshot_id: str, body: ScoreInput) -> SnapshotInfo:
    return s.store.set_score(snapshot_id, body.score)


@router.get("/jargon")
def list_jargon(s: S) -> list[JargonWord]:
    return s.store.list_jargon()


@router.put("/jargon")
def save_jargon(s: S, body: list[JargonWord]) -> list[JargonWord]:
    return s.store.save_jargon(body)
