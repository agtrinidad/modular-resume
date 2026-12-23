"""Short ways to call the matcher and to build a document or library item."""

from datetime import UTC, datetime

from modular_resume.matching.engine import match_posting
from modular_resume.schema import (
    BulletContent,
    DocumentType,
    EntryContent,
    JobTerm,
    LayoutSettings,
    LibraryContent,
    LibraryItem,
    ProfileContent,
    ResolvedBullet,
    ResolvedDocument,
    ResolvedEntry,
    ResolvedSection,
    ResolvedSkill,
    ResolvedText,
    SectionKind,
    SkillContent,
    TermReport,
    TextContent,
)

WHEN = datetime(2024, 5, 1, tzinfo=UTC)


def document(
    *bullets: str,
    skills: list[str] | None = None,
    text: str = "",
    entry: EntryContent | None = None,
    headline: str = "",
    condensed: bool = False,
) -> ResolvedDocument:
    placed = [
        ResolvedBullet(item_id=f"b{n}", library_id="l", content=BulletContent(text=t), text=t)
        for n, t in enumerate(bullets)
    ]
    content = entry or EntryContent(title="Role")
    work = ResolvedSection(
        id="work",
        kind=SectionKind.entries,
        title="Work",
        condensed=condensed,
        entries=[ResolvedEntry(item_id="e", library_id="l", content=content, bullets=placed)],
    )
    other = ResolvedSection(
        id="other",
        kind=SectionKind.skills,
        title="Skills",
        texts=[
            ResolvedText(item_id="t", library_id="l", content=TextContent(text=text), text=text)
        ],
        skills=[
            ResolvedSkill(item_id="k", library_id="l", content=SkillContent(items=skills or []))
        ],
    )
    return ResolvedDocument(
        type=DocumentType.resume,
        title="Case",
        template_id="classic",
        layout=LayoutSettings(),
        profile=ProfileContent(name="Rowan Alder", headline=headline),
        sections=[work, other],
    )


def item(id: str, content: LibraryContent, **values: object) -> LibraryItem:
    fields = {"id": id, "content": content, "revision": 1, "created_at": WHEN, "updated_at": WHEN}
    return LibraryItem.model_validate(fields | values)


def match(
    posting: str,
    shown: ResolvedDocument | None = None,
    *,
    direction: list[str] | None = None,
    added: list[str] | None = None,
    ignored: list[str] | None = None,
    library: list[LibraryItem] | None = None,
) -> TermReport:
    return match_posting(
        posting,
        direction_terms=direction or [],
        added_terms=added or [],
        ignored_terms=ignored or [],
        document=shown or document(),
        library=library or [],
    )


def terms(posting: str) -> list[str]:
    return [term.term for term in match(posting).terms]


def only(report: TermReport) -> JobTerm:
    assert len(report.terms) == 1, [term.term for term in report.terms]
    return report.terms[0]


def places(term: str, shown: ResolvedDocument) -> list[tuple[str | None, str, str]]:
    """(item, words, match) for one term the user added."""
    found = only(match("", shown, added=[term])).places
    return [(place.item_id, place.written, place.match) for place in found]
