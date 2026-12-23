"""Directions, applications, versions, scores and settings: the part of the store that aims documents."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime

from pydantic import Field, TypeAdapter, model_validator

from ..interfaces import ConflictError, NotFoundError
from ..schema import (
    Application,
    ApplicationInput,
    Direction,
    DirectionInput,
    DocItem,
    Document,
    DocumentInput,
    DocumentVersion,
    ExternalScore,
    JargonWord,
    LibraryContent,
    LibraryItemInput,
    MarkdownRecord,
    Model,
    ResolvedDocument,
    SnapshotInfo,
    new_id,
)
from ._content import all_items, resolve
from ._database import Database, now
from ._records import (
    STALE,
    LibraryReader,
    document_row,
    insert_document,
    insert_item,
    read_document,
    read_score,
    replace_document,
    stored_body,
)

JARGON: TypeAdapter[list[JargonWord]] = TypeAdapter(list[JargonWord])
# Enough for a few rounds with several models. Older ones hold a copy of the resume for nothing.
KEPT_MARKDOWN_EXPORTS = 30


def read_record[Record: (Direction, Application)](row: sqlite3.Row, model: type[Record]) -> Record:
    extra = {k: row[k] for k in ("id", "version", "created_at", "updated_at")}
    if model is Application:
        extra["archived"] = bool(row["archived"])
    return model.model_validate({**json.loads(row["body"]), **extra})


def read_version(row: sqlite3.Row) -> DocumentVersion:
    return DocumentVersion(
        id=row["id"],
        document_id=row["document_id"],
        name=row["name"],
        created_at=row["created_at"],
    )


class SavedContents(Model):
    """The library as a version saw it."""

    contents: dict[str, LibraryContent]
    # A bullet can print its entry's organization, so the entry is kept even when not placed.
    parents: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def _without_parents(cls, data: object) -> object:
        """The first versions were saved as contents alone."""
        if isinstance(data, dict) and "contents" not in data:
            return {"contents": data}
        return data


def saved_contents(library: LibraryReader, document: DocumentInput) -> SavedContents:
    saved = SavedContents(contents={})
    for placed, _ in all_items(document):
        item = library.get(placed.library_id)
        saved.contents[item.id] = item.content
        if item.parent_id is not None:
            saved.parents[item.id] = item.parent_id
            saved.contents[item.parent_id] = library.get(item.parent_id).content
    return saved


def _check_version(row: sqlite3.Row) -> None:
    read_version(row)
    body = DocumentInput.model_validate_json(row["body"])
    ResolvedDocument.model_validate_json(row["resolved"])
    saved = SavedContents.model_validate_json(row["contents"])
    needed = {placed.library_id for placed, _ in all_items(body)}
    if not needed | saved.parents.keys() | set(saved.parents.values()) <= saved.contents.keys():
        raise ValueError("A version is missing some of its text")
    for placed, _ in all_items(body):
        kind = saved.contents[placed.library_id].kind
        if placed.override is not None and placed.override.kind != kind:
            raise ValueError("A version holds an edit of another kind of item")
    for child, parent in saved.parents.items():
        if saved.contents[child].kind != "bullet" or saved.contents[parent].kind != "entry":
            raise ValueError("A version links items that cannot belong together")


def check_usable(connection: sqlite3.Connection) -> None:
    """The counterpart of `_records.check_usable` for these tables. Raises on unreadable rows."""
    for row in connection.execute("SELECT * FROM directions"):
        read_record(row, Direction)
    for row in connection.execute("SELECT * FROM applications"):
        read_record(row, Application)
    for row in connection.execute("SELECT * FROM versions"):
        _check_version(row)
    for row in connection.execute("SELECT * FROM scores"):
        ExternalScore.model_validate_json(row["body"])
    for row in connection.execute("SELECT * FROM markdown_exports"):
        record = MarkdownRecord.model_validate_json(row["body"])
        if (record.export_id, record.document_id) != (row["id"], row["document_id"]):
            raise ValueError("A Markdown record does not match its row")
    for row in connection.execute("SELECT * FROM settings WHERE key = 'jargon'"):
        JARGON.validate_json(row["body"])


def drop_dead_direction(connection: sqlite3.Connection, application: ApplicationInput) -> None:
    """A form opened earlier can still name a direction that was deleted meanwhile."""
    if not connection.execute(
        "SELECT 1 FROM directions WHERE id = ?", (application.direction_id,)
    ).fetchone():
        application.direction_id = None


class TailoringStore:
    _db: Database

    def _row(self, connection: sqlite3.Connection, table: str, record_id: str) -> sqlite3.Row:
        row: sqlite3.Row | None = connection.execute(
            f"SELECT * FROM {table} WHERE id = ?",  # noqa: S608
            (record_id,),
        ).fetchone()
        if row is None:
            raise NotFoundError(f"That {table[:-1]} no longer exists")
        return row

    def _update(
        self, connection: sqlite3.Connection, table: str, record_id: str, version: int, body: str
    ) -> sqlite3.Row:
        if self._row(connection, table, record_id)["version"] != version:
            raise ConflictError(STALE)
        connection.execute(
            f"UPDATE {table} SET version = version + 1, body = ?, updated_at = ? WHERE id = ?",  # noqa: S608
            (body, now(), record_id),
        )
        return self._row(connection, table, record_id)

    def _remove(self, table: str, record_id: str, link: str) -> None:
        """Documents stay when the thing they were aimed at is deleted."""
        with self._db.transaction(write=True) as c:
            self._row(c, table, record_id)
            c.execute(f"DELETE FROM {table} WHERE id = ?", (record_id,))  # noqa: S608
            for other in ("documents", "applications"):
                c.execute(
                    f"UPDATE {other} SET body = json_set(body, '$.{link}', NULL) "  # noqa: S608
                    f"WHERE json_extract(body, '$.{link}') = ?",
                    (record_id,),
                )

    # Directions

    def list_directions(self) -> list[Direction]:
        with self._db.transaction() as c:
            rows = c.execute(
                "SELECT * FROM directions ORDER BY json_extract(body, '$.name') COLLATE NOCASE, id"
            ).fetchall()
        return [read_record(row, Direction) for row in rows]

    def get_direction(self, direction_id: str) -> Direction:
        with self._db.transaction() as c:
            return read_record(self._row(c, "directions", direction_id), Direction)

    def create_direction(self, direction: DirectionInput) -> Direction:
        with self._db.transaction(write=True) as c:
            direction_id, stamp = new_id(), now()
            c.execute(
                "INSERT INTO directions VALUES (?, 1, ?, ?, ?)",
                (direction_id, direction.model_dump_json(), stamp, stamp),
            )
            return read_record(self._row(c, "directions", direction_id), Direction)

    def update_direction(
        self, direction_id: str, direction: DirectionInput, base_version: int
    ) -> Direction:
        with self._db.transaction(write=True) as c:
            body = direction.model_dump_json()
            row = self._update(c, "directions", direction_id, base_version, body)
            return read_record(row, Direction)

    def delete_direction(self, direction_id: str) -> None:
        self._remove("directions", direction_id, "direction_id")

    # Applications

    def list_applications(self, *, include_archived: bool = False) -> list[Application]:
        where = "" if include_archived else "WHERE archived = 0"
        with self._db.transaction() as c:
            rows = c.execute(
                f"SELECT * FROM applications {where} ORDER BY created_at DESC"  # noqa: S608
            ).fetchall()
        return [read_record(row, Application) for row in rows]

    def get_application(self, application_id: str) -> Application:
        with self._db.transaction() as c:
            return read_record(self._row(c, "applications", application_id), Application)

    def create_application(
        self, application: ApplicationInput, document: DocumentInput | None = None
    ) -> tuple[Application, Document | None]:
        with self._db.transaction(write=True) as c:
            drop_dead_direction(c, application)
            application_id, stamp = new_id(), now()
            c.execute(
                "INSERT INTO applications VALUES (?, 1, 0, ?, ?, ?)",
                (application_id, application.model_dump_json(), stamp, stamp),
            )
            made = None
            if document is not None:
                aimed = document.model_copy(update={"application_id": application_id})
                made = insert_document(c, aimed)
            return (
                read_record(self._row(c, "applications", application_id), Application),
                read_document(document_row(c, made), LibraryReader(c)) if made else None,
            )

    def update_application(
        self, application_id: str, application: ApplicationInput, base_version: int
    ) -> Application:
        with self._db.transaction(write=True) as c:
            drop_dead_direction(c, application)
            body = application.model_dump_json()
            row = self._update(c, "applications", application_id, base_version, body)
            return read_record(row, Application)

    def archive_application(self, application_id: str, archived: bool = True) -> Application:
        with self._db.transaction(write=True) as c:
            self._row(c, "applications", application_id)
            c.execute(
                "UPDATE applications SET archived = ? WHERE id = ?", (archived, application_id)
            )
            return read_record(self._row(c, "applications", application_id), Application)

    def delete_application(self, application_id: str) -> None:
        self._remove("applications", application_id, "application_id")

    # Versions

    def list_versions(self, document_id: str) -> list[DocumentVersion]:
        with self._db.transaction() as c:
            document_row(c, document_id)
            rows = c.execute(
                "SELECT * FROM versions WHERE document_id = ? ORDER BY rowid DESC", (document_id,)
            ).fetchall()
        return [read_version(row) for row in rows]

    def create_version(self, document_id: str, name: str) -> DocumentVersion:
        with self._db.transaction(write=True) as c:
            return self._save_version(c, document_id, name)

    def _save_version(
        self, connection: sqlite3.Connection, document_id: str, name: str
    ) -> DocumentVersion:
        library = LibraryReader(connection)
        document = read_document(document_row(connection, document_id), library)
        version_id = new_id()
        connection.execute(
            "INSERT INTO versions (id, document_id, name, created_at, body, resolved, contents) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                version_id,
                document_id,
                name,
                now(),
                stored_body(document).model_dump_json(),
                resolve(document, library).model_dump_json(),
                saved_contents(library, document).model_dump_json(),
            ),
        )
        return read_version(self._row(connection, "versions", version_id))

    def version_content(self, version_id: str) -> tuple[DocumentVersion, ResolvedDocument]:
        with self._db.transaction() as c:
            row = self._row(c, "versions", version_id)
        return read_version(row), ResolvedDocument.model_validate_json(row["resolved"])

    def restore_version(self, version_id: str, base_version: int) -> Document:
        with self._db.transaction(write=True) as c:
            row = self._row(c, "versions", version_id)
            document_id = row["document_id"]
            if document_row(c, document_id)["version"] != base_version:
                raise ConflictError(STALE)
            # Going back is a change like any other, so it can be undone the same way.
            self._save_version(c, document_id, f"Before going back to {row['name']}")
            body = DocumentInput.model_validate_json(row["body"])
            saved = SavedContents.model_validate_json(row["contents"])
            _as_it_read(c, body, saved)
            replace_document(c, document_id, base_version, body)
            return read_document(document_row(c, document_id), LibraryReader(c))

    def delete_version(self, version_id: str) -> None:
        with self._db.transaction(write=True) as c:
            self._row(c, "versions", version_id)
            c.execute("DELETE FROM versions WHERE id = ?", (version_id,))

    # Scores, jargon and Markdown exports

    def set_score(self, snapshot_id: str, score: ExternalScore | None) -> SnapshotInfo:
        with self._db.transaction(write=True) as c:
            row = c.execute("SELECT * FROM snapshots WHERE id = ?", (snapshot_id,)).fetchone()
            if row is None:
                raise NotFoundError("That export no longer exists")
            c.execute("DELETE FROM scores WHERE snapshot_id = ?", (snapshot_id,))
            if score is not None:
                stamped = score.model_copy(update={"recorded_at": datetime.now(UTC)})
                c.execute(
                    "INSERT INTO scores VALUES (?, ?)", (snapshot_id, stamped.model_dump_json())
                )
            return read_score(c, SnapshotInfo.model_validate_json(row["info"]))

    def list_jargon(self) -> list[JargonWord]:
        with self._db.transaction() as c:
            row = c.execute("SELECT body FROM settings WHERE key = 'jargon'").fetchone()
        return JARGON.validate_json(row["body"]) if row else []

    def save_jargon(self, words: list[JargonWord]) -> list[JargonWord]:
        with self._db.transaction(write=True) as c:
            c.execute(
                "INSERT INTO settings VALUES ('jargon', ?) "
                "ON CONFLICT(key) DO UPDATE SET body = excluded.body",
                (JARGON.dump_json(words).decode(),),
            )
        return words

    def save_markdown_record(self, record: MarkdownRecord) -> None:
        with self._db.transaction(write=True) as c:
            document_row(c, record.document_id)
            c.execute(
                "INSERT INTO markdown_exports (id, document_id, body) VALUES (?, ?, ?)",
                (record.export_id, record.document_id, record.model_dump_json()),
            )
            c.execute(
                "DELETE FROM markdown_exports WHERE document_id = ? AND rowid NOT IN ("
                "SELECT rowid FROM markdown_exports WHERE document_id = ? "
                "ORDER BY rowid DESC LIMIT ?)",
                (record.document_id, record.document_id, KEPT_MARKDOWN_EXPORTS),
            )

    def find_markdown_record(self, export_id: str) -> MarkdownRecord | None:
        with self._db.transaction() as c:
            row = c.execute(
                "SELECT body FROM markdown_exports WHERE id = ?", (export_id,)
            ).fetchone()
        return MarkdownRecord.model_validate_json(row["body"]) if row else None


def _as_it_read(connection: sqlite3.Connection, body: DocumentInput, saved: SavedContents) -> None:
    """Makes a restored document say what it said then, without touching the library's text.

    Shared text that has moved on becomes an edit in this document. Deleted text is added back.
    """
    library = LibraryReader(connection)
    added: dict[str, str] = {}

    def parent_of(library_id: str) -> str | None:
        """The entry a bullet belonged to, added back when it was deleted."""
        parent = saved.parents.get(library_id)
        if parent is None or library.find(parent) is not None:
            return parent
        if parent not in added:
            added[parent] = insert_item(
                connection, LibraryItemInput(content=saved.contents[parent])
            )
        return added[parent]

    def settle(item: DocItem, placed_in: str | None) -> None:
        content = saved.contents[item.library_id]
        parent_id = parent_of(item.library_id)
        if item.library_id in added:
            item.library_id, item.source_revision = added[item.library_id], 1
        elif library.find(item.library_id) is None:
            again = LibraryItemInput(content=content, parent_id=parent_id or placed_in)
            fresh = insert_item(connection, again)
            added[item.library_id] = fresh
            item.library_id, item.source_revision = fresh, 1
            item.facts_confirmed = item.mode == "edited"
        else:
            current = library.get(item.library_id)
            if parent_id is not None and current.parent_id is None:
                connection.execute(
                    "UPDATE items SET parent_id = ? WHERE id = ?", (parent_id, item.library_id)
                )
            if item.mode == "shared" and current.content != content:
                item.mode, item.override, item.facts_confirmed = "edited", content, True
        for child in item.children:
            settle(child, item.library_id)

    if body.profile is not None:
        settle(body.profile, None)
    for section in body.sections:
        for item in section.items:
            settle(item, None)
