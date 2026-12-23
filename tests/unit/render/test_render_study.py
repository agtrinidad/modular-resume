"""Degrees in every layout: the page and the text export say the same, and lose nothing."""

from __future__ import annotations

import io
import json
from typing import Any

import pypdf
import pytest
from render_samples import dates, document, entry, pages, section, work
from study_cases import CASES, Degree

from modular_resume.exporters.text import to_text
from modular_resume.schema import EntryContent, RenderInput, ResolvedDocument, ResolvedEntry

LONG = "Fernhill and Lower Marlowe Valley Institute for Regional Planning, Housing Policy, Public Administration and the Applied Social Sciences"
RIGHT = {"location_place": "right"}


def resolved(*items: ResolvedEntry, layout: Any = None, **switches: bool) -> ResolvedDocument:
    part = section("Education", *items).model_copy(update=switches)
    return document(part, profile=None, layout=dict(layout or {}))


def page_text(renderer, doc: ResolvedDocument) -> list[str]:
    pdf = renderer.pdf(doc, timestamp=1)
    return [line for page in pages(pdf) for line in (page.extract_text() or "").split("\n")]


def words(value: str) -> str:
    return " ".join(value.split())


def placed(case: Degree) -> ResolvedEntry:
    return entry(**dict(case.content.model_copy(deep=True)))


@pytest.mark.parametrize("title_first", [False, True])
@pytest.mark.parametrize("place", ["beside", "right"])
@pytest.mark.parametrize("style", ["lines", "compact"])
@pytest.mark.parametrize("name", CASES)
def test_full_entries_lose_nothing(renderer, name, style, place, title_first):
    case = CASES[name]
    layout = {"study_style": style, "location_place": place}
    doc = resolved(placed(case), layout=layout, title_first=title_first)
    said = doc.sections[0].entries[0].printed
    content = case.content
    wanted = [content.organization, content.location, said.title, case.says, *said.lines]
    wanted += [*case.facts, *content.details]
    for found in (page_text(renderer, doc), to_text(doc).split("\n")):
        text = words(" ".join(found))
        assert [w for w in wanted if words(w) not in text] == []
        assert text.index(said.lines[0] if said.lines else said.title) < text.index("Residential")
    if content.status == "not_completed":
        assert said.title != content.title


@pytest.mark.parametrize("title_first", [False, True])
@pytest.mark.parametrize("style", ["lines", "compact"])
@pytest.mark.parametrize("name", CASES)
def test_condensed_entries_still_say_the_status(renderer, name, style, title_first):
    case = CASES[name]
    doc = resolved(
        placed(case),
        layout={"study_style": style, **RIGHT},
        condensed=True,
        condensed_location=True,
        title_first=title_first,
    )
    said, content = doc.sections[0].entries[0].printed, case.content
    names = [content.organization, said.title]
    line = ", ".join([*(reversed(names) if title_first else names), content.location])
    assert words(" ".join(page_text(renderer, doc)[1:])) == f"{line} {case.says}"
    assert to_text(doc) == f"EDUCATION\n{line}, {case.says}\n"


def test_condensed_leaves_the_location_out_unless_asked(renderer):
    doc = resolved(placed(CASES["expected"]), condensed=True)
    line = "Three Rivers University, Master of Social Work"
    assert page_text(renderer, doc)[1:] == [f"{line} Expected May 2027"]
    assert to_text(doc).endswith(f"\n{line}, Expected May 2027\n")


FACTS = {
    "organization": "Moss",
    "title": "Analyst",
    "location": "Erie, PA",
    "dates": dates(None, (2024, 5)),
}


@pytest.mark.parametrize(
    ("missing", "title_first", "expected"),
    [
        ([], False, ["Moss Erie, PA", "Analyst May 2024"]),
        ([], True, ["Analyst Erie, PA", "Moss May 2024"]),
        (["location"], False, ["Moss May 2024", "Analyst"]),
        (["dates"], False, ["Moss Erie, PA", "Analyst"]),
        (["title"], False, ["Moss, Erie, PA May 2024"]),
        (["organization"], False, ["Analyst, Erie, PA May 2024"]),
        (["organization"], True, ["Analyst, Erie, PA May 2024"]),
        (["organization", "dates"], False, ["Analyst Erie, PA"]),
        (["organization", "title"], False, ["Erie, PA May 2024"]),
        (["organization", "title", "location"], False, ["May 2024"]),
        (["organization", "title", "location", "dates"], False, []),
    ],
)
def test_location_on_the_right_leaves_no_half_empty_line(renderer, missing, title_first, expected):
    fields = {k: v for k, v in FACTS.items() if k not in missing}
    doc = resolved(entry(**fields), layout=RIGHT, title_first=title_first)
    assert page_text(renderer, doc) == ["EDUCATION", *expected]


def test_title_first_keeps_the_city_with_the_organization(renderer):
    doc = resolved(entry(**FACTS), title_first=True)
    assert page_text(renderer, doc) == ["EDUCATION", "Analyst May 2024", "Moss, Erie, PA"]
    assert to_text(doc) == "EDUCATION\nAnalyst\nMoss, Erie, PA\nMay 2024\n"


@pytest.mark.parametrize("title_first", [False, True])
def test_a_long_name_comes_out_whole_with_the_location_after_it(renderer, title_first):
    doc = resolved(entry(**{**FACTS, "organization": LONG}), layout=RIGHT, title_first=title_first)
    side = "May 2024" if title_first else "Erie, PA"
    assert f"{LONG} {side}" in words(" ".join(page_text(renderer, doc)))
    reader = pypdf.PdfReader(io.BytesIO(renderer.pdf(doc, timestamp=1)))
    assert f"{LONG} {side}" in words(reader.pages[0].extract_text())


def test_a_long_location_goes_back_beside_the_name(renderer):
    place = "Online, with two residential weeks each year in Erie, Pittsburgh and Harrisburg"
    fields = {**FACTS, "location": place}
    found = page_text(renderer, resolved(entry(**fields), layout=RIGHT))
    assert found == page_text(renderer, resolved(entry(**fields)))
    assert words(" ".join(found)).startswith(f"EDUCATION Moss, {place} May 2024 Analyst")


def test_location_and_dates_share_the_right_edge(renderer):
    page = pages(renderer.pdf(resolved(entry(**FACTS), layout=RIGHT), timestamp=1))[0]
    ends = {w["text"]: round(w["x1"], 1) for w in page.extract_words()}
    assert ends["PA"] == ends["2024"] == pytest.approx(576, abs=0.5)
    tops = sorted({round(w["bottom"], 1) for w in page.extract_words()})
    assert tops[-1] - tops[-2] == pytest.approx(11.925, abs=0.1)


def test_location_on_the_right_keeps_employers_with_their_bullets(renderer):
    jobs = work(34)
    for job in jobs.entries:
        job.content.location = "Erie, PA"
    doc = document(jobs, type="cv", layout={"page_limit": None, **RIGHT})
    for page in pages(renderer.pdf(doc, timestamp=1))[:-1]:
        assert page.extract_text().split("\n")[-1].startswith("•")


@pytest.mark.parametrize("organization", ["Moss", LONG])
def test_spots_reach_the_new_lines(renderer, organization):
    fields = dict(CASES["double_major"].content) | {"organization": organization}
    doc = resolved(entry(**fields), layout=RIGHT)
    spots = renderer.preview(doc).spots
    assert [s.field for s in spots] == [
        "title", "organization", "location", "title", "dates", "study.0", "study.1", "details",
    ]  # fmt: skip
    # Same top edge: otherwise a click on a wrapped name would open its location.
    assert spots[1].y == spots[2].y and spots[1].x < spots[2].x
    assert spots[3].y == spots[4].y
    assert {s.item_id for s in spots[1:]} == {doc.sections[0].entries[0].item_id}


def test_an_export_saved_before_these_settings_renders_the_same(renderer):
    def without(value: Any, *names: str) -> Any:
        if isinstance(value, list):
            return [without(v, *names) for v in value]
        if isinstance(value, dict):
            return {k: without(v, *names) for k, v in value.items() if k not in names}
        return value

    doc = document(work(2), section("Education", entry(**FACTS)))
    saved = json.loads(RenderInput(document=doc, timestamp=5).model_dump_json())
    old = without(
        saved, "printed", "study", "status", "unfinished_wording", "location_place", "study_style",
        "condensed_location", "title_first",
    )  # fmt: skip
    assert old != saved
    again = RenderInput.model_validate_json(json.dumps(old)).document
    assert renderer.pdf(again, timestamp=5) == renderer.pdf(doc, timestamp=5)


def test_degree_text_is_never_typst_source(renderer):
    hostile = '#panic("x") *b* $y$ <spot> [z]'
    parts = [{"kind": "major", "text": hostile}, {"kind": "other", "text": hostile}]
    content = EntryContent.model_validate(
        {"title": hostile, "study": parts, "status": "not_completed", "unfinished_wording": hostile}
    )
    found = page_text(renderer, resolved(entry(**dict(content))))
    assert found == ["EDUCATION", hostile, f"Major in {hostile}", hostile]
