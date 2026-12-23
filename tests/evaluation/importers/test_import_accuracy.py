"""Accuracy gates for the importers.

Run this file as a script to print the full table:
    PYTHONPATH=backend python tests/evaluation/importers/test_import_accuracy.py [dev|held-out]
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from scoring import FILES, labels, merge, overall, parse, report, score

from modular_resume.importers._structure import _letters, assigned_lines

ALL = labels()


@pytest.mark.parametrize("truth", ALL, ids=lambda x: x["file"])
def test_every_source_word_is_assigned_or_listed(truth: dict) -> None:
    draft = parse(truth["file"])
    assert assigned_lines(draft) | set(draft.unassigned) == {x.number for x in draft.source}
    assert not assigned_lines(draft) & set(draft.unassigned)
    seen = _letters(" ".join(x.text for x in draft.source))
    missing = [w for w in _independent_words(truth["file"]) if _letters(w) not in seen]
    assert not missing
    listed = " ".join(x.text for x in draft.source if x.number in draft.unassigned)
    for text in truth.get("unassigned_text", []):
        assert text in listed


def _independent_words(name: str) -> list[str]:
    """The file's words as read by a different library than the importer uses."""
    if name.endswith(".pdf"):
        import pypdf

        return " ".join(p.extract_text() for p in pypdf.PdfReader(FILES / name).pages).split()
    if name.endswith(".docx"):
        import mammoth

        with (FILES / name).open("rb") as f:
            return mammoth.extract_raw_text(f).value.split()
    return []


@pytest.mark.parametrize("split", ["dev", "held-out"])
@pytest.mark.parametrize("kind", ["pdf", "docx", "json"])
def test_single_column_field_f1(split: str, kind: str) -> None:
    chosen = [x for x in labels(split) if x["file"].endswith(kind) and x["columns"] == 1]
    assert chosen
    total = overall(merge([score(parse(x["file"]), x) for x in chosen]))
    assert total.f1 >= 0.90, report(split)


def test_a_third_is_held_out() -> None:
    held = [x for x in ALL if x["split"] == "held-out"]
    assert len(ALL) >= 30
    assert len(held) * 3 >= len(ALL)


if __name__ == "__main__":
    for chosen_split in sys.argv[1:] or ["dev", "held-out"]:
        print(report(chosen_split))
