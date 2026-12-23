"""Bullets that are hard to scan, or too short to say anything."""

from __future__ import annotations

from ...interfaces import CheckContext
from ...schema import CheckCategory, Finding, Severity
from ._shared import LINKEDIN, RESUME, CheckRule, rule_info, work_bullets
from ._verbs import word_count

LONGEST = 35
SHORTEST = 4


def _run(context: CheckContext) -> list[Finding]:
    findings = []
    for placed in work_bullets(context.document):
        count = word_count(placed.text)
        if count > LONGEST:
            message = f"This bullet has {count} words. Could it be split, or lose a detail?"
        elif count < SHORTEST:
            message = "This bullet is very short. Is there a detail that would make it clearer?"
        else:
            continue
        findings.append(
            PLUGIN.finding(
                message,
                section=placed.section,
                item_id=placed.bullet.item_id,
                excerpt=placed.text,
            )
        )
    return findings


PLUGIN = CheckRule(
    rule_info(
        "bullet_length",
        "Bullet length",
        f"Finds bullets over {LONGEST} words, which are hard to scan, and bullets under "
        f"{SHORTEST} words, which rarely say enough.",
        CheckCategory.writing,
        Severity.suggestion,
        [RESUME, LINKEDIN],
    ),
    _run,
)
