"""The one place that decides how a degree reads."""

import pytest

from modular_resume.schema import (
    DateRange,
    EntryContent,
    EntryStatus,
    PartialDate,
    StudyPart,
    changed_facts,
    print_study,
    with_status,
)

MAY = PartialDate(year=2027, month=5)
AUGUST = PartialDate(year=2025, month=8)


def degree(*parts: tuple[str, str], **fields: object) -> EntryContent:
    study = [StudyPart.model_validate({"kind": kind, "text": text}) for kind, text in parts]
    return EntryContent.model_validate(
        {"category": "education", "title": "Bachelor of Arts", "study": study, **fields}
    )


@pytest.mark.parametrize(
    ("parts", "lines"),
    [
        ([("minor", "Statistics")], ["Minor in Statistics"]),
        ([("major", "Economics"), ("major", "History")], ["Majors: Economics; History"]),
        ([("minor", "Minor in Music")], ["Minor in Music"]),
        ([("minor", "Minority Studies")], ["Minor in Minority Studies"]),
        ([("gpa", "3.8/4.0")], ["GPA: 3.8/4.0"]),
        ([("gpa", "Major GPA: 3.9/4.0")], ["Major GPA: 3.9/4.0"]),
        ([("honors", "magna cum laude"), ("other", "Study abroad, Lyon")],
         ["magna cum laude", "Study abroad, Lyon"]),
        ([("coursework", "Econometrics"), ("coursework", "Policy")],
         ["Coursework: Econometrics, Policy"]),
        ([("minor", " ")], []),
    ],
)  # fmt: skip
def test_lines(parts: list[tuple[str, str]], lines: list[str]) -> None:
    assert print_study(degree(*parts)).lines == lines


def test_own_label_and_courses_under_way() -> None:
    content = degree()
    content.study = [
        StudyPart.model_validate({"kind": "concentration", "label": "Track", "text": "Policy"}),
        StudyPart.model_validate({"kind": "coursework", "text": "Ethics", "in_progress": True}),
        StudyPart.model_validate({"kind": "minor", "text": "Music", "in_progress": True}),
    ]
    assert print_study(content).lines == [
        "Track: Policy",
        "Coursework in progress: Ethics",
        "Minor in Music (in progress)",
    ]


def test_compact_keeps_every_label() -> None:
    content = degree(("minor", "Psychology"), ("gpa", "3.9/4.0"), ("honors", "Dean's List"))
    printed = print_study(content, compact=True)
    assert printed.title == "Bachelor of Arts, Minor in Psychology"
    assert printed.lines == ["GPA: 3.9/4.0 | Dean's List"]


@pytest.mark.parametrize(
    ("status", "dates", "shown"),
    [
        ("expected", DateRange(end=MAY), "Expected X"),
        ("expected", DateRange(start=AUGUST, end=MAY), "X (expected)"),
        ("expected", DateRange(start=AUGUST), "In progress since X"),
        ("completed", DateRange(end=MAY), "X"),
        ("not_stated", DateRange(end=MAY), "X"),
        ("not_completed", DateRange(end=MAY), "Until X"),
    ],
)
def test_dates_say_whether_it_was_earned(status: str, dates: DateRange, shown: str) -> None:
    assert with_status("X", print_study(degree(dates=dates, status=status))) == shown


def test_expected_without_dates() -> None:
    assert with_status("", print_study(degree(status="expected"))) == "In progress"


@pytest.mark.parametrize(
    ("title", "wording", "shown"),
    [
        ("Bachelor of Arts", "", "Coursework toward Bachelor of Arts"),
        ("Bachelor of Arts", "Studies toward [degree] (not completed)",
         "Studies toward Bachelor of Arts (not completed)"),
        ("Bachelor of Arts", "Doctoral studies (not completed)", "Doctoral studies (not completed)"),
        ("", "", "Attended, no degree completed"),
    ],
)  # fmt: skip
def test_unfinished_degree_never_reads_as_finished(title: str, wording: str, shown: str) -> None:
    content = degree(title=title, status="not_completed", unfinished_wording=wording)
    assert print_study(content).title == shown


def test_changed_facts() -> None:
    full = degree(("minor", "Statistics"), ("coursework", "Ethics"))
    assert changed_facts(degree(), full) == []
    assert changed_facts(degree(("major", "Statistics")), full) == ["study"]
    assert changed_facts(degree(("minor", "Statistics"), ("coursework", "Law")), full) == []
    finished = full.model_copy(update={"status": EntryStatus.completed})
    assert changed_facts(finished, full) == ["status"]
