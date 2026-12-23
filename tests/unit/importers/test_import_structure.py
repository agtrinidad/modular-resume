"""Field grouping on lines built by hand, without a file format in the way."""

from __future__ import annotations

from collections import Counter

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from modular_resume.importers._dates import find_date
from modular_resume.importers._fields import is_known_heading, is_place, split_place
from modular_resume.importers._lines import Cell, Line, Run, take_marker
from modular_resume.importers._structure import (
    _Joiner,
    assigned_lines,
    build_draft,
    check_draft,
    split_items,
)
from modular_resume.schema import ImportDraft


def line(*cells: str, bold: bool = False, **more: object) -> Line:
    return Line(cells=[Cell((Run(c, bold=bold),)) for c in cells], size=10, **more)  # type: ignore[arg-type]


def draft_of(*lines: Line) -> ImportDraft:
    return build_draft(list(lines), filename="x.pdf", format="pdf", warnings=[])


@pytest.mark.parametrize(
    ("text", "start", "end", "present"),
    [
        ("Jan 2020 - Present", (2020, 1), None, True),
        ("January 2020 to March 2021", (2020, 1), (2021, 3), False),
        ("06/2019 \u2013 12/2020", (2019, 6), (2020, 12), False),
        ("2019-06 - 2020-12", (2019, 6), (2020, 12), False),
        ("2018\u20142020", (2018, None), (2020, None), False),
        ("June - August 2023", (2023, 6), (2023, 8), False),
        ("Sept. 2021", None, (2021, 9), False),
        ("Fall 2021 - Spring 2022", (2021, None), (2022, None), False),
        ("Expected May 2027", None, (2027, 5), False),
        ("Since 2020", (2020, None), None, True),
        ("6/15/2020 - 8/20/2020", (2020, 6), (2020, 8), False),
    ],
)
def test_dates_keep_the_precision_given(text, start, end, present) -> None:
    found = find_date(text)
    assert found
    got = found.dates
    assert (got.start and (got.start.year, got.start.month)) == start
    assert (got.end and (got.end.year, got.end.month)) == end
    assert got.present is present


@pytest.mark.parametrize(
    "text", ["the 2020 census team", "Served 2,019 meals", "Room 2020B", "$2020"]
)
def test_numbers_inside_phrases_are_not_dates(text) -> None:
    assert find_date(text) is None


def test_places() -> None:
    assert is_place("Pittsburgh, PA") and is_place("Remote") and is_place("London, United Kingdom")
    assert not is_place("Analytics, Data")
    assert split_place("Fernhill Trust, Dayton, OH") == ("Fernhill Trust", "Dayton, OH")


def test_known_headings_need_every_word() -> None:
    assert is_known_heading("RELEVANT WORK EXPERIENCE") and is_known_heading("Honors & Awards")
    assert not is_known_heading("Volunteer Coordinator") and not is_known_heading("Data Analytics")


@pytest.mark.parametrize("glyph", ["\uf0b7", "•", "▪", "-", "\u2013", "*"])
def test_bullet_markers(glyph) -> None:
    assert take_marker(f"{glyph} Built a thing") == (True, "Built a thing")


def test_hyphenated_words_are_not_bullets() -> None:
    assert take_marker("-5 percent") == (False, "-5 percent")


def test_title_and_organization_in_either_order() -> None:
    draft = draft_of(
        line("Ana Pérez", bold=True),
        line("EXPERIENCE", bold=True),
        line("Kestrel Foundation", "2019 - 2020"),
        line("Program Manager"),
        line("Ran a program", bullet=True),
        line("Data Analyst", "2017 - 2019"),
        line("Moss University"),
    )
    a, b = draft.sections[0].entries
    assert (a.content.organization, a.content.title) == ("Kestrel Foundation", "Program Manager")
    assert (b.content.organization, b.content.title) == ("Moss University", "Data Analyst")
    assert not a.uncertain_fields


def test_second_role_inherits_the_employer_and_says_so() -> None:
    draft = draft_of(
        line("Ana Pérez", bold=True),
        line("EXPERIENCE", bold=True),
        line("Bluebird Logistics", "Chicago, IL", bold=True),
        line("Operations Manager", "Jan 2021 - Present"),
        line("Managed 12 people", bullet=True),
        line("Operations Analyst", "Mar 2018 - Dec 2020"),
        line("Built reports", bullet=True),
    )
    second = draft.sections[0].entries[1]
    assert second.content.organization == "Bluebird Logistics"
    assert second.content.title == "Operations Analyst"
    assert "organization" in second.uncertain_fields


def test_unknown_names_are_marked_uncertain() -> None:
    draft = draft_of(
        line("Ana Pérez", bold=True),
        line("EXPERIENCE", bold=True),
        line("Moss and Rye", "2019 - 2020"),
        line("Bookkeeping"),
    )
    assert draft.sections[0].entries[0].uncertain_fields == ["organization", "title"]


def test_single_date_on_education_is_the_end() -> None:
    draft = draft_of(
        line("Ana Pérez", bold=True),
        line("EDUCATION", bold=True),
        line("Moss University", "May 2027"),
        line("Master of Arts"),
        line("GPA: 3.9"),
    )
    entry = draft.sections[0].entries[0]
    assert entry.content.dates.start is None and entry.content.dates.end
    assert [p.text for p in entry.content.study] == ["3.9"] and not entry.content.details


def test_text_that_reaches_no_field_is_listed() -> None:
    draft = draft_of(
        line("Ana Pérez", bold=True),
        line("Accountant"),
        line("Ask me about bees"),
        line("EDUCATION", bold=True),
        line("Moss University", "2020"),
    )
    assert draft.profile.headline == "Accountant"
    assert [draft.source[n - 1].text for n in draft.unassigned] == ["Ask me about bees"]


def test_no_headings_leaves_a_warning() -> None:
    draft = draft_of(line("Ana Pérez"), line("I keep bees"))
    assert any("No section headings" in w for w in draft.warnings)


def test_wrapped_hyphens() -> None:
    joiner = _Joiner(Counter(["data-driven"]))
    assert joiner([line("a data-"), line("driven plan")]) == ("a data-driven plan", False)
    assert joiner([line("the commu-"), line("nity center")]) == ("the community center", False)
    assert joiner([line("a zorb-"), line("flim test")]) == ("a zorb-flim test", True)


def test_items_in_brackets_stay_whole() -> None:
    assert split_items("Excel (pivots, macros), SQL") == ["Excel (pivots, macros)", "SQL"]


def test_check_draft_rejects_a_lost_line() -> None:
    draft = draft_of(line("Ana Pérez"), line("I keep bees"))
    draft.unassigned = []
    draft.profile_source_lines = []
    with pytest.raises(AssertionError):
        check_draft(draft)


words = st.sampled_from(
    [
        *"Experience EDUCATION Skills Analyst University 2020 May 2021 - | , • Present Boston, MA ana@example.com "
        "Contact Python: SQL; (555) 555-0101 example.com/a at \ufb01rm data- GPA: 3.9 Remote".split(
            " "
        ),
        "Minor in Music",
        "Expected graduation: May 2027",
        "Expected",
        "in progress",
        "magna cum laude",
        "Track:",
    ]
)
texts = st.lists(words, max_size=8).map(" ".join) | st.text(max_size=30)
lines = st.builds(
    lambda cells, size, **flags: Line(
        cells=[Cell((Run(t, bold=b),)) for t, b in cells], size=size, **flags
    ),
    st.lists(st.tuples(texts, st.booleans()), min_size=1, max_size=3),
    st.sampled_from([9.0, 10.0, 14.0]),
    bullet=st.booleans(),
    heading=st.booleans(),
    break_before=st.booleans(),
    wrapped=st.booleans(),
    hanging=st.booleans(),
    stream_start=st.booleans(),
    skip=st.booleans(),
)


@settings(max_examples=300, deadline=None)
@given(st.lists(lines, max_size=14))
def test_any_input_accounts_for_every_line(many) -> None:
    draft = draft_of(*many)
    assert assigned_lines(draft) | set(draft.unassigned) == {x.number for x in draft.source}
