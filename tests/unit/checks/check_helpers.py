"""Builders for resolved documents, so each test states only what matters to it."""

from modular_resume.checks.engine import run_checks
from modular_resume.interfaces import Renderer
from modular_resume.schema import (
    BulletContent,
    DateRange,
    DocumentType,
    EntryCategory,
    EntryContent,
    Finding,
    FormatPreset,
    LayoutSettings,
    LetterBody,
    PartialDate,
    ProfileContent,
    ResolvedBullet,
    ResolvedDocument,
    ResolvedEntry,
    ResolvedSection,
    SectionKind,
    new_id,
)

WORK, EDU = EntryCategory.work, EntryCategory.education
Moment = tuple[int, int | None] | int | None


def moment(value: Moment) -> PartialDate | None:
    if value is None:
        return None
    year, month = value if isinstance(value, tuple) else (value, None)
    return PartialDate(year=year, month=month)


def dates(start: Moment = None, end: Moment = None, present: bool = False) -> DateRange:
    return DateRange(start=moment(start), end=moment(end), present=present)


def bullets(*texts: str) -> list[ResolvedBullet]:
    return [
        ResolvedBullet(item_id=t, library_id="l", content=BulletContent(text=t), text=t)
        for t in texts
    ]


def entry(
    *texts: str,
    organization: str = "Fernhill Trust",
    title: str = "Analyst",
    category: EntryCategory = WORK,
    when: DateRange | None = None,
    url: str = "",
) -> ResolvedEntry:
    content = EntryContent(
        category=category,
        organization=organization,
        title=title,
        dates=when or DateRange(),
        url=url,
    )
    return ResolvedEntry(item_id=new_id(), library_id="l", content=content, bullets=bullets(*texts))


def section(*entries: ResolvedEntry, title: str = "Experience") -> ResolvedSection:
    return ResolvedSection(id=title, kind=SectionKind.entries, title=title, entries=list(entries))


def resume(
    *sections: ResolvedSection,
    type: DocumentType = DocumentType.resume,
    letter: LetterBody | None = None,
    layout: LayoutSettings | None = None,
) -> ResolvedDocument:
    return ResolvedDocument(
        type=type,
        title="Internal",
        template_id="classic",
        layout=layout or LayoutSettings(),
        profile=ProfileContent(name="Rowan Lind", email="rowan@example.com", phone="555-555-0101"),
        sections=list(sections),
        letter=letter,
    )


def found(
    document: ResolvedDocument,
    rule_id: str,
    preset: FormatPreset | None = None,
    renderer: Renderer | None = None,
) -> list[Finding]:
    report = run_checks(document, renderer=renderer, preset=preset, dismissals=[])
    assert rule_id in report.rules_run
    return [f for f in report.findings if f.rule_id == rule_id]
