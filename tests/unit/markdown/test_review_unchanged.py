"""An export that nobody edited must come back without a single change."""

from __future__ import annotations

import pytest
from hypothesis import example, given, settings
from markdown_samples import document, documents, entry, exported, resume, since

from modular_resume.documents.markdown_review import export_id_of, review_markdown
from modular_resume.schema import ResolvedSection, SectionKind


def item_count(doc) -> int:
    return sum(
        1 + len(s.entries) + len(s.bullets) + len(s.texts) + len(s.skills)
        + sum(len(e.bullets) for e in s.entries)
        for s in doc.sections
    )  # fmt: skip


@settings(max_examples=600, deadline=None)
@given(documents())
def test_marked_export_has_no_changes(doc) -> None:
    text, record = exported(doc)
    review = review_markdown(text, record=record, current=doc)
    assert (review.changes, review.unplaced, review.not_returned) == ([], [], [])
    assert review.unchanged == item_count(doc)
    assert not review.warnings or not doc.sections
    assert export_id_of(text) == record.export_id


def untitled(*titles: str):
    kind = SectionKind.entries
    return document(
        sections=[ResolvedSection(id=f"s{i}", kind=kind, title=t) for i, t in enumerate(titles)]
    )


def with_entry(doc, at=0, **content):
    doc.sections[at].entries = [entry(f"e{at}", [], dates=since(2020, 1), **content)]
    return doc


# A title that spells out an entity also reads as a blank one, which another section may have.
@settings(max_examples=300, deadline=None)
@given(documents())
@example(untitled("&#10;", ""))
@example(untitled("", "&#10;", ""))
@example(untitled("", "\u00a0"))
@example(with_entry(untitled("", "", "\u00a0")))
@example(with_entry(with_entry(untitled("", ""), 0, details=[""]), 1))
def test_unmarked_export_never_invents_a_change(doc) -> None:
    text, _ = exported(doc, markers=False)
    review = review_markdown(text, record=None, current=doc)
    assert review.changes == []


@pytest.mark.parametrize("known", [True, False])
def test_unmarked_export_matches_by_text(known) -> None:
    doc = resume()
    text, record = exported(doc, markers=False)
    review = review_markdown(text, record=record if known else None, current=doc)
    assert (review.changes, review.unplaced, review.not_returned) == ([], [], [])
    assert review.unchanged == item_count(doc) and not review.matched_by_marker


def wrap(text: str) -> str:
    """Hard-wraps at about 40 characters, as mail programs do."""
    found = []
    for line in text.split("\n"):
        while len(line) > 40 and not line.startswith((">", "#")) and " " in line[:40]:
            at = line.rindex(" ", 0, 40)
            found.append(line[:at])
            line = "  " + line[at + 1 :]
            if " " not in line.strip()[:38]:
                break
        found.append(line)
    return "\n".join(found)


HABITS = {
    "fence": lambda t: f"Here is your revised resume:\n\n```markdown\n{t}```\n\nGood luck!",
    "fence without markers outside": lambda t: f"```\n{t}```",
    "unclosed fence": lambda t: f"```md\n{t}",
    "stray closing fence": lambda t: f"{t}\n```",
    "text before": lambda t: f"Here is your revised resume:\n\n{t}",
    "star bullets": lambda t: t.replace("\n- ", "\n* "),
    "plus bullets": lambda t: t.replace("\n- ", "\n+ "),
    "glyph bullets": lambda t: t.replace("\n- ", "\n• "),
    "blank lines": lambda t: t.replace("\n- ", "\n\n- "),
    "windows lines": lambda t: t.replace("\n", "\r\n"),
    "byte order mark": lambda t: "\ufeff" + t,
    "no front matter": lambda t: t.split("---\n", 2)[2],
    "front matter without rules": lambda t: t.replace("---\n", ""),
    "no notice": lambda t: "\n".join(x for x in t.split("\n") if not x.startswith(">")),
    "deeper headings": lambda t: t.replace("\n#", "\n##"),
    "rules between sections": lambda t: t.replace("\n## ", "\n---\n\n## "),
    "wrapped": wrap,
    "bold fields": lambda t: t.replace("Dates:", "**Dates:**").replace("\nLocation:", "\n- **Location**:"),
    "bold headings": lambda t: t.replace("### Analyst | Moss Agency", "### **Analyst** | __Moss Agency__"),
    "bold bullets": lambda t: t.replace("Python {", "**Python** {").replace("- Cut report", "- **Cut report**"),
    "plain label": lambda t: t.replace("**Tools:**", "Tools:"),
    "outer colon": lambda t: t.replace("**Tools:**", "**Tools**:"),
    "linked address": lambda t: t.replace("URL: https://example.com/moss", "URL: [example.com/moss](https://example.com/moss)"),
    "linked email": lambda t: t.replace("jo@example.com", "[jo@example.com](mailto:jo@example.com)"),
    "escaped markers": lambda t: t.replace("{#", "\\{#"),
    "dash in dates": lambda t: t.replace("2023-06 to present", "2023-06\u2013Present"),
    "quoted": lambda t: "\n".join(f"> {x}".rstrip() for x in t.split("\n")),
    "trailing spaces": lambda t: t.replace("\n", "  \n"),
}  # fmt: skip


@pytest.mark.parametrize("habit", HABITS)
def test_habits_of_models_are_not_edits(habit) -> None:
    doc = resume()
    text, record = exported(doc)
    changed = HABITS[habit](text)
    assert changed != text
    review = review_markdown(changed, record=record, current=doc)
    assert (review.changes, review.unplaced, review.not_returned) == ([], [], [])
    assert review.matched_by_marker and review.unchanged == item_count(doc)
    left_out = [w for w in review.warnings if not w.startswith("Text outside the resume")]
    assert left_out == []


def test_markers_may_move_within_their_line() -> None:
    doc = resume()
    text, record = exported(doc)
    lines = []
    for line in text.split("\n"):
        body, brace, marker = line.partition(" {#")
        brace = "" if line.startswith(">") else brace
        if brace and line.startswith("- "):
            lines.append(f"- {{#{marker} {body[2:]}")
        elif brace and line.startswith("#"):
            lines += [body, f"{{#{marker}"]
        elif brace:
            lines.append(f"{{#{marker} {body}")
        else:
            lines.append(line)
    review = review_markdown("\n".join(lines), record=record, current=doc)
    assert (review.changes, review.unplaced, review.not_returned) == ([], [], [])


@pytest.mark.parametrize("above", [True, False])
def test_markers_on_lines_of_their_own(above) -> None:
    doc = resume()
    text, record = exported(doc)
    lines = []
    for line in text.split("\n"):
        body, brace, marker = line.partition(" {#")
        pair = [body, f"{{#{marker}"] if brace and not line.startswith(">") else [line]
        lines += reversed(pair) if above else pair
    review = review_markdown("\n".join(lines), record=record, current=doc)
    assert (review.changes, review.unplaced, review.not_returned) == ([], [], [])


def test_lost_escapes_are_not_edits() -> None:
    doc = resume()
    texts = ["Used snake_case and [a](b) & R&D | ops", "C:\\temp *twice* <b>x</b>", "1. one", "- dash",
             "__init__ and **literal** stars", "Email: help desk"]  # fmt: skip
    doc.sections[1].entries[0].bullets = [
        b.model_copy(update={"text": t, "item_id": f"n{i}"})
        for i, (b, t) in enumerate(
            zip([doc.sections[1].entries[0].bullets[0]] * 6, texts, strict=True)
        )
    ]
    text, record = exported(doc)
    head, body = text.split("## Summary")
    review = review_markdown(
        head + "## Summary" + body.replace("\\", ""), record=record, current=doc
    )
    # Losing the escape of a real backslash cannot be told from an edit.
    assert [c.before for c in review.changes] == [texts[1]]
    assert not review.unplaced and not review.not_returned
