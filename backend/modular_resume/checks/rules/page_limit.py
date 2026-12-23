"""Page count against the limit the user set."""

from __future__ import annotations

from ...interfaces import CheckContext
from ...schema import CheckCategory, Finding, Severity
from ._shared import PRINTED, CheckRule, rule_info


def _run(context: CheckContext) -> list[Finding]:
    pages, limit = context.page_count, context.document.layout.page_limit
    if pages is None or limit is None or pages <= limit:
        return []
    return [
        PLUGIN.finding(
            f"This runs to {pages} pages and your limit is {limit}. "
            "Raise the limit in the layout settings if you want the extra space, or trim to fit.",
            field="layout.page_limit",
        )
    ]


PLUGIN = CheckRule(
    rule_info(
        "page_limit",
        "Page limit",
        "Compares the page count with the limit in your layout settings. The limit is yours to "
        "choose: a longer document is not a fault.",
        CheckCategory.layout,
        Severity.suggestion,
        PRINTED,
        experimental=True,
    ),
    _run,
    needs_pdf=True,
    applies=lambda document: document.layout.page_limit is not None,
)
