"""Labelled fictional cases for the education and format rules, as if today were 15 June 2026.

True means the rule should report the case. Groups are the ones in `fact_cases`.
"""

from modular_resume.schema import (
    DateRange,
    EntryCategory,
    EntryContent,
    EntryStatus,
    PartialDate,
    StudyKind,
    StudyPart,
)

S, A, T, N, X, P = "students", "analysts", "trades", "nurses", "executives", "pivoters"
WORK, EDU, CERT, AWARD = (
    EntryCategory.work,
    EntryCategory.education,
    EntryCategory.certification,
    EntryCategory.award,
)
DONE, SOON, LEFT, UNSAID = (
    EntryStatus.completed,
    EntryStatus.expected,
    EntryStatus.not_completed,
    EntryStatus.not_stated,
)
Moment = tuple[int, int | None] | None


def made(
    category: EntryCategory = EDU,
    start: Moment = None,
    end: Moment = None,
    status: EntryStatus = UNSAID,
    title: str = "Bachelor of Arts",
    gpa: str = "",
    detail: str = "",
    wording: str = "",
    present: bool = False,
) -> EntryContent:
    def partial(value: Moment) -> PartialDate | None:
        return PartialDate(year=value[0], month=value[1]) if value else None

    return EntryContent(
        category=category,
        organization="Fernhill College",
        title=title,
        dates=DateRange(start=partial(start), end=partial(end), present=present),
        status=status,
        unfinished_wording=wording,
        study=[StudyPart(kind=StudyKind.gpa, text=gpa)] if gpa else [],
        details=[detail] if detail else [],
    )


def _dates(rule: str, status: EntryStatus, rows: list[tuple[str, Moment, Moment, bool]]) -> list:
    return [(rule, g, [made(start=s, end=e, status=status)], bad) for g, s, e, bad in rows]


def _gpas(rule: str, rows: list[tuple[str, str, bool]]) -> list:
    return [(rule, g, [made(gpa=text)], bad) for g, text, bad in rows]


# (rule, group, entries of one section, should report)
CASES: list[tuple[str, str, list[EntryContent], bool]] = [
    *_dates(
        "expected_date_passed",
        SOON,
        [
            (S, None, (2026, 5), True),
            (S, None, (2026, 6), False),
            (S, (2022, 8), (2025, None), True),
            (A, None, (2026, None), False),
            (P, (2024, 1), (2027, 5), False),
            (T, None, None, False),
            (N, None, (2024, 12), True),
            (N, None, (2026, 12), False),
            (X, (2020, 9), (2023, 6), True),
            (X, (2025, 9), None, False),
        ],
    ),
    *_dates(
        "future_graduation",
        UNSAID,
        [
            (S, (2024, 8), (2028, 5), True),
            (S, None, (2026, 6), False),
            (A, None, (2026, 7), True),
            (A, None, (2026, None), False),
            (P, None, (2027, None), True),
            (T, (2010, None), (2012, None), False),
            (N, None, (2027, 5), True),
            (N, None, (2014, 5), False),
            (X, (2025, 9), (2027, 6), True),
            (X, (1994, None), (1998, None), False),
        ],
    ),
    ("future_graduation", S, [made(end=(2027, 5), status=SOON)], False),
    ("future_graduation", T, [made(CERT, end=(2028, 1), title="Welding certificate")], False),
    ("future_graduation", N, [made(CERT, end=(2027, 11), title="RN license")], False),
    ("future_graduation", X, [made(end=(2027, 5), status=LEFT)], False),
    *_dates(
        "finished_but_ahead",
        DONE,
        [
            (S, None, (2030, 5), True),
            (S, None, (2026, 6), False),
            (A, (2024, 8), (2027, None), True),
            (T, None, (2012, None), False),
            (N, None, (2026, 9), True),
            (X, None, (2026, None), False),
            (X, (2025, 1), (2028, 1), True),
        ],
    ),
    *[
        ("finished_but_current", g, [made(category, (2025, 1), status=s, present=True)], bad)
        for g, category, s, bad in [
            (S, EDU, DONE, True),
            (S, EDU, SOON, False),
            (P, EDU, LEFT, True),
            (A, WORK, UNSAID, False),
            (N, EDU, DONE, True),
            (X, EDU, LEFT, True),
            (X, EDU, UNSAID, False),
        ]
    ],
    *_gpas(
        "gpa_above_scale",
        [
            (S, "3.77/4.33", False),
            (S, "4.7/4.0", True),
            (S, "3.8 out of 4.0", False),
            (A, "8.9 / 10", False),
            (A, "38/4.0", True),
            (P, "3.9", False),
            (P, "3,7/4,0", False),
            (T, "4.0/4.0", False),
            (N, "3.6/3.0", True),
            (N, "3.6/4.0, dean's list 2024", False),
            (X, "5.2 out of 5", True),
            (X, "72%", False),
        ],
    ),
    ("gpa_above_scale", A, [made(detail="GPA: 9.1/4.0")], True),
    ("gpa_above_scale", X, [made(detail="Won 12/10 stars from the review board")], False),
    *_gpas(
        "gpa_scale",
        [
            (S, "3.8", True),
            (S, "3.8/4.0", False),
            (S, "3.77 out of 4.33", False),
            (S, "3.8 on 4.0", False),
            (P, "3.8 of 4.0", False),
            (T, "3.8 (4.0)", False),
            (A, "3.9 (major)", True),
            (A, "88%", False),
            (P, "First class", False),
            (T, "3.5 on a 4.0 scale", False),
            (N, "3.7", True),
            (N, "3.7 / 4", False),
            (X, "GPA 4.0", True),
            (X, "Distinction", False),
        ],
    ),
    ("gpa_scale", P, [made(detail="Cumulative GPA: 3.62")], True),
    ("gpa_scale", X, [made(detail="Managed 3.8 million in grants")], False),
    *[
        ("unfinished_wording", g, [made(status=LEFT, wording=w)], bad)
        for g, w, bad in [
            (S, "Studies toward [degree]", False),
            (S, "[degree]", True),
            (S, "", False),
            (A, "[degree], two years completed", True),
            (A, "Completed 90 credits of [degree]", False),
            (P, "[degree] (2 of 4 years)", True),
            (T, "Attended, [degree]", False),
            (T, "Three semesters of [degree]", False),
            (N, "[degree] candidate", True),
            (N, "[degree] (not completed)", False),
            (X, "[degree], Fernhill", True),
            (X, "Coursework in finance", False),
        ]
    ],
    *_dates(
        "degree_date_range",
        DONE,
        [
            (S, (2020, 8), (2024, 5), True),
            (S, None, (2024, 5), False),
            (A, (2016, None), (2020, None), True),
            (N, (2010, 8), (2014, 5), True),
            (N, None, (2014, None), False),
            (X, (1994, None), (1998, None), True),
        ],
    ),
    ("degree_date_range", P, [made(start=(2018, 8), end=(2022, 5))], True),
    ("degree_date_range", S, [made(start=(2024, 8), end=(2028, 5))], False),
    ("degree_date_range", S, [made(start=(2024, 8), end=(2028, 5), status=SOON)], False),
    ("degree_date_range", T, [made(start=(2015, 8), end=(2017, 5), status=LEFT)], False),
    (
        "degree_date_range",
        S,
        [made(start=(2023, 1), end=(2023, 5), title="Semester abroad, economics")],
        False,
    ),
    ("degree_date_range", X, [made(WORK, start=(2015, 1), end=(2020, 1))], False),
    *[
        ("newest_first", g, rows, bad)
        for g, rows, bad in [
            (S, [made(end=(2022, 5)), made(end=(2026, 5))], True),
            (S, [made(end=(2028, 5), status=SOON), made(end=(2024, 5))], False),
            (S, [made(end=(2024, 5)), made(start=(2024, 8), status=SOON)], True),
            (A, [made(WORK, present=True, start=(2020, 1)), made(WORK, end=(2019, 12))], False),
            (A, [made(WORK, end=(2019, 12)), made(WORK, present=True, start=(2020, 1))], True),
            (A, [made(WORK, end=(2021, None)), made(WORK, end=(2021, 6))], False),
            (S, [made(end=(2027, 5), status=SOON), made(CERT, (2026, 1), present=True)], False),
            (P, [made(WORK), made(WORK, end=(2021, 6))], False),
            (T, [made(AWARD, end=(2015, None)), made(AWARD, end=(2019, None))], True),
            (N, [made(WORK, end=(2018, 6)), made(WORK, end=(2022, 2))], True),
            (N, [made(WORK, end=(2022, 2)), made(WORK), made(WORK, end=(2018, 6))], False),
            (X, [made(WORK, end=(2008, None)), made(WORK, end=(2015, None))], True),
            (
                X,
                [
                    made(WORK, present=True, start=(2015, 1)),
                    made(WORK, present=True, start=(2019, 1)),
                ],
                False,
            ),
        ]
    ],
]
