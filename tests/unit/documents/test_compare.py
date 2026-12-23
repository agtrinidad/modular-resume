"""Rows of a comparison: what changed, what moved, and what only one side has."""

from modular_resume.documents.compare import compare
from modular_resume.schema import (
    BulletContent,
    CompareRow,
    DateRange,
    EntryContent,
    LayoutSettings,
    LetterBody,
    ProfileContent,
    ResolvedBullet,
    ResolvedDocument,
    ResolvedEntry,
    ResolvedSection,
    SectionKind,
    new_id,
)


def bullets(spec: str) -> list[ResolvedBullet]:
    """'a=Text one; b' makes two bullets with library ids a and b."""
    pairs = [part.strip().partition("=") for part in spec.split(";") if part.strip()]
    return [
        ResolvedBullet(
            item_id=new_id(),
            library_id=key,
            content=BulletContent(text=text or key),
            text=text or key,
        )
        for key, _, text in pairs
    ]


def job(id: str, spec: str, **fields: object) -> ResolvedEntry:
    content = EntryContent.model_validate(
        {"organization": f"Org {id}", "title": "Analyst"} | fields
    )
    return ResolvedEntry(item_id=new_id(), library_id=id, content=content, bullets=bullets(spec))


def document(*entries: ResolvedEntry, **extra: object) -> ResolvedDocument:
    section = ResolvedSection(
        id=new_id(), kind=SectionKind.entries, title="Experience", entries=list(entries)
    )
    return ResolvedDocument.model_validate(
        {
            "type": "resume",
            "title": "Any",
            "template_id": "classic",
            "layout": LayoutSettings(),
            "profile": ProfileContent(name="Rowan Lind"),
            "sections": [section],
            **extra,
        }
    )


def rows(left: ResolvedDocument, right: ResolvedDocument) -> dict[str, CompareRow]:
    return {r.right or r.left: r for r in compare(left, right, "L", "R").rows}


def test_identical_documents_show_no_difference() -> None:
    one = document(job("x", "a; b"), job("y", "c"))
    found = compare(one, one, "L", "R")
    assert {r.status for r in found.rows} == {"same"}
    assert not any(r.moved for r in found.rows) and found.layout_changes == []


def test_changed_added_and_removed_lines() -> None:
    found = rows(
        document(job("x", "a=Ran five routes; b")), document(job("x", "a=Ran six routes; c"))
    )
    assert [found[k].status for k in ("Ran six routes", "b", "c")] == [
        "changed",
        "left_only",
        "right_only",
    ]
    parts = found["Ran six routes"].parts
    assert "".join(p.text for p in parts if p.change != "added") == "Ran five routes"
    assert "".join(p.text for p in parts if p.change != "removed") == "Ran six routes"
    assert found["c"].under == "Org x, Analyst"


def test_removed_line_is_listed_where_it_was() -> None:
    left, right = document(job("x", "a; b; c")), document(job("x", "a; c"))
    shown = [r.left or r.right for r in compare(left, right, "L", "R").rows]
    assert shown[-3:] == ["a", "b", "c"]


def test_moving_an_entry_does_not_mark_its_bullets() -> None:
    left = document(job("x", "a"), job("y", "b"), job("z", "c"))
    right = document(job("z", "c"), job("x", "a"), job("y", "b"))
    moved = {r.right.split(" | ")[0] for r in compare(left, right, "L", "R").rows if r.moved}
    assert moved == {"Org z"}


def test_bullet_under_another_employer_counts_as_moved() -> None:
    found = rows(
        document(job("x", "a; b"), job("y", "c")), document(job("x", "a"), job("y", "c; b"))
    )
    assert [found[k].moved for k in "abc"] == [False, True, False]


def test_facts_are_told_apart_from_other_edits() -> None:
    base = document(job("x", ""))
    place = compare(base, document(job("x", "", location="Oslo")), "L", "R").rows[-1]
    title = compare(base, document(job("x", "", title="Lead")), "L", "R").rows[-1]
    dates = DateRange.model_validate({"start": {"year": 2020}, "present": True})
    when = compare(base, document(job("x", "", dates=dates)), "L", "R").rows[-1]
    assert [r.facts_differ for r in (place, title, when)] == [False, True, True]
    assert "2020 to Present" in when.right


def test_item_used_twice_is_paired_in_order() -> None:
    found = compare(document(job("x", "a; a")), document(job("x", "a")), "L", "R")
    assert [r.status for r in found.rows][-2:] == ["same", "left_only"]


def test_layout_changes_are_named() -> None:
    other = LayoutSettings(font_size_pt=11, page_limit=2)
    found = compare(document(), document(layout=other), "L", "R").layout_changes
    assert "Font size: 9 to 11" in found and "Page limit: 1 to 2" in found


def test_letter_opening_and_closing_are_compared() -> None:
    first = LetterBody(salutation="Dear Ada,", paragraphs=["Hello"])
    second = LetterBody(salutation="Dear Bo,", paragraphs=["Hello"], closing="Regards,")
    found = compare(document(letter=first), document(letter=second), "L", "R").rows
    assert [r.status for r in found if r.kind == "letter"] == ["changed", "same", "changed"]


def test_condensed_sections_and_templates_are_named() -> None:
    left, right = document(job("x", "")), document(job("x", ""), template_id="other")
    right.sections[0].condensed = True
    assert compare(left, right, "L", "R").layout_changes == [
        "Template: classic to other",
        "Experience: now one line per entry",
    ]


def test_a_status_that_prints_nothing_is_not_a_difference() -> None:
    plain, done = document(job("x", "")), document(job("x", "", status="completed"))
    assert compare(plain, done, "L", "R").rows[-1].facts_differ is False
    left = document(job("x", "", status="not_completed"))
    assert compare(plain, left, "L", "R").rows[-1].facts_differ is True


def test_locations_in_one_line_entries_are_named_as_a_change() -> None:
    one, two = document(job("x", "")), document(job("x", ""))
    one.sections[0].condensed = two.sections[0].condensed = True
    two.sections[0].condensed_location = True
    assert "Experience: now with locations" in str(compare(one, two, "L", "R"))
