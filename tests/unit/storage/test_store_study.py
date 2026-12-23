"""Study parts in documents: hiding, confirming, re-importing and old exports."""

import json

import pytest
from storage_helpers import add, export, use

from modular_resume.interfaces import InvalidInputError, Store
from modular_resume.schema import (
    DocItem,
    DocSection,
    Document,
    DocumentInput,
    EntryContent,
    EntryStatus,
    LibraryItem,
    RenderInput,
    SectionKind,
    StudyKind,
    StudyPart,
)
from modular_resume.storage._content import printed_content, printed_key


def degree(store: Store) -> LibraryItem:
    study = [
        StudyPart(kind=StudyKind.minor, text="Statistics"),
        StudyPart(kind=StudyKind.gpa, text="3.8/4.0"),
    ]
    return add(store, EntryContent(organization="Lakeshore", title="BA Economics", study=study))


def place(store: Store, item: DocItem) -> Document:
    section = DocSection(kind=SectionKind.entries, title="Education", items=[item])
    return store.create_document(DocumentInput(title="Main", sections=[section]))


def minor_of(item: LibraryItem) -> str:
    assert isinstance(item.content, EntryContent)
    return item.content.study[0].id


def test_hidden_part_leaves_the_page_but_not_the_library(store: Store) -> None:
    item = degree(store)
    document = place(store, use(item, hidden_parts=[minor_of(item), "gone"]))
    entry = store.resolve(document).sections[0].entries[0]
    assert entry.printed.lines == ["GPA: 3.8/4.0"]
    assert [p.kind for p in entry.content.study] == [StudyKind.gpa]
    assert store.get_item(item.id) == item
    placed = document.sections[0].items[0]
    assert placed.mode == "shared" and placed.hidden_parts == [minor_of(item), "gone"]


@pytest.mark.parametrize("change", ["status", "study"])
def test_a_new_claim_needs_confirming(store: Store, change: str) -> None:
    item = degree(store)
    assert isinstance(item.content, EntryContent)
    new = item.content.model_copy(deep=True)
    if change == "status":
        new.status = EntryStatus.completed
    else:
        new.study[0].kind = StudyKind.major
    placed = use(item, mode="edited", override=new)
    with pytest.raises(InvalidInputError, match="Confirm"):
        place(store, placed)
    placed.facts_confirmed = True
    place(store, placed)


def test_update_everywhere_keeps_a_part_hidden_here(store: Store) -> None:
    item = degree(store)
    assert isinstance(item.content, EntryContent)
    new = item.content.model_copy(update={"location": "Erie, PA"})
    document = place(store, use(item, mode="edited", override=new, hidden_parts=[minor_of(item)]))
    placed = document.sections[0].items[0]
    after = store.update_everywhere(document.id, placed.id, document.version)
    assert after.sections[0].items[0].hidden_parts == [minor_of(item)]
    saved = store.get_item(item.id).content
    assert isinstance(saved, EntryContent) and len(saved.study) == 2


def test_restoring_a_version_brings_back_what_it_hid(store: Store) -> None:
    item = degree(store)
    document = place(store, use(item, hidden_parts=[minor_of(item)]))
    version = store.create_version(document.id, "Short")
    document.sections[0].items[0].hidden_parts = []
    document = store.save_document(document)
    back = store.restore_version(version.id, document.version)
    assert store.resolve(back).sections[0].entries[0].printed.lines == ["GPA: 3.8/4.0"]


def test_new_ids_do_not_make_a_degree_new() -> None:
    one, two = (
        EntryContent(study=[StudyPart(kind=StudyKind.minor, text="Music")]) for _ in range(2)
    )
    assert one.study[0].id != two.study[0].id
    assert printed_key(one) == printed_key(two)


def test_exports_from_before_study_parts_are_unchanged(store: Store) -> None:
    item = add(store, EntryContent(organization="Lakeshore", title="BA", details=["GPA: 3.8"]))
    document = place(store, use(item))
    export(store, document)
    now = store.resolve(document)
    old = json.loads(now.model_dump_json())
    for section in old["sections"]:
        del section["title_first"], section["condensed_location"]
        for entry in section["entries"]:
            del entry["printed"]
            for field in ("study", "status", "unfinished_wording"):
                del entry["content"][field]
    for field in ("location_place", "study_style"):
        del old["layout"][field]
    saved = RenderInput.model_validate({"document": old, "timestamp": 0}).document
    assert printed_content(saved) == printed_content(now)
    done = now.model_copy(deep=True)
    done.sections[0].entries[0].content.status = EntryStatus.completed
    assert printed_content(done) == printed_content(now)


def test_words_for_leaving_early_are_not_shared_once_the_status_changes(store: Store) -> None:
    private = "Left after an illness"
    content = EntryContent(title="BA", status=EntryStatus.completed, unfinished_wording=private)
    document = place(store, use(add(store, content)))
    assert private not in store.resolve(document).model_dump_json()
    content.status = EntryStatus.not_completed
    assert private in store.resolve(place(store, use(add(store, content)))).model_dump_json()
