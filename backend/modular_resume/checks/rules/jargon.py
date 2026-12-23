"""Words the user has decided to keep out of what they send."""

from __future__ import annotations

import re

from ...interfaces import CheckContext
from ...schema import CheckCategory, Finding, Severity
from ._shared import ALL_TYPES, CheckRule, prose, quoted, rule_info


def _pattern(word: str) -> re.Pattern[str]:
    spaced = r"\s+".join(map(re.escape, word.split()))
    # Not \b, which fails beside marks such as the ones in "R&D" or "C++".
    # An abbreviation is matched as written, so "IT" does not match "it".
    return re.compile(rf"(?<!\w){spaced}(?!\w)", 0 if word.isupper() else re.IGNORECASE)


def _jargon(context: CheckContext) -> list[Finding]:
    words = [(w, _pattern(w.word)) for w in context.jargon if w.word.strip()]
    return [
        JARGON.finding(
            f"{quoted(match.group())} is on your list of words to avoid."
            + (f" You could say {quoted(word.instead)}." if word.instead else ""),
            section=piece.section,
            item_id=piece.item_id,
            field=piece.field,
            excerpt=match.group(),
        )
        for piece in prose(context.document)
        for word, pattern in words
        if (match := pattern.search(piece.text))
    ]


JARGON = CheckRule(
    rule_info(
        "jargon",
        "Your words to avoid",
        "Finds the words you listed under Settings, such as internal project names or terms from "
        "a field you are leaving. The list starts empty and only you fill it.",
        CheckCategory.writing,
        Severity.suggestion,
        ALL_TYPES,
    ),
    _jargon,
)

PLUGIN = JARGON
