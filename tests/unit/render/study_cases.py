"""Fictional degrees: finished, under way, left early, and with every kind of study part."""

from __future__ import annotations

from dataclasses import dataclass

from render_samples import dates

from modular_resume.schema import DateRange, EntryContent, EntryStatus, StudyKind, StudyPart


@dataclass(frozen=True)
class Degree:
    content: EntryContent
    says: str  # the words that carry its status, with its dates
    facts: tuple[str, ...]  # what was studied, which no layout may lose


def part(kind: str, text: str, *, label: str = "", in_progress: bool = False) -> StudyPart:
    return StudyPart(kind=StudyKind(kind), text=text, label=label, in_progress=in_progress)


def degree(
    title: str,
    says: str,
    *parts: StudyPart,
    status: str = "not_stated",
    when: DateRange | None = None,
    school: str = "Three Rivers University",
    location: str = "Erie, PA",
    wording: str = "",
) -> Degree:
    content = EntryContent.model_validate(
        {
            "category": "education",
            "organization": school,
            "title": title,
            "location": location,
            "dates": when or DateRange(),
            "status": EntryStatus(status),
            "unfinished_wording": wording,
            "study": list(parts),
            "details": ["Residential program"],
        }
    )
    return Degree(content, says, tuple(p.text for p in parts))


CASES = {
    "double_major": degree(
        "Bachelor of Arts",
        "May 2024",
        part("major", "Economics"),
        part("major", "History"),
        part("gpa", "3.8/4.0"),
        status="completed",
        when=dates(None, (2024, 5)),
    ),
    "two_minors": degree(
        "Bachelor of Science",
        "August 2020 - May 2024",
        part("major", "Biology"),
        part("minor", "Statistics"),
        part("minor", "Music"),
        part("honors", "magna cum laude"),
        when=DateRange(start=dates((2020, 8)).start, end=dates(None, (2024, 5)).end),
    ),
    "own_label": degree(
        "Master of Public Policy",
        "May 2023",
        part("concentration", "Data Analytics", label="Track"),
        part("thesis", "Buses after midnight"),
        when=dates(None, (2023, 5)),
    ),
    "in_progress": degree(
        "Bachelor of Arts",
        "In progress since August 2025",
        part("major", "Sociology"),
        part("coursework", "Ethics", in_progress=True),
        status="expected",
        when=DateRange(start=dates((2025, 8)).start),
    ),
    "in_progress_without_dates": degree("Associate of Arts", "In progress", status="expected"),
    "expected": degree(
        "Master of Social Work",
        "Expected May 2027",
        part("minor", "Spanish", in_progress=True),
        status="expected",
        when=dates(None, (2027, 5)),
    ),
    "expected_with_start": degree(
        "Master of Social Work",
        "August 2025 - May 2027 (expected)",
        part("gpa", "3.9/4.0"),
        part("honors", "Dean's List"),
        status="expected",
        when=dates((2025, 8), (2027, 5)),
    ),
    "left_early": degree(
        "Bachelor of Fine Arts",
        "Until May 2019",
        part("major", "Printmaking"),
        status="not_completed",
        when=dates(None, (2019, 5)),
    ),
    "own_unfinished_wording": degree(
        "Doctor of Philosophy",
        "August 2018 - May 2020",
        part("concentration", "Urban History"),
        status="not_completed",
        wording="Doctoral study toward [degree], left before the dissertation",
        when=dates((2018, 8), (2020, 5)),
    ),
    "no_degree": degree(
        "", "2016 - 2017", status="not_completed",
        when=DateRange.model_validate({"start": {"year": 2016}, "end": {"year": 2017}}),
    ),
    "bootcamp": degree(
        "Certificate in Data Engineering",
        "March 2022",
        part("coursework", "SQL"),
        part("coursework", "Airflow"),
        school="Harbor Code Bootcamp",
        location="Remote",
        when=dates(None, (2022, 3)),
    ),
    "degree_abroad": degree(
        "Licenciatura en Economía",
        "July 2015",
        part("gpa", "Promedio 9.1/10"),
        part("other", "Taught in Spanish"),
        school="Universidad del Río Claro",
        location="Rosario, Argentina",
        status="completed",
        when=dates(None, (2015, 7)),
    ),
}  # fmt: skip
