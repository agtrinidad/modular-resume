"""Bullets where some end with a period and some do not."""

from __future__ import annotations

import re

from ...interfaces import CheckContext
from ...schema import CheckCategory, Finding, Severity
from ._shared import CV, LINKEDIN, RESUME, CheckRule, printed_bullets, rule_info

# These end with a period whichever style the writer uses, so they say nothing about it.
_ABBREVIATION = re.compile(
    r"(?:\b(?:etc|inc|ltd|co|corp|jr|sr|dept|univ|st|vs)|\b[A-Za-z]\.\w)\.$", re.I
)


def ends_with_period(text: str) -> bool | None:
    """None when the ending does not show a style."""
    end = text.rstrip().rstrip("\"'\u201d\u2019)")
    if not end or end.endswith(("?", "!", ":", "...", "\u2026")) or _ABBREVIATION.search(end):
        return None
    return end.endswith(".")


def _run(context: CheckContext) -> list[Finding]:
    styles = [(p, ends_with_period(p.text)) for p in printed_bullets(context.document)]
    with_period = [p for p, style in styles if style is True]
    without = [p for p, style in styles if style is False]
    if not with_period or not without:
        return []
    fewer, more, advice = (
        (with_period, without, "This ends with a period")
        if len(with_period) <= len(without)
        else (without, with_period, "This has no period at the end")
    )
    return [
        PLUGIN.finding(
            f"{advice}, unlike {len(more)} other bullet{'s' if len(more) > 1 else ''}. "
            "Either style works if it is the same throughout.",
            section=placed.section,
            item_id=placed.bullet.item_id,
            excerpt=placed.text[-20:],
        )
        for placed in fewer
    ]


PLUGIN = CheckRule(
    rule_info(
        "end_punctuation",
        "Consistent bullet endings",
        "Finds bullets that end differently from most of the others, with or without a period.",
        CheckCategory.writing,
        Severity.suggestion,
        [RESUME, CV, LINKEDIN],
        experimental=True,
    ),
    _run,
)
