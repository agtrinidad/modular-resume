"""Content or settings that the chosen template would silently leave out."""

from __future__ import annotations

from ...interfaces import CheckContext
from ...schema import CheckCategory, EntryStatus, Finding, Severity
from ._shared import PRINTED, CheckRule, entries, rule_info


def _run(context: CheckContext) -> list[Finding]:
    template, document = context.template, context.document
    if template is None:
        return []
    placed = [entry for _, entry in entries(document)]
    says_status = any(
        e.content.status in {EntryStatus.expected, EntryStatus.not_completed} for e in placed
    )
    missing = [
        name
        for feature, used, name in (
            ("study", says_status, "whether a degree is finished"),
            ("study", any(e.printed.lines for e in placed), "majors, minors and other study lines"),
            ("location_right", document.layout.location_place == "right", "locations on the right"),
            ("title_first", any(s.title_first for s in document.sections), "titles first"),
        )
        if used and feature not in template.supports
    ]
    return [
        PLUGIN.finding(
            f"The template {template.name} does not print {name}. Choose another template, or "
            "ask its author to add it.",
            field="template_id",
        )
        for name in missing
    ]


PLUGIN = CheckRule(
    rule_info(
        "template_support",
        "Template prints everything",
        "Finds content or layout settings that your template does not support, so nothing goes "
        "missing without notice.",
        CheckCategory.layout,
        Severity.suggestion,
        PRINTED,
        experimental=True,
    ),
    _run,
)
