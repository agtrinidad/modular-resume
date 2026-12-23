from __future__ import annotations

import time

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from markdown_samples import documents, exported, resume
from markdown_samples import text as awkward

from modular_resume.exporters.markdown import PLUGIN as EXPORTER
from modular_resume.importers._structure import assigned_lines
from modular_resume.importers.markdown import PLUGIN
from modular_resume.interfaces import InvalidInputError
from modular_resume.schema import EntryContent, ImportDraft, LetterBody, ProfileContent
from modular_resume.storage.sqlite_store import SqliteStore


def read(text: str) -> ImportDraft:
    return PLUGIN.parse("resume.md", text.encode())


def without_ids(content: EntryContent) -> dict:
    """Ids of study parts stay inside the app, so each reading makes new ones."""
    found = content.model_dump(exclude={"study": {"__all__": {"id"}}})
    # Wording left over from another status is not exported.
    return found if content.status == "not_completed" else found | {"unfinished_wording": ""}


def carried(doc) -> tuple:
    """The printed content, leaving out where a loose bullet is from."""
    return (
        doc.profile or ProfileContent(name=""),
        [
            (
                s.title,
                [(without_ids(e.content), [b.text for b in e.bullets]) for e in s.entries],
                [x.text for x in (*s.bullets, *s.texts)],
                [k.content for k in s.skills],
            )
            for s in doc.sections
        ],
    )


def drafted(draft: ImportDraft) -> tuple:
    return (
        draft.profile,
        [
            (s.title, [(without_ids(e.content), e.bullets) for e in s.entries], s.texts, s.skills)
            for s in draft.sections
        ],
    )


def check_lines(draft: ImportDraft, text: str) -> None:
    """Every line with text is used or listed, and none is both."""
    used = assigned_lines(draft)
    assert used.isdisjoint(draft.unassigned)
    assert used | set(draft.unassigned) == {x.number for x in draft.source}
    assert [x.text for x in draft.source] == [x for x in text.split("\n") if x.strip()]


@settings(max_examples=500, deadline=None)
@given(documents(), st.booleans())
def test_own_format_is_read_without_loss(doc, markers) -> None:
    text, _ = exported(doc, markers=markers)
    draft = read(text)
    # Addresses such as 'Email: x' look like an unsafe scheme and are left for the user.
    if not any("was left out" in w for w in draft.warnings):
        assert drafted(draft) == carried(doc)
        assert bool(draft.unassigned) == (doc.letter is not None)
    check_lines(draft, text)


def test_export_import_resolve_prints_the_same(tmp_path) -> None:
    store = SqliteStore(tmp_path / "data.db")
    try:
        doc = resume()
        data = EXPORTER.export(doc, "x").data
        draft = store.save_import(PLUGIN.parse("x.md", data))
        made = store.resolve(store.commit_import(draft, "Again"))
        assert carried(made) == carried(doc)
        assert [s.kind for s in made.sections] == [s.kind for s in doc.sections]
        again = store.save_import(PLUGIN.parse("x.md", EXPORTER.export(made, "x").data))
        assert carried(store.resolve(store.commit_import(again, "Third"))) == carried(doc)
    finally:
        store.close()


def test_letter_is_listed_with_a_warning() -> None:
    doc = resume()
    doc.letter = LetterBody(salutation="Dear team,", paragraphs=["I am applying."])
    draft = read(exported(doc, markers=False)[0])
    lines = {x.number: x.text for x in draft.source}
    assert [lines[n] for n in draft.unassigned] == [
        "---", "Salutation: Dear team,", "I am applying.", "Closing: Sincerely,",
    ]  # fmt: skip
    assert any("cover letter" in w for w in draft.warnings)


def test_own_format_after_edits_by_hand() -> None:
    text, _ = exported(resume(), markers=False)
    text = text.replace("Dates: 2020 to 2022", "Dates: a while ago\nNote to self")
    text = text.replace("https://example.com/moss", "javascript:alert(1)")
    draft = read(text)
    clerk = draft.sections[1].entries[1]
    assert clerk.uncertain_fields == ["dates"] and clerk.content.dates.start is None
    lines = {x.number: x.text for x in draft.source}
    assert [lines[n] for n in draft.unassigned] == [
        "URL: javascript:alert(1)", "Dates: a while ago", "Note to self",
    ]  # fmt: skip
    assert len(draft.warnings) == 3
    check_lines(draft, text)


OTHER = """\
# Jo Marsh

**Data analyst**
[jo@example.com](mailto:jo@example.com) | (555) 555-0101 | [Site](https://example.com/jo) | Dayton, OH

## Experience

### **Moss Agency** | Dayton, OH
*Analyst* | June 2021 \u2013 Present

- Cut report time by **40%** with [a tool](https://example.com/tool)
- Trained clerks to check
  intake forms with snake_case names

### Fernhill Trust
**Clerk**, *2018 - 2020*
* Answered 60 calls a day

Skills
------

- **Languages:** Python, SQL

---
| a | b |
|---|---|
"""


def test_other_markdown_is_read_by_its_layout() -> None:
    draft = read(OTHER)
    p = draft.profile
    assert (p.name, p.headline, p.email, p.phone, p.location) == (
        "Jo Marsh", "Data analyst", "jo@example.com", "(555) 555-0101", "Dayton, OH",
    )  # fmt: skip
    assert [(x.label, x.url) for x in p.links] == [("Site", "https://example.com/jo")]
    work, skills = draft.sections
    moss, fernhill = work.entries
    assert (moss.content.organization, moss.content.title) == ("Moss Agency", "Analyst")
    assert moss.content.dates.present and moss.content.location == "Dayton, OH"
    assert moss.bullets == [
        "Cut report time by 40% with a tool (https://example.com/tool)",
        "Trained clerks to check intake forms with snake_case names",
    ]
    assert (fernhill.content.title, fernhill.bullets) == ("Clerk", ["Answered 60 calls a day"])
    assert skills.title == "Skills" and skills.skills[0].items == ["Python", "SQL"]
    lines = {x.number: x.text for x in draft.source}
    assert {"---", "|---|---|", "------"} <= {lines[n] for n in draft.unassigned}


pieces = st.sampled_from(
    ["# ", "## ", "### ", "- ", "* ", "> ", "    ", "\n", "\n\n", "**", "_", "`", "```\n", "| ", "---\n", "===\n",
     "Experience", "Skills", "Moss Agency", "June 2021 - Present", "Clerk", "jo@example.com", "[a](https://example.com)",
     "[b](javascript:x)", "<b>", "format: x", "\\", "words of text "]
) | awkward.map(lambda t: t.replace("\0", ""))  # fmt: skip


@settings(max_examples=500, deadline=None)
@given(st.lists(pieces, max_size=25).map("".join))
def test_any_markdown_keeps_every_line(text) -> None:
    text = text.encode("utf-8", "ignore").decode()
    try:
        draft = read(text)
    except InvalidInputError:
        return
    used = assigned_lines(draft)
    assert used.isdisjoint(draft.unassigned)
    assert used | set(draft.unassigned) == {x.number for x in draft.source}
    assert draft.format == "markdown"


def test_encodings() -> None:
    assert (
        PLUGIN.parse("a.md", "\ufeff# Jo Marsh\n\nhi".encode("utf-16")).profile.name == "Jo Marsh"
    )
    assert PLUGIN.parse("a.md", b"\xef\xbb\xbf# Jo Marsh\r\n\r\nhi").profile.name == "Jo Marsh"


@pytest.mark.parametrize(
    ("data", "said"),
    [
        ("# Zo\u00eb".encode("latin-1"), "save it again as UTF-8"),
        (b"\xff\xfe\x00", "save it again as UTF-8"),
        (b"PK\x00\x01", "not text"),
        (b" \n ", "empty"),
        (b"---\n", "no text"),
        (b"a" * 1_000_001, "too long"),
        (b"a\n\n" * 5001, "too long"),
        (b"# Jo\n\n" + b"a" * 10_001, "Line 3"),
    ],
)
def test_files_that_cannot_be_read(data, said) -> None:
    with pytest.raises(InvalidInputError, match=said):
        PLUGIN.parse("a.md", data)


@pytest.mark.parametrize("own", [True, False])
@pytest.mark.parametrize(
    "piece",
    [
        "[a](",
        "Minor: a; ",
        "Coursework: a, ",
        "**a ",
        "*a",
        "`",
        "\\",
        "|",
        "-",
        "|-",
        "a, ",
        "<https://",
        "a@",
        "1.",
        "(5",
        " ",
    ],
)
def test_hostile_lines_are_quick(piece, own) -> None:
    front = "---\nformat: modular-resume/1\nexport: ab\n---\n" if own else ""
    line = f"x{piece * ((500_000 if own else 9_000) // len(piece))}x\n\n"
    text = f"{front}# Jo\n\n## Skills\n\n{line * (1 if own else 50)}"
    started = time.perf_counter()
    read(text)
    assert time.perf_counter() - started < 8
