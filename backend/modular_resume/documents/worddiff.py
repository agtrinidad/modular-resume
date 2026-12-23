"""Compares two texts word by word."""

from __future__ import annotations

import re
from difflib import SequenceMatcher

from ..schema import DiffPart

# A number keeps its currency sign and percent sign, so '$1,200' changes as one word.
_WORD = re.compile(r"\s+|[$€£¥₱]?\w+(?:[.,:/'\u2019-]\w+)*%?|[^\w\s]")
_SENTENCE = re.compile(r"[^.!?\n]*(?:[.!?\n]+\s*|$)")
# Comparing takes time in proportion to the product of both lengths.
_MOST_PAIRS = 1_000_000

_Edit = tuple[str, str, str]  # (same text, removed text, added text)


def word_diff(before: str, after: str) -> list[DiffPart]:
    """Same and removed parts join to `before`; same and added parts join to `after`."""
    parts: list[DiffPart] = []
    for same, removed, added in _merge_islands(_edits(before, after)):
        if same:
            parts.append(DiffPart(text=same, change="same"))
        if removed:
            parts.append(DiffPart(text=removed, change="removed"))
        if added:
            parts.append(DiffPart(text=added, change="added"))
    return parts


def _edits(before: str, after: str) -> list[_Edit]:
    a, b = _WORD.findall(before), _WORD.findall(after)
    # Most edits touch a few words of a long text, so matching ends are set aside first.
    start = 0
    while start < min(len(a), len(b)) and a[start] == b[start]:
        start += 1
    end = 0
    while end < min(len(a), len(b)) - start and a[-1 - end] == b[-1 - end]:
        end += 1
    middle_a, middle_b = a[start : len(a) - end], b[start : len(b) - end]
    if len(middle_a) * len(middle_b) > _MOST_PAIRS:
        middle_a = _SENTENCE.findall("".join(middle_a))
        middle_b = _SENTENCE.findall("".join(middle_b))
    if len(middle_a) * len(middle_b) > _MOST_PAIRS:
        middle_a, middle_b = ["".join(middle_a)], ["".join(middle_b)]

    found: list[_Edit] = [("".join(a[:start]), "", "")]
    matcher = SequenceMatcher(None, middle_a, middle_b, autojunk=False)
    for kind, a1, a2, b1, b2 in matcher.get_opcodes():
        if kind == "equal":
            found.append(("".join(middle_a[a1:a2]), "", ""))
        else:
            found.append(("", "".join(middle_a[a1:a2]), "".join(middle_b[b1:b2])))
    found.append(("".join(a[len(a) - end :]), "", ""))
    return found


def _merge_islands(edits: list[_Edit]) -> list[_Edit]:
    """Joins changes that only a space or a short word separates, so whole phrases are shown."""
    merged: list[_Edit] = []
    edits = [x for x in edits if any(x)]
    for i, (same, removed, added) in enumerate(edits):
        if not same:
            if merged and not merged[-1][0]:
                _, r, a = merged.pop()
                removed, added = r + removed, a + added
            merged.append(("", removed, added))
        elif merged and not merged[-1][0] and i + 1 < len(edits) and _is_tiny(same):
            _, r, a = merged.pop()
            around = min(len(r) + len(a), len(edits[i + 1][1]) + len(edits[i + 1][2]))
            if not same.strip() or len(same.strip()) < around:
                merged.append(("", r + same, a + same))
            else:
                merged += [("", r, a), (same, "", "")]
        elif merged and merged[-1][0]:
            merged.append((merged.pop()[0] + same, "", ""))
        else:
            merged.append((same, "", ""))
    return merged


def _is_tiny(same: str) -> bool:
    return len(same.strip()) <= 3 and "\n" not in same
