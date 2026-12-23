"""What starting an application changes in the copy, and what it must leave alone."""

from modular_resume.documents.tailor import tailored_copy
from modular_resume.schema import (
    ApplicationInput,
    BulletContent,
    Direction,
    DocItem,
    DocSection,
    DocumentInput,
    DocumentType,
    LibraryContent,
    LibraryItem,
    Phrasing,
    SectionKind,
    TextContent,
)

STAMP = "2026-01-05T09:00:00Z"
MOSS = ApplicationInput(company="Moss Agency", role="Analyst")


def direction(**fields: object) -> Direction:
    base = {"id": "d1", "name": "Transit", "version": 1, "created_at": STAMP, "updated_at": STAMP}
    return Direction.model_validate({**base, **fields})


def item(id: str, content: LibraryContent) -> LibraryItem:
    return LibraryItem.model_validate(
        {
            "id": id,
            "content": content,
            "revision": 1,
            "created_at": STAMP,
            "updated_at": STAMP,
        }
    )


def section(title: str, *items: DocItem, kind: SectionKind = SectionKind.bullets) -> DocSection:
    return DocSection(kind=kind, title=title, items=list(items))


def placed(id: str, **extra: object) -> DocItem:
    return DocItem.model_validate({"library_id": id, "source_revision": 1, **extra})


def test_named_sections_come_first_and_the_rest_keep_their_order() -> None:
    base = DocumentInput(title="Main", sections=[section(t) for t in "ABCD"])
    copy = tailored_copy(base, MOSS, direction(section_order=[" d", "B", "Missing"]), [])
    assert [s.title for s in copy.sections] == ["D", "B", "A", "C"]
    assert (copy.title, copy.direction_id) == ("Moss Agency, Analyst", "d1")
    assert [s.title for s in base.sections] == ["A", "B", "C", "D"] and base.title == "Main"


def test_preferred_wording_is_used_unless_edited_by_hand() -> None:
    wordings = [Phrasing(id="p1", text="Planned routes"), Phrasing(id="p2", text="Ran GTFS")]
    wordings[1].direction_id = "d1"
    library = [item("b", BulletContent(text="Planned", phrasings=wordings))]
    by_hand = placed("b", mode="edited", override=BulletContent(text="Mine"))
    base = DocumentInput(title="Main", sections=[section("A", placed("b"), by_hand)])
    chosen = tailored_copy(base, MOSS, direction(), library).sections[0].items
    assert [i.phrasing_id for i in chosen] == ["p2", None]
    assert base.sections[0].items[0].phrasing_id is None


def test_summary_replaces_a_summary_section_or_adds_one() -> None:
    library = [item("s", TextContent(text="Plans bus networks."))]
    aim = direction(summary_id="s")
    old = section("Professional Summary", placed("old"), kind=SectionKind.text)
    base = DocumentInput(title="Main", sections=[section("Skills"), old])
    copy = tailored_copy(base, MOSS, aim, library)
    assert [[i.library_id for i in s.items] for s in copy.sections] == [[], ["s"]]
    base = DocumentInput(title="Main", sections=[section("Skills")])
    copy = tailored_copy(base, MOSS, aim, library)
    assert [s.title for s in copy.sections] == ["Summary", "Skills"]


def test_without_a_direction_only_the_title_changes() -> None:
    base = DocumentInput(title="Main", sections=[section("A"), section("B")])
    copy = tailored_copy(base, ApplicationInput(company="Moss Agency"), None, [])
    assert copy == base.model_copy(update={"title": "Moss Agency"})


def test_summary_uses_the_directions_own_wording() -> None:
    wording = Phrasing(id="p1", text="Plans bus networks.", direction_id="d1")
    library = [item("s", TextContent(text="General", phrasings=[wording]))]
    copy = tailored_copy(DocumentInput(title="Main"), MOSS, direction(summary_id="s"), library)
    assert copy.sections[0].items[0].phrasing_id == "p1"


def test_cover_letter_gets_no_summary() -> None:
    library = [item("s", TextContent(text="Plans bus networks."))]
    base = DocumentInput(title="Letter", type=DocumentType.cover_letter)
    assert tailored_copy(base, MOSS, direction(summary_id="s"), library).sections == []
