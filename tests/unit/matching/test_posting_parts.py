"""Which parts of a posting are searched, and how it is cut into sentences."""

import pytest
from matching_helpers import match, terms

LAYOUTS = {
    "colons": "Benefits:\n- SQL classes\nRequirements:\n- Python",
    "markdown": "## Benefits\n### Learning\nSQL classes\n\n## Requirements\nPython",
    "bold": "**Benefits**\nSQL classes\n\n**Requirements**\nPython",
    "capitals": "BENEFITS\nSQL CLASSES\nREQUIREMENTS\nPython",
    "plain": "Benefits\nSQL classes\n\nRequirements\nPython",
    "flat": "Benefits: SQL classes. Requirements: Python. " + "Our days are calm. " * 15,
    "flat without colons": "We grow. Benefits SQL classes. Requirements Python. "
    + "Be calm. " * 30,
    "flat bullets": "What We Offer \u2022 SQL classes \u2022 Lunch What You'll Need \u2022 Python",
}


@pytest.mark.parametrize("posting", LAYOUTS.values(), ids=LAYOUTS)
def test_benefits_are_skipped_in_every_layout(posting: str) -> None:
    report = match(posting)
    assert [term.term for term in report.terms] == ["Python"]
    assert report.skipped_headings in (["Benefits"], ["BENEFITS"], ["What We Offer"])
    assert report.terms[0].heading.lower() in ("requirements", "what you'll need")


@pytest.mark.parametrize(
    "heading",
    [
        "Compensation & Benefits", "Pay", "Salary Range", "Equal Opportunity Employer", "EEO Statement",
        "Legal", "Privacy Notice", "About Us", "About Fernhollow", "Who We Are", "Why Join Us?",
        "How to Apply", "Application Process", "What You\u2019ll Get", "Our Values",
        "Reasonable Accommodation",
    ],
)  # fmt: skip
def test_headings_that_are_not_searched(heading: str) -> None:
    report = match(f"{heading}:\nPython\n\nSkills:\nSQL")
    assert (report.skipped_headings, [t.term for t in report.terms]) == ([heading], ["SQL"])


@pytest.mark.parametrize(
    "heading",
    [
        "About the Role",
        "About You",
        "Who You Are",
        "The Opportunity",
        "Benefits Analyst",
        "Bonus Points",
    ],
)
def test_headings_that_are_searched(heading: str) -> None:
    report = match(f"{heading}:\nPython")
    assert (report.skipped_headings, [t.heading for t in report.terms]) == ([], [heading])


def test_a_pay_line_skips_only_itself() -> None:
    assert terms("Salary: $70,000, with SQL classes\n\nYou will write Python.") == ["Python"]


def test_legal_and_contact_sentences_are_skipped_anywhere() -> None:
    posting = (
        "Use Python. Send your SQL sample to jobs@example.com. "
        "We are an equal opportunity employer of Java users."
    )
    assert terms(posting) == ["Python"]


def test_wrapped_lines_are_one_sentence() -> None:
    posting = "You will lead a small group of analysts and project\nmanagement staff, e.g. in Ohio."
    term = match(posting).terms[0]
    assert (term.term, term.sentence) == ("project management", posting.replace("\n", " "))
