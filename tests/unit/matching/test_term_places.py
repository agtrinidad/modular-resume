"""Where terms are found in the document and in the library."""

import pytest
from matching_helpers import document, item, match, only, places

from modular_resume.schema import (
    BulletContent,
    EntryContent,
    LetterBody,
    Phrasing,
    ProfileContent,
    SkillContent,
    TextContent,
)


@pytest.mark.parametrize(
    ("term", "text", "expected"),
    [
        ("project management", "Led project management", ("project management", "exact")),
        ("project management", "Led project-management work", ("project-management", "exact")),
        ("managing budgets", "Managed budgets of $2M", ("Managed budgets", "inflected")),
        ("permit reviews", "Finished a permit review", ("permit review", "inflected")),
        ("budgeting", "Budgeted for six sites", ("Budgeted", "inflected")),
        ("KPIs", "Set one KPI", ("KPI", "inflected")),
        ("PostgreSQL", "Tuned Postgres", ("Postgres", "alias")),
        ("Excel", "Built models in Microsoft Excel", ("Excel", "exact")),
        ("SEO", "Led search engine optimization", ("search engine optimization", "alias")),
        ("Raiser's Edge", "Used Raiser\u2019s Edge", ("Raiser\u2019s Edge", "exact")),
        ("C", "Wrote drivers in C for pumps", ("C", "exact")),
        ("Sourdough Starters", "Kept a sourdough starter", ("sourdough starter", "inflected")),
    ],
)
def test_ways_to_match(term: str, text: str, expected: tuple[str, str]) -> None:
    assert places(term, document(text)) == [("b0", *expected)]


@pytest.mark.parametrize(
    ("term", "text"),
    [
        ("Java", "Wrote JavaScript"),
        ("R", "Led R&D with R. Alder"),
        ("C", "Briefed the C-suite on Plan C"),
        ("Go", "Go to market lead"),
        ("Go", "Let teams go live"),
        ("Excel", "Excelled at sales and chosen to excel in service"),
        (".NET", "Grew net income at shop.example.net"),
        ("React", "Built React Native apps"),
        ("IT", "Made it work"),
        ("management", "Hired a manager"),
        ("rating", "Caught a rat"),
        ("data analysis", "Data, analysis and charts"),
    ],
)
def test_words_that_only_look_alike(term: str, text: str) -> None:
    assert places(term, document(text)) == []


@pytest.mark.parametrize("term", ["R", "C", "Go", "Excel", "C++"])
def test_a_skill_line_needs_no_other_evidence(term: str) -> None:
    assert places(term, document(skills=["Pottery", term])) == [("k", term, "exact")]


def test_every_visible_field_is_searched() -> None:
    entry = EntryContent(
        organization="SQL Partners",
        title="SQL Analyst",
        descriptor="SQL",
        scope_line="SQL for 4 teams",
        details=["SQL prize"],
    )
    shown = document(
        "Wrote SQL", text="Knows SQL", skills=["SQL"], entry=entry, headline="SQL lead"
    )
    shown.letter = LetterBody(paragraphs=["Dear team", "I write SQL"])
    found = only(match("SQL", shown)).places
    assert [(p.section_id, p.item_id) for p in found] == [
        (None, "profile"), *[("work", "e")] * 4, ("work", "b0"), ("other", "t"), ("other", "k"),
        (None, None),
    ]  # fmt: skip


def test_condensed_sections_show_only_their_line() -> None:
    entry = EntryContent(title="SQL Analyst", scope_line="SQL", details=["SQL"])
    found = only(match("SQL", document("Wrote SQL", entry=entry, condensed=True))).places
    assert [(p.item_id, p.excerpt) for p in found] == [("e", "SQL Analyst")]


def test_excerpt_is_a_short_window() -> None:
    text = "Met with neighbors " * 10 + "and wrote SQL for the county " + "every single week " * 10
    excerpt = only(match("SQL", document(text))).places[0].excerpt
    assert excerpt.startswith("...") and excerpt.endswith("...") and " SQL " in excerpt
    assert len(excerpt) < 120


def test_library_is_searched_only_for_missing_terms() -> None:
    library = [
        item("b", BulletContent(text="Wrote queries", phrasings=[Phrasing(text="Wrote SQL")])),
        item("t", TextContent(text="SQL and Python")),
        item("k", SkillContent(items=["SQL"])),
        item("e", EntryContent(organization="SQL Partners", title="SQL Analyst")),
        item("org", EntryContent(organization="SQL Partners")),
        item("old", TextContent(text="SQL"), archived=True),
        item("me", ProfileContent(name="Rowan", headline="SQL")),
        item("private", BulletContent(text="Led"), tags=["SQL"], evidence_note="SQL logs"),
    ]
    python, sql = match("Python, SQL", document("Wrote Python"), library=library).terms
    assert python.places and not python.in_library
    assert [(hit.library_id, hit.excerpt) for hit in sql.in_library] == [
        ("b", "Wrote SQL"),
        ("t", "SQL and Python"),
        ("k", "SQL"),
        ("e", "SQL Analyst"),
    ]
