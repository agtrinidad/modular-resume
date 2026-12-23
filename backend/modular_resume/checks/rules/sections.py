"""Section titles compared with the preset the user chose."""

from __future__ import annotations

from ...interfaces import CheckContext
from ...schema import CheckCategory, Finding, ResolvedSection, Severity
from ._shared import CV, RESUME, CheckRule, comparable, quoted, rule_info


def _filled(section: ResolvedSection) -> bool:
    return bool(section.entries or section.bullets or section.texts or section.skills)


def _titled(context: CheckContext) -> list[ResolvedSection]:
    # Untitled sections continue the one above, so they have no name to compare.
    return [s for s in context.document.sections if s.title.strip()]


def _required(context: CheckContext) -> list[Finding]:
    if context.preset is None:
        return []
    present = {comparable(s.title) for s in _titled(context) if _filled(s)}
    return [
        REQUIRED.finding(
            f"The preset {quoted(context.preset.name)} expects a section called {quoted(title)}. "
            "Add it, or show it if it is hidden or empty.",
            excerpt=title,
        )
        for title in context.preset.required_sections
        if comparable(title) not in present
    ]


REQUIRED = CheckRule(
    rule_info(
        "required_sections",
        "Required sections",
        "Checks that every section your preset requires is on the page and has content.",
        CheckCategory.layout,
        Severity.error,
        [RESUME, CV],
        experimental=True,
    ),
    _required,
)


def _order(context: CheckContext) -> list[Finding]:
    if context.preset is None or not context.preset.section_order:
        return []
    wanted = {comparable(title): n for n, title in enumerate(context.preset.section_order)}
    findings = []
    furthest = -1
    before = ""
    for section in _titled(context):
        place = wanted.get(comparable(section.title))
        if place is None:
            findings.append(
                ORDER.finding(
                    f"The preset {quoted(context.preset.name)} has no section called "
                    f"{quoted(section.title)}. Its sections are: "
                    f"{', '.join(context.preset.section_order)}.",
                    section=section,
                    field="title",
                    excerpt=section.title,
                )
            )
        elif place < furthest:
            findings.append(
                ORDER.finding(
                    f"The preset {quoted(context.preset.name)} places {quoted(section.title)} "
                    f"before {quoted(before)}.",
                    section=section,
                    excerpt=section.title,
                )
            )
        else:
            furthest, before = place, section.title
    return findings


ORDER = CheckRule(
    rule_info(
        "section_order",
        "Section names and order",
        "Compares your section titles and their order with the preset you chose. "
        "Without a preset, any names and order are fine.",
        CheckCategory.layout,
        Severity.suggestion,
        [RESUME, CV],
        experimental=True,
    ),
    _order,
)

PLUGINS = [REQUIRED, ORDER]
