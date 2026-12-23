"""Section titles compared with the format the user chose."""

from __future__ import annotations

from ...interfaces import CheckContext
from ...schema import CheckCategory, Finding, FormatPreset, ResolvedSection, Severity
from ._shared import CV, RESUME, CheckRule, comparable, quoted, rule_info

# A format that ships with the app must not object to a common name for the same section. Formats
# people save themselves may follow a rule about exact names, so those are compared as written.
_SAME_AS = {
    "education": {"academic background", "education and training", "academics"},
    "skills": {
        "technical skills", "core skills", "key skills", "skills and tools", "tools and skills",
        "skills and interests", "computer skills",
    },
    "experience": {
        "work experience", "professional experience", "relevant experience", "employment",
        "employment history", "work history", "career history",
    },
    "projects": {"academic projects", "selected projects", "personal projects", "project work"},
    "leadership": {
        "leadership experience", "leadership and activities", "activities", "leadership and service",
        "leadership and involvement", "campus involvement", "extracurricular activities",
    },
}  # fmt: skip
_USUAL = {other: name for name, others in _SAME_AS.items() for other in others}


def _name(title: str, preset: FormatPreset) -> str:
    name = comparable(title.replace("&", " and "))
    return _USUAL.get(name, name) if preset.built_in else name


def _filled(section: ResolvedSection) -> bool:
    return bool(section.entries or section.bullets or section.texts or section.skills)


def _titled(context: CheckContext) -> list[ResolvedSection]:
    # Untitled sections continue the one above, so they have no name to compare.
    return [s for s in context.document.sections if s.title.strip()]


def _required(context: CheckContext) -> list[Finding]:
    if context.preset is None:
        return []
    preset = context.preset
    present = {_name(s.title, preset) for s in _titled(context) if _filled(s)}
    findings = [
        REQUIRED.finding(
            f"The format {quoted(preset.name)} expects a section called {quoted(title)}. "
            "Add it, or show it if it is hidden or empty.",
            excerpt=title,
        )
        for title in preset.required_sections
        if _name(title, preset) not in present
    ]
    if preset.built_in:  # The user chose a common convention, not a school's rule.
        return [f.model_copy(update={"severity": Severity.suggestion}) for f in findings]
    return findings


REQUIRED = CheckRule(
    rule_info(
        "required_sections",
        "Required sections",
        "Checks that every section your format requires is on the page and has content.",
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
    preset = context.preset
    wanted = {_name(title, preset): n for n, title in enumerate(preset.section_order)}
    findings = []
    furthest = -1
    before = ""
    for section in _titled(context):
        place = wanted.get(_name(section.title, preset))
        if place is None and preset.built_in:
            continue  # Extra sections are the user's choice.
        if place is None:
            findings.append(
                ORDER.finding(
                    f"The format {quoted(preset.name)} has no section called "
                    f"{quoted(section.title)}. Its sections are: "
                    f"{', '.join(preset.section_order)}.",
                    section=section,
                    field="title",
                    excerpt=section.title,
                )
            )
        elif place < furthest:
            findings.append(
                ORDER.finding(
                    f"The format {quoted(preset.name)} places {quoted(section.title)} "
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
        "Compares your section titles and their order with the format you chose. "
        "Without a format, any names and order are fine.",
        CheckCategory.layout,
        Severity.suggestion,
        [RESUME, CV],
        experimental=True,
    ),
    _order,
)

PLUGINS = [REQUIRED, ORDER]
