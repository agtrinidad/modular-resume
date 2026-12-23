"""Dates that contradict each other, mix precision or leave a long gap."""

from __future__ import annotations

import datetime
from dataclasses import dataclass
from itertools import combinations

from ...interfaces import CheckContext
from ...schema import (
    CheckCategory,
    DateRange,
    EntryCategory,
    EntryStatus,
    Finding,
    PartialDate,
    ResolvedEntry,
    ResolvedSection,
    Severity,
)
from ._shared import (
    CV,
    RESUME,
    WITH_ENTRIES,
    CheckRule,
    comparable,
    entries,
    entry_name,
    rule_info,
    show_date,
)

JOBS = frozenset({EntryCategory.work, EntryCategory.volunteering})
GAP_MONTHS = 6


def today() -> datetime.date:
    return datetime.date.today()


def _first(date: PartialDate) -> int:
    return date.year * 12 + (date.month or 1) - 1


def _last(date: PartialDate) -> int:
    return date.year * 12 + (date.month or 12) - 1


def date_problem(dates: DateRange, *, is_job: bool, now: datetime.date) -> str | None:
    """Only certain contradictions: '2023 to March 2023' can be true, so it passes."""
    start, end = dates.start, dates.end
    if end is None:
        return None
    if start is not None and _last(end) < _first(start):
        return (
            f"ends in {show_date(end)}, before it starts in {show_date(start)}. Check both dates."
        )
    if is_job and _first(end) > now.year * 12 + now.month - 1:
        return (
            f"ends in {show_date(end)}, which has not happened yet. "
            "If you still work there, mark it as current."
        )
    return None


def _date_order(context: CheckContext) -> list[Finding]:
    findings = []
    for section, entry in entries(context.document):
        problem = date_problem(
            entry.content.dates, is_job=entry.content.category in JOBS, now=today()
        )
        if problem:
            findings.append(
                DATE_ORDER.finding(
                    f"{entry_name(entry)} {problem}",
                    section=section,
                    item_id=entry.item_id,
                    field="dates",
                )
            )
    return findings


DATE_ORDER = CheckRule(
    rule_info(
        "date_order",
        "Dates in order",
        "Finds entries that end before they start, and past jobs that end in the future. "
        "Expected graduation dates are fine.",
        CheckCategory.facts,
        Severity.error,
        WITH_ENTRIES,
    ),
    _date_order,
)

# Awards and publications often carry only a year by convention.
_PRECISION_SCOPE = frozenset(
    {
        EntryCategory.work,
        EntryCategory.volunteering,
        EntryCategory.project,
        EntryCategory.education,
    }
)


def _date_precision(context: CheckContext) -> list[Finding]:
    if context.document.layout.date_format == "yyyy":
        return []  # Every date prints as a year, so nothing looks mixed.
    year_only, with_month = [], 0
    for _, entry in entries(context.document):
        if entry.content.category not in _PRECISION_SCOPE:
            continue
        dates = [d for d in (entry.content.dates.start, entry.content.dates.end) if d]
        # A year is enough for a degree already earned, so it is never the odd one out.
        earned = (
            entry.content.category is EntryCategory.education
            and entry.content.status is not EntryStatus.expected
        )
        if any(d.month is None for d in dates) and not earned:
            year_only.append(entry_name(entry))
        with_month += any(d.month is not None for d in dates)
    if not year_only or not with_month:
        return []
    names = ", ".join(year_only[:3]) + (" and others" if len(year_only) > 3 else "")
    return [
        DATE_PRECISION.finding(
            f"Some dates show a month and some only a year: {names}. Add the months you know, "
            "or choose the year-only date format in the layout settings.",
            field="dates",
        )
    ]


DATE_PRECISION = CheckRule(
    rule_info(
        "date_precision",
        "Matching date detail",
        "Finds documents where some jobs, projects or degrees show months and others only years.",
        CheckCategory.facts,
        Severity.suggestion,
        WITH_ENTRIES,
        experimental=True,
    ),
    _date_precision,
)


def _differs(one: PartialDate | None, two: PartialDate | None) -> bool:
    """2021 and March 2021 agree; only certain differences count."""
    if one is None or two is None:
        return False
    return _last(one) < _first(two) or _last(two) < _first(one)


def _overlap(one: DateRange, two: DateRange) -> bool:
    def bounds(dates: DateRange) -> tuple[int, int]:
        start = _first(dates.start) if dates.start else (_first(dates.end) if dates.end else 0)
        end = _last(dates.end) if dates.end else (10**6 if dates.present else start)
        return start, end

    (a, b), (c, d) = bounds(one), bounds(two)
    return a <= d and c <= b


def dates_conflict(one: DateRange, two: DateRange) -> bool:
    """For one role listed twice. Separate spells in the same role do not overlap, so they pass."""
    ended = (one.present and two.end is not None) or (two.present and one.end is not None)
    differs = _differs(one.start, two.start) or _differs(one.end, two.end) or ended
    return differs and _overlap(one, two)


def _date_conflict(context: CheckContext) -> list[Finding]:
    findings = []
    placed = [
        (section, entry)
        for section, entry in entries(context.document)
        if entry.content.category in JOBS and entry.content.organization.strip()
    ]
    for (_, one), (section, two) in combinations(placed, 2):
        same = all(
            comparable(getattr(one.content, name)) == comparable(getattr(two.content, name))
            for name in ("organization", "title")
        )
        if same and dates_conflict(one.content.dates, two.content.dates):
            role = two.content.title or "the same role"
            findings.append(
                DATE_CONFLICT.finding(
                    f"{two.content.organization} lists {role} twice with different dates. "
                    "Check which dates are right.",
                    section=section,
                    item_id=two.item_id,
                    field="dates",
                )
            )
    return findings


DATE_CONFLICT = CheckRule(
    rule_info(
        "date_conflict",
        "Dates that disagree",
        "Finds the same role at the same organization listed twice with overlapping dates that do "
        "not match. Different roles at one organization are fine.",
        CheckCategory.facts,
        Severity.error,
        WITH_ENTRIES,
        experimental=True,
    ),
    _date_conflict,
)

_COVERS_TIME = JOBS | {
    EntryCategory.education,
    EntryCategory.training,
    EntryCategory.career_break,
    EntryCategory.project,
}


@dataclass(frozen=True)
class _Span:
    start: int | None
    end: int
    section: ResolvedSection
    entry: ResolvedEntry


def _spans(context: CheckContext) -> list[_Span]:
    now = today()
    spans = []
    for section, entry in entries(context.document):
        dates = entry.content.dates
        if entry.content.category not in _COVERS_TIME:
            continue
        end = now.year * 12 + now.month - 1 if dates.present else None
        if dates.end is not None:
            end = _last(dates.end)
        elif end is None and dates.start is not None:
            end = _last(dates.start)
        if end is not None:
            start = _first(dates.start) if dates.start else None
            spans.append(_Span(start, end, section, entry))
    return sorted(spans, key=lambda s: (s.end if s.start is None else s.start, s.end))


def _length(months: int) -> str:
    years, rest = divmod(months, 12)
    parts = [f"{n} {unit}{'s' * (n != 1)}" for n, unit in ((years, "year"), (rest, "month")) if n]
    return " and ".join(parts)


def _date_gap(context: CheckContext) -> list[Finding]:
    if not any(e.content.category in JOBS for _, e in entries(context.document)):
        return []  # With no job entered yet, the time between two schools is not a gap.
    findings = []
    latest: _Span | None = None
    for span in _spans(context):
        # Without a start date we cannot tell how far back an entry reaches, so assume no gap.
        if latest is not None and span.start is not None:
            months = span.start - latest.end - 1
            if months > GAP_MONTHS:
                findings.append(
                    DATE_GAP.finding(
                        f"{_length(months)} passed between {entry_name(latest.entry)} and "
                        f"{entry_name(span.entry)}. This note is only for you, in case someone "
                        "asks. Gaps are common and nothing needs to change.",
                        section=span.section,
                        item_id=span.entry.item_id,
                        field="dates",
                    )
                )
        if latest is None or span.end > latest.end:
            latest = span
    return findings


DATE_GAP = CheckRule(
    rule_info(
        "date_gap",
        "Time between entries",
        f"A private note when more than {GAP_MONTHS} months pass between entries. It is never "
        "exported. Career breaks you list count as covered time.",
        CheckCategory.facts,
        Severity.note,
        [RESUME, CV],
        experimental=True,
    ),
    _date_gap,
)


def _this_month() -> int:
    return today().year * 12 + today().month - 1


def _latest(entry: ResolvedEntry) -> DateRange | None:
    """The range to order by, or None when an entry has nothing certain to compare."""
    dates = entry.content.dates
    if dates.present or (entry.content.status is EntryStatus.expected and dates.end is None):
        return None  # Current entries come first among themselves in any order.
    end = dates.end or dates.start
    return DateRange(start=end, end=end) if end else None


def _is_current(entry: ResolvedEntry) -> bool:
    dates = entry.content.dates
    still_studying = entry.content.status is EntryStatus.expected and dates.start is not None
    return dates.present or (still_studying and dates.end is None)


def _newest_first(context: CheckContext) -> list[Finding]:
    findings = []
    for section in context.document.sections:
        above: ResolvedEntry | None = None
        for entry in section.entries:
            when, before = _latest(entry), _latest(above) if above else None
            older_above = (
                before is not None
                and before.end is not None
                and (
                    # A degree still to be earned is no older than something under way now.
                    (_is_current(entry) and _last(before.end) < _this_month())
                    or (
                        when is not None
                        and when.start is not None
                        and _last(before.end) < _first(when.start)
                    )
                )
            )
            if older_above and above is not None:
                findings.append(
                    NEWEST_FIRST.finding(
                        f"{entry_name(entry)} is more recent than {entry_name(above)} above it. "
                        "This format lists the newest first.",
                        section=section,
                        item_id=entry.item_id,
                        field="dates",
                    )
                )
                break  # One entry out of place is enough to look at the whole section.
            if when is not None or _is_current(entry):
                above = entry
    return findings


NEWEST_FIRST = CheckRule(
    rule_info(
        "newest_first",
        "Newest first",
        "Finds sections where a more recent entry stands below an older one.",
        CheckCategory.layout,
        Severity.suggestion,
        WITH_ENTRIES,
        needs_format=True,
        experimental=True,
    ),
    _newest_first,
)

PLUGINS = [DATE_ORDER, DATE_PRECISION, DATE_CONFLICT, DATE_GAP, NEWEST_FIRST]
