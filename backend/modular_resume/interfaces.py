"""Module boundaries. Modules depend on these protocols, never on each other's internals."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from .schema.document import (
    Document,
    DocumentInput,
    DocumentSummary,
    ItemStatus,
    ItemUse,
    ResolvedDocument,
)
from .schema.library import LibraryItem, LibraryItemInput, LibraryRevision
from .schema.results import (
    Dismissal,
    ExportedFile,
    ExportFormat,
    Finding,
    FitResult,
    FormatPreset,
    ImportDraft,
    Preview,
    RuleInfo,
    SnapshotInfo,
    TemplateInfo,
)


class NotFoundError(Exception):
    """The requested record does not exist. API: 404."""


class ConflictError(Exception):
    """The record changed since it was loaded. API: 409."""


class InvalidInputError(Exception):
    """The message is shown to the user, so write it for them. API: 422."""


class Store(Protocol):
    # Library
    def list_items(self, *, include_archived: bool = False) -> list[LibraryItem]: ...
    def get_item(self, item_id: str) -> LibraryItem: ...
    def create_item(self, item: LibraryItemInput) -> LibraryItem: ...
    def update_item(self, item_id: str, item: LibraryItemInput, base_revision: int) -> LibraryItem:
        """Appends a revision when content changed. ConflictError if base_revision is stale."""

    def archive_item(self, item_id: str, archived: bool = True) -> LibraryItem: ...
    def delete_item(self, item_id: str) -> None:
        """Permanent. InvalidInputError while any document still uses it."""

    def revisions(self, item_id: str) -> list[LibraryRevision]: ...
    def usage(self, item_id: str) -> list[ItemUse]: ...

    # Documents
    def list_documents(self, *, include_archived: bool = False) -> list[DocumentSummary]: ...
    def get_document(self, document_id: str) -> Document: ...
    def create_document(self, document: DocumentInput) -> Document: ...
    def save_document(self, document: Document) -> Document:
        """ConflictError if document.version is stale. Rejects unconfirmed fact overrides."""

    def duplicate_document(self, document_id: str, title: str) -> Document: ...
    def archive_document(self, document_id: str, archived: bool = True) -> None: ...
    def delete_document(self, document_id: str) -> None:
        """Permanent, including its snapshots."""

    def resolve(self, document: DocumentInput) -> ResolvedDocument:
        """Works on unsaved drafts. Drops hidden content."""

    def item_statuses(self, document: DocumentInput) -> list[ItemStatus]: ...
    def update_everywhere(self, document_id: str, item_id: str, base_version: int) -> Document:
        """Promotes an edited item's text to the library and returns the item to shared.

        ConflictError when the document has moved past `base_version`.
        """

    # Import, presets, dismissals
    def save_import(self, draft: ImportDraft) -> ImportDraft: ...
    def get_import(self, import_id: str) -> ImportDraft: ...
    def commit_import(self, draft: ImportDraft, title: str) -> Document:
        """One transaction: creates library items and a document, then removes the draft.

        NotFoundError when the draft is not saved, so the same import cannot be added twice.
        """

    def discard_import(self, import_id: str) -> None: ...
    def list_presets(self) -> list[FormatPreset]: ...
    def save_preset(self, preset: FormatPreset) -> FormatPreset: ...
    def delete_preset(self, preset_id: str) -> None: ...
    def list_dismissals(self, document_id: str) -> list[Dismissal]: ...
    def add_dismissal(self, dismissal: Dismissal) -> None: ...
    def remove_dismissal(self, dismissal: Dismissal) -> None: ...

    # Snapshots
    def add_snapshot(
        self,
        info: SnapshotInfo,
        file: bytes,
        render_input_json: str,
        template_archive: bytes,
    ) -> SnapshotInfo: ...
    def list_snapshots(self, document_id: str) -> list[SnapshotInfo]: ...
    def snapshot_file(self, snapshot_id: str) -> tuple[SnapshotInfo, bytes]: ...
    def snapshot_source(self, snapshot_id: str) -> tuple[str, bytes]:
        """(render_input_json, template_archive)"""

    # Whole-database
    def backup(self) -> bytes: ...
    def restore(self, archive: bytes) -> None:
        """Replaces all data. Validates the whole archive before changing anything."""

    def erase_all(self) -> None: ...
    def close(self) -> None: ...


class Renderer(Protocol):
    name_version: str

    def templates(self) -> list[TemplateInfo]: ...
    def preview(self, document: ResolvedDocument) -> Preview: ...
    def pdf(self, document: ResolvedDocument, *, timestamp: int) -> bytes: ...
    def fit(self, document: ResolvedDocument) -> FitResult: ...
    def template_archive(self, template_id: str) -> bytes:
        """Deterministic zip of the template folder and the fonts it uses."""

    def pdf_from_archive(
        self, document: ResolvedDocument, template_archive: bytes, *, timestamp: int
    ) -> bytes: ...


class Importer(Protocol):
    format: str
    extensions: tuple[str, ...]

    def parse(self, filename: str, data: bytes) -> ImportDraft:
        """InvalidInputError with a clear message for scans and damaged files."""


class Exporter(Protocol):
    format: ExportFormat

    def export(self, document: ResolvedDocument, filename_stem: str) -> ExportedFile: ...


class CheckContext(Protocol):
    document: ResolvedDocument
    preset: FormatPreset | None
    page_count: int | None
    extracted_text: str | None


class Rule(Protocol):
    info: RuleInfo

    def run(self, context: CheckContext) -> list[Finding]: ...


def repo_or_package_dir(repo_name: str, package_name: str) -> Path:
    """Data folders live at the repo root in development and inside the wheel when installed."""
    here = Path(__file__).resolve().parent
    packaged = here / package_name
    return packaged if packaged.is_dir() else here.parents[1] / repo_name
