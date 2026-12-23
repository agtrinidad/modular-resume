from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from storage_helpers import add, bullet, bullets_document, edit, entry, use

from modular_resume.interfaces import ConflictError, InvalidInputError, NotFoundError, Store
from modular_resume.schema import BulletContent, LibraryItemInput, TextContent
from modular_resume.storage.sqlite_store import SqliteStore


def test_only_content_changes_add_a_revision(store: Store) -> None:
    job = entry(store)
    item = bullet(store)
    same = store.update_item(
        item.id,
        LibraryItemInput(
            content=item.content, parent_id=job.id, tags=["ops"], evidence_note="See report"
        ),
        1,
    )
    assert (same.revision, same.tags, same.evidence_note, same.parent_id) == (
        1,
        ["ops"],
        "See report",
        job.id,
    )
    changed = edit(store, same, BulletContent(text="Planned 14 bus routes"))
    assert changed.revision == 2
    texts = [r.content.text for r in store.revisions(item.id)]  # type: ignore[union-attr]
    assert texts == ["Planned 12 bus routes", "Planned 14 bus routes"]


def test_stale_revision_conflicts(store: Store) -> None:
    item = bullet(store)
    edit(store, item, BulletContent(text="New"))
    with pytest.raises(ConflictError):
        edit(store, item, BulletContent(text="Lost update"))
    assert store.get_item(item.id).content == BulletContent(text="New")


def test_kind_cannot_change(store: Store) -> None:
    with pytest.raises(InvalidInputError):
        edit(store, bullet(store), TextContent(text="A summary"))


def test_parent_must_be_an_entry(store: Store) -> None:
    other = bullet(store)
    for parent_id in (other.id, "missing"):
        with pytest.raises(InvalidInputError):
            bullet(store, parent_id=parent_id)
    with pytest.raises(InvalidInputError):
        add(store, TextContent(text="x"), parent_id=entry(store).id)


def test_archived_items_are_hidden_by_default(store: Store) -> None:
    item = bullet(store)
    assert store.archive_item(item.id).archived
    assert store.list_items() == []
    assert [i.id for i in store.list_items(include_archived=True)] == [item.id]
    assert not store.archive_item(item.id, False).archived


def test_delete_is_refused_while_used(store: Store) -> None:
    item = bullet(store)
    # Hidden items still count: the user can show them again.
    document = store.create_document(bullets_document(use(item, visible=False)))
    assert [d.id for d in store.usage(item.id)] == [document.id]
    with pytest.raises(InvalidInputError, match="1 document"):
        store.delete_item(item.id)
    store.delete_document(document.id)
    store.delete_item(item.id)
    with pytest.raises(NotFoundError):
        store.get_item(item.id)


def test_entry_delete_is_refused_while_its_bullets_are_used(store: Store) -> None:
    job = entry(store)
    item = bullet(store, parent_id=job.id)
    document = store.create_document(bullets_document(use(item, show_origin=True)))
    with pytest.raises(InvalidInputError):
        store.delete_item(job.id)
    store.delete_document(document.id)
    store.delete_item(job.id)
    assert store.get_item(item.id).parent_id is None


@pytest.mark.parametrize("name", ["get_item", "archive_item", "delete_item", "revisions", "usage"])
def test_missing_item(store: Store, name: str) -> None:
    with pytest.raises(NotFoundError):
        getattr(store, name)("missing")


def test_concurrent_updates_never_lose_one(store: Store) -> None:
    item = bullet(store, "0")

    def attempt(n: int) -> bool:
        try:
            edit(store, item, BulletContent(text=f"version {n}"))
        except ConflictError:
            return False
        return True

    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(attempt, range(40)))
    assert results.count(True) == 1
    assert store.get_item(item.id).revision == 2


def test_concurrent_creates_and_reads(store: Store) -> None:
    def work(n: int) -> int:
        bullet(store, f"Bullet {n}")
        return len(store.list_items())

    with ThreadPoolExecutor(8) as pool:
        assert max(pool.map(work, range(60))) == 60


def test_two_open_copies_share_one_file(store: Store, path: Path) -> None:
    second = SqliteStore(path)
    try:

        def work(n: int) -> None:
            bullet(store if n % 2 else second, f"Bullet {n}")

        with ThreadPoolExecutor(6) as pool:
            list(pool.map(work, range(40)))
        assert len(second.list_items()) == 40
    finally:
        second.close()
