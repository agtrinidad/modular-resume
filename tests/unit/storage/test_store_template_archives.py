import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from storage_helpers import export, full_document

from modular_resume.interfaces import InvalidInputError, Store

TEMPLATE = b"template and fonts" * 1000


def archives(path: Path) -> int:
    with closing(sqlite3.connect(path)) as raw:
        return int(raw.execute("SELECT count(*) FROM template_archives").fetchone()[0])


def test_identical_archives_are_stored_once(store: Store, path: Path) -> None:
    document = full_document(store)
    snapshots = [export(store, document, TEMPLATE) for _ in range(20)]
    assert archives(path) == 1
    backup = store.backup()
    store.delete_document(document.id)
    assert archives(path) == 0
    store.restore(backup)
    assert archives(path) == 1
    assert all(store.snapshot_source(s.id)[1] == TEMPLATE for s in snapshots)
    store.erase_all()
    assert archives(path) == 0


def test_archive_stays_while_another_document_uses_it(store: Store, path: Path) -> None:
    first, second = full_document(store), full_document(store)
    export(store, first, TEMPLATE)
    kept = export(store, second, TEMPLATE)
    store.delete_document(first.id)
    assert archives(path) == 1
    assert store.snapshot_source(kept.id)[1] == TEMPLATE


def test_damaged_archive_is_refused_on_read(store: Store, path: Path) -> None:
    snapshot = export(store, full_document(store), TEMPLATE)
    with closing(sqlite3.connect(path)) as raw, raw:
        raw.execute("UPDATE template_archives SET data = x'00'")
    with pytest.raises(InvalidInputError, match="damaged"):
        store.snapshot_source(snapshot.id)
    assert store.snapshot_file(snapshot.id)[1] == b"%PDF fake"
