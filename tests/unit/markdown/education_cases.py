"""Twelve fictional degrees that between them use every part, status and awkward wording."""

from __future__ import annotations

from modular_resume.schema import DateRange, EntryContent, PartialDate, StudyPart


def part(kind: str, text: str, label: str = "", in_progress: bool = False) -> StudyPart:
    return StudyPart.model_validate(
        {"kind": kind, "text": text, "label": label, "in_progress": in_progress}
    )


def degree(title: str, *study: StudyPart, **fields: object) -> EntryContent:
    return EntryContent.model_validate(
        {
            "category": "education",
            "organization": "Moss University",
            "title": title,
            "study": list(study),
            **fields,
        }
    )


MAY_2027 = PartialDate(year=2027, month=5)
AUGUST_2025 = PartialDate(year=2025, month=8)

CASES: dict[str, EntryContent] = {
    "double major": degree(
        "Bachelor of Arts", part("major", "Economics"), part("major", "History and Physics"),
        part("gpa", "3.8/4.0"), dates=DateRange(end=PartialDate(year=2021, month=5)), status="completed",
    ),
    "two minors": degree(
        "Bachelor of Science in Biology", part("minor", "Statistics"), part("minor", "Music, Theory"),
        part("gpa", "3.77/4.33"), part("gpa", "3.9/4.33", "Major GPA"), location="Dayton, OH",
    ),
    "own label": degree(
        "Master of Public Policy", part("concentration", "Data Analytics", "Track"),
        part("concentration", "Housing | Transit"), descriptor="STEM designated",
    ),
    "courses under way": degree(
        "Master of Public Policy", part("coursework", "Econometrics, Ethics", "Relevant Coursework"),
        part("coursework", "Machine Learning", in_progress=True), part("minor", "Law", in_progress=True),
        dates=DateRange(start=AUGUST_2025, present=True),
    ),
    "expected": degree(
        "Master of Science", part("gpa", "3.91/4.0"), dates=DateRange(start=AUGUST_2025, end=MAY_2027),
        status="expected", details=["Harlow Fellow", "Study abroad: Lyon"],
    ),
    "expected without a date": degree("Ph.D. in Ecology", part("thesis", "Seeds & small mammals"),
                                      dates=DateRange(start=AUGUST_2025), status="expected"),
    "completed with honors": degree(
        "Bachelor of Arts in History", part("honors", "magna cum laude"),
        part("honors", "Dean's List, 2019 and 2020", "Honors"), status="completed",
        url="https://example.com/degree", scope_line="Cohort of 20",
    ),
    "left early": degree(
        "Doctor of Philosophy in Economics", part("major", "Labor Economics"), status="not_completed",
        unfinished_wording="Studies toward [degree] (left for industry)",
        dates=DateRange(start=PartialDate(year=2018), end=PartialDate(year=2020)),
    ),
    "left early, usual words": degree("Bachelor of Arts", status="not_completed",
                                      dates=DateRange(end=PartialDate(year=2016))),
    "no degree": degree("", part("coursework", "Accounting I; Accounting II"), status="not_completed"),
    "bootcamp": degree(
        "Data Science Certificate", part("other", "480 hours, full time"), organization="Fernhill Bootcamp",
        details=["Final project: bus stop map"], dates=DateRange(end=PartialDate(year=2023)),
    ),
    "another country": degree(
        "Laurea Magistrale in Economia", part("gpa", "110/110 e lode", "Voto"), part("thesis", "Il lavoro \u00e8 *vivo*"),
        part("honors", "First Class {#e-ab12}"), organization="Universit\u00e0 di Moss", location="Torino, Italy",
    ),
}  # fmt: skip
