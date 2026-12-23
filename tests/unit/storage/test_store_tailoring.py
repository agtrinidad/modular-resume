"""Directions, applications, versions, scores, jargon and remembered Markdown exports."""

import sqlite3
from collections.abc import Callable
from contextlib import closing
from pathlib import Path

import pytest
from storage_helpers import add, bullet, bullets_document, edit, entry, export, full_document, use
from test_store_backup import altered

from modular_resume.interfaces import ConflictError, InvalidInputError, NotFoundError, Store
from modular_resume.schema import (
    ApplicationInput,
    BulletContent,
    DirectionInput,
    DocSection,
    Document,
    DocumentInput,
    ExternalScore,
    JargonWord,
    MarkdownRecord,
    SectionKind,
    TextContent,
)
from modular_resume.storage import migrations
from modular_resume.storage.sqlite_store import SqliteStore


def lines(store: Store, document: Document) -> list[str]:
    resolved = store.resolve(document)
    return [b.text for s in resolved.sections for b in s.bullets] + [
        b.text for s in resolved.sections for e in s.entries for b in e.bullets
    ]


def record(store: Store, document: Document, export_id: str) -> MarkdownRecord:
    return MarkdownRecord(
        export_id=export_id, document_id=document.id, aliases={}, original=store.resolve(document)
    )


def test_direction_edits_need_the_current_version(store: Store) -> None:
    made = store.create_direction(DirectionInput(name="Transit analyst", key_terms=["GTFS"]))
    saved = store.update_direction(made.id, DirectionInput(name="Planner"), made.version)
    assert (saved.name, saved.version) == ("Planner", 2)
    with pytest.raises(ConflictError):
        store.update_direction(made.id, DirectionInput(name="Late"), made.version)
    assert store.list_directions() == [saved]


def test_deleting_an_aim_keeps_the_documents(store: Store) -> None:
    direction = store.create_direction(DirectionInput(name="Transit"))
    draft = bullets_document(use(bullet(store))).model_copy(update={"direction_id": direction.id})
    application, document = store.create_application(
        ApplicationInput(company="Moss Agency", direction_id=direction.id), draft
    )
    assert document is not None and document.application_id == application.id
    store.delete_direction(direction.id)
    assert store.get_application(application.id).direction_id is None
    assert store.get_document(document.id).direction_id is None
    store.delete_application(application.id)
    assert store.get_document(document.id).application_id is None
    with pytest.raises(NotFoundError):
        store.get_application(application.id)


def test_failed_document_leaves_no_application(store: Store) -> None:
    lost = use(bullet(store)).model_copy(update={"library_id": "gone"})
    with pytest.raises((InvalidInputError, NotFoundError)):
        store.create_application(ApplicationInput(company="Moss"), bullets_document(lost))
    assert store.list_applications() == []


def test_archived_applications_are_listed_on_request(store: Store) -> None:
    application, _ = store.create_application(ApplicationInput(company="Moss Agency"))
    store.archive_application(application.id)
    assert store.list_applications() == []
    assert [a.archived for a in store.list_applications(include_archived=True)] == [True]


def test_going_back_restores_the_words_of_that_day(store: Store) -> None:
    kept, reworded = bullet(store, "Kept"), bullet(store, "First wording")
    document = store.create_document(bullets_document(use(kept), use(reworded)))
    version = store.create_version(document.id, "Sent to Moss")
    edit(store, reworded, BulletContent(text="Second wording"))
    document = store.save_document(document.model_copy(update={"title": "Changed"}))
    with pytest.raises(ConflictError):
        store.restore_version(version.id, document.version - 1)
    back = store.restore_version(version.id, document.version)
    assert back.title == "Draft" and lines(store, back) == ["Kept", "First wording"]
    assert [i.mode for i in back.sections[0].items] == ["shared", "edited"]
    # The library keeps its newer text, and the state before going back is saved too.
    assert "Second wording" in str(store.get_item(reworded.id).content)
    newest = store.list_versions(document.id)[0]
    assert newest.name == "Before going back to Sent to Moss"
    again = store.restore_version(newest.id, back.version)
    assert lines(store, again) == ["Kept", "Second wording"]


def test_version_outlives_deleted_library_items(store: Store) -> None:
    document = full_document(store)
    before = store.resolve(document)
    version = store.create_version(document.id, "Full")
    empty = document.model_copy(update={"sections": [], "profile": None})
    document = store.save_document(empty)
    for item in [i for i in store.list_items() if i.parent_id] + [
        i for i in store.list_items() if not i.parent_id
    ]:
        store.delete_item(item.id)
    back = store.restore_version(version.id, document.version)
    after = store.resolve(back)
    assert after.profile == before.profile
    old, new = before.sections[0].entries[0], after.sections[0].entries[0]
    assert (old.content, old.bullets[0].text) == (new.content, new.bullets[0].text)
    child = store.get_item(back.sections[0].items[0].children[0].library_id)
    assert child.parent_id == back.sections[0].items[0].library_id


def test_version_content_does_not_follow_edits(store: Store) -> None:
    item = bullet(store, "Then")
    document = store.create_document(bullets_document(use(item)))
    version = store.create_version(document.id, "Then")
    edit(store, item, BulletContent(text="Now"))
    assert store.version_content(version.id)[1].sections[0].bullets[0].text == "Then"


def test_score_belongs_to_one_export(store: Store) -> None:
    document = full_document(store)
    first, second = export(store, document), export(store, document)
    scored = store.set_score(first.id, ExternalScore(score=84)).external_score
    assert scored is not None and scored.recorded_at is not None
    found = {s.id: s.external_score for s in store.list_snapshots(document.id)}
    assert found == {first.id: scored, second.id: None}
    assert store.set_score(first.id, None).external_score is None
    with pytest.raises(NotFoundError):
        store.set_score("gone", None)


def test_old_markdown_exports_are_forgotten(store: Store) -> None:
    document = full_document(store)
    for number in range(32):
        store.save_markdown_record(record(store, document, f"x{number}"))
    assert store.find_markdown_record("x1") is None
    assert store.find_markdown_record("x2") is not None
    assert store.find_markdown_record("never") is None


def tailored(store: Store) -> Callable[[Store], list[object]]:
    """Fills every table of this module and returns a way to read it all back."""
    summary = add(store, TextContent(text="Plans bus networks."))
    direction = store.create_direction(DirectionInput(name="Transit", summary_id=summary.id))
    document = full_document(store)
    application, _ = store.create_application(ApplicationInput(company="Moss Agency"))
    version = store.create_version(document.id, "Named")
    snapshot = export(store, document)
    store.set_score(snapshot.id, ExternalScore(score=84))
    store.save_jargon([JargonWord(word="synergy", instead="teamwork")])
    store.save_markdown_record(record(store, document, "x7k2m9"))
    return lambda s: [
        s.get_direction(direction.id),
        s.get_application(application.id),
        s.version_content(version.id),
        s.list_snapshots(document.id),
        s.list_jargon(),
        s.find_markdown_record("x7k2m9"),
    ]


def test_backup_carries_everything_and_erase_removes_it(store: Store, path: Path) -> None:
    read = tailored(store)
    before, archive = read(store), store.backup()
    store.erase_all()
    assert store.list_directions() == [] and store.list_jargon() == []
    with closing(sqlite3.connect(path)) as raw:
        for table in ("versions", "scores", "markdown_exports", "applications", "settings"):
            assert raw.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0, table
    store.restore(archive)
    assert read(store) == before


def test_first_release_library_is_upgraded(path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    released = migrations.MIGRATIONS
    monkeypatch.setattr(migrations, "MIGRATIONS", released[:1])
    old = SqliteStore(path)
    item = bullet(old)
    old.close()
    monkeypatch.setattr(migrations, "MIGRATIONS", released)
    store = SqliteStore(path)
    try:
        assert store.get_item(item.id) == item
        read = tailored(store)
        assert len(read(store)) == 6
    finally:
        store.close()


def highlight(store: Store) -> tuple[Document, str]:
    """A bullet printed away from its entry, with the entry's name beside it."""
    job = entry(store, "Moss Agency")
    item = bullet(store, parent_id=job.id)
    return store.create_document(bullets_document(use(item, show_origin=True))), job.id


def test_going_back_brings_back_a_deleted_employer(store: Store) -> None:
    document, job = highlight(store)
    before = store.resolve(document)
    version = store.create_version(document.id, "Full")
    document = store.save_document(document.model_copy(update={"sections": []}))
    store.delete_item(job)
    back = store.restore_version(version.id, document.version)
    assert store.resolve(back).sections[0].bullets[0].origin == "Moss Agency"
    assert store.resolve(back).sections[0].bullets[0].text == before.sections[0].bullets[0].text


def test_versions_saved_without_employers_still_load(store: Store, path: Path) -> None:
    document = store.create_document(bullets_document(use(bullet(store, "Kept"))))
    version = store.create_version(document.id, "Old form")
    with closing(sqlite3.connect(path)) as raw, raw:
        raw.execute("UPDATE versions SET contents = json_extract(contents, '$.contents')")
    assert lines(store, store.restore_version(version.id, document.version)) == ["Kept"]


def test_stale_form_cannot_bring_back_a_deleted_direction(store: Store) -> None:
    direction = store.create_direction(DirectionInput(name="Transit"))
    wanted = ApplicationInput(company="Moss", direction_id=direction.id)
    application, _ = store.create_application(wanted)
    store.delete_direction(direction.id)
    saved = store.update_application(
        application.id,
        ApplicationInput(company="Moss", direction_id=direction.id),
        application.version,
    )
    assert saved.direction_id is None


def test_deleted_text_leaves_the_markdown_records(store: Store) -> None:
    document = store.create_document(bullets_document(use(bullet(store, "Private"))))
    item = document.sections[0].items[0].library_id
    store.save_markdown_record(record(store, document, "x1"))
    store.save_document(document.model_copy(update={"sections": []}))
    store.delete_item(item)
    assert store.find_markdown_record("x1") is None


@pytest.mark.parametrize(
    "damage",
    [
        "UPDATE versions SET contents = '{}'",
        "UPDATE versions SET contents = '{\"contents\": {}}'",
        "UPDATE versions SET resolved = '[]'",
        "UPDATE markdown_exports SET body = json_set(body, '$.document_id', 'gone')",
        "UPDATE applications SET body = json_set(body, '$.company', '')",
        "UPDATE settings SET body = '[1]'",
    ],
)
def test_backup_with_damaged_rows_is_refused(store: Store, tmp_path: Path, damage: str) -> None:
    read = tailored(store)
    before = read(store)
    bad = altered(tmp_path, store.backup(), damage)
    with pytest.raises(InvalidInputError):
        store.restore(bad)
    assert read(store) == before


def test_going_back_relinks_a_bullet_whose_text_also_changed(store: Store) -> None:
    document, job = highlight(store)
    before = store.resolve(document).sections[0].bullets[0]
    version = store.create_version(document.id, "Full")
    document = store.save_document(document.model_copy(update={"sections": []}))
    store.delete_item(job)
    edit(store, store.get_item(before.library_id), BulletContent(text="Other"))
    back = store.restore_version(version.id, document.version)
    after = store.resolve(back).sections[0].bullets[0]
    assert (after.text, after.origin) == (before.text, "Moss Agency")


def test_going_back_leaves_a_standalone_bullet_unattached(store: Store) -> None:
    job, loose = entry(store, "Moss Agency"), bullet(store)
    placed = use(job)
    placed.children = [use(loose)]
    section = DocSection(kind=SectionKind.entries, title="Experience", items=[placed])
    document = store.create_document(DocumentInput(title="Main", sections=[section]))
    version = store.create_version(document.id, "Full")
    store.restore_version(version.id, document.version)
    assert store.get_item(loose.id).parent_id is None
