"""Reads and writes single records inside a transaction the caller has opened."""

from __future__ import annotations

import json
import sqlite3

from pydantic import TypeAdapter

from ..interfaces import ConflictError, InvalidInputError, NotFoundError
from ..schema import (
    Dismissal,
    Document,
    DocumentInput,
    DocumentSummary,
    ExternalScore,
    LibraryContent,
    LibraryItem,
    LibraryItemInput,
    LibraryRevision,
    RenderInput,
    SnapshotInfo,
    new_id,
)
from ._content import (
    all_items,
    printed_content,
    resolve,
    validate,
)
from ._database import now

CONTENT: TypeAdapter[LibraryContent] = TypeAdapter(LibraryContent)
STALE = "This was changed somewhere else since you opened it. Reload to get the latest version"
IMPORT_GONE = (
    "That import was already added or discarded. Look in Documents, or import the file again"
)
ITEM_QUERY = (
    "SELECT i.*, r.content FROM items i "
    "JOIN revisions r ON r.item_id = i.id AND r.revision = i.revision"
)


def read_item(row: sqlite3.Row) -> LibraryItem:
    return LibraryItem(
        id=row["id"],
        content=CONTENT.validate_json(row["content"]),
        parent_id=row["parent_id"],
        tags=json.loads(row["tags"]),
        evidence_note=row["evidence_note"],
        revision=row["revision"],
        archived=bool(row["archived"]),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def read_revision(row: sqlite3.Row) -> LibraryRevision:
    return LibraryRevision(
        item_id=row["item_id"],
        revision=row["revision"],
        content=CONTENT.validate_json(row["content"]),
        created_at=row["created_at"],
    )


def read_dismissal(row: sqlite3.Row) -> Dismissal:
    return Dismissal(
        document_id=row["document_id"],
        rule_id=row["rule_id"],
        item_id=row["item_id"] or None,
        reason=row["reason"],
    )


class LibraryReader:
    """Library reads within one transaction, each row loaded once."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection
        self._items: dict[str, LibraryItem | None] = {}

    def find(self, item_id: str) -> LibraryItem | None:
        if item_id not in self._items:
            row = self._connection.execute(f"{ITEM_QUERY} WHERE i.id = ?", (item_id,)).fetchone()
            self._items[item_id] = read_item(row) if row else None
        return self._items[item_id]

    def get(self, item_id: str) -> LibraryItem:
        found = self.find(item_id)
        if found is None:
            raise NotFoundError("That library item no longer exists")
        return found

    def content_at(self, item_id: str, revision: int) -> LibraryContent | None:
        row = self._connection.execute(
            "SELECT content FROM revisions WHERE item_id = ? AND revision = ?", (item_id, revision)
        ).fetchone()
        return CONTENT.validate_json(row["content"]) if row else None


def add_revision(
    connection: sqlite3.Connection, item_id: str, revision: int, content: LibraryContent
) -> None:
    connection.execute(
        "INSERT INTO revisions VALUES (?, ?, ?, ?)",
        (item_id, revision, content.model_dump_json(), now()),
    )


def check_parent(library: LibraryReader, item: LibraryItemInput) -> None:
    if item.parent_id is None:
        return
    if item.content.kind != "bullet":
        raise InvalidInputError("Only a bullet can belong to an entry")
    parent = library.find(item.parent_id)
    if parent is None or parent.content.kind != "entry":
        raise InvalidInputError("The entry this bullet belongs to does not exist. Choose another")


def insert_item(connection: sqlite3.Connection, item: LibraryItemInput) -> str:
    check_parent(LibraryReader(connection), item)
    item_id, stamp = new_id(), now()
    connection.execute(
        "INSERT INTO items VALUES (?, ?, ?, ?, ?, 0, 1, ?, ?)",
        (
            item_id,
            item.content.kind,
            item.parent_id,
            json.dumps(item.tags),
            item.evidence_note,
            stamp,
            stamp,
        ),
    )
    add_revision(connection, item_id, 1, item.content)
    return item_id


def document_row(connection: sqlite3.Connection, document_id: str) -> sqlite3.Row:
    row: sqlite3.Row | None = connection.execute(
        "SELECT * FROM documents WHERE id = ?", (document_id,)
    ).fetchone()
    if row is None:
        raise NotFoundError("That document no longer exists")
    return row


def read_document(row: sqlite3.Row, library: LibraryReader) -> Document:
    body = DocumentInput.model_validate_json(row["body"])
    for item, _ in all_items(body):
        # A shared item shows the latest text, so report that revision as its source. Switching
        # it to edited then starts from what the user was looking at.
        found = library.find(item.library_id)
        if item.mode == "shared" and found is not None:
            item.source_revision = found.revision
    return Document(
        **dict(body),
        id=row["id"],
        version=row["version"],
        archived=bool(row["archived"]),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def read_score(connection: sqlite3.Connection, info: SnapshotInfo) -> SnapshotInfo:
    row = connection.execute("SELECT body FROM scores WHERE snapshot_id = ?", (info.id,)).fetchone()
    score = ExternalScore.model_validate_json(row["body"]) if row else None
    return info.model_copy(update={"external_score": score})


def drop_dead_links(connection: sqlite3.Connection, body: DocumentInput) -> None:
    """An open editor can still name a direction or application that was deleted meanwhile."""
    for field, table in (("direction_id", "directions"), ("application_id", "applications")):
        found = connection.execute(
            f"SELECT 1 FROM {table} WHERE id = ?",  # noqa: S608
            (getattr(body, field),),
        ).fetchone()
        if not found:
            setattr(body, field, None)


def stored_body(document: DocumentInput) -> DocumentInput:
    """A private copy without stored metadata or leftovers from a previous edit."""
    copy = DocumentInput.model_validate(
        document.model_dump(include=set(DocumentInput.model_fields))
    )
    for item, _ in all_items(copy):
        if item.mode == "shared":
            item.override = None
            item.facts_confirmed = False
    return copy


def index_items(connection: sqlite3.Connection, document_id: str, body: DocumentInput) -> None:
    connection.execute("DELETE FROM document_items WHERE document_id = ?", (document_id,))
    connection.executemany(
        "INSERT INTO document_items VALUES (?, ?)",
        [(document_id, used) for used in sorted({i.library_id for i, _ in all_items(body)})],
    )


def insert_document(connection: sqlite3.Connection, document: DocumentInput) -> str:
    body = stored_body(document)
    validate(body, LibraryReader(connection))
    drop_dead_links(connection, body)
    document_id, stamp = new_id(), now()
    connection.execute(
        "INSERT INTO documents VALUES (?, 1, 0, ?, ?, ?)",
        (document_id, body.model_dump_json(), stamp, stamp),
    )
    index_items(connection, document_id, body)
    return document_id


def replace_document(
    connection: sqlite3.Connection, document_id: str, base_version: int, document: DocumentInput
) -> None:
    if document_row(connection, document_id)["version"] != base_version:
        raise ConflictError(STALE)
    body = stored_body(document)
    validate(body, LibraryReader(connection))
    drop_dead_links(connection, body)
    connection.execute(
        "UPDATE documents SET version = version + 1, body = ?, updated_at = ? WHERE id = ?",
        (body.model_dump_json(), now(), document_id),
    )
    index_items(connection, document_id, body)


def read_summary(
    connection: sqlite3.Connection, row: sqlite3.Row, library: LibraryReader
) -> DocumentSummary:
    document = read_document(row, library)
    last = connection.execute(
        "SELECT info, render_input FROM snapshots WHERE document_id = ? ORDER BY seq DESC LIMIT 1",
        (document.id,),
    ).fetchone()
    changed = False
    if last is not None:
        try:
            exported = RenderInput.model_validate_json(last["render_input"]).document
            changed = printed_content(exported) != printed_content(resolve(document, library))
        except ValueError:
            changed = True
    return DocumentSummary(
        id=document.id,
        type=document.type,
        title=document.title,
        version=document.version,
        updated_at=document.updated_at,
        last_exported_at=SnapshotInfo.model_validate_json(last["info"]).created_at
        if last
        else None,
        changed_since_export=changed,
        direction_id=document.direction_id,
        application_id=document.application_id,
    )


def drop_unused_archives(connection: sqlite3.Connection) -> None:
    connection.execute(
        "DELETE FROM template_archives WHERE sha256 NOT IN (SELECT template_sha256 FROM snapshots)"
    )


def check_usable(connection: sqlite3.Connection) -> None:
    """Raises on rows the app could not read or resolve later."""
    library = LibraryReader(connection)
    for row in connection.execute(ITEM_QUERY):
        item = read_item(row)
        check_parent(library, LibraryItemInput(content=item.content, parent_id=item.parent_id))
    for row in connection.execute("SELECT * FROM revisions"):
        read_revision(row)
    for row in connection.execute("SELECT * FROM dismissals"):
        read_dismissal(row)
    for row in connection.execute("SELECT * FROM documents"):
        document = read_document(row, library)
        validate(document, library)
        resolve(document, library)
        read_summary(connection, row, library)
