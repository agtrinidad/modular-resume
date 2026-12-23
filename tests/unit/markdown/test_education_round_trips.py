"""Degrees leave as Markdown or JSON and come back the same."""

from __future__ import annotations

import json

import pytest
from education_cases import CASES
from markdown_samples import bullet, document, exported

from modular_resume.documents.markdown_review import review_markdown
from modular_resume.exporters.json_export import from_json, to_json, to_json_resume
from modular_resume.exporters.markdown import PLUGIN as MARKDOWN_OUT
from modular_resume.importers._structure import assigned_lines
from modular_resume.importers.json_resume import PLUGIN as JSON_IN
from modular_resume.importers.markdown import PLUGIN as MARKDOWN_IN
from modular_resume.schema import (
    EntryContent,
    ImportDraft,
    ImportEntry,
    ResolvedDocument,
    ResolvedEntry,
    ResolvedSection,
    SectionKind,
)
from modular_resume.storage.sqlite_store import SqliteStore


def resolved(*contents: EntryContent, **section: object) -> ResolvedDocument:
    entries = [
        ResolvedEntry(item_id=f"e{i}", library_id="lib", content=c, bullets=[bullet(f"b{i}", "Ran")])
        for i, c in enumerate(contents)
    ]  # fmt: skip
    made = ResolvedSection.model_validate(
        {"id": "edu", "kind": SectionKind.entries, "title": "Education", "entries": entries, **section}
    )  # fmt: skip
    return document(sections=[made])


def words(content: EntryContent) -> dict:
    return content.model_dump(exclude={"study": {"__all__": {"id"}}})


def unassigned(draft: ImportDraft) -> list[str]:
    texts = {x.number: x.text for x in draft.source}
    return [texts[n] for n in draft.unassigned if not texts[n].startswith("$schema")]


def back(draft: ImportDraft) -> list[dict]:
    assert unassigned(draft) == [] and not [w for w in draft.warnings if "name" not in w]
    return [words(e.content) for s in draft.sections for e in s.entries]


@pytest.mark.parametrize("case", CASES)
def test_markdown(case) -> None:
    doc = resolved(CASES[case])
    text = MARKDOWN_OUT.export(doc, "x").data
    assert back(MARKDOWN_IN.parse("x.md", text)) == [words(CASES[case])]
    marked, record = exported(doc)
    review = review_markdown(marked, record=record, current=doc)
    assert (review.changes, review.unplaced, review.not_returned) == ([], [], [])
    assert not review.warnings


@pytest.mark.parametrize("case", CASES)
def test_own_json_is_exact(case) -> None:
    doc = resolved(CASES[case])
    assert from_json(to_json(doc)) == doc.model_copy(update={"title": ""})


@pytest.mark.parametrize("case", CASES)
def test_json_resume(case) -> None:
    text = json.dumps(to_json_resume(resolved(CASES[case])))
    draft = JSON_IN.parse("x.json", text.encode())
    assert back(draft) == [words(CASES[case])]
    assert draft.sections[0].entries[0].bullets == ["Ran"]
    assert not draft.sections[0].entries[0].uncertain_fields
    assert not any(p.id in text for p in CASES[case].study)


def test_all_together_twice() -> None:
    doc = resolved(*CASES.values())
    everything = [words(c) for c in CASES.values()]
    assert back(MARKDOWN_IN.parse("x.md", MARKDOWN_OUT.export(doc, "x").data)) == everything
    assert back(JSON_IN.parse("x.json", json.dumps(to_json_resume(doc)).encode())) == everything


def test_layout_does_not_change_the_markdown() -> None:
    plain = resolved(*CASES.values())
    short = resolved(*CASES.values(), condensed=True, condensed_location=True, title_first=True)
    short.layout.study_style = "compact"
    one, two = (exported(d, markers=False)[0].split("---\n", 2)[2] for d in (plain, short))
    assert one == two


def test_markdown_reads_well() -> None:
    text, _ = exported(resolved(CASES["own label"], CASES["left early"]), markers=False)
    assert (
        "### Master of Public Policy | Moss University\n\n"
        "Category: education\nDescriptor: STEM designated\n"
        "Concentration: Track | Data Analytics\nConcentration: Housing \\| Transit\n"
    ) in text
    assert (
        "Dates: 2018 to 2020\nStatus: not completed\n"
        "Unfinished wording: Studies toward \\[degree\\] (left for industry)\n"
        "Major: Labor Economics\n"
    ) in text


def test_unknown_status_is_left_for_the_user() -> None:
    text, _ = exported(resolved(CASES["expected"]), markers=False)
    draft = MARKDOWN_IN.parse("x.md", text.replace("Status: expected", "Status: soon").encode())
    entry = draft.sections[0].entries[0]
    assert entry.content.status == "not_stated" and entry.uncertain_fields == ["status"]
    assert unassigned(draft) == ["Status: soon"]


# JSON Resume


def test_usual_fields_are_the_standard_ones() -> None:
    def row(case: str) -> dict:
        return to_json_resume(resolved(CASES[case]))["education"][0]

    double = row("double major")
    assert (double["studyType"], double["area"], double["score"]) == (
        "Bachelor of Arts", "Economics; History and Physics", "3.8/4.0",
    )  # fmt: skip
    assert "courses" not in row("two minors")  # a minor is no course
    assert row("two minors")["score"] == "3.77/4.33"
    assert row("courses under way")["courses"] == [
        "Econometrics, Ethics", "Machine Learning (in progress)",
    ]  # fmt: skip
    # Other programs never see a degree that was not earned as if it were.
    assert row("left early")["studyType"].startswith("Studies toward Doctor")


def education(**fields: object) -> EntryContent:
    return EntryContent.model_validate({"category": "education", "title": "BA", **fields})


def read_row(row: dict) -> ImportEntry:
    draft = JSON_IN.parse("x.json", json.dumps({"education": [row]}).encode())
    return draft.sections[0].entries[0]


def test_an_expected_degree_says_so_to_other_programs() -> None:
    def study_type(**fields: object) -> str:
        return to_json_resume(resolved(education(**fields)))["education"][0]["studyType"]

    assert study_type(status="expected") == "BA (expected)"
    assert study_type(status="expected", descriptor="STEM") == "BA (STEM) (expected)"
    assert study_type(status="expected", title="") == "(expected)"
    assert study_type(status="completed") == study_type() == "BA"


@pytest.mark.parametrize("status", ["expected", "not_stated", "completed", "not_completed"])
@pytest.mark.parametrize("title", ["BA", "BA (expected)", "BA (Expected)", "", "(expected)"])
@pytest.mark.parametrize("descriptor", ["", "expected", "STEM"])
def test_the_added_word_is_undone_exactly(status, title, descriptor) -> None:
    content = education(status=status, title=title, descriptor=descriptor)
    text = json.dumps(to_json_resume(resolved(content)))
    draft = JSON_IN.parse("x.json", text.encode())
    assert back(draft) == [words(content)]
    assert not draft.sections[0].entries[0].uncertain_fields


def test_another_file_with_an_expected_degree() -> None:
    entry = read_row({"studyType": "BA (expected)", "area": "Economics", "endDate": "2027-05"})
    assert (entry.content.title, entry.content.status) == ("BA, Economics", "expected")
    assert entry.uncertain_fields == ["status"]


@pytest.mark.parametrize(
    ("status", "edited", "title", "found"),
    [
        ("expected", "BS (expected)", "BS", "expected"),
        ("expected", "BA", "BA", "not_stated"),
        ("completed", "BS", "BS", "completed"),
        ("completed", "BA (expected)", "BA", "expected"),
        ("not_completed", "BA", "BA", "not_stated"),
    ],
)
def test_a_degree_edited_elsewhere_wins(status, edited, title, found) -> None:
    row = to_json_resume(resolved(education(status=status)))["education"][0]
    entry = read_row(row | {"studyType": edited})
    assert (entry.content.title, entry.content.status) == (title, found)
    assert ("status" in entry.uncertain_fields) is (found != status)


def test_leftover_wording_is_not_exported() -> None:
    doc = resolved(education(status="completed", unfinished_wording="Left after a dispute"))
    text, record = exported(doc)
    assert "dispute" not in text + json.dumps(to_json_resume(doc))
    review = review_markdown(text, record=record, current=doc)
    assert not review.changes and not review.not_returned


def test_grades_without_a_colon_are_scores() -> None:
    old = EntryContent(category="education", title="BA", details=["GPA 3.8/4.0"])
    mapped = to_json_resume(resolved(old))
    assert mapped["education"][0]["score"] == "3.8/4.0" and "courses" not in mapped["education"][0]
    assert back(JSON_IN.parse("x.json", json.dumps(mapped).encode())) == [words(old)]


def test_other_files_fill_study_parts() -> None:
    row = {"institution": "Moss", "studyType": "BA", "area": "Economics", "score": "3.8",
           "courses": ["Ethics", "Law"], "endDate": "2020"}  # fmt: skip
    draft = JSON_IN.parse("x.json", json.dumps({"education": [row]}).encode())
    content = draft.sections[0].entries[0].content
    assert content.title == "BA, Economics" and not content.details
    assert [(p.kind.value, p.text) for p in content.study] == [
        ("gpa", "3.8"), ("coursework", "Ethics"), ("coursework", "Law"),
    ]  # fmt: skip
    row["score"] = "First Class"
    entry = (
        JSON_IN.parse("x.json", json.dumps({"education": [row]}).encode()).sections[0].entries[0]
    )
    assert (entry.content.study[0].kind, entry.content.study[0].text) == ("other", "First Class")
    assert "study" in entry.uncertain_fields


def test_a_score_edited_elsewhere_wins() -> None:
    mapped = to_json_resume(resolved(CASES["double major"]))
    mapped["education"][0]["score"] = "3.9/4.0"
    draft = JSON_IN.parse("x.json", json.dumps(mapped).encode())
    entry = draft.sections[0].entries[0]
    assert [p.text for p in entry.content.study] == ["Economics", "History and Physics", "3.9/4.0"]
    assert entry.content.status == "completed" and "study" in entry.uncertain_fields
    assert any("3.8/4.0" in x for x in unassigned(draft))
    assert assigned_lines(draft).isdisjoint(draft.unassigned)


@pytest.mark.parametrize(
    "extra", ["x", {"study": "Music"}, {"study": [{"kind": "x", "text": "a"}]}]
)
def test_an_unreadable_extra_is_listed(extra) -> None:
    row = {"institution": "Moss", "studyType": "BA", "score": "3.8", "modularResume": extra}
    draft = JSON_IN.parse("x.json", json.dumps({"education": [row]}).encode())
    assert draft.sections[0].entries[0].content.title == "BA"
    assert unassigned(draft) and any("modularResume" in w for w in draft.warnings)


def test_status_survives_outside_education() -> None:
    licence = EntryContent(category="certification", title="Licence", status="expected")
    draft = JSON_IN.parse("x.json", json.dumps(to_json_resume(resolved(licence))).encode())
    assert draft.sections[0].entries[0].content.status == "expected"


# Importing the same file again


def test_importing_twice_adds_nothing_to_the_library(tmp_path) -> None:
    store = SqliteStore(tmp_path / "data.db")
    try:
        data = MARKDOWN_OUT.export(resolved(*CASES.values()), "x").data
        for title in ("One", "Two"):
            store.commit_import(store.save_import(MARKDOWN_IN.parse("x.md", data)), title)
        entries = [x for x in store.list_items() if x.content.kind == "entry"]
        assert len(entries) == len(CASES)
    finally:
        store.close()
