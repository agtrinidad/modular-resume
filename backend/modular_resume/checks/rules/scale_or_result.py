"""Does a bullet say how much, how often, or what came of it."""

from __future__ import annotations

import re

from ...interfaces import CheckContext
from ...schema import CheckCategory, Finding, Severity
from ._shared import LINKEDIN, RESUME, CheckRule, rule_info, work_bullets

_NUMBER_WORDS = (
    r"one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|"
    r"sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|"
    r"hundreds?|thousands?|millions?|billions?|dozens?|half|third|quarter of|doubl(?:e|ed|ing)|"
    r"tripl(?:e|ed|ing)|quadrupled|halved|halving|single|twice|first"
)
_FREQUENCY = (
    r"daily|nightly|weekly|biweekly|monthly|yearly|annually|hourly|"
    r"(?:every|each|per|an?) (?:day|night|shift|week|month|quarter|season|semester|term|year|hour|"
    r"morning|patient|region|site|store)"
)
_REACH = r"nationwide|statewide|citywide|company-?wide|district-?wide|worldwide|global(?:ly)?"
# A clause that says what changed, or what the work was meant to change.
_OUTCOME = (
    r"so that|so (?:the|they|we|staff|patients|customers)|in order to|result(?:ed|ing) in|"
    r"le(?:d|ading) to|which \w+|that (?:\w+ed|cut|won|led|now|still|helped)|"
    r"(?:sav|cutt?|reduc|increas|improv|lower|rais|boost|grow|speed|shorten|prevent|avoid|enabl|"
    r"allow|bring|keep|eliminat|free|help|mak|turn|end|clos|attract|earn|winn|restor|expand)ing|"
    r"to (?:\w+ly )?(?:help|reduce|cut|improve|increase|raise|support|show|shape|stop|prevent|"
    r"avoid|keep|save|make|let|get|bring|focus|speed|shorten|lower|protect|ensure|enable|allow|"
    r"attract|win|free|meet|expand|grow|add|find|plan|flag|restore|give|fund)|"
    r"without|back (?:in)?to|ahead of schedule|under budget|on time"
)
_OUTCOME_VERBS = (
    r"reduced|increased|improved|grew|won|cut|raised|saved|lowered|eliminated|recovered|"
    r"shortened|boosted|earned|exceeded|relieved|restored|prevented|sold|surpassed"
)
_STATED = re.compile(rf"\d|\b(?:{_NUMBER_WORDS}|{_FREQUENCY}|{_REACH}|{_OUTCOME})\b", re.IGNORECASE)
_OPENS_WITH_OUTCOME = re.compile(rf"(?:\w+ly )?(?:{_OUTCOME_VERBS})\b", re.IGNORECASE)


def says_scale_or_result(text: str) -> bool:
    # "Level 1" style labels aside, a digit nearly always states a size, so digits count.
    if _STATED.search(text):
        return True
    opens = _OPENS_WITH_OUTCOME.match(text)
    return opens is not None and len(text.split()) >= 4


def _run(context: CheckContext) -> list[Finding]:
    return [
        PLUGIN.finding(
            "Is there a size, a frequency or a result here that you could support? "
            "It does not need to be a number, and it is fine to leave this as it is.",
            section=placed.section,
            item_id=placed.bullet.item_id,
            excerpt=placed.text,
        )
        for placed in work_bullets(context.document)
        if not says_scale_or_result(placed.text)
    ]


PLUGIN = CheckRule(
    rule_info(
        "scale_or_result",
        "Scale or result",
        "Asks about bullets that name a task without saying how large it was, how often it "
        "happened or what came of it. Only add what you can back up.",
        CheckCategory.writing,
        Severity.suggestion,
        [RESUME, LINKEDIN],
    ),
    _run,
)
