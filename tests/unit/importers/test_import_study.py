"""Majors, minors, grades and expected dates, on lines that were once read as schools or titles."""

from __future__ import annotations

import time

import pytest

from modular_resume.importers._dates import find_date
from modular_resume.importers._lines import Cell, Line, Run
from modular_resume.importers._structure import build_draft
from modular_resume.importers._study import read_line, read_part, take_parts
from modular_resume.schema import EntryContent, ImportDraft, ImportEntry


def line(*cells: str, bold: bool = False, **more: object) -> Line:
    return Line(cells=[Cell((Run(c, bold=bold),)) for c in cells], size=10, **more)  # type: ignore[arg-type]


def drafted(*lines: Line, section: str = "EDUCATION") -> ImportDraft:
    top = [line("Ana Pérez", bold=True), line(section, bold=True)]
    return build_draft([*top, *lines], filename="x.pdf", format="pdf", warnings=[])


def entries(*lines: Line, section: str = "EDUCATION") -> list[ImportEntry]:
    draft = drafted(*lines, section=section)
    assert not draft.unassigned
    return draft.sections[0].entries


def parts(content: EntryContent) -> list[tuple[str, str, str]]:
    return [(p.kind.value, p.label, p.text) for p in content.study]


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("GPA: 3.77/4.33", ("gpa", "", "3.77/4.33")),
        ("GPA 3.8/4.0", ("gpa", "", "3.8/4.0")),
        ("Major GPA: 3.9", ("gpa", "Major GPA", "3.9")),
        ("3.8/4.0 GPA", ("gpa", "", "3.8/4.0 GPA")),
        ("Minor in History and Physics", ("minor", "", "History and Physics")),
        ("Minor: Environmental Studies", ("minor", "", "Environmental Studies")),
        ("Minors: Music, Dance", ("minor", "Minors", "Music, Dance")),
        ("Double Major in Economics and History", ("major", "Double Major", "Economics and History")),
        ("Concentration in Applied Economics", ("concentration", "", "Applied Economics")),
        ("Track: Policy", ("concentration", "Track", "Policy")),
        ("Relevant Coursework: Ethics, Program Evaluation",
         ("coursework", "Relevant Coursework", "Ethics, Program Evaluation")),
        ("Dissertation: Seed dispersal", ("thesis", "Dissertation", "Seed dispersal")),
        ("magna cum laude", ("honors", "", "magna cum laude")),
        ("Honors: Summa cum laude", ("honors", "Honors", "Summa cum laude")),
    ],
)  # fmt: skip
def test_clear_clauses(text, found) -> None:
    part = read_part(text)
    assert part and (part.kind.value, part.label, part.text) == found


@pytest.mark.parametrize(
    "text",
    ["History and Physics", "Music minor", "GPA: top of the class", "Minority Studies", "Major Gifts Officer",
     "Study abroad, Lyon", "Bachelor of Arts (Honours)", "Dean's List, 2019 and 2020", "Honors College",
     "GPA: 3.8, Varsity Tennis", "Majored in Economics"],
)  # fmt: skip
def test_unclear_text_stays_whole(text) -> None:
    assert read_line(text) == (text, [])


def test_courses_under_way() -> None:
    part = read_part("Coursework in progress: Ethics")
    assert part and part.in_progress and (part.label, part.text) == ("", "Ethics")


@pytest.mark.parametrize(
    ("text", "kept", "found"),
    [
        ("Bachelor of Arts in Economics, Minor in Music", "Bachelor of Arts in Economics", ["Music"]),
        ("BA in Economics, Minor in Music, Dance, GPA: 3.8", "BA in Economics", ["Music, Dance", "3.8"]),
        ("BA in Economics, Minor in Music, Moss University", "BA in Economics, Moss University", ["Music"]),
        ("Bachelor of Arts, History and Physics", "Bachelor of Arts, History and Physics", []),
        ("BA in Economics and Minor in Music", "BA in Economics and Minor in Music", []),
    ],
)  # fmt: skip
def test_clauses_leave_the_rest_of_a_title(text, kept, found) -> None:
    rest, study = take_parts(text)
    assert (rest, [p.text for p in study]) == (kept, found)


def test_grades_beside_a_school_or_a_degree() -> None:
    for lines in (
        [line("Moss University | GPA: 3.77/4.33", "May 2020"), line("Bachelor of Arts in Economics")],
        [line("Moss University", "GPA: 3.77/4.33"), line("Bachelor of Arts in Economics", "May 2020")],
        [line("Bachelor of Arts in Economics | GPA: 3.77/4.33"), line("Moss University", "May 2020")],
        [line("Moss University", "May 2020"), line("Bachelor of Arts in Economics \u2013 GPA: 3.77/4.33")],
        [line("GPA: 3.77/4.33"), line("Moss University", "May 2020"), line("Bachelor of Arts in Economics")],
    ):  # fmt: skip
        (entry,) = entries(*lines)
        c = entry.content
        assert (c.organization, c.title) == ("Moss University", "Bachelor of Arts in Economics")
        assert parts(c) == [("gpa", "", "3.77/4.33")] and not c.location and not c.details
        assert "study" in entry.uncertain_fields


def test_a_field_of_study_after_a_dash_is_no_school() -> None:
    degree = "Master of Public Policy - Data Analytics"
    (alone,) = entries(line(degree, "May 2020"))
    assert (alone.content.organization, alone.content.title) == ("", degree)
    (entry,) = entries(line(degree, "May 2020"), line("Moss University"))
    assert (entry.content.organization, entry.content.title) == ("Moss University", degree)
    split = Line(
        cells=[Cell((Run("Master of Public Policy", bold=True), Run(" \u2013 Data Analytics")))]
    )
    (entry,) = entries(split, line("Moss University", "May 2020"))
    assert entry.content.organization == "Moss University"
    assert "Data Analytics" in entry.content.title


def test_a_grade_that_cannot_be_read_is_a_detail() -> None:
    (entry,) = entries(line("Bachelor of Arts | GPA: top tenth"), line("Moss University", "2020"))
    c = entry.content
    assert (c.organization, c.title) == ("Moss University", "Bachelor of Arts")
    assert c.details == ["GPA: top tenth"] and not c.study


def test_an_expected_date_alone_belongs_to_the_entry_above() -> None:
    (entry,) = entries(
        line("Moss University", bold=True),
        line("Master of Public Policy"),
        line("Expected graduation: May 2027", break_before=True),
    )
    c = entry.content
    assert (c.organization, c.title, c.details) == (
        "Moss University",
        "Master of Public Policy",
        [],
    )
    assert c.dates.end and (c.dates.end.year, c.dates.end.month) == (2027, 5)
    assert c.status == "expected" and {"status", "dates"} <= set(entry.uncertain_fields)


def test_an_expected_date_after_other_dates_or_bullets() -> None:
    first, second = entries(
        line("Moss University", "August 2025 - Present"),
        line("Master of Public Policy"),
        line("Expected May 2027"),
        line("Fern College", break_before=True),
        line("Bachelor of Arts"),
        line("Led the debate club", bullet=True),
        line("Expected graduation: May 2028"),
    )
    assert first.content.dates.present and first.content.details == ["Expected May 2027"]
    assert first.content.status == second.content.status == "expected"
    assert second.content.dates.end and second.content.dates.end.year == 2028


def test_a_dated_minor_is_not_an_entry() -> None:
    (entry,) = entries(
        line("Moss University", "May 2024"),
        line("Bachelor of Arts in Economics"),
        line("Minor in Music, expected May 2025", break_before=True),
    )
    assert parts(entry.content) == [("minor", "", "Music, expected May 2025")]
    assert entry.content.status == "not_stated"
    (entry,) = entries(
        line("Moss University"),
        line("Bachelor of Arts in Economics"),
        line("Minor in Music, expected May 2025"),
    )
    assert entry.content.dates.end is None and entry.content.status == "not_stated"


@pytest.mark.parametrize(
    ("text", "status"),
    [
        ("Expected May 2027", "expected"),
        ("Anticipated completion: May 2027", "expected"),
        ("Graduation expected May 2027", "expected"),
        ("Expected to graduate May 2027", "expected"),
        ("August 2025 - May 2027 (expected)", "expected"),
        ("August 2025 - In progress", "expected"),
        ("Graduated May 2020", "completed"),
        ("Graduation: May 2099", "not_stated"),
        ("May 2099", "not_stated"),
        ("August 2025 - Present", "not_stated"),
    ],
)
def test_status_comes_from_words_only(text, status) -> None:
    found = find_date(text)
    assert found and found.status == status
    assert (found.start, found.end) == (0, len(text))


def test_a_candidate_has_not_finished() -> None:
    (entry,) = entries(line("Moss University", "2023 - 2027"), line("Ph.D. Candidate in Ecology"))
    assert entry.content.title == "Ph.D. Candidate in Ecology"
    assert entry.content.status == "expected"
    (job,) = entries(line("Moss Agency", "2023 - 2027"), line("Candidate Relations Manager"),
                     section="EXPERIENCE")  # fmt: skip
    assert job.content.status == "not_stated"


def test_place_and_remote_stay_together() -> None:
    for lines in (
        [line("Moss Agency", "Pittsburgh, PA | Remote"), line("Policy Analyst", "2020 - 2021")],
        [line("Moss Agency", "2020 - 2021"), line("Policy Analyst"), line("Pittsburgh, PA | Remote")],
        [line("Policy Analyst", "2020 - 2021"), line("Moss Agency | Pittsburgh, PA | Remote")],
        [line("Moss Agency", "Pittsburgh, PA"), line("Policy Analyst", "Remote"), line("2020 - 2021")],
    ):  # fmt: skip
        (entry,) = entries(*lines, section="EXPERIENCE")
        c = entry.content
        assert (c.organization, c.title) == ("Moss Agency", "Policy Analyst")
        assert c.location == "Pittsburgh, PA | Remote" and not c.details


def test_lines_under_a_degree() -> None:
    (entry,) = entries(
        line("Moss University", "May 2020"),
        line("Bachelor of Arts in Economics, Minor in Music"),
        line("GPA: 3.8/4.0 | Magna cum laude | Varsity tennis"),
        line("Relevant Coursework: Statistics, Leadership in School Systems"),
        line("Study abroad in Lyon"),
    )
    assert parts(entry.content) == [
        ("minor", "", "Music"),
        ("gpa", "", "3.8/4.0"),
        ("honors", "", "Magna cum laude"),
        ("coursework", "Relevant Coursework", "Statistics, Leadership in School Systems"),
    ]
    assert entry.content.details == ["Varsity tennis", "Study abroad in Lyon"]


def test_other_sections_keep_their_details() -> None:
    (entry,) = entries(line("Moss Agency", "2020 - 2021"), line("Analyst"), line("Focus: Transit"),
                       section="EXPERIENCE")  # fmt: skip
    assert entry.content.details == ["Focus: Transit"] and not entry.content.study


@pytest.mark.parametrize(
    "piece", ["Minor in ", "GPA: 3.8, ", "a | ", "a - ", "(", "BA, ", "Expected "]
)
def test_hostile_degrees_are_quick(piece) -> None:
    lines = [line(piece * (9_000 // len(piece))) for _ in range(50)]
    lines += [line(f"{piece}{i}"[:100], "May 2020") for i in range(3000)]
    started = time.perf_counter()
    drafted(*lines)
    assert time.perf_counter() - started < 8
