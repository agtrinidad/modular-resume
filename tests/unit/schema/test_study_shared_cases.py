"""The forms show this wording before anything is saved, so the interface has its own copy of it.

frontend/src/document/study.test.ts reads the same cases, which keeps the two from drifting apart.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from modular_resume.schema import EntryContent, changed_facts, print_study, with_status

CASES = Path(__file__).parents[3] / "fixtures" / "study"


def cases(name: str) -> list[Any]:
    found: list[Any] = json.loads((CASES / name).read_text(encoding="utf-8"))
    return [pytest.param(case, id=case["name"]) for case in found]


@pytest.mark.parametrize("case", cases("printed.json"))
def test_printed(case: dict[str, Any]) -> None:
    content = EntryContent.model_validate(case["content"])
    printed = print_study(content, compact=case.get("compact", False))
    assert [printed.title, printed.lines] == [case["title"], case["lines"]]
    assert with_status("X", printed) == case["dates"]


@pytest.mark.parametrize("case", cases("facts.json"))
def test_changed_facts(case: dict[str, Any]) -> None:
    new, old = (EntryContent.model_validate(case[side]) for side in ("new", "old"))
    assert changed_facts(new, old) == case["changed"]
