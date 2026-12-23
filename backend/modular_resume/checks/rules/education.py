"""Degrees: whether they are finished, and marks that a reader could misread.

Whether a degree was earned is the user's statement. These rules only point at statements that
disagree with each other or with the calendar, and never fill one in.
"""

from __future__ import annotations

import re
from collections.abc import Iterator

from ...interfaces import CheckContext
from ...schema import (
    CheckCategory,
    EntryCategory,
    EntryStatus,
    Finding,
    PartialDate,
    ResolvedEntry,
    ResolvedSection,
    Severity,
    StudyKind,
)
from . import dates as calendar
from ._shared import WITH_ENTRIES, CheckRule, entries, entry_name, quoted, rule_info, show_date


def _over(date: PartialDate) -> bool:
    """Only after the stated month or year has ended: May 2026 is not over on 20 May."""
    now = calendar.today()
    return (date.year, date.month or 12) < (now.year, now.month)


def _ahead(date: PartialDate) -> bool:
    now = calendar.today()
    return (date.year, date.month or 1) > (now.year, now.month)


def _degrees(context: CheckContext) -> Iterator[tuple[ResolvedSection, ResolvedEntry]]:
    for section, entry in entries(context.document):
        if entry.content.category is EntryCategory.education:
            yield section, entry


def _expected_passed(context: CheckContext) -> list[Finding]:
    return [
        EXPECTED_PASSED.finding(
            f"{entry_name(entry)} says it is expected in {show_date(end)}, which has passed. "
            "Choose Finished if you completed it, or change the date.",
            section=section,
            item_id=entry.item_id,
            field="status",
        )
        for section, entry in entries(context.document)
        if entry.content.status is EntryStatus.expected
        and not entry.content.dates.present
        and (end := entry.content.dates.end) is not None
        and _over(end)
    ]


EXPECTED_PASSED = CheckRule(
    rule_info(
        "expected_date_passed",
        "Expected date has passed",
        "Finds degrees still marked as expected after the month or year you gave has ended.",
        CheckCategory.facts,
        Severity.suggestion,
        WITH_ENTRIES,
        experimental=True,
    ),
    _expected_passed,
)


def _finished_ahead(context: CheckContext) -> list[Finding]:
    return [
        FINISHED_AHEAD.finding(
            f"{entry_name(entry)} is marked as finished, but it ends in {show_date(end)}, which "
            "has not happened yet. Choose Still studying, or change the date.",
            section=section,
            item_id=entry.item_id,
            field="status",
        )
        for section, entry in _degrees(context)
        if entry.content.status is EntryStatus.completed
        and (end := entry.content.dates.end) is not None
        and _ahead(end)
    ]


FINISHED_AHEAD = CheckRule(
    rule_info(
        "finished_but_ahead",
        "Finished, but dated ahead",
        "Finds degrees marked as finished with an end date that has not happened yet.",
        CheckCategory.facts,
        Severity.suggestion,
        WITH_ENTRIES,
        experimental=True,
    ),
    _finished_ahead,
)


def _future_graduation(context: CheckContext) -> list[Finding]:
    return [
        FUTURE_GRADUATION.finding(
            f"{entry_name(entry)} ends in {show_date(end)}, which has not happened yet. "
            "Choose Still studying so it prints as expected. This note is only for you.",
            section=section,
            item_id=entry.item_id,
            field="status",
        )
        for section, entry in _degrees(context)
        if entry.content.status is EntryStatus.not_stated
        and (end := entry.content.dates.end) is not None
        and _ahead(end)
    ]


FUTURE_GRADUATION = CheckRule(
    rule_info(
        "future_graduation",
        "Graduation date ahead",
        "A private note when a degree ends in the future and nothing says that it is not finished "
        "yet. It is never exported.",
        CheckCategory.facts,
        Severity.note,
        WITH_ENTRIES,
        experimental=True,
    ),
    _future_graduation,
)


def _still_current(context: CheckContext) -> list[Finding]:
    words = {
        EntryStatus.completed: "finished",
        EntryStatus.not_completed: "left before finishing",
    }
    return [
        STILL_CURRENT.finding(
            f"{entry_name(entry)} is marked as {words[entry.content.status]}, but its dates run to "
            "the present. Give it an end date, or change the choice.",
            section=section,
            item_id=entry.item_id,
            field="dates",
        )
        for section, entry in entries(context.document)
        if entry.content.dates.present and entry.content.status in words
    ]


STILL_CURRENT = CheckRule(
    rule_info(
        "finished_but_current",
        "Finished, but still current",
        "Finds degrees marked as finished or left whose dates still say Present.",
        CheckCategory.facts,
        Severity.suggestion,
        WITH_ENTRIES,
        experimental=True,
    ),
    _still_current,
)

_NUMBER = r"\d+(?:[.,]\d+)?"
_SCALED = re.compile(rf"({_NUMBER})\s*(?:/|\bout of\b)\s*({_NUMBER})", re.IGNORECASE)
_GPA_LINE = re.compile(r"\bG\.?P\.?A\b", re.IGNORECASE)
_SAYS_SCALE = re.compile(
    rf"/|%|\bscale\b|\bper ?cent\b|{_NUMBER}\s*(?:(?:out )?of|on)\s*(?:an? )?{_NUMBER}"
    rf"|{_NUMBER}\s*\({_NUMBER}\)",
    re.IGNORECASE,
)


def _marks(context: CheckContext) -> Iterator[tuple[ResolvedSection, ResolvedEntry, str, str]]:
    """GPA parts, and detail lines that name a GPA, with the field each one is in."""
    for section, entry in entries(context.document):
        if section.condensed:
            continue  # One-line entries print neither.
        for part in entry.content.study:
            if part.kind is StudyKind.gpa and part.text.strip():
                yield section, entry, "study", part.text
        for detail in entry.content.details:
            if _GPA_LINE.search(detail):
                yield section, entry, "details", detail


def _value(text: str) -> float:
    return float(text.replace(",", "."))


def _gpa_above_scale(context: CheckContext) -> list[Finding]:
    findings = []
    for section, entry, field, text in _marks(context):
        match = _SCALED.search(text)
        if match and _value(match[1]) > _value(match[2]):
            findings.append(
                GPA_ABOVE_SCALE.finding(
                    f"The GPA {match[1]} is above its scale of {match[2]}. Check both numbers. "
                    "Some schools do award more than the scale, and then this is fine.",
                    section=section,
                    item_id=entry.item_id,
                    field=field,
                    excerpt=text,
                )
            )
    return findings


GPA_ABOVE_SCALE = CheckRule(
    rule_info(
        "gpa_above_scale",
        "GPA above its scale",
        "Finds a GPA that is higher than the scale written beside it, which is often a typo.",
        CheckCategory.facts,
        Severity.suggestion,
        WITH_ENTRIES,
        experimental=True,
    ),
    _gpa_above_scale,
)


def _gpa_scale(context: CheckContext) -> list[Finding]:
    return [
        GPA_SCALE.finding(
            f"{entry_name(entry)} shows a GPA without its scale. Add it, for example 3.7/4.0, "
            "because schools use different ones.",
            section=section,
            item_id=entry.item_id,
            field=field,
            excerpt=text,
        )
        for section, entry, field, text in _marks(context)
        if re.search(r"\d", text) and not _SAYS_SCALE.search(text)
    ]


GPA_SCALE = CheckRule(
    rule_info(
        "gpa_scale",
        "GPA with its scale",
        "Finds a GPA written without the scale it is measured on.",
        CheckCategory.writing,
        Severity.suggestion,
        WITH_ENTRIES,
        needs_format=True,
        experimental=True,
    ),
    _gpa_scale,
)

_SAYS_UNFINISHED = re.compile(
    r"\b(course ?work|courses?|classes|stud(?:y|ies|ied)|towards?|attended|credits?|units|"
    r"incomplete|uncompleted|unfinished|partial(?:ly)?|part of|no degree|without|not|never|"
    r"didn['\u2019]t|left|withdrew|withdrawn|discontinued|paused|years? of|semesters? of|"
    r"terms? of|abd|all but)\b",
    re.IGNORECASE,
)


def _unfinished_wording(context: CheckContext) -> list[Finding]:
    return [
        UNFINISHED_WORDING.finding(
            f"You marked this as left before finishing, but {quoted(entry.printed.title)} can be "
            "read as a finished degree. Coursework toward the degree is a common way to say it.",
            section=section,
            item_id=entry.item_id,
            field="unfinished_wording",
            excerpt=entry.printed.title,
        )
        for section, entry in entries(context.document)
        if entry.content.status is EntryStatus.not_completed
        and entry.content.unfinished_wording.strip()
        and not _SAYS_UNFINISHED.search(entry.printed.title)
    ]


UNFINISHED_WORDING = CheckRule(
    rule_info(
        "unfinished_wording",
        "Unfinished degree says so",
        "Finds your own wording for an unfinished degree when nothing in it says it is unfinished.",
        CheckCategory.facts,
        Severity.suggestion,
        WITH_ENTRIES,
        experimental=True,
    ),
    _unfinished_wording,
)

# Time spent somewhere is the point of these, so their range is worth keeping.
_STAY = re.compile(
    r"\b(exchange|abroad|visiting|semester|summer|non-degree|boot ?camp|certificate)\b",
    re.IGNORECASE,
)


def _degree_date_range(context: CheckContext) -> list[Finding]:
    findings = []
    for section, entry in _degrees(context):
        content, dates = entry.content, entry.content.dates
        finished = content.status is EntryStatus.completed or (
            content.status is EntryStatus.not_stated and dates.end is not None and _over(dates.end)
        )
        if not (finished and dates.start and dates.end and content.title.strip()):
            continue
        if _STAY.search(content.title):
            continue
        findings.append(
            DEGREE_DATE_RANGE.finding(
                f"{entry_name(entry)} shows when you started and finished. This format shows only "
                "the graduation date for a finished degree.",
                section=section,
                item_id=entry.item_id,
                field="dates",
            )
        )
    return findings


DEGREE_DATE_RANGE = CheckRule(
    rule_info(
        "degree_date_range",
        "Graduation date only",
        "Finds finished degrees that show the years attended as well as the graduation date.",
        CheckCategory.layout,
        Severity.suggestion,
        WITH_ENTRIES,
        needs_format=True,
        experimental=True,
    ),
    _degree_date_range,
)

PLUGINS = [
    EXPECTED_PASSED,
    FUTURE_GRADUATION,
    FINISHED_AHEAD,
    STILL_CURRENT,
    GPA_ABOVE_SCALE,
    GPA_SCALE,
    UNFINISHED_WORDING,
    DEGREE_DATE_RANGE,
]
