"""Accuracy gates on fictional postings.

The skill list, the rules and the labels share an author, so read the held-out sets differently:

- held_out.txt covers common fields. The skill list was written after its labels, so its recall
  says little about other postings.
- held_out_fresh.txt was written after the rules and the list were frozen, and scored once. It is
  the better guide to a posting nobody planned for.

Recall is printed (pytest -s) and not gated: a missed term can be added by hand.
"""

import pytest
from term_scoring import read_cases, score

SETS = ["development.txt", "development_fields.txt", "held_out.txt", "held_out_fresh.txt"]


@pytest.mark.parametrize("name", SETS)
def test_precision(name: str) -> None:
    cases = list(read_cases(name))
    terms, places = score(cases)
    print(f"\n{name}, {len(cases)} postings\n  terms:  {terms}\n  places: {places}")
    assert len(cases) >= 8
    assert terms.right >= 50 and places.right >= 20
    assert terms.precision >= 0.90, terms.wrong
    assert places.precision >= 0.90, places.wrong
