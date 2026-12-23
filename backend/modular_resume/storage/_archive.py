"""Backup archives: a manifest plus one consistent copy of the database."""

from __future__ import annotations

import hashlib
import io
import json
import sqlite3
import zipfile
import zlib
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from pydantic import TypeAdapter

from ..interfaces import InvalidInputError
from ..schema import DocumentInput, FormatPreset, ImportDraft, LibraryContent, SnapshotInfo
from ._database import check_version, connect, migrate

FORMAT_VERSION = 1
MANIFEST = "manifest.json"
DATABASE = "library.sqlite3"
MAX_MANIFEST_BYTES = 1024 * 1024
MAX_DATABASE_BYTES = 2 * 1024 * 1024 * 1024
CHUNK = 1024 * 1024
DAMAGED = "This backup is damaged or incomplete. Nothing was changed. Try another backup file"


def create(connection: sqlite3.Connection, folder: Path) -> bytes:
    # The copy stays inside the data folder: it holds everything the user has written.
    with TemporaryDirectory(dir=folder, prefix="backup-") as temp:
        copy = Path(temp) / DATABASE
        with closing(sqlite3.connect(copy)) as target:
            connection.backup(target)
            target.execute("PRAGMA journal_mode = DELETE")
        data = copy.read_bytes()
    manifest = {
        "format_version": FORMAT_VERSION,
        "files": {DATABASE: hashlib.sha256(data).hexdigest()},
    }
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(MANIFEST, json.dumps(manifest, indent=2))
        archive.writestr(DATABASE, data)
    return out.getvalue()


@contextmanager
def opened(data: bytes, folder: Path) -> Iterator[sqlite3.Connection]:
    """Yields a fully validated staging database. Raises before the caller touches live data."""
    with TemporaryDirectory(dir=folder, prefix="restore-") as temp:
        staged = Path(temp) / DATABASE
        try:
            _extract(data, staged)
            connection = connect(staged)
        except (zipfile.BadZipFile, zlib.error, EOFError, RuntimeError, OSError) as error:
            raise InvalidInputError(DAMAGED) from error
        try:
            _validate(connection)
            yield connection
        finally:
            connection.close()


def _extract(data: bytes, staged: Path) -> None:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        # Requiring these exact names also rules out path traversal and duplicate members.
        if sorted(info.filename for info in archive.infolist()) != [DATABASE, MANIFEST]:
            raise InvalidInputError(
                "This file is not a Modular Resume backup. Choose a file ending in .mrbackup.zip"
            )
        with archive.open(MANIFEST) as source:
            raw = source.read(MAX_MANIFEST_BYTES + 1)
        expected = _expected_hash(raw)
        digest, size = hashlib.sha256(), 0
        with archive.open(DATABASE) as source, staged.open("wb") as target:
            # Counts real bytes: the size declared in a zip header can lie.
            while chunk := source.read(CHUNK):
                size += len(chunk)
                if size > MAX_DATABASE_BYTES:
                    raise InvalidInputError("This backup is too large to restore")
                digest.update(chunk)
                target.write(chunk)
    if digest.hexdigest() != expected:
        raise InvalidInputError(DAMAGED)


def _expected_hash(raw: bytes) -> str:
    if len(raw) > MAX_MANIFEST_BYTES:
        raise InvalidInputError(DAMAGED)
    try:
        manifest = json.loads(raw)
        version = manifest["format_version"]
        files = manifest["files"]
        expected = files[DATABASE]
    except (ValueError, KeyError, TypeError, RecursionError) as error:
        raise InvalidInputError(DAMAGED) from error
    if type(version) is not int or version < 1 or len(files) != 1 or not isinstance(expected, str):
        raise InvalidInputError(DAMAGED)
    if version > FORMAT_VERSION:
        raise InvalidInputError(
            "This backup was made by a newer version of Modular Resume. Update the app, then try again"
        )
    return expected


def _validate(connection: sqlite3.Connection) -> None:
    try:
        if check_version(connection, "This backup") < 1:
            raise InvalidInputError(DAMAGED)
        if connection.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise InvalidInputError(DAMAGED)
        migrate(connection)
        if _schema(connection) != _current_schema():
            raise InvalidInputError(DAMAGED)
        _parse_everything(connection)
    except (sqlite3.DatabaseError, ValueError) as error:
        raise InvalidInputError(DAMAGED) from error


def _schema(connection: sqlite3.Connection) -> set[tuple[str, ...]]:
    return {
        tuple(row)
        for row in connection.execute("SELECT type, name, coalesce(sql, '') FROM sqlite_master")
    }


def _current_schema() -> set[tuple[str, ...]]:
    with closing(sqlite3.connect(":memory:", isolation_level=None)) as fresh:
        migrate(fresh)
        return _schema(fresh)


def _parse_everything(connection: sqlite3.Connection) -> None:
    """A row the app cannot read would break every later list call, so find it now."""
    content: TypeAdapter[LibraryContent] = TypeAdapter(LibraryContent)
    for (text,) in connection.execute("SELECT content FROM revisions"):
        content.validate_json(text)
    for query, model in (
        ("SELECT body FROM documents", DocumentInput),
        ("SELECT body FROM imports", ImportDraft),
        ("SELECT body FROM presets", FormatPreset),
        ("SELECT info FROM snapshots", SnapshotInfo),
    ):
        for (text,) in connection.execute(query):
            model.model_validate_json(text)
    orphans = connection.execute(
        "SELECT count(*) FROM items WHERE NOT EXISTS (SELECT 1 FROM revisions r "
        "WHERE r.item_id = items.id AND r.revision = items.revision)"
    ).fetchone()[0]
    if orphans:
        raise InvalidInputError(DAMAGED)
