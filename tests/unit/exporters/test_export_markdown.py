"""Round trips through the shared grammar, using the smallest possible reader."""

from __future__ import annotations

import re

import pytest
import yaml
from hypothesis import example, given, settings
from hypothesis import strategies as st
from markdown_it import MarkdownIt

from modular_resume import markdown_grammar as g
from modular_resume.exporters.markdown import PLUGIN, to_markdown, to_markdown_with_map
from modular_resume.schema import (
    BulletContent,
    DateRange,
    DocumentType,
    EntryContent,
    EntryStatus,
    ExportFormat,
    LayoutSettings,
    LetterBody,
    Link,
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

CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\ufffd\s]")

# The text and structure that Markdown carries, as plain data


def carried(document: ResolvedDocument, aliases: dict[str, str]) -> dict:
    """What a reader should recover. `aliases` maps item ids back to aliases."""

    def bullet(b: ResolvedBullet) -> tuple:
        return (b.text, b.origin, aliases.get(b.item_id, ""))

    p, x = document.profile or ProfileContent(name=""), document.letter
    return {
        "profile": (
            p.name,
            p.headline,
            p.email,
            p.phone,
            p.location,
            [(k.label, k.url) for k in p.links],
        ),
        "sections": [
            {
                "title": s.title,
                "alias": aliases.get(s.id, ""),
                "entries": [
                    (_facts(e.content), [bullet(b) for b in e.bullets], aliases.get(e.item_id, ""))
                    for e in s.entries
                ],
                "bullets": [bullet(b) for b in s.bullets],
                "texts": [(t.text, aliases.get(t.item_id, "")) for t in s.texts],
                "skills": [
                    (k.content.label, k.content.items, aliases.get(k.item_id, "")) for k in s.skills
                ],
            }
            for s in document.sections
        ],
        "letter": x and x.model_dump(),
    }


def _facts(c: EntryContent) -> dict:
    found = c.model_dump(exclude={"kind": True, "study": {"__all__": {"id"}}}, mode="json")
    # Wording left over from another status is not exported.
    return found if c.status == "not_completed" else found | {"unfinished_wording": ""}


def read(text: str) -> dict:
    """Test-only reader. The app's parser also handles edits; this one only proves the grammar."""
    _, front, body = text.split("---\n", 2)
    assert set(yaml.safe_load(front)) == {"format", "export"}
    profile: dict = {"Link": []}
    sections: list[dict] = []
    letter: dict | None = None
    entry: tuple | None = None
    name = ""
    for line in g.logical_lines(body):
        b = g.read_block(line)
        value = g.unescape(b.value)
        if b.kind == "h1":
            name = value
        elif b.kind == "h2":
            entry = None
            sections.append({"title": value, "alias": b.alias, "entries": [], "bullets": [],
                             "texts": [], "skills": []})  # fmt: skip
        elif b.kind == "h3":
            title, organization = g.split_pair(b.value)
            facts = _facts(EntryContent(title=title, organization=organization))
            entry = (facts, [], b.alias)
            sections[-1]["entries"].append(entry)
        elif b.kind == "bullet":
            target = entry[1] if entry else sections[-1]["bullets"]
            target.append((*g.split_pair(b.value), b.alias))
        elif b.kind == "skill":
            items = g.split_skill_items(b.value)
            sections[-1]["skills"].append((g.unescape(b.name), items, b.alias))
        elif b.kind == "rule":
            letter = {"recipient_lines": [], "date_text": "", "salutation": "", "paragraphs": []}
        elif b.kind == "text" and letter is not None:
            letter["paragraphs"].append(value)
        elif b.kind == "text":
            sections[-1]["texts"].append((value, b.alias))
        elif b.kind == "field" and letter is not None:
            if b.name == "To":
                letter["recipient_lines"].append(value)
            else:
                key = {"Date": "date_text", "Salutation": "salutation", "Closing": "closing"}[
                    b.name
                ]
                letter[key] = value
        elif b.kind == "field" and entry:
            if b.name == "Detail":
                entry[0]["details"].append(value)
            elif b.name == "Dates":
                entry[0]["dates"] = g.read_dates(value).model_dump()
            elif b.name == "Status":
                entry[0]["status"] = g.read_status(value).value
            elif b.name in g.STUDY_FIELDS:
                part = g.read_study(b.name, b.value)
                entry[0]["study"].append(part.model_dump(exclude={"id"}, mode="json"))
            else:
                key = {"Scope": "scope_line"}.get(b.name, b.name.lower().replace(" ", "_"))
                entry[0][key] = value
        elif b.kind == "field" and b.name == "Link":
            profile["Link"].append(g.split_pair(b.value))
        elif b.kind == "field":
            profile[b.name] = value
    keys = ("Headline", "Email", "Phone", "Location")
    return {
        "profile": (name, *(profile.get(k, "") for k in keys), profile["Link"]),
        "sections": sections,
        "letter": letter,
    }


# Documents

tricky = st.sampled_from(
    ["", "|", " | ", "{#b-ab12}", "\\", "\\\\", "- dash", "+", "# head", "#", "C#", "a #", "## x {#s-aaaa}",
     "> quote", "1. one", "12) x", "**bold:** a", "Email: x", "Skills: a, b", "Dates:", "Detail: GPA: 3",
     "---", "===", "```", "<!-- empty -->", "&amp;", "&#10;", "&", " lead", "trail ", "two\nlines", "\n", "a\n\nb",
     "a\\\nb", "\n- x", "a\n  # b", "R&D, ops", "snake_case_name", "[x](y)", "\u00a0", "\u2028", "\r\n", "\t", "{", "{ #x",
     "é \u4e2d\u6587 \U0001f600", "to", "present", "{#", "\\{#b-ab12}", "x\\", "~~no~~", "\x00", "\x85"]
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
bullets = st.lists(
    st.builds(
        lambda i, t, o: ResolvedBullet(
            item_id=i, library_id="lib", content=BulletContent(text=t), text=t, origin=o
        ),
        ids, text, text,
    ),
    max_size=3,
)  # fmt: skip
entries = st.builds(
    ResolvedEntry,
    item_id=ids,
    library_id=st.just("lib"),
    content=st.builds(
        EntryContent, organization=text, title=text, descriptor=text, location=text, dates=dates,
        url=text, scope_line=text, details=st.lists(text, max_size=2),
        status=st.sampled_from(EntryStatus), unfinished_wording=text,
        study=st.lists(
            st.builds(
                StudyPart, kind=st.sampled_from(StudyKind), label=st.just("") | text, text=text,
                in_progress=st.booleans(),
            ),
            max_size=3,
        ),
    ),
    bullets=bullets,
)  # fmt: skip
texts = st.builds(
    lambda i, t: ResolvedText(item_id=i, library_id="lib", content=TextContent(text=t), text=t),
    ids, text,
)  # fmt: skip
skills = st.builds(
    ResolvedSkill,
    item_id=ids,
    library_id=st.just("lib"),
    content=st.builds(SkillContent, label=text, items=st.lists(text, max_size=3)),
)
sections = st.one_of(
    st.builds(ResolvedSection, id=ids, title=text, kind=st.just(kind), **{name: values})
    for kind, name, values in (
        (SectionKind.entries, "entries", st.lists(entries, max_size=2)),
        (SectionKind.bullets, "bullets", bullets),
        (SectionKind.text, "texts", st.lists(texts, max_size=3)),
        (SectionKind.skills, "skills", st.lists(skills, max_size=3)),
    )
)
profiles = st.builds(
    ProfileContent, name=text, headline=text, email=text, phone=text, location=text,
    links=st.lists(st.builds(Link, label=text, url=text), max_size=2),
)  # fmt: skip
letters = st.builds(
    LetterBody, recipient_lines=st.lists(text, max_size=2), date_text=text, salutation=text,
    paragraphs=st.lists(text, max_size=3), closing=text,
)  # fmt: skip


def document(**parts) -> ResolvedDocument:
    return ResolvedDocument(
        type=DocumentType.resume, title="Private title", template_id="classic",
        layout=LayoutSettings(), **parts,
    )  # fmt: skip


documents = st.builds(
    document,
    profile=st.none() | profiles,
    sections=st.lists(sections, max_size=3),
    letter=st.none() | letters,
)


@settings(max_examples=400, deadline=None)
@given(documents, st.booleans())
def test_round_trip(doc, markers) -> None:
    export, aliases = to_markdown_with_map(doc, markers=markers, include_contact=True)
    assert read(export.text) == carried(doc, {v: k for k, v in aliases.items()})
    count = sum(
        1 + len(s.entries) + len(s.bullets) + len(s.texts) + len(s.skills)
        + sum(len(e.bullets) for e in s.entries)
        for s in doc.sections
    )  # fmt: skip
    assert len(aliases) == (count if markers else 0)


@settings(max_examples=400, deadline=None)
@given(text)
@example("a_b_c *x* `y` <b> [l](u) &copy; ~~s~~ C#\n1. x\n- y")
def test_escaped_text_is_literal_to_other_markdown_readers(value) -> None:
    """A standard renderer must show the words the author typed, with no markup of its own."""
    tokens = MarkdownIt("commonmark").enable("strikethrough").parse("start " + g.escape(value))
    kinds = {c.type for t in tokens for c in t.children or []}
    assert kinds <= {"text", "text_special", "softbreak"}
    block = MarkdownIt("commonmark").enable("table").parse(g.escape_block(value))
    assert {t.type for t in block} <= {"paragraph_open", "inline", "paragraph_close"}
    shown = "".join(
        " " if c.type in ("softbreak", "hardbreak") else c.content
        for t in block
        for c in t.children or []
    )
    # Control characters and spaces have no visible form, and renderers replace some of them.
    assert CONTROL.sub("", shown) == CONTROL.sub("", value)


def sample(**profile) -> ResolvedDocument:
    details = {"name": "Jo Marsh", "email": "jo@example.com", "phone": "(555) 555-0101",
               "location": "Dayton, OH", "links": [Link(url="https://example.com/jo")]} | profile  # fmt: skip
    line = "Wrote to sam@example.com"
    entry = ResolvedEntry(
        item_id="internal-entry",
        library_id="internal-library",
        content=EntryContent(
            title="Clerk", organization="Moss",
            dates=DateRange(start=PartialDate(year=2023, month=6), present=True), location="Dayton, OH",
        ),
        bullets=[ResolvedBullet(item_id="internal-bullet", library_id="l", content=BulletContent(text=line), text=line)],
    )  # fmt: skip
    section = ResolvedSection(
        id="internal-section", kind=SectionKind.entries, title="Experience", entries=[entry]
    )
    return document(profile=ProfileContent(**details), sections=[section])


def test_shape() -> None:
    export = to_markdown(sample(), markers=False, include_contact=True)
    assert export.text.split("---\n", 2)[2] == (
        "\n# Jo Marsh\n\nEmail: jo@example.com\nPhone: (555) 555-0101\nLocation: Dayton, OH\n"
        "Link: | https://example.com/jo\n\n## Experience\n\n### Clerk | Moss\n\n"
        "Category: work\nDates: 2023-06 to present\nLocation: Dayton, OH\n\n- Wrote to sam@example.com\n"
    )


def test_contact_details_are_withheld_and_strays_reported() -> None:
    export, aliases = to_markdown_with_map(sample(), markers=True, include_contact=False)
    assert export.withheld == ["email", "phone", "location", "links"]
    assert "jo@example.com" not in export.text and "555-0101" not in export.text
    assert export.warnings == [
        "An email address appears in the section 'Experience': sam@example.com"
    ]
    assert "internal" not in export.text and "Private title" not in export.text
    assert set(aliases.values()) == {"internal-section", "internal-entry", "internal-bullet"}
    assert g.NOTICE in export.text
    again = to_markdown_with_map(sample(), markers=True, include_contact=False)[1]
    assert set(again) != set(aliases)


def test_plugin_writes_the_clean_file() -> None:
    file = PLUGIN.export(sample(), "Jo-Marsh-Resume")
    assert PLUGIN.format is ExportFormat.markdown and file.filename == "Jo-Marsh-Resume.md"
    assert b"jo@example.com" in file.data and b"{#" not in file.data


@pytest.mark.parametrize(
    ("value", "found"),
    [
        ("Call 555-555-0101", "A phone number"),
        ("+44 20 7946 0958", "A phone number"),
        ("See github.io/jo/site and more", "A web address"),
        ("Launched example.com", "A web address"),
        ("Raised $1,200,000 from 2019-2021", None),
        ("ASP.NET, Socket.io and Node.js", None),
        ("Served 555 of 1,000 homes in 2020", None),
    ],
)
def test_stray_contact_patterns(value, found) -> None:
    doc = document(sections=[ResolvedSection(id="s", kind=SectionKind.text, title=value)])
    warnings = to_markdown(doc, markers=False, include_contact=False).warnings
    assert [w.split(" appears")[0] for w in warnings] == ([found] if found else [])
