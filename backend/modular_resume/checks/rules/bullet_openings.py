"""Opening verbs: is there one, and is it always the same one."""

from __future__ import annotations

from collections import defaultdict

from ...interfaces import CheckContext
from ...schema import CheckCategory, Finding, Severity
from ._shared import (
    LINKEDIN,
    RESUME,
    WITH_ENTRIES,
    CheckRule,
    PlacedBullet,
    quoted,
    rule_info,
    work_bullets,
)
from ._verbs import opening, opening_verb, opens_without_verb

ALWAYS_TOO_MANY = 4
TOO_MANY = 3
TOO_LARGE_A_SHARE = 0.2


def _action_verb(context: CheckContext) -> list[Finding]:
    return [
        ACTION_VERB.finding(
            f"This opens with {quoted(opening(placed.text)[0])}. "
            "Could it open with what you did, such as built, taught or repaired?",
            section=placed.section,
            item_id=placed.bullet.item_id,
            excerpt=opening(placed.text)[0],
        )
        for placed in work_bullets(context.document)
        if opens_without_verb(placed.text)
    ]


ACTION_VERB = CheckRule(
    rule_info(
        "action_verb",
        "Opens with a verb",
        "Looks at the first word of each work, project or volunteering bullet. Opening with a verb "
        "tells the reader what you did before anything else.",
        CheckCategory.writing,
        Severity.suggestion,
        WITH_ENTRIES,
    ),
    _action_verb,
)


def _repeated_verb(context: CheckContext) -> list[Finding]:
    groups: dict[str, list[PlacedBullet]] = defaultdict(list)
    total = 0
    for placed in work_bullets(context.document):
        total += 1
        verb = opening_verb(placed.text)
        if verb:
            groups[verb].append(placed)
    findings = []
    for uses in groups.values():
        count = len(uses)
        if count < TOO_MANY or (count < ALWAYS_TOO_MANY and count <= total * TOO_LARGE_A_SHARE):
            continue
        last = uses[-1]
        word = opening(last.text)[0]
        findings.append(
            REPEATED_VERB.finding(
                f"{count} of {total} bullets open with a form of {quoted(word.lower())}. "
                "Would a more specific verb fit some of them?",
                section=last.section,
                item_id=last.bullet.item_id,
                excerpt=word,
            )
        )
    return findings


REPEATED_VERB = CheckRule(
    rule_info(
        "repeated_verb",
        "Varied opening verbs",
        "Counts how often bullets open with the same verb. Repeating one verb can make different "
        "kinds of work read as the same task.",
        CheckCategory.writing,
        Severity.suggestion,
        [RESUME, LINKEDIN],
        experimental=True,
    ),
    _repeated_verb,
)

PLUGINS = [ACTION_VERB, REPEATED_VERB]
