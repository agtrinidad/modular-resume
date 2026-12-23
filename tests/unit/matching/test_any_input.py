"""No posting, term or document may crash the matcher or make it slow."""

import time

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from matching_helpers import document, item, match

from modular_resume.schema import BulletContent

PIECES = [
    "# ", "## Benefits", "**", "- ", "\u2022 ", ":", "\n", "\n\n", "R", "C", "C++", "C#", ".NET", "Go", "go",
    "Excel", "excel", "and", "or", ",", "/", "(", ")", "&", "'", "\u2019", "Requirements", "Pay: $5",
    "experience with", "degree in", "not needed", "Python", "SNAP", "\u00e9", "e\u0301", "\u0130", "\x00", ".",
]  # fmt: skip
anything = st.text(max_size=300) | st.lists(st.sampled_from(PIECES), max_size=40).map(" ".join)
words = st.lists(anything, max_size=4)


@settings(max_examples=300, deadline=None)
@given(posting=anything, texts=words, direction=words, added=words, ignored=words)
def test_no_input_crashes(
    posting: str, texts: list[str], direction: list[str], added: list[str], ignored: list[str]
) -> None:
    shown = document(*texts, skills=texts, headline=posting)
    library = [item(str(n), BulletContent(text=text)) for n, text in enumerate([posting, *texts])]
    first = match(
        posting, shown, direction=direction, added=added, ignored=ignored, library=library
    )
    again = match(
        posting, shown, direction=direction, added=added, ignored=ignored, library=library
    )
    assert first == again
    assert all(term.term for term in first.terms)
    assert len({term.term for term in first.terms}) == len(first.terms)
    assert not any(term.places and term.in_library for term in first.terms)


@pytest.mark.parametrize(
    ("posting", "added", "expected"),
    [("x", ": & :", []), ("C++", ": & C++", ["C++"]), ("", "C++ & :", ["C++"])],
)
def test_a_loose_ampersand_is_not_part_of_a_term(
    posting: str, added: str, expected: list[str]
) -> None:
    keys = {
        name
        for term in match(posting, added=[added]).terms
        for name in expected
        if name in term.term
    }
    assert len(match(posting, added=[added]).terms) == len(expected)
    assert keys == set(expected)


@pytest.mark.parametrize(
    "piece",
    ["a", "degree in ", "knowledge of ", "no needed ", "C, ", "**", "* ", "Benefits ", "x: ", "\u2022 ", "A. ",
     "#", "[", "excel, "],
)  # fmt: skip
def test_repetition_stays_fast(piece: str) -> None:
    posting = piece * (100_000 // len(piece))
    start = time.perf_counter()
    match(posting)
    assert time.perf_counter() - start < 10


def test_a_long_posting_and_a_large_library_are_quick() -> None:
    line = "Lead policy analysis with SQL, Tableau and careful notes for partners in {} towns.\n"
    posting = "".join(line.format(n) for n in range(130))[:10_000]
    bullet = "Managed {} projects with vendors and cut report time while writing notes for auditors"
    library = [item(str(n), BulletContent(text=bullet.format(n))) for n in range(500)]
    times = []
    for _ in range(4):  # The first call also reads the skill list.
        start = time.perf_counter()
        match(posting, library=library)
        times.append(time.perf_counter() - start)
    assert min(times) < 0.15
