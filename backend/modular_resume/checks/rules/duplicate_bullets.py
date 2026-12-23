"""The same bullet printed twice."""

from __future__ import annotations

from ...interfaces import CheckContext
from ...schema import CheckCategory, Finding, Severity
from ._shared import WITH_ENTRIES, CheckRule, comparable, printed_bullets, rule_info


def _run(context: CheckContext) -> list[Finding]:
    seen: dict[str, str] = {}
    findings = []
    for placed in printed_bullets(context.document):
        key = comparable(placed.text)
        if not key:
            continue
        if key in seen:
            where = f" in {seen[key]}" if seen[key] else ""
            findings.append(
                PLUGIN.finding(
                    f"This bullet already appears earlier{where}. Remove or hide one of them.",
                    section=placed.section,
                    item_id=placed.bullet.item_id,
                    excerpt=placed.text,
                )
            )
        else:
            seen[key] = placed.section.title
    return findings


PLUGIN = CheckRule(
    rule_info(
        "duplicate_bullets",
        "Repeated bullets",
        "Finds bullets with the same words, ignoring capitals and punctuation.",
        CheckCategory.facts,
        Severity.error,
        WITH_ENTRIES,
    ),
    _run,
)
