"""Single edits: what is offered, what is left for the user to place, and what is ticked."""

from __future__ import annotations

import re
import time

import pytest
from markdown_samples import bullet, exported, paragraph, resume, since, skill

from modular_resume.documents._markdown_facts import changed_facts
from modular_resume.documents.markdown_review import export_id_of, review_markdown
from modular_resume.interfaces import InvalidInputError
from modular_resume.schema import DateRange, LetterBody, PartialDate

COUNT = 15  # items in the fictional resume


def reviewed(edit, doc=None, current=None):
    doc = doc or resume()
    text, record = exported(doc)
    changed = edit(text)
    assert changed != text
    return review_markdown(changed, record=record, current=current or doc)


def marker(text: str, start: str) -> str:
    """The marker on the line that starts this way."""
    line = next(x for x in text.split("\n") if x.startswith(start))
    return re.search(r"\{#.*\}", line).group()


def test_reworded_bullet_is_offered_and_ticked() -> None:
    review = reviewed(lambda t: t.replace("Trained new clerks", "Coached new clerks"))
    (change,) = review.changes
    assert (change.item_id, change.field, change.label) == ("b2", "text", "Analyst, Moss Agency")
    assert change.before == "Trained new clerks to check intake forms"
    assert change.after == change.value == "Coached new clerks to check intake forms"
    assert [p.text for p in change.parts if p.change == "added"] == ["Coached"]
    assert change.preselected and not change.highlights and not change.is_fact
    assert review.unchanged == COUNT - 1 and not review.unplaced and not review.not_returned


@pytest.mark.parametrize(
    ("before", "after", "marks"),
    [
        ("by 40%", "by 55%", {"40%", "55%"}),
        ("across 12 offices", "across offices", {"12"}),
        ("across 12 offices", "across 12 offices in 3 states", {"3"}),
        ("across 12 offices", "across twelve offices", {"12", "twelve"}),
        ("by 40% across 12", "by 12% across 40", {"40%", "12", "12%", "40"}),
        ("across 12 offices", "across 12 offices, saving $1.2M", {"$1.2M"}),
        ("across 12 offices", "across 12 offices in June", {"June"}),
    ],
)
def test_changed_numbers_are_marked_and_not_ticked(before, after, marks) -> None:
    (change,) = reviewed(lambda t: t.replace(before, after)).changes
    assert set(change.highlights) == marks and not change.preselected


def test_new_names_are_marked() -> None:
    (change,) = reviewed(lambda t: t.replace("using Python", "using Tableau and SQL")).changes
    assert change.highlights == ["Python", "Tableau", "SQL"] and not change.preselected


@pytest.mark.parametrize(
    ("before", "after", "marks"),
    [
        (
            "Ran it for Moss Agency with SQL",
            "Ran it for Google with SQL",
            {"Moss", "Agency", "Google"},
        ),
        ("Ran it for Moss Agency with SQL", "Managed it for Moss Agency with SQL", set()),
        ("Ran it for Moss Agency with SQL", "Using SQL, ran it for Moss Agency", set()),
    ],
)
def test_changed_names_are_not_ticked_and_rewording_is(before, after, marks) -> None:
    doc = resume()
    doc.sections[1].entries[0].bullets[1] = bullet("b2", before)
    (change,) = reviewed(lambda t: t.replace(before, after), doc).changes
    assert set(change.highlights) == marks and change.preselected is not bool(marks)


def test_added_skills_are_not_ticked() -> None:
    doc = resume()
    doc.sections[3].skills = [skill("k1", "Tools", "SQL")]
    (change,) = reviewed(lambda t: t.replace(" SQL {", " SQL, Kubernetes, Tableau {"), doc).changes
    assert change.value == ["SQL", "Kubernetes", "Tableau"]
    assert change.highlights == ["Kubernetes", "Tableau"] and not change.preselected


@pytest.mark.parametrize(
    ("before", "after", "field", "value"),
    [
        ("### Analyst |", "### Senior analyst |", "title", "Senior analyst"),
        ("| Moss Agency {", "| Moss Group {", "organization", "Moss Group"),
        ("2023-06 to present", "2022-06 to present", "dates", since(2022, 6).model_dump(mode="json")),
        ("2020 to 2022", "2019-05\u20132022", "dates",
         DateRange(start=PartialDate(year=2019, month=5), end=PartialDate(year=2022)).model_dump(mode="json")),
    ],
)  # fmt: skip
def test_facts_are_marked_and_not_ticked(before, after, field, value) -> None:
    (change,) = reviewed(lambda t: t.replace(before, after)).changes
    assert (change.field, change.value, change.is_fact) == (field, value, True)
    assert change.highlights and not change.preselected


@pytest.mark.parametrize(
    ("before", "after", "field", "value"),
    [
        ("Location: Dayton, OH\nURL", "Location: Remote\nURL", "location", "Remote"),
        ("Category: work\nDates: 2020", "Category: Volunteering\nDates: 2020", "category", "volunteering"),
        ("Detail: Reports to the director", "Detail: Reports to the board\nDetail: Leads a team",
         "details", ["Reports to the board", "Leads a team"]),
        ("**Tools:**", "**Software:**", "label", "Software"),
        ("Python, SQL, Excel", "Python, SQL, R\\, base", "items", ["Python", "SQL", "R, base"]),
        ("## Highlights", "## Awards", "section_title", "Awards"),
        ("URL: https://example.com/moss", "URL: https://example.com/team", "url", "https://example.com/team"),
        ("Dates: 2020", "Scope: Team of four\nDates: 2020", "scope_line", "Team of four"),
    ],
)  # fmt: skip
def test_other_fields(before, after, field, value) -> None:
    review = reviewed(lambda t: t.replace(before, after))
    (change,) = review.changes
    assert (change.field, change.value, change.is_fact) == (field, value, False)
    assert not review.unplaced


def test_origin_of_a_bullet_is_not_editable() -> None:
    review = reviewed(lambda t: t.replace("award | Moss Agency", "award | Fernhill"))
    assert not review.changes and not review.unplaced
    (change,) = reviewed(lambda t: t.replace("service award |", "service prize |")).changes
    assert change.after == "Won the county service prize"


@pytest.mark.parametrize(
    "dates", ["Summer 2023 to now", "2023-13", "recently", "2021 to 2022 to 2023"]
)
def test_unreadable_dates_are_never_guessed(dates) -> None:
    review = reviewed(lambda t: t.replace("2023-06 to present", dates))
    assert not review.changes
    (left,) = review.unplaced
    assert dates in left.text and left.entry_id == "e1" and left.section_id == "exp"
    assert any(dates in w for w in review.warnings)


@pytest.mark.parametrize(
    "address", ["javascript:alert(1)", "data:text/html,x", "file:///etc/x", "https://a b"]
)
def test_unsafe_addresses_are_refused(address) -> None:
    review = reviewed(lambda t: t.replace("https://example.com/moss", address))
    assert not review.changes and address in review.unplaced[0].text


def test_missing_items_are_listed_and_kept() -> None:
    def drop(text: str) -> str:
        text = re.sub(r"- Trained.*\n", "", text)
        text = re.sub(r"## Highlights(.|\n)*?(?=## Skills)", "", text)
        return text.replace("Location: Dayton, OH\nURL", "URL")

    review = reviewed(drop)
    assert not review.changes and not review.unplaced
    assert review.not_returned == [
        "Location of 'Analyst, Moss Agency'",
        "Bullet 'Trained new clerks to check intake forms' in 'Analyst, Moss Agency'",
        "Section 'Highlights'",
        "Bullet 'Won the county service award' in 'Highlights'",
    ]


def test_new_text_is_unplaced_with_its_surroundings() -> None:
    def add(text: str) -> str:
        text = text.replace(
            "- Trained", "- Led a team of 9 {#b-new1}\n- Spoke at a fair\n- Trained"
        )
        return text.replace(
            "## Skills",
            "## Awards\n\n- Best clerk\n\n### Cook | Elm Cafe\nDates: 2019\n\n## Skills",
        )

    review = reviewed(add)
    assert not review.changes and not review.not_returned
    found = [(x.kind, x.text, x.section_id, x.entry_id) for x in review.unplaced]
    assert found == [
        ("bullet", "Led a team of 9", "exp", "e1"),
        ("bullet", "Spoke at a fair", "exp", "e1"),
        ("section", "Awards", None, None),
        ("bullet", "Best clerk", None, None),
        ("entry", "Cook | Elm Cafe\nDates: 2019", None, None),
    ]
    assert "b-new1" in review.unplaced[0].reason and all(x.reason for x in review.unplaced)


def test_copies_of_a_marker_are_all_unplaced() -> None:
    def copy(text: str) -> str:
        return text.replace("- Trained", f"- Ran a workshop {marker(text, '- Trained')}\n- Trained")

    review = reviewed(copy)
    assert not review.changes and not review.not_returned
    assert [x.text for x in review.unplaced] == [
        "Ran a workshop",
        "Trained new clerks to check intake forms",
    ]
    assert all("more than one line" in x.reason for x in review.unplaced)


def test_merged_lines_are_unplaced() -> None:
    def merge(text: str) -> str:
        first, second = marker(text, "- Trained"), marker(text, "- Moved")
        text = re.sub(
            r"- Trained.*\n- Moved.*", f"- Trained clerks and moved records {first} {second}", text
        )
        return text

    review = reviewed(merge)
    assert not review.changes and not review.not_returned and len(review.unplaced) == 1


def swap(text: str, a: str, b: str) -> str:
    first, second = marker(text, a), marker(text, b)
    return text.replace(first, "@@").replace(second, first).replace("@@", second)


def test_swapped_markers_are_suspicious() -> None:
    review = reviewed(lambda t: swap(t, "- Trained", "- Answered"))
    assert {c.item_id for c in review.changes} == {"b2", "b4"}
    assert all(c.suspicious and not c.preselected for c in review.changes)


def test_swapped_markers_on_edited_text_are_suspicious() -> None:
    review = reviewed(
        lambda t: swap(t, "- Trained", "- Wrote").replace("Trained new", "Trained the new")
    )
    assert {c.item_id for c in review.changes} == {"b2", "b5"}
    assert all(c.suspicious and not c.preselected for c in review.changes)


def test_swapped_entries_are_suspicious_with_all_their_fields() -> None:
    review = reviewed(lambda t: swap(t, "### Analyst", "### Clerk"))
    assert {c.item_id for c in review.changes} == {"e1", "e2"}
    assert {c.field for c in review.changes} >= {"title", "organization", "dates"}
    assert all(c.suspicious and not c.preselected for c in review.changes)


def test_marker_of_another_kind_is_suspicious() -> None:
    review = reviewed(lambda t: swap(t, "## Skills", "- Trained"))
    assert {(c.item_id, bool(c.suspicious), c.preselected) for c in review.changes} == {
        ("sk", True, False), ("b2", True, False),
    }  # fmt: skip


def edited_since() -> object:
    doc = resume()
    doc.sections[1].entries[0].bullets[1] = bullet("b2", "Trained six clerks")
    return doc


def test_text_as_exported_does_not_undo_a_later_edit() -> None:
    text, record = exported(resume())
    review = review_markdown(text, record=record, current=edited_since())
    assert not review.changes and not review.unplaced and review.unchanged == COUNT


def test_both_sides_edited_is_a_conflict() -> None:
    review = reviewed(lambda t: t.replace("Trained new", "Coached new"), current=edited_since())
    (change,) = review.changes
    assert change.changed_since_export and not change.preselected
    assert change.before == "Trained six clerks"
    assert change.exported == "Trained new clerks to check intake forms"


def test_the_same_edit_on_both_sides_is_no_change() -> None:
    text, record = exported(resume())
    text = text.replace("Trained new clerks to check intake forms", "Trained six clerks")
    assert not review_markdown(text, record=record, current=edited_since()).changes


def test_items_added_or_removed_since_the_export() -> None:
    current = resume()
    current.sections[0].texts = [paragraph("t9", "Added later")]
    text, record = exported(resume())
    review = review_markdown(text, record=record, current=current)
    assert not review.changes and not review.not_returned
    assert "no longer in the document" in review.unplaced[0].reason


def test_new_order_gives_one_warning() -> None:
    def reorder(text: str) -> str:
        a, b = (next(x for x in text.split("\n") if x.startswith(s)) for s in ("- Cut", "- Moved"))
        return text.replace(a, "@@").replace(b, a).replace("@@", b)

    review = reviewed(reorder)
    assert not review.changes and not review.unplaced
    assert len(review.warnings) == 1 and "order was not changed" in review.warnings[0]


def test_contact_details_and_letter_only_warn() -> None:
    doc = resume()
    doc.letter = LetterBody(salutation="Dear team,", paragraphs=["I am applying."])
    review = reviewed(
        lambda t: t.replace("# Jo Marsh", "# Joanna Marsh").replace("555-0101", "555-0199")
        .replace("Headline: Data analyst", "Headline: Lead analyst").replace("I am applying", "I apply"),
        doc,
    )  # fmt: skip
    assert not review.changes and not review.unplaced
    assert [w.split(" came back")[0] for w in review.warnings] == [
        "The name", "The headline", "The phone", "The cover letter",
    ]  # fmt: skip


def test_withheld_contact_details_are_not_missed() -> None:
    text, record = exported(resume(), include_contact=False)
    review = review_markdown(text, record=record, current=resume())
    assert not review.warnings and not review.changes


def test_html_stays_text() -> None:
    (change,) = reviewed(
        lambda t: t.replace("Trained new", "<script>x</script> [a](javascript:x)")
    ).changes
    assert change.after.startswith("<script>x</script> [a](javascript:x)")


def test_literal_asterisks_survive_added_emphasis() -> None:
    (change,) = reviewed(
        lambda t: t.replace("Trained new", r"**Trained** \*\*many\*\* 5\*")
    ).changes
    assert change.after == "Trained **many** 5* clerks to check intake forms"


def test_long_remarks_are_unplaced_and_short_ones_reported() -> None:
    remark = "I moved a few things. " * 30
    review = reviewed(lambda t: f"Sure!\n\n```\n{t}\n```\n\n{remark}")
    assert [w for w in review.warnings if "Sure!" in w]
    assert review.unplaced[0].text == remark.strip()


def test_spacing_alone_does_not_match_an_empty_item() -> None:
    doc = resume()
    doc.sections[1].entries[0].bullets = [bullet("n1", "&#10;"), bullet("n2", "")]
    text, _ = exported(doc, markers=False)
    review = review_markdown(text, record=None, current=doc)
    assert not review.changes and not review.unplaced and not review.not_returned


def test_renamed_heading_without_markers_keeps_unique_text() -> None:
    text, _ = exported(resume(), markers=False)
    review = review_markdown(
        text.replace("## Experience", "## Work"), record=None, current=resume()
    )
    assert not review.changes and [x.text for x in review.unplaced] == ["Work"]
    assert review.not_returned == ["Section 'Experience'"]


@pytest.mark.parametrize(
    "text", ["", "   \n", "Sorry, I cannot help with that.", "\\", "{#b-x}", "```", "# "]
)
def test_text_without_a_resume(text) -> None:
    _, record = exported(resume())
    review = review_markdown(text, record=record, current=resume())
    assert not review.changes and len(review.not_returned) == COUNT and review.warnings


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("---\nformat: modular-resume/1\nexport: ab12cd34ab12cd34\n---\n# X", "ab12cd34ab12cd34"),
        ('Hi:\n```\n---\nexport: "ab12"\n---\n# X\n```', "ab12"),
        ("# X\n\nexport: ab12", None),
        ("", None),
    ],
)
def test_export_id(text, found) -> None:
    assert export_id_of(text) == found


def test_facts_by_word() -> None:
    assert changed_facts("Led a team", "Led the team") == ([], False)
    assert changed_facts("Q3 plan", "Q4 plan") == (["Q3", "Q4"], True)
    assert changed_facts("a 20-person team", "a team of 20") == ([], False)
    assert changed_facts("2019\u20132021", "2019-2021") == ([], False)
    assert changed_facts("-5 points", "5 points") == (["-5", "5"], True)
    assert changed_facts("$2 million", "$2 billion") == (["million", "billion"], True)
    assert changed_facts("Worked with Moss.", "With Moss, worked") == ([], False)
    assert changed_facts("the Lead", "the lead", every_word=True)[0]


def test_too_long() -> None:
    with pytest.raises(InvalidInputError, match="too long"):
        review_markdown("a" * 1_000_001, record=None, current=resume())


HOSTILE = [
    "\\\n", "{#", "{#b-aaaa}", "- {#b-aaaa}\n", "**a ", "**a**", "**", "__a", "[a](", "[a](b", "`", "```\n", "&#1;",
    "&#9999999999999;", "&", "a:", "# a\n", "### a | b\n", "a|", "- a\n", "Dates: 1\n", "Minor: a\n", "GPA: a|", "> ", "> a\n", "\\", " ", "\n", "-",
    "- - ", "*a* ", "1", "a", "**a:** b, \n", "Skills: ,", "export: a\n", "<!--", "Detail: x\n", "a\\\n", "é1-", "(-",
]  # fmt: skip


@pytest.mark.parametrize("piece", HOSTILE)
@pytest.mark.parametrize("place", ["whole", "bullet"])
def test_hostile_text_is_quick(piece, place) -> None:
    text, record = exported(resume())
    much = piece * (400_000 // len(piece))
    if place == "bullet":
        much = text.replace("- Trained", f"- {much} Trained")
    started = time.perf_counter()
    review_markdown(much, record=record, current=resume())
    assert time.perf_counter() - started < 8
