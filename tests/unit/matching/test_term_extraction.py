"""Which terms are taken from a posting."""

import pytest
from matching_helpers import match, only, terms


@pytest.mark.parametrize(
    ("posting", "expected"),
    [
        ("Experience with R.", ["R"]),
        ("Python, R, and SQL", ["Python", "R", "SQL"]),
        ("python, r, sql", ["Python", "R", "SQL"]),
        ("Owns R&D budgets", []),
        ("Report to R. Alder", []),
        ("Built R's garden", []),
        ("Skilled in C/C++", ["C", "C++"]),
        ("C#/.NET developer", ["C#", ".NET"]),
        ("Vitamin C and hepatitis C", []),
        ("Work with the C-suite on Plan C", []),
        ("A Series C company", []),
        ("Write Python and Go services", ["Python", "Go"]),
        ("Lead go-to-market plans", []),
        ("Go to market fast", []),
        ("We use Python and go home early", ["Python"]),
        ("Java", ["Java"]),
        ("JavaScript", ["JavaScript"]),
        ("Visit jobs.example.net today", []),
        ("Advanced Excel is a must", ["Excel"]),
        ("Proficiency in excel", ["Excel"]),
        ("word, excel and access", ["Word", "Excel", "Access"]),
        ("Excel at sales", []),
        ("Must excel in teamwork", []),
        ("EXCEL AT SELLING", []),
        ("Access to a car", []),
        ("React to change", []),
        ("React Native apps", ["React Native"]),
        ("SQL Server", ["SQL Server"]),
        ("Help families apply for SNAP", ["SNAP"]),
        ("A snap decision", []),
        ("SQL-based reports", ["SQL"]),
        ("data, analysis", []),
        ("A flexible schedule", []),
    ],
)
def test_names_that_are_also_words(posting: str, expected: list[str]) -> None:
    assert terms(posting) == expected


def test_soft_words_are_not_terms() -> None:
    assert terms("Responsible team player with a strong work ethic and the ability to learn") == []


def test_phrases_outside_the_skill_list() -> None:
    assert terms("Experience with Quillbase, Fernlytics and kiln maintenance.") == [
        "Quillbase",
        "Fernlytics",
        "kiln maintenance",
    ]


@pytest.mark.parametrize(
    "posting",
    [
        "Experience with a variety of customers and their needs",
        "Knowledge of State and Federal Regulations",
        "Experience in fast-paced teams",
        "Understanding of what matters",
        "Bachelor's degree in economics, public policy, or a related field",
        "No Java experience required",
        "Python is not needed",
    ],
)
def test_vague_or_unwanted_phrases_are_left_out(posting: str) -> None:
    assert terms(posting) == []


def test_aliases_merge_into_one_term() -> None:
    term = only(match("We use Postgres.\nPostgreSQL runs everything. POSTGRES!"))
    assert (term.term, term.mentions, term.sentence) == ("Postgres", 3, "We use Postgres.")


@pytest.mark.parametrize(
    ("posting", "written"),
    [
        ("We like python", "Python"),
        ("Budgeting is part of the job", "budgeting"),
        ("LEAD PROJECT MANAGEMENT", "project management"),
        ("You will lead Project Management here", "Project Management"),
        ("Use Search Engine Optimization daily", "Search Engine Optimization"),
        ("Improve front-end development", "front-end development"),
    ],
)
def test_terms_are_written_like_the_posting(posting: str, written: str) -> None:
    assert terms(posting) == [written]
