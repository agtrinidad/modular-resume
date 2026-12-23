"""Fictional documents: one realistic, and strategies for documents with awkward text."""

from __future__ import annotations

from hypothesis import strategies as st

from modular_resume.exporters.markdown import to_markdown_with_map
from modular_resume.schema import (
    BulletContent,
    DateRange,
    DocumentType,
    EntryContent,
    EntryStatus,
    LayoutSettings,
    LetterBody,
    Link,
    MarkdownRecord,
    PartialDate,
    ProfileContent,
    ResolvedBullet,
    ResolvedDocument,
    ResolvedEntry,
    ResolvedSection,
    ResolvedSkill,
    ResolvedText,
    SectionKind,
    SkillContent,
    StudyKind,
    StudyPart,
    TextContent,
)


def document(**parts) -> ResolvedDocument:
    return ResolvedDocument(
        type=DocumentType.resume, title="Private title", template_id="classic",
        layout=LayoutSettings(), **parts,
    )  # fmt: skip


def bullet(item_id: str, text: str, origin: str = "") -> ResolvedBullet:
    content = BulletContent(text=text)
    return ResolvedBullet(
        item_id=item_id, library_id="lib", content=content, text=text, origin=origin
    )


def entry(item_id: str, bullets: list[ResolvedBullet], **content) -> ResolvedEntry:
    return ResolvedEntry(
        item_id=item_id, library_id="lib", content=EntryContent(**content), bullets=bullets
    )


def paragraph(item_id: str, text: str) -> ResolvedText:
    return ResolvedText(
        item_id=item_id, library_id="lib", content=TextContent(text=text), text=text
    )


def skill(item_id: str, label: str, *items: str) -> ResolvedSkill:
    content = SkillContent(label=label, items=list(items))
    return ResolvedSkill(item_id=item_id, library_id="lib", content=content)


def since(year: int, month: int) -> DateRange:
    return DateRange(start=PartialDate(year=year, month=month), present=True)


def resume() -> ResolvedDocument:
    return document(
        profile=ProfileContent(
            name="Jo Marsh", headline="Data analyst", email="jo@example.com",
            phone="(555) 555-0101", location="Dayton, OH", links=[Link(url="https://example.com/jo")],
        ),
        sections=[
            ResolvedSection(
                id="sum", kind=SectionKind.text, title="Summary",
                texts=[paragraph("t1", "Analyst who turns case records into plain advice.")],
            ),
            ResolvedSection(
                id="exp", kind=SectionKind.entries, title="Experience",
                entries=[
                    entry(
                        "e1",
                        [
                            bullet("b1", "Cut report time by 40% across 12 offices using Python"),
                            bullet("b2", "Trained new clerks to check intake forms"),
                            bullet("b3", "Moved the records of the Fernhill office to one system"),
                        ],
                        title="Analyst", organization="Moss Agency", location="Dayton, OH",
                        dates=since(2023, 6), details=["Reports to the director"],
                        url="https://example.com/moss",
                    ),
                    entry(
                        "e2",
                        [bullet("b4", "Answered 60 calls a day"), bullet("b5", "Wrote the phone guide")],
                        title="Clerk", organization="Fernhill Trust",
                        dates=DateRange(start=PartialDate(year=2020), end=PartialDate(year=2022)),
                    ),
                ],
            ),
            ResolvedSection(
                id="hi", kind=SectionKind.bullets, title="Highlights",
                bullets=[bullet("b6", "Won the county service award", "Moss Agency")],
            ),
            ResolvedSection(
                id="sk", kind=SectionKind.skills, title="Skills",
                skills=[skill("k1", "Tools", "Python", "SQL", "Excel"), skill("k2", "", "Spanish")],
            ),
        ],
    )  # fmt: skip


def exported(doc: ResolvedDocument, **options) -> tuple[str, MarkdownRecord]:
    export, aliases = to_markdown_with_map(
        doc, **{"markers": True, "include_contact": True} | options
    )
    record = MarkdownRecord(
        export_id=export.export_id, document_id="doc", aliases=aliases, original=doc
    )
    return export.text, record


# Awkward text

tricky = st.sampled_from(
    ["", "|", " | ", "{#b-ab12}", "\\", "\\\\", "- dash", "+", "# head", "#", "C#", "a #", "## x {#s-aaaa}",
     "> quote", "1. one", "12) x", "**bold:** a", "**b** c", "__init__", "Email: x", "Skills: a, b", "Dates:",
     "Detail: GPA: 3", "Minor: x", "GPA:", "---", "===", "***", "```", "~~~", "<!-- empty -->", "&amp;", "&#10;", "&#99999999999;",
     "&", " lead", "trail ", "two\nlines", "\n", "a\n\nb", "a\\\nb", "\n- x", "a\n  # b", "a\n• b", "• b", "R&D, ops",
     "snake_case_name", "[x](y)", "<b>x</b>", "\u00a0", "\u2028", "\r\n", "\t", "{", "{ #x", "{#", "\\{#b-ab12}",
     "é \u4e2d\u6587 \U0001f600", "to", "present", "x\\", "~~no~~", "\x00", "\x85", "format: modular-resume/1",
     "export: abc", "Closing: x", "1", "2 "]
)  # fmt: skip
text = tricky | st.text(max_size=20) | st.lists(tricky, max_size=3).map("".join)
number = iter(range(10**9))
ids = st.builds(lambda: f"id{next(number)}")
date = st.none() | st.builds(
    PartialDate, year=st.integers(1900, 2100), month=st.none() | st.integers(1, 12)
)
dates = st.builds(DateRange, start=date, end=date) | st.builds(
    DateRange, start=date, present=st.just(True)
)


def studies(text: st.SearchStrategy[str]) -> st.SearchStrategy[list[StudyPart]]:
    part = st.builds(
        StudyPart, kind=st.sampled_from(StudyKind), label=st.just("") | text, text=text,
        in_progress=st.booleans(),
    )  # fmt: skip
    return st.lists(part, max_size=3)


def documents(text: st.SearchStrategy[str] = text) -> st.SearchStrategy[ResolvedDocument]:
    bullets = st.lists(st.builds(bullet, ids, text, text), max_size=3)
    content = st.fixed_dictionaries(
        {"organization": text, "title": text, "descriptor": text, "location": text, "dates": dates,
         "url": text, "scope_line": text, "details": st.lists(text, max_size=2),
         "study": studies(text), "status": st.sampled_from(EntryStatus), "unfinished_wording": text}
    )  # fmt: skip
    entries = st.builds(lambda i, b, c: entry(i, b, **c), ids, bullets, content)
    skills = st.builds(
        lambda i, label, x: skill(i, label, *x), ids, text, st.lists(text, max_size=3)
    )
    kinds = (
        (SectionKind.entries, "entries", st.lists(entries, max_size=2)),
        (SectionKind.bullets, "bullets", bullets),
        (SectionKind.text, "texts", st.lists(st.builds(paragraph, ids, text), max_size=3)),
        (SectionKind.skills, "skills", st.lists(skills, max_size=3)),
    )
    sections = st.one_of(
        st.builds(ResolvedSection, id=ids, title=text, kind=st.just(kind), **{name: values})
        for kind, name, values in kinds
    )
    links = st.lists(st.builds(Link, label=text, url=text), max_size=2)
    profiles = st.builds(
        ProfileContent, name=text, headline=text, email=text, phone=text, location=text, links=links
    )
    letters = st.builds(
        LetterBody, recipient_lines=st.lists(text, max_size=2), date_text=text, salutation=text,
        paragraphs=st.lists(text, max_size=3), closing=text,
    )  # fmt: skip
    return st.builds(
        document, profile=st.none() | profiles, sections=st.lists(sections, max_size=3),
        letter=st.none() | letters,
    )  # fmt: skip
