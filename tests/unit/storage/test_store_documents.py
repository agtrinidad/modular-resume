from concurrent.futures import ThreadPoolExecutor

import pytest
from storage_helpers import (
    add,
    bullet,
    bullets_document,
    edit,
    entry,
    export,
    full_document,
    use,
)

from modular_resume.interfaces import ConflictError, InvalidInputError, NotFoundError, Store
from modular_resume.schema import (
    BulletContent,
    Dismissal,
    DocumentInput,
    FormatPreset,
    Phrasing,
    ProfileContent,
    TextContent,
)
from modular_resume.schema.document import DocSection, SectionKind


def texts(store: Store, document: DocumentInput) -> list[str]:
    return [b.text for s in store.resolve(document).sections for b in s.bullets]


def test_shared_follows_library_and_edited_does_not(store: Store) -> None:
    item = bullet(store, "Old")
    edited = use(item, mode="edited", override=BulletContent(text="Mine"))
    document = store.create_document(bullets_document(use(item), edited))
    edit(store, item, BulletContent(text="New"))
    assert texts(store, document) == ["New", "Mine"]
    shared, own = store.item_statuses(document)
    assert (shared.mode, shared.shared_changed, shared.used_in) == ("shared", False, 1)
    assert (own.mode, own.shared_changed) == ("edited", True)


def test_reloaded_shared_item_reports_the_revision_it_shows(store: Store) -> None:
    item = bullet(store, "Old")
    document = store.create_document(bullets_document(use(item)))
    edit(store, item, BulletContent(text="New"))
    assert store.get_document(document.id).sections[0].items[0].source_revision == 2


def test_phrasing_picks_the_wording_and_others_stay_private(store: Store) -> None:
    other = Phrasing(text="For policy roles")
    item = add(store, BulletContent(text="Main", phrasings=[other, Phrasing(text="Secret")]))
    draft = bullets_document(use(item, phrasing_id=other.id), use(item, phrasing_id="gone"))
    assert texts(store, draft) == ["For policy roles", "Main"]
    assert "Secret" not in store.resolve(draft).model_dump_json()


def test_resolve_drops_hidden_and_private_content(store: Store) -> None:
    kept = bullet(store, "Kept", tags=["PRIVATE-TAG"], evidence_note="PRIVATE-NOTE")
    gone = bullet(store, "HIDDEN-ITEM")
    draft = bullets_document(use(kept), use(gone, visible=False))
    draft.sections.append(
        DocSection(kind=SectionKind.bullets, title="HIDDEN-SECTION", visible=False)
    )
    dumped = store.resolve(draft).model_dump_json()
    assert "Kept" in dumped
    assert "PRIVATE" not in dumped and "HIDDEN" not in dumped


def test_hidden_profile_and_children_are_dropped(store: Store) -> None:
    document = full_document(store)
    assert document.profile is not None
    document.profile.visible = False
    document.sections[0].items[0].children[0].visible = False
    resolved = store.resolve(document)
    assert resolved.profile is None
    assert resolved.sections[0].entries[0].bullets == []


def test_origin_comes_from_the_parent_entry(store: Store) -> None:
    item = bullet(store, parent_id=entry(store, "Fernhill Trust").id)
    loose = bullet(store, "Loose")
    draft = bullets_document(use(item, show_origin=True), use(item), use(loose, show_origin=True))
    assert [b.origin for b in store.resolve(draft).sections[0].bullets] == [
        "Fernhill Trust",
        "",
        "",
    ]


def test_stale_version_conflicts(store: Store) -> None:
    document = store.create_document(bullets_document(use(bullet(store))))
    saved = store.save_document(document.model_copy(update={"title": "Second"}))
    assert (saved.version, saved.title) == (2, "Second")
    with pytest.raises(ConflictError):
        store.save_document(document.model_copy(update={"title": "Stale"}))
    assert store.get_document(document.id).title == "Second"


def test_concurrent_saves_accept_exactly_one(store: Store) -> None:
    document = store.create_document(bullets_document())

    def attempt(n: int) -> bool:
        try:
            store.save_document(document.model_copy(update={"title": str(n)}))
        except ConflictError:
            return False
        return True

    with ThreadPoolExecutor(8) as pool:
        assert list(pool.map(attempt, range(30))).count(True) == 1


def test_unknown_or_mismatched_library_items_are_rejected(store: Store) -> None:
    item = bullet(store)
    text = add(store, TextContent(text="A summary"))
    unknown = bullets_document(use(item).model_copy(update={"library_id": "missing"}))
    for draft in (
        unknown,
        bullets_document(use(text)),
        bullets_document(use(item, children=[use(item)])),
    ):
        with pytest.raises(InvalidInputError):
            store.create_document(draft)
    with pytest.raises(InvalidInputError):
        store.resolve(unknown)
    assert store.list_documents() == []


@pytest.mark.parametrize("override", [None, TextContent(text="Wrong kind")])
def test_edited_item_needs_a_matching_override(store: Store, override: TextContent | None) -> None:
    placed = use(bullet(store), mode="edited", override=override)
    with pytest.raises(InvalidInputError):
        store.create_document(bullets_document(placed))


def test_edited_item_needs_a_real_source_revision(store: Store) -> None:
    placed = use(bullet(store), mode="edited", override=BulletContent(text="x"), source_revision=9)
    with pytest.raises(InvalidInputError):
        store.create_document(bullets_document(placed))


def test_fact_changes_need_confirmation(store: Store) -> None:
    document = full_document(store)
    placed = document.sections[0].items[0]
    content = store.get_item(placed.library_id).content
    placed.mode = "edited"
    placed.override = content.model_copy(update={"location": "Leeds"})
    document = store.save_document(document)
    placed = document.sections[0].items[0]
    placed.override = content.model_copy(update={"title": "Director"})
    with pytest.raises(InvalidInputError, match="title of Fernhill Trust"):
        store.save_document(document)
    placed.facts_confirmed = True
    assert store.save_document(document).version == 3


def test_update_everywhere_updates_other_documents(store: Store) -> None:
    item = bullet(store, "Old")
    other = store.create_document(bullets_document(use(item)))
    placed = use(item, mode="edited", override=BulletContent(text="Better"))
    document = store.create_document(bullets_document(placed))
    result = store.update_everywhere(document.id, placed.id, 1)
    after = result.sections[0].items[0]
    assert (after.mode, after.override, after.source_revision, result.version) == (
        "shared",
        None,
        2,
        2,
    )
    assert texts(store, store.get_document(other.id)) == ["Better"]
    with pytest.raises(InvalidInputError):
        store.update_everywhere(document.id, placed.id, 2)
    with pytest.raises(NotFoundError):
        store.update_everywhere(document.id, "missing", 2)


def test_update_everywhere_refuses_a_stale_tab(store: Store) -> None:
    item = bullet(store, "Old")
    placed = use(item, mode="edited", override=BulletContent(text="First tab"))
    document = store.create_document(bullets_document(placed))
    document.sections[0].items[0].override = BulletContent(text="Second tab")
    store.save_document(document)
    with pytest.raises(ConflictError):
        store.update_everywhere(document.id, placed.id, 1)
    assert store.get_item(item.id).content == BulletContent(text="Old")


def test_usage_says_which_documents_keep_their_own_text(store: Store) -> None:
    item = bullet(store)
    own = use(item, mode="edited", override=BulletContent(text="Mine"))
    edited = store.create_document(bullets_document(own))
    shared = store.create_document(bullets_document(use(item)))
    both = store.create_document(
        bullets_document(use(item), own.model_copy(update={"id": "another"}))
    )
    kept = {use.id: use.keeps_own_text for use in store.usage(item.id)}
    assert kept == {edited.id: True, shared.id: False, both.id: False}


def test_blank_lines_are_not_printed(store: Store) -> None:
    blank = use(bullet(store), mode="edited", override=BulletContent(text=" "))
    document = store.create_document(bullets_document(blank, use(bullet(store, "Kept"))))
    assert texts(store, document) == ["Kept"]


def test_update_everywhere_keeps_other_phrasings(store: Store) -> None:
    one, two = Phrasing(text="One"), Phrasing(text="Two")
    item = add(store, BulletContent(text="Main", phrasings=[one, two]))
    placed = use(item, mode="edited", override=BulletContent(text="New main"))
    document = store.create_document(bullets_document(placed))
    # Added to the library after this copy was edited.
    three = Phrasing(text="Three")
    edit(store, item, BulletContent(text="Main", phrasings=[one, two, three]))
    store.update_everywhere(document.id, placed.id, 1)
    assert store.get_item(item.id).content == BulletContent(
        text="New main", phrasings=[one, two, three]
    )


def test_editing_a_selected_phrasing_changes_only_that_one(store: Store) -> None:
    one, two = Phrasing(text="One"), Phrasing(text="Two")
    item = add(store, BulletContent(text="Main", phrasings=[one, two]))
    changed = one.model_copy(update={"text": "One, better"})
    override = BulletContent(text="Main", phrasings=[changed, two])
    placed = use(item, mode="edited", override=override, phrasing_id=one.id)
    document = store.create_document(bullets_document(placed))
    assert texts(store, document) == ["One, better"]
    after = store.update_everywhere(document.id, placed.id, 1)
    assert texts(store, after) == ["One, better"]
    assert store.get_item(item.id).content == BulletContent(text="Main", phrasings=[changed, two])


def test_a_selected_phrasing_prints_after_the_main_text_was_edited(store: Store) -> None:
    one = Phrasing(text="One")
    item = add(store, BulletContent(text="Main", phrasings=[one]))
    override = BulletContent(text="New main", phrasings=[one])
    placed = use(item, mode="edited", override=override, phrasing_id=one.id)
    document = store.create_document(bullets_document(placed))
    assert texts(store, document) == ["One"]
    after = store.update_everywhere(document.id, placed.id, 1)
    assert texts(store, after) == ["One"]
    assert store.get_item(item.id).content == override


def test_changed_since_export(store: Store) -> None:
    item = bullet(store, "Old")
    document = store.create_document(bullets_document(use(item)))
    assert not store.list_documents()[0].changed_since_export
    export(store, document)
    store.save_document(document.model_copy(update={"title": "Renamed privately"}))
    summary = store.list_documents()[0]
    assert summary.last_exported_at is not None and not summary.changed_since_export
    changed = edit(store, item, BulletContent(text="New"))
    assert store.list_documents()[0].changed_since_export
    edit(store, changed, BulletContent(text="Old"))
    assert not store.list_documents()[0].changed_since_export


def test_snapshots_round_trip_and_leave_with_the_document(store: Store) -> None:
    document = full_document(store)
    first, second = export(store, document), export(store, document, b"other template")
    assert [s.id for s in store.list_snapshots(document.id)] == [second.id, first.id]
    assert store.snapshot_file(first.id) == (first, b"%PDF fake")
    source, template = store.snapshot_source(second.id)
    assert "Fernhill Trust" in source and template == b"other template"
    store.delete_document(document.id)
    for call in (store.snapshot_file, store.snapshot_source):
        with pytest.raises(NotFoundError):
            call(first.id)


def test_duplicate_and_archive(store: Store) -> None:
    document = full_document(store)
    copy = store.duplicate_document(document.id, "Copy")
    assert copy.id != document.id and (copy.title, copy.version) == ("Copy", 1)
    assert store.resolve(copy).sections == store.resolve(document).sections
    store.archive_document(document.id)
    assert [d.id for d in store.list_documents()] == [copy.id]
    assert len(store.list_documents(include_archived=True)) == 2


def test_missing_document(store: Store) -> None:
    for call in (store.get_document, store.delete_document, store.archive_document):
        with pytest.raises(NotFoundError):
            call("missing")


def test_presets(store: Store) -> None:
    preset = store.save_preset(FormatPreset(name="Campus"))
    store.save_preset(preset.model_copy(update={"name": "Campus 2"}))
    assert [p.name for p in store.list_presets()] == ["Campus 2"]
    store.delete_preset(preset.id)
    with pytest.raises(NotFoundError):
        store.delete_preset(preset.id)


def test_dismissals(store: Store) -> None:
    document = store.create_document(bullets_document())
    whole = Dismissal(document_id=document.id, rule_id="gap")
    one = Dismissal(document_id=document.id, rule_id="gap", item_id="a", reason="Fine")
    for dismissal in (whole, one, one):
        store.add_dismissal(dismissal)
    assert store.list_dismissals(document.id) == [whole, one]
    store.remove_dismissal(whole)
    assert store.list_dismissals(document.id) == [one]
    with pytest.raises(NotFoundError):
        store.add_dismissal(Dismissal(document_id="missing", rule_id="gap"))


def test_profile_only_document(store: Store) -> None:
    profile = add(store, ProfileContent(name="Rowan Lind"))
    resolved = store.resolve(DocumentInput(title="t", profile=use(profile)))
    assert resolved.profile == ProfileContent(name="Rowan Lind")
