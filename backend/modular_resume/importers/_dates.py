"""Finds date ranges in text and keeps the precision the author gave."""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..schema import DateRange, EntryStatus, PartialDate

_NAMES = "jan feb mar apr may jun jul aug sep oct nov dec".split()
_MONTH = (
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?"
    r"|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?"
)
_SEASON = r"(?:spring|summer|fall|autumn|winter)"
_YEAR = r"(?:19|20)\d\d"
_POINT = (
    rf"(?:{_MONTH},?\s+(?:\d{{1,2}},?\s+)?{_YEAR}|{_SEASON},?\s+{_YEAR}"
    rf"|\d{{1,2}}/\d{{1,2}}/{_YEAR}|(?:0?[1-9]|1[0-2])[/.]{_YEAR}"
    rf"|{_YEAR}[-/.](?:0[1-9]|1[0-2])(?!\d)|{_YEAR})"
)
_NOW = r"(?:present|current|now|ongoing|today|in progress)"
_TO = r"\s*(?:-|\u2010|\u2011|\u2013|\u2014|\bto\b|\buntil\b|\bthrough\b)\s*"  # hyphens and dashes
_AFTER_GOAL = r"(?:\s+(?:to\s+graduate|expected|anticipated|graduation|grad\b\.?|completion|degree|date|in|by)){0,4}"


def _range(goal: str) -> re.Pattern[str]:
    """`goal` matches the words that say a date has not come yet."""
    prefix = (
        rf"(?P<prefix>(?:degree\s+)?(?:{goal}|graduat(?:ed|ion|ing)|since|from|date)"
        rf"{_AFTER_GOAL}:?\s+)?"
    )
    between = rf"(?:\(?(?:{goal}){_AFTER_GOAL}:?\s+)?"
    # Followed by more words, 'expected' is part of a sentence.
    suffix = (
        rf"(?:,?\s+\(?(?:(?:graduation|completion|degree)\s+)?(?:{goal}){_AFTER_GOAL}\)?"
        r"(?=\s*(?:$|[|•·;,)\u2013\u2014-])))?"
    )
    return re.compile(
        rf"(?<![\w$/.,-]){prefix}(?:(?P<a>{_POINT})(?:{_TO}{between}(?P<b>{_POINT}|{_NOW}))?"
        rf"|(?P<m>{_MONTH}|{_SEASON}){_TO}{between}(?P<c>{_POINT})){suffix}(?![\w%/]|,\d|-\d)",
        re.IGNORECASE,
    )


_GOAL = r"\b(?:expected|anticipated|projected|will\s+graduate)\b"
_RANGE = _range(_GOAL)
# Beside a degree 'Exp.' is short for expected. Elsewhere it means experience or expires.
_DEGREE_GOAL = rf"{_GOAL}|\bexp\."
_DEGREE_RANGE = _range(_DEGREE_GOAL)
_UNFINISHED = re.compile(rf"{_DEGREE_GOAL}|graduating|to\s+graduate|in progress", re.IGNORECASE)
_GOAL_WORD = re.compile(rf"{_DEGREE_GOAL}|\bgraduating\b", re.IGNORECASE)
_SEPARATORS = "|•·;,()[]:\u2013\u2014-"


@dataclass(frozen=True)
class FoundDate:
    dates: DateRange
    start: int
    end: int
    is_range: bool
    guessed: bool
    season: bool
    status: EntryStatus = EntryStatus.not_stated  # only from words, never from today's date


def _point(text: str) -> tuple[PartialDate, bool]:
    """(date, whether a season was dropped)"""
    lowered = text.lower()
    found = re.search(_YEAR, text)
    assert found  # noqa: S101  every _POINT holds a year
    year = int(found.group())
    if lowered[:3] in _NAMES:
        return PartialDate(year=year, month=_NAMES.index(lowered[:3]) + 1), False
    numbers = [int(n) for n in re.findall(r"\d+", text)]
    if len(numbers) > 1:
        month = numbers[1] if numbers[0] == year else numbers[0]
        return PartialDate(year=year, month=month if 1 <= month <= 12 else None), False
    return PartialDate(year=year), bool(re.match(_SEASON, lowered))


def _read(found: re.Match[str]) -> FoundDate:
    a, b, month, c = found["a"], found["b"], found["m"], found["c"]
    prefix = (found["prefix"] or "").lower()
    season = False
    start = end = None
    present = False
    if month:
        end, season = _point(c)
        # 'June to August 2023' gives the year once, for both months.
        start, dropped = _point(f"{month} {end.year}")
        season = season or dropped
    elif b:
        start, season = _point(a)
        if re.fullmatch(_NOW, b, re.IGNORECASE):
            present = True
        else:
            end, dropped = _point(b)
            season = season or dropped
    else:
        end, season = _point(a)
        if prefix.startswith("since"):
            start, end, present = end, None, True
    backwards = bool(start and end and (start.year, start.month or 0) > (end.year, end.month or 12))
    status = EntryStatus.not_stated
    if _UNFINISHED.search(found.group()):
        status = EntryStatus.expected
    elif prefix.startswith("graduated"):
        status = EntryStatus.completed
    return FoundDate(
        dates=DateRange(start=start, end=end, present=present),
        start=found.start(),
        end=found.end(),
        is_range=bool(b or month) or present,
        guessed=backwards or season or bool(prefix) or status is not EntryStatus.not_stated,
        season=season,
        status=status,
    )


def has_goal_word(text: str) -> bool:
    """Only for text beside a degree, where such a word says that it is not finished."""
    return _GOAL_WORD.search(text) is not None


def find_date(text: str, *, degree: bool = False) -> FoundDate | None:
    """A date set apart from the words around it: at an edge or between separators.

    A year inside a phrase, such as 'the 2020 census', is not a date of the entry.
    """
    best: FoundDate | None = None
    for found in (_DEGREE_RANGE if degree else _RANGE).finditer(text):
        before, after = text[: found.start()].rstrip(), text[found.end() :].strip()
        closes = not after.strip(".)]") or after[0] in _SEPARATORS
        opens = not before or before[-1] in _SEPARATORS or not after.strip(".)]")
        if not (closes and opens):
            continue
        candidate = _read(found)
        if best is None or (candidate.is_range and not best.is_range):
            best = candidate
    return best
