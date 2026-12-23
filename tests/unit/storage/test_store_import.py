from pathlib import Path

import pytest

from modular_resume.interfaces import NotFoundError, Store
from modular_resume.schema import (
    EntryContent,
    ImportDraft,
    ImportEntry,
    ImportSection,
    ProfileContent,
    SectionKind,
    SkillContent,
    new_id,
)
from modular_resume.storage._content import printed_content

SAMPLE = Path(__file__).parents[3] / "fixtures" / "sample" / "import-draft.json"


def draft(*sections: ImportSection, name: str = "Rowan Lind") -> ImportDraft:
    return ImportDraft(
        filename="a.pdf",
        format="pdf",
        source=[],
        profile=ProfileContent(name=name),
        sections=list(sections),
    )


def test_sample_becomes_a_document(store: Store) -> None:
    sample = ImportDraft.model_validate_json(SAMPLE.read_text(encoding="utf-8"))
    document = store.commit_import(store.save_import(sample), "Sample resume")
    resolved = store.resolve(document)
    assert [s.title for s in resolved.sections] == [s.title for s in sample.sections]
    jobs = resolved.sections[1].entries
    assert [b.text for b in jobs[0].bullets] == sample.sections[1].entries[0].bullets
    assert store.get_item(jobs[0].bullets[0].library_id).parent_id == jobs[0].library_id


def test_commit_removes_the_draft_and_reuses_the_profile(store: Store) -> None:
    first = store.save_import(draft())
    assert store.get_import(first.id) == first
    one = store.commit_import(first, "One")
    with pytest.raises(NotFoundError):
        store.get_import(first.id)
    with pytest.raises(NotFoundError):
        store.commit_import(first, "One again")
    assert len(store.list_documents()) == 1
    two = store.commit_import(store.save_import(draft()), "Two")
    three = store.commit_import(store.save_import(draft(name="Someone Else")), "Three")
    assert one.profile and two.profile and three.profile
    assert one.profile.library_id == two.profile.library_id != three.profile.library_id


def test_importing_again_reuses_what_the_library_has(store: Store) -> None:
    def sample() -> ImportDraft:
        read = ImportDraft.model_validate_json(SAMPLE.read_text(encoding="utf-8"))
        return store.save_import(read.model_copy(update={"id": new_id()}))

    one = store.commit_import(sample(), "One")
    count = len(store.list_items())
    two = store.commit_import(sample(), "Two")
    assert len(store.list_items()) == count
    assert printed_content(store.resolve(two)) == printed_content(store.resolve(one))
    # An archived item stays archived, so its text is added as a new one.
    store.archive_item(one.sections[0].items[0].library_id)
    store.commit_import(sample(), "Three")
    assert len(store.list_items()) == count


def test_mixed_sections_lose_nothing(store: Store) -> None:
    mixed = ImportSection(
        title="Experience",
        kind=SectionKind.entries,
        texts=["Loose line", "  "],
        entries=[ImportEntry(content=EntryContent(title="Analyst"), bullets=["Did it", ""])],
        skills=[SkillContent(items=["SQL"])],
    )
    loose = ImportSection(title="Highlights", kind=SectionKind.bullets, texts=["A bullet"])
    empty = ImportSection(title="Awards", kind=SectionKind.text)
    document = store.commit_import(store.save_import(draft(mixed, loose, empty)), "Mixed")
    assert [(s.title, s.kind.value, len(s.items)) for s in document.sections] == [
        ("Experience", "entries", 1),
        ("", "text", 1),
        ("", "skills", 1),
        ("Highlights", "bullets", 1),
        ("Awards", "text", 0),
    ]


def test_failed_commit_creates_nothing(store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    saved = store.save_import(
        draft(ImportSection(title="A", kind=SectionKind.bullets, texts=["One"]))
    )
    from modular_resume.storage import sqlite_store

    def fail(*_: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(sqlite_store, "_index_items", fail)
    with pytest.raises(OSError):
        store.commit_import(saved, "Title")
    assert store.list_items() == [] and store.list_documents() == []
    assert store.get_import(saved.id) == saved


def test_discard(store: Store) -> None:
    saved = store.save_import(draft())
    store.discard_import(saved.id)
    with pytest.raises(NotFoundError):
        store.discard_import(saved.id)
