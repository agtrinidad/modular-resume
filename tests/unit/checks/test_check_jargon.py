"""The user's own list of words to avoid."""

import pytest
from check_helpers import entry, resume, section

from modular_resume.checks.engine import run_checks
from modular_resume.schema import JargonWord


def found(text: str, *words: JargonWord) -> list[tuple[str, str]]:
    document = resume(section(entry(text)))
    report = run_checks(document, renderer=None, preset=None, dismissals=[], jargon=list(words))
    return [(f.excerpt, f.message) for f in report.findings if f.rule_id == "jargon"]


def test_empty_list_finds_nothing() -> None:
    assert found("Drove synergy across teams") == []


@pytest.mark.parametrize(
    ("word", "text", "excerpt"),
    [
        ("synergy", "Drove Synergy across teams", "Synergy"),
        ("synergy", "Drove synergy-led work", "synergy"),
        ("deep  dive", "Led a deep dive on cost", "deep dive"),
        ("C++", "Wrote C++ tools", "C++"),
        ("IT", "Ran IT support", "IT"),
        ("OPS (new)", "Moved to OPS (new) in May", "OPS (new)"),
    ],
)
def test_listed_words_are_found(word: str, text: str, excerpt: str) -> None:
    assert [e for e, _ in found(text, JargonWord(word=word))] == [excerpt]


@pytest.mark.parametrize(
    ("word", "text"), [("IT", "Made it faster"), ("act", "Wrote a contract"), (" ", "Any words")]
)
def test_other_words_are_not(word: str, text: str) -> None:
    assert found(text, JargonWord(word=word)) == []


def test_replacement_is_offered() -> None:
    [(_, message)] = found("Drove synergy", JargonWord(word="synergy", instead="teamwork"))
    assert "teamwork" in message
