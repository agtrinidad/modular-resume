"""The Store protocol on one SQLite file."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any

from ..interfaces import ConflictError, InvalidInputError, NotFoundError
from ..schema import (
    Dismissal,
    DocItem,
    Document,
    DocumentInput,
    DocumentSummary,
    FormatPreset,
    ImportDraft,
    ItemStatus,
    ItemUse,
    LibraryContent,
    LibraryItem,
    LibraryItemInput,
    LibraryRevision,
    ResolvedDocument,
    SnapshotInfo,
)
from . import _archive, _tailoring
from ._content import (
    all_items,
    library_item,
    printed_key,
    promoted,
    resolve,
)
from ._database import Database, now
from ._importing import build_document
from ._records import (
    CONTENT,
    IMPORT_GONE,
    ITEM_QUERY,
    STALE,
    LibraryReader,
    add_revision,
    check_parent,
    check_usable,
    document_row,
    drop_unused_archives,
    insert_document,
    insert_item,
    read_dismissal,
    read_document,
    read_item,
    read_revision,
    read_score,
    read_summary,
    replace_document,
)
from ._tailoring import TailoringStore


def _check_usable(staged: sqlite3.Connection) -> None:
    """Reads a restored library the way the app will, while the current one is still in place."""
    try:
        check_usable(staged)
        _tailoring.check_usable(staged)
    except (ValueError, TypeError, RecursionError, InvalidInputError) as error:
        raise InvalidInputError(_archive.DAMAGED) from error


class SqliteStore(TailoringStore):
    def __init__(self, path: Path | str) -> None:
        self._db = Database(Path(path))

    # Library

    def list_items(self, *, include_archived: bool = False) -> list[LibraryItem]:
        where = "" if include_archived else " WHERE i.archived = 0"
        with self._db.transaction() as c:
            rows = c.execute(f"{ITEM_QUERY}{where} ORDER BY i.created_at, i.rowid").fetchall()
        return [read_item(row) for row in rows]

    def get_item(self, item_id: str) -> LibraryItem:
        with self._db.transaction() as c:
            return LibraryReader(c).get(item_id)

    def create_item(self, item: LibraryItemInput) -> LibraryItem:
        with self._db.transaction(write=True) as c:
            return LibraryReader(c).get(insert_item(c, item))

    def update_item(self, item_id: str, item: LibraryItemInput, base_revision: int) -> LibraryItem:
        with self._db.transaction(write=True) as c:
            library = LibraryReader(c)
            current = library.get(item_id)
            if current.revision != base_revision:
                raise ConflictError(STALE)
            if item.content.kind != current.content.kind:
                raise InvalidInputError(
                    "A library item cannot change its kind. Create a new item instead"
                )
            check_parent(library, item)
            revision = current.revision
            if item.content != current.content:
                revision += 1
                add_revision(c, item_id, revision, item.content)
            c.execute(
                "UPDATE items SET parent_id = ?, tags = ?, evidence_note = ?, revision = ?, "
                "updated_at = ? WHERE id = ?",
                (
                    item.parent_id,
                    json.dumps(item.tags),
                    item.evidence_note,
                    revision,
                    now(),
                    item_id,
                ),
            )
            return LibraryReader(c).get(item_id)

    def archive_item(self, item_id: str, archived: bool = True) -> LibraryItem:
        with self._db.transaction(write=True) as c:
            c.execute(
                "UPDATE items SET archived = ?, updated_at = ? WHERE id = ?",
                (archived, now(), item_id),
            )
            return LibraryReader(c).get(item_id)

    def delete_item(self, item_id: str) -> None:
        with self._db.transaction(write=True) as c:
            LibraryReader(c).get(item_id)
            count = c.execute(
                "SELECT count(*) FROM document_items WHERE library_id = ?", (item_id,)
            ).fetchone()[0]
            if count:
                raise InvalidInputError(
                    f"This item is used in {count} document{'s' if count > 1 else ''}. "
                    "Remove it there first, or archive it instead"
                )
            # Those bullets may print this entry's organization, which would silently disappear.
            if c.execute(
                "SELECT 1 FROM items i JOIN document_items d ON d.library_id = i.id "
                "WHERE i.parent_id = ? LIMIT 1",
                (item_id,),
            ).fetchone():
                raise InvalidInputError(
                    "Bullets from this entry are still used in a document. "
                    "Remove them there first, or archive the entry instead"
                )
            c.execute("DELETE FROM items WHERE id = ?", (item_id,))
            # These only help match pasted text. Versions stay, because the user named them.
            c.execute("DELETE FROM markdown_exports WHERE instr(body, ?)", (item_id,))

    def revisions(self, item_id: str) -> list[LibraryRevision]:
        with self._db.transaction() as c:
            LibraryReader(c).get(item_id)
            rows = c.execute(
                "SELECT * FROM revisions WHERE item_id = ? ORDER BY revision", (item_id,)
            ).fetchall()
        return [read_revision(row) for row in rows]

    def usage(self, item_id: str) -> list[ItemUse]:
        with self._db.transaction() as c:
            library = LibraryReader(c)
            library.get(item_id)
            rows = c.execute(
                "SELECT d.* FROM documents d JOIN document_items i ON i.document_id = d.id "
                "WHERE i.library_id = ? ORDER BY d.updated_at DESC",
                (item_id,),
            ).fetchall()
            return [
                ItemUse(
                    **dict(read_summary(c, row, library)),
                    keeps_own_text=all(
                        item.mode == "edited"
                        for item, _ in all_items(read_document(row, library))
                        if item.library_id == item_id
                    ),
                )
                for row in rows
            ]

    # Documents

    def list_documents(self, *, include_archived: bool = False) -> list[DocumentSummary]:
        where = "" if include_archived else "WHERE archived = 0"
        with self._db.transaction() as c:
            library = LibraryReader(c)
            rows = c.execute(f"SELECT * FROM documents {where} ORDER BY updated_at DESC").fetchall()  # noqa: S608
            return [read_summary(c, row, library) for row in rows]

    def get_document(self, document_id: str) -> Document:
        with self._db.transaction() as c:
            return read_document(document_row(c, document_id), LibraryReader(c))

    def create_document(self, document: DocumentInput) -> Document:
        with self._db.transaction(write=True) as c:
            document_id = insert_document(c, document)
            return read_document(document_row(c, document_id), LibraryReader(c))

    def save_document(self, document: Document) -> Document:
        with self._db.transaction(write=True) as c:
            replace_document(c, document.id, document.version, document)
            return read_document(document_row(c, document.id), LibraryReader(c))

    def duplicate_document(self, document_id: str, title: str) -> Document:
        with self._db.transaction(write=True) as c:
            source = read_document(document_row(c, document_id), LibraryReader(c))
            copy_id = insert_document(c, source.model_copy(update={"title": title}))
            return read_document(document_row(c, copy_id), LibraryReader(c))

    def archive_document(self, document_id: str, archived: bool = True) -> None:
        with self._db.transaction(write=True) as c:
            document_row(c, document_id)
            c.execute("UPDATE documents SET archived = ? WHERE id = ?", (archived, document_id))

    def delete_document(self, document_id: str) -> None:
        with self._db.transaction(write=True) as c:
            document_row(c, document_id)
            c.execute("DELETE FROM documents WHERE id = ?", (document_id,))
            drop_unused_archives(c)

    def resolve(self, document: DocumentInput) -> ResolvedDocument:
        with self._db.transaction() as c:
            return resolve(document, LibraryReader(c))

    def item_statuses(self, document: DocumentInput) -> list[ItemStatus]:
        with self._db.transaction() as c:
            library = LibraryReader(c)
            counts: dict[str, int] = dict(
                c.execute(
                    "SELECT library_id, count(*) FROM document_items GROUP BY library_id"
                ).fetchall()
            )
            return [
                ItemStatus(
                    item_id=item.id,
                    library_id=item.library_id,
                    mode=item.mode,
                    used_in=counts.get(item.library_id, 0),
                    shared_changed=item.mode == "edited"
                    and library_item(library, item, kind).revision > item.source_revision,
                )
                for item, kind in all_items(document)
            ]

    def update_everywhere(self, document_id: str, item_id: str, base_version: int) -> Document:
        with self._db.transaction(write=True) as c:
            library = LibraryReader(c)
            row = document_row(c, document_id)
            if row["version"] != base_version:
                raise ConflictError(STALE)
            document = read_document(row, library)
            placed: DocItem | None = next(
                (i for i, _ in all_items(document) if i.id == item_id), None
            )
            if placed is None:
                raise NotFoundError("That item is no longer in this document")
            if placed.mode != "edited" or placed.override is None:
                raise InvalidInputError(
                    "This item already shows the shared text. Edit it here first, then update"
                )
            current = library.get(placed.library_id)
            content = promoted(placed, current.content, library)
            if content != current.content:
                add_revision(c, current.id, current.revision + 1, content)
                c.execute(
                    "UPDATE items SET revision = ?, updated_at = ? WHERE id = ?",
                    (current.revision + 1, now(), current.id),
                )
            placed.mode = "shared"
            replace_document(c, document_id, base_version, document)
            return read_document(document_row(c, document_id), LibraryReader(c))

    # Import, presets, dismissals

    def save_import(self, draft: ImportDraft) -> ImportDraft:
        with self._db.transaction(write=True) as c:
            c.execute(
                "INSERT INTO imports VALUES (?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET body = excluded.body",
                (draft.id, draft.model_dump_json(), now()),
            )
        return draft

    def get_import(self, import_id: str) -> ImportDraft:
        with self._db.transaction() as c:
            row = c.execute("SELECT body FROM imports WHERE id = ?", (import_id,)).fetchone()
        if row is None:
            raise NotFoundError(IMPORT_GONE)
        return ImportDraft.model_validate_json(row["body"])

    def commit_import(self, draft: ImportDraft, title: str) -> Document:
        with self._db.transaction(write=True) as c:
            # Inside the transaction, so a double click cannot import the same file twice.
            if not c.execute("DELETE FROM imports WHERE id = ?", (draft.id,)).rowcount:
                raise NotFoundError(IMPORT_GONE)

            # Importing a file again would otherwise fill the library with copies, and a later
            # correction would reach only one of them.
            known: dict[tuple[str | None, str], str] = {}
            for row in c.execute(f"{ITEM_QUERY} WHERE i.archived = 0 ORDER BY i.rowid"):
                key = row["parent_id"], printed_key(CONTENT.validate_json(row["content"]))
                known.setdefault(key, row["id"])

            def add(content: LibraryContent, parent_id: str | None) -> str:
                return known.get((parent_id, printed_key(content))) or insert_item(
                    c, LibraryItemInput(content=content, parent_id=parent_id)
                )

            document_id = insert_document(c, build_document(draft, title, add))
            return read_document(document_row(c, document_id), LibraryReader(c))

    def discard_import(self, import_id: str) -> None:
        self._delete("imports", import_id, "That import no longer exists")

    def list_presets(self) -> list[FormatPreset]:
        with self._db.transaction() as c:
            rows = c.execute("SELECT body FROM presets ORDER BY name COLLATE NOCASE, id").fetchall()
        return [FormatPreset.model_validate_json(row["body"]) for row in rows]

    def save_preset(self, preset: FormatPreset) -> FormatPreset:
        with self._db.transaction(write=True) as c:
            c.execute(
                "INSERT INTO presets VALUES (?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET name = excluded.name, body = excluded.body",
                (preset.id, preset.name, preset.model_dump_json()),
            )
        return preset

    def delete_preset(self, preset_id: str) -> None:
        self._delete("presets", preset_id, "That preset no longer exists")

    def _delete(self, table: str, record_id: str, missing: str) -> None:
        with self._db.transaction(write=True) as c:
            if not c.execute(f"DELETE FROM {table} WHERE id = ?", (record_id,)).rowcount:  # noqa: S608
                raise NotFoundError(missing)

    def list_dismissals(self, document_id: str) -> list[Dismissal]:
        with self._db.transaction() as c:
            rows = c.execute(
                "SELECT * FROM dismissals WHERE document_id = ? ORDER BY rowid", (document_id,)
            ).fetchall()
        return [read_dismissal(row) for row in rows]

    def add_dismissal(self, dismissal: Dismissal) -> None:
        with self._db.transaction(write=True) as c:
            document_row(c, dismissal.document_id)
            c.execute(
                "INSERT INTO dismissals VALUES (?, ?, ?, ?) "
                "ON CONFLICT DO UPDATE SET reason = excluded.reason",
                (
                    dismissal.document_id,
                    dismissal.rule_id,
                    dismissal.item_id or "",
                    dismissal.reason,
                ),
            )

    def remove_dismissal(self, dismissal: Dismissal) -> None:
        with self._db.transaction(write=True) as c:
            c.execute(
                "DELETE FROM dismissals WHERE document_id = ? AND rule_id = ? AND item_id = ?",
                (dismissal.document_id, dismissal.rule_id, dismissal.item_id or ""),
            )

    # Snapshots

    def add_snapshot(
        self,
        info: SnapshotInfo,
        file: bytes,
        render_input_json: str,
        template_archive: bytes,
    ) -> SnapshotInfo:
        # Template archives carry whole font files and rarely change, so each is stored once.
        digest = hashlib.sha256(template_archive).hexdigest()
        with self._db.transaction(write=True) as c:
            document_row(c, info.document_id)
            c.execute(
                "INSERT INTO template_archives VALUES (?, ?) ON CONFLICT DO NOTHING",
                (digest, template_archive),
            )
            c.execute(
                "INSERT INTO snapshots (id, document_id, info, file, render_input, template_sha256) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    info.id,
                    info.document_id,
                    info.model_dump_json(),
                    file,
                    render_input_json,
                    digest,
                ),
            )
        return info

    def list_snapshots(self, document_id: str) -> list[SnapshotInfo]:
        with self._db.transaction() as c:
            document_row(c, document_id)
            rows = c.execute(
                "SELECT info FROM snapshots WHERE document_id = ? ORDER BY seq DESC", (document_id,)
            ).fetchall()
            return [read_score(c, SnapshotInfo.model_validate_json(r["info"])) for r in rows]

    def _snapshot(self, snapshot_id: str) -> dict[str, Any]:
        with self._db.transaction() as c:
            row = c.execute(
                "SELECT s.info, s.file, s.render_input, s.template_sha256, t.data FROM snapshots s "
                "JOIN template_archives t ON t.sha256 = s.template_sha256 WHERE s.id = ?",
                (snapshot_id,),
            ).fetchone()
        if row is None:
            raise NotFoundError("That export no longer exists")
        return dict(row)

    def snapshot_file(self, snapshot_id: str) -> tuple[SnapshotInfo, bytes]:
        row = self._snapshot(snapshot_id)
        return SnapshotInfo.model_validate_json(row["info"]), row["file"]

    def snapshot_source(self, snapshot_id: str) -> tuple[str, bytes]:
        row = self._snapshot(snapshot_id)
        if hashlib.sha256(row["data"]).hexdigest() != row["template_sha256"]:
            raise InvalidInputError(
                "The template saved with this export is damaged, so it cannot be rebuilt. "
                "The exported file itself is stored separately"
            )
        return row["render_input"], row["data"]

    # Whole-database

    def backup(self) -> bytes:
        with self._db.lock:
            return _archive.create(self._db.connection, self._db.path.parent)

    def restore(self, archive: bytes) -> None:
        with _archive.opened(archive, self._db.path.parent) as staged, self._db.lock:
            _check_usable(staged)
            # SQLite writes the copy as one transaction: a failure midway keeps the old data.
            staged.backup(self._db.connection)
            self._db.purge()

    def erase_all(self) -> None:
        with self._db.transaction(write=True) as c:
            for table in (
                "scores",
                "versions",
                "markdown_exports",
                "applications",
                "directions",
                "settings",
                "snapshots",
                "template_archives",
                "dismissals",
                "document_items",
                "documents",
                "imports",
                "presets",
                "revisions",
                "items",
            ):
                c.execute(f"DELETE FROM {table}")  # noqa: S608
        self._db.purge()
        for copy in self._db.migration_copies():
            copy.unlink(missing_ok=True)

    def close(self) -> None:
        self._db.close()
