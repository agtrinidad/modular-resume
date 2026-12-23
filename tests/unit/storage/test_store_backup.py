import hashlib
import io
import json
import sqlite3
import zipfile
from collections.abc import Callable
from contextlib import closing
from pathlib import Path

import pytest
from storage_helpers import bullet, export, full_document

from modular_resume.interfaces import InvalidInputError, Store
from modular_resume.schema import ImportDraft, ProfileContent
from modular_resume.storage import _archive, migrations
from modular_resume.storage.sqlite_store import SqliteStore

DB, MANIFEST = "library.sqlite3", "manifest.json"


def pack(database: bytes, manifest: object = None, extra: dict[str, bytes] | None = None) -> bytes:
    if manifest is None:
        manifest = {"format_version": 1, "files": {DB: hashlib.sha256(database).hexdigest()}}
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr(MANIFEST, json.dumps(manifest))
        archive.writestr(DB, database)
        for name, data in (extra or {}).items():
            archive.writestr(name, data)
    return out.getvalue()


def database_from(archive: bytes) -> bytes:
    with zipfile.ZipFile(io.BytesIO(archive)) as opened:
        return opened.read(DB)


def altered(tmp_path: Path, archive: bytes, *statements: str) -> bytes:
    copy = tmp_path / "altered.sqlite3"
    copy.write_bytes(database_from(archive))
    with closing(sqlite3.connect(copy)) as connection, connection:
        for statement in statements:
            connection.execute(statement)
    return pack(copy.read_bytes())


def test_backup_and_restore_round_trip(store: Store, path: Path) -> None:
    document = full_document(store)
    snapshot = export(store, document)
    archive = store.backup()
    store.delete_document(document.id)
    bullet(store, "Written after the backup")
    store.restore(archive)
    assert store.get_document(document.id) == document
    assert store.snapshot_file(snapshot.id) == (snapshot, b"%PDF fake")
    assert "after the backup" not in str(store.list_items())
    assert [p.name for p in path.parent.iterdir() if p.name.startswith(("backup", "restore"))] == []
    # Still usable, and still in write-ahead mode, after the swap.
    bullet(store, "Works")
    with closing(sqlite3.connect(path)) as raw:
        assert raw.execute("PRAGMA journal_mode").fetchone()[0] == "wal"


def test_restore_into_another_folder(store: Store, tmp_path: Path) -> None:
    document = full_document(store)
    (tmp_path / "other").mkdir()
    other = SqliteStore(tmp_path / "other" / DB)
    try:
        other.restore(store.backup())
        assert other.get_document(document.id) == document
    finally:
        other.close()


def truncated(_: Path, good: bytes) -> bytes:
    return good[: len(good) // 2]


def flipped(_: Path, good: bytes) -> bytes:
    data = bytearray(database_from(good))
    data[len(data) // 2] ^= 0xFF
    manifest = {
        "format_version": 1,
        "files": {DB: hashlib.sha256(database_from(good)).hexdigest()},
    }
    return pack(bytes(data), manifest)


def broken_pages(_: Path, good: bytes) -> bytes:
    data = bytearray(database_from(good))
    data[4096:] = b"\x55" * (len(data) - 4096)
    return pack(bytes(data))


BAD: dict[str, Callable[[Path, bytes], bytes]] = {
    "empty": lambda _, good: b"",
    "not a zip": lambda _, good: b"hello",
    "truncated": truncated,
    "flipped byte": flipped,
    "broken pages": broken_pages,
    "not a database": lambda _, good: pack(b"plain text, not a database" * 50),
    "empty database": lambda _, good: pack(b""),
    "traversal": lambda _, good: pack(database_from(good), extra={"../../evil.txt": b"x"}),
    "extra file": lambda _, good: pack(database_from(good), extra={"evil.txt": b"x"}),
    "manifest list": lambda _, good: pack(database_from(good), []),
    "manifest without hash": lambda _, good: pack(
        database_from(good), {"format_version": 1, "files": {}}
    ),
    "future format": lambda _, good: pack(
        database_from(good), {"format_version": 99, "files": {DB: "0"}}
    ),
    "future schema": lambda tmp, good: altered(tmp, good, "PRAGMA user_version = 99"),
    "unversioned schema": lambda tmp, good: altered(tmp, good, "PRAGMA user_version = 0"),
    "added trigger": lambda tmp, good: altered(
        tmp, good, "CREATE TRIGGER t AFTER INSERT ON items BEGIN DELETE FROM documents; END"
    ),
    "missing table": lambda tmp, good: altered(tmp, good, "DROP TABLE presets"),
    "unreadable document": lambda tmp, good: altered(tmp, good, "UPDATE documents SET body = '{}'"),
    "tags of the wrong type": lambda tmp, good: altered(tmp, good, "UPDATE items SET tags = '5'"),
    "tags that are not JSON": lambda tmp, good: altered(tmp, good, "UPDATE items SET tags = '['"),
    "bad date": lambda tmp, good: altered(tmp, good, "UPDATE items SET created_at = 'soon'"),
    "bad document version": lambda tmp, good: altered(tmp, good, "UPDATE documents SET version=0"),
    "document without its items": lambda tmp, good: altered(
        tmp,
        good,
        'UPDATE documents SET body = replace(body, \'"library_id":"\', \'"library_id":"x\')',
    ),
    "lost revisions": lambda tmp, good: altered(tmp, good, "DELETE FROM revisions"),
}


@pytest.mark.parametrize("case", BAD)
def test_bad_archive_leaves_data_untouched(store: Store, tmp_path: Path, case: str) -> None:
    document = full_document(store)
    bad = BAD[case](tmp_path, store.backup())
    later = bullet(store, "Written after the backup")
    with pytest.raises(InvalidInputError):
        store.restore(bad)
    assert store.get_document(document.id) == document
    assert store.get_item(later.id) == later


def test_size_limit_counts_real_bytes(store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    archive = store.backup()
    monkeypatch.setattr(_archive, "MAX_DATABASE_BYTES", 1000)
    with pytest.raises(InvalidInputError, match="too large"):
        store.restore(archive)


def test_newer_library_is_refused(path: Path) -> None:
    SqliteStore(path).close()
    with closing(sqlite3.connect(path)) as raw:
        raw.execute("PRAGMA user_version = 99")
    before = path.read_bytes()
    with pytest.raises(InvalidInputError, match="newer version"):
        SqliteStore(path)
    assert path.read_bytes() == before


def test_foreign_and_damaged_files_are_refused(tmp_path: Path) -> None:
    foreign = tmp_path / "foreign.sqlite3"
    with closing(sqlite3.connect(foreign)) as raw:
        raw.execute("CREATE TABLE photos (id)")
    damaged = tmp_path / "damaged.sqlite3"
    damaged.write_bytes(b"not a database" * 1000)
    for path in (foreign, damaged):
        with pytest.raises(InvalidInputError):
            SqliteStore(path)


def test_migration_copies_the_old_file_first(path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    old = SqliteStore(path)
    item = bullet(old)
    archive = old.backup()
    old.close()
    released = len(migrations.MIGRATIONS)
    step = ("ALTER TABLE presets ADD COLUMN note TEXT",)
    monkeypatch.setattr(migrations, "MIGRATIONS", [*migrations.MIGRATIONS, step])
    store = SqliteStore(path)
    try:
        assert store.get_item(item.id) == item
        copies = list(path.parent.glob("*.bak"))
        assert len(copies) == 1
        with closing(sqlite3.connect(copies[0])) as raw:
            assert raw.execute("PRAGMA user_version").fetchone()[0] == released
            assert raw.execute("SELECT count(*) FROM items").fetchone()[0] == 1
        # A backup from the older version is migrated while staged.
        store.restore(archive)
        assert store.get_item(item.id) == item
        store.erase_all()
        assert list(path.parent.glob("*.bak")) == []
    finally:
        store.close()


def test_failed_migration_keeps_the_old_version(
    path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    SqliteStore(path).close()
    released = migrations.MIGRATIONS
    broken = ("CREATE TABLE extra (id)", "NOT SQL")
    monkeypatch.setattr(migrations, "MIGRATIONS", [*released, broken])
    with pytest.raises(InvalidInputError):
        SqliteStore(path)
    monkeypatch.setattr(migrations, "MIGRATIONS", released)
    SqliteStore(path).close()


def test_erase_leaves_no_trace_in_the_files(store: Store, path: Path) -> None:
    marker = "zebra-crossing-marker"
    for n in range(200):
        bullet(store, f"{marker} {n}", evidence_note=marker)
    export(store, full_document(store))
    store.save_import(
        ImportDraft(filename=marker, format="pdf", source=[], profile=ProfileContent(name=marker))
    )
    store.erase_all()
    assert store.list_items(include_archived=True) == []
    assert store.list_documents(include_archived=True) == []
    for file in path.parent.iterdir():
        assert marker.encode() not in file.read_bytes(), file.name
    bullet(store, "Still works")
