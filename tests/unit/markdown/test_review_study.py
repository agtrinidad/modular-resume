"""Edited study parts keep their ids, hidden ones stay, and new claims are pointed out."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from education_cases import degree, part
from fastapi.testclient import TestClient
from hypothesis import given, settings
from hypothesis import strategies as st
from markdown_samples import document, exported, studies, text

from modular_resume.api.app import create_app
from modular_resume.api.cli import build_services
from modular_resume.api.services import Services
from modular_resume.documents.markdown_review import review_markdown
from modular_resume.schema import (
    DocItem,
    DocSection,
    Document,
    DocumentInput,
    EntryContent,
    LibraryItemInput,
    MarkdownChange,
    MarkdownReview,
    ResolvedDocument,
    ResolvedEntry,
    ResolvedSection,
    SectionKind,
    StudyPart,
)

PARTS = [
    part("major", "Economics"),
    part("minor", "Statistics"),
    part("minor", "Music"),
    part("gpa", "3.8/4.0"),
    part("coursework", "Ethics, Econometrics"),
]
MUSIC = PARTS[2].id


def placed(study: list[StudyPart], **fields: object) -> ResolvedDocument:
    entry = ResolvedEntry(
        item_id="e1", library_id="lib", content=degree("Bachelor of Arts", *study, **fields)
    )
    section = ResolvedSection(id="s", kind=SectionKind.entries, title="Education", entries=[entry])
    return document(sections=[section])


WHOLE = placed(PARTS)
SHOWN = placed([p for p in PARTS if p.id != MUSIC])


def reviewed(edit, current: ResolvedDocument = SHOWN, whole: ResolvedDocument = WHOLE) -> MarkdownReview:  # fmt: skip
    text, record = exported(SHOWN)
    changed = edit(text)
    assert changed != text
    return review_markdown(changed, record=record, current=current, with_hidden=whole)


def value(change: MarkdownChange) -> list[StudyPart]:
    assert change.field == "study" and isinstance(change.value, list)
    return [StudyPart.model_validate(x) for x in change.value]


def test_a_hidden_part_is_neither_missing_nor_deleted() -> None:
    text, record = exported(SHOWN)
    assert "Music" not in text
    for with_record in (record, None):
        review = review_markdown(text, record=with_record, current=SHOWN, with_hidden=WHOLE)
        assert (review.changes, review.unplaced, review.not_returned) == ([], [], [])


def test_an_edited_claim_keeps_its_id_and_the_hidden_part() -> None:
    (change,) = reviewed(lambda t: t.replace("Minor: Statistics", "Minor: Data Science")).changes
    assert [(p.id, p.text) for p in value(change)] == [
        (p.id, "Data Science" if p.text == "Statistics" else p.text) for p in PARTS
    ]
    assert change.is_fact and not change.preselected
    assert "Music" not in change.before + change.after
    assert change.before.split("\n")[1] == "Minor: Statistics"
    assert set(change.highlights) == {"Statistics", "Data", "Science"}


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("Major: Economics", "Major in progress: Economics"),
        ("Major: Economics", "Concentration: Economics"),
        ("GPA: 3.8/4.0", "GPA: 3.9/4.0"),
        ("GPA: 3.8/4.0", "GPA: Major GPA | 3.8/4.0"),
        ("GPA: 3.8/4.0", "GPA: 3.8/4.0\nHonors: cum laude"),
    ],
)
def test_claims_are_facts(before, after) -> None:
    review = reviewed(lambda t: t.replace(before, after))
    (change,) = review.changes
    assert change.is_fact and change.highlights and not change.preselected
    assert {p.id for p in PARTS} <= {p.id for p in value(change)} and not review.not_returned


def test_courses_are_no_claim() -> None:
    (change,) = reviewed(
        lambda t: t.replace("Ethics, Econometrics", "Econometrics, Ethics")
    ).changes
    assert not change.is_fact and [p.id for p in value(change)] == [p.id for p in PARTS]


@pytest.mark.parametrize(
    "line",
    [
        "Other study: graduated with highest honors",
        "Coursework: ethics",
        "Thesis: on bees",
        "Descriptor: with distinction",
        "Scope: the most selective class in the school",
        "Detail: graduated with highest honors",
    ],
)
def test_nothing_new_about_a_degree_is_ticked(line) -> None:
    (change,) = reviewed(lambda t: t.replace("GPA:", f"{line}\nGPA:")).changes
    assert not change.preselected and not change.is_fact


def test_new_words_in_place_of_a_part_are_not_ticked() -> None:
    doc = placed([part("other", "ran the debate club")])
    text, record = exported(doc)
    edited = text.replace("ran the debate club", "graduated with highest honors")
    (change,) = review_markdown(edited, record=record, current=doc).changes
    assert not change.preselected


def test_a_new_part_stands_where_it_came_back() -> None:
    (change,) = reviewed(
        lambda t: t.replace("GPA: 3.8/4.0", "GPA: 3.8/4.0\nThesis: Bus stops")
    ).changes
    assert [p.text for p in value(change)] == [
        "Economics", "Statistics", "Music", "3.8/4.0", "Bus stops", "Ethics, Econometrics",
    ]  # fmt: skip


def test_a_lost_part_is_reported_and_kept() -> None:
    review = reviewed(lambda t: t.replace("GPA: 3.8/4.0\n", ""))
    assert not review.changes
    assert review.not_returned == ["GPA: 3.8/4.0 in 'Bachelor of Arts, Moss University'"]
    review = reviewed(
        lambda t: t.replace("GPA: 3.8/4.0\n", "").replace("Statistics", "Data Science")
    )
    (change,) = review.changes
    assert PARTS[3].id in {p.id for p in value(change)} and len(review.not_returned) == 1


def test_another_order_is_only_mentioned() -> None:
    review = reviewed(
        lambda t: t.replace("Major: Economics\nMinor: Statistics", "Minor: Statistics\nMajor: Economics")
    )  # fmt: skip
    assert not review.changes and "order was not changed" in review.warnings[0]


def test_naming_the_hidden_part_is_answered() -> None:
    review = reviewed(lambda t: t.replace("GPA:", "Minor: Music\nGPA:"))
    assert not review.changes and "hidden in this document" in review.unplaced[0].reason
    review = reviewed(lambda t: t.replace("GPA:", "Minor: Statistics\nGPA:"))
    assert not review.changes and "more than once" in review.unplaced[0].reason


def test_a_part_hidden_or_edited_after_the_export_is_respected() -> None:
    text, record = exported(WHOLE)
    review = review_markdown(text, record=record, current=SHOWN, with_hidden=WHOLE)
    assert not review.changes and not review.unplaced and not review.warnings
    newer = [p.model_copy(update={"text": "3.9/4.0"}) if p.kind == "gpa" else p for p in PARTS]
    review = review_markdown(text, record=record, current=placed(newer))
    assert not review.changes
    review = review_markdown(
        text.replace("3.8/4.0", "4.0/4.0"), record=record, current=placed(newer)
    )
    assert review.changes[0].changed_since_export


@pytest.mark.parametrize(
    ("before", "after", "field", "proposed"),
    [
        ("Status: expected", "Status: completed", "status", "completed"),
        ("Status: expected", "Status: Not completed", "status", "not_completed"),
        ("Status: expected", "Status: expected\nUnfinished wording: Two years of [degree]",
         "unfinished_wording", "Two years of [degree]"),
    ],
)  # fmt: skip
def test_status_is_a_fact(before, after, field, proposed) -> None:
    doc = placed(PARTS, status="expected")
    text, record = exported(doc)
    review = review_markdown(text.replace(before, after), record=record, current=doc)
    (change,) = review.changes
    assert (change.field, change.value, change.is_fact, change.preselected) == (
        field, proposed, True, False,
    )  # fmt: skip


def test_an_unknown_or_missing_status_changes_nothing() -> None:
    doc = placed(PARTS, status="expected")
    text, record = exported(doc)
    odd = review_markdown(text.replace(": expected", ": soon"), record=record, current=doc)
    assert not odd.changes and "Use one of: completed, expected" in odd.unplaced[0].reason
    gone = review_markdown(text.replace("Status: expected\n", ""), record=record, current=doc)
    assert not gone.changes and gone.not_returned[0].startswith("Status of")


# Any parts, any of them hidden, any lines coming back


@settings(max_examples=300, deadline=None)
@given(studies(text), st.sets(st.integers(0, 2)), st.booleans())
def test_unchanged_parts_never_differ(study, hide, with_record) -> None:
    shown = placed([p for i, p in enumerate(study) if i not in hide])
    out, record = exported(shown)
    review = review_markdown(
        out, record=record if with_record else None, current=shown, with_hidden=placed(study)
    )
    assert (review.changes, review.unplaced, review.not_returned) == ([], [], [])


lines = st.lists(
    st.sampled_from(["Major", "Minor", "GPA", "Coursework in progress", "Honors"]).flatmap(
        lambda name: text.map(lambda t: f"{name}: {t}".replace("\n", " "))
    ),
    max_size=5,
)


@settings(max_examples=300, deadline=None)
@given(studies(text), st.sets(st.integers(0, 2)), lines)
def test_no_reply_can_drop_a_part(study, hide, came_back) -> None:
    hidden = {p.id for i, p in enumerate(study) if i in hide}
    shown = placed([p for p in study if p.id not in hidden])
    out, record = exported(shown)
    kept = [
        x for x in out.split("\n") if x.startswith(("#", "Category", "format", "export", "---"))
    ]
    review = review_markdown(
        "\n".join([*kept, *came_back]), record=record, current=shown, with_hidden=placed(study)
    )
    for change in review.changes:
        if change.field == "study":
            ids = [p.id for p in value(change)]
            assert len(ids) == len(set(ids)) and [x for x in ids if x in {p.id for p in study}] == [
                p.id for p in study
            ]
            assert {p.id: p for p in value(change) if p.id in hidden} == {
                p.id: p for p in study if p.id in hidden
            }


# Through the store and the address the interface calls


@pytest.fixture
def services(tmp_path: Path) -> Iterator[Services]:
    found = build_services(tmp_path)
    yield found
    found.store.close()


def test_update_everywhere_after_a_review_keeps_the_hidden_minor(services: Services) -> None:
    store = services.store
    item = store.create_item(LibraryItemInput(content=degree("Bachelor of Arts", *PARTS)))
    entry = DocItem(library_id=item.id, source_revision=item.revision, hidden_parts=[MUSIC])
    section = DocSection(kind=SectionKind.entries, title="Education", items=[entry])
    saved = store.create_document(DocumentInput(title="Main", sections=[section]))

    client = TestClient(create_app(services))
    draft = saved.model_dump(mode="json", include=set(DocumentInput.model_fields))
    body = {"document": draft, "document_id": saved.id, "markers": True}
    text = client.post("/api/drafts/markdown", json=body).json()["text"]
    assert "Music" not in text
    answer = client.post(
        f"/api/documents/{saved.id}/markdown-review",
        json={"text": text.replace("Minor: Statistics", "Minor: Data Science"), "document": draft},
    )
    (change,) = answer.json()["changes"]
    assert change["is_fact"]

    accepted = EntryContent.model_validate(
        {**item.content.model_dump(mode="json"), "study": change["value"]}
    )
    edited = entry.model_copy(
        update={"mode": "edited", "override": accepted, "facts_confirmed": True}
    )
    saved.sections[0].items = [edited]
    saved = store.save_document(Document.model_validate(saved.model_dump()))
    after = store.update_everywhere(saved.id, entry.id, saved.version)
    assert after.sections[0].items[0].hidden_parts == [MUSIC]
    kept = store.get_item(item.id).content
    assert isinstance(kept, EntryContent)
    assert [p.text for p in kept.study] == [
        "Economics", "Data Science", "Music", "3.8/4.0", "Ethics, Econometrics",
    ]  # fmt: skip
    shown = store.resolve(after).sections[0].entries[0].content.study
    assert MUSIC not in {p.id for p in shown} and len(shown) == 4
