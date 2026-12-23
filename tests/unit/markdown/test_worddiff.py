from __future__ import annotations

import time

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from modular_resume.documents.worddiff import word_diff

words = st.lists(
    st.sampled_from(["led", "a", "team", "of", "12", "40%", "$1,200", " ", "  ", "\n", ".", "é", "\\"])
).map(" ".join)  # fmt: skip


def sides(before: str, after: str) -> tuple[str, str]:
    parts = word_diff(before, after)
    assert all(p.text for p in parts)
    return (
        "".join(p.text for p in parts if p.change != "added"),
        "".join(p.text for p in parts if p.change != "removed"),
    )


@settings(max_examples=400, deadline=None)
@given(words | st.text(max_size=40), words | st.text(max_size=40))
def test_both_texts_can_be_rebuilt(before, after) -> None:
    assert sides(before, after) == (before, after)


@pytest.mark.parametrize(
    ("before", "after", "changes"),
    [
        ("Led a team", "Led a team", []),
        ("", "New", ["+New"]),
        ("Cut costs 40% in a year", "Cut costs 55% in a year", ["-40%", "+55%"]),
        ("Spent $1,200 here", "Spent $1,300 here", ["-$1,200", "+$1,300"]),
        ("Led team", "Led the team", ["+the "]),
        # The space between two changed words is not worth keeping.
        ("a big dog ran", "a small cat ran", ["-big dog", "+small cat"]),
    ],
)
def test_changes_read_well(before, after, changes) -> None:
    signs = {"added": "+", "removed": "-"}
    found = [signs[p.change] + p.text for p in word_diff(before, after) if p.change != "same"]
    assert found == changes


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("a " * 200_000, "b " * 200_000),
        ("a b " * 500, "b a " * 500),
        ("a. b. " * 60_000, "b. a. " * 60_000),
        ("x" * 500_000, "x" * 400_000 + "y"),
        ("a.b" * 200_000, "a.c" * 200_000),
        ("." * 500_000, "!" * 500_000),
    ],
)
def test_long_texts_stay_quick(before, after) -> None:
    started = time.perf_counter()
    assert sides(before, after) == (before, after)
    assert time.perf_counter() - started < 5
