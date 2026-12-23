"""Accuracy gates on fictional postings.

The skill list, the rules and the labels share an author, and the skill list was written after the
held-out labels. The numbers show that the rules work as described on new layouts. They do not
show how the matcher does on real postings, where recall will be lower.
"""

import pytest
from term_scoring import read_cases, score


@pytest.mark.parametrize("name", ["development.txt", "held_out.txt"])
def test_precision(name: str) -> None:
    cases = list(read_cases(name))
    terms, places = score(cases)
    print(f"\n{name}, {len(cases)} postings\n  terms:  {terms}\n  places: {places}")
    assert len(cases) >= 8
    assert terms.right >= 100 and places.right >= 40
    assert terms.precision >= 0.90, terms.wrong
    assert places.precision >= 0.90, places.wrong
