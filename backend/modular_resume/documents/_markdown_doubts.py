"""Finds markers that look swapped or moved to another line."""

from __future__ import annotations

from collections import Counter, defaultdict

from .. import markdown_grammar as g
from ._markdown_items import Item, Key
from ._markdown_readings import cut_origin, reads_as, squeeze

_FAR, _NEAR = 0.3, 0.6
_COMMON = 50  # a word shared by more items than this tells nothing apart

Marked = list[tuple[Item, g.Passage]]


def find_doubts(marked: Marked, originals: list[Item]) -> dict[Key, str]:
    """Reasons to distrust a marker, by item. `marked` pairs original items with their lines."""
    doubts: dict[Key, str] = {}
    for headings in (True, False):
        known = [x for x in originals if (x.kind in "se") is headings]
        lookup = _Lookup(known)
        for item, p in marked:
            if (item.kind in "se") is headings and not is_unchanged(item, p):
                reason = _wrong_kind(item, p) or lookup.closer(item, returned_text(item, p))
                if reason:
                    doubts[item.key] = reason
    return doubts


def returned_text(item: Item, p: g.Passage) -> str:
    """In the form of `Item.text`."""
    if item.kind == "e":
        return squeeze(" ".join(g.plain(x) for x in g.split_unescaped(p.value, "|")))
    if item.kind == "k":
        return squeeze(g.plain(p.whole))
    return squeeze(g.plain(cut_origin(p.value) if item.origin else p.value))


def is_unchanged(item: Item, p: g.Passage) -> bool:
    if item.kind == "e":
        return returned_text(item, p) == squeeze(item.text)
    tries = [p.value, p.whole, p.raw, *([cut_origin(p.value)] if item.origin else [])]
    return any(reads_as(x, item.text) for x in tries)


def closeness(a: str, b: str) -> float:
    """Shared words, from 0 to 1."""
    first, second = Counter(a.casefold().split()), Counter(b.casefold().split())
    total = first.total() + second.total()
    return 2 * (first & second).total() / total if total else 1.0


def _wrong_kind(item: Item, p: g.Passage) -> str:
    if item.kind in "se":
        if p.kind != "heading":
            return "This marker belongs to a heading but came back on another line"
        return ""
    if p.kind == "heading":
        return "This marker belongs to a line of text but came back on a heading"
    expected = {"b": "bullet", "t": "text", "k": "skill"}[item.kind]
    if p.kind != expected and closeness(returned_text(item, p), item.text) < _FAR:
        return "This marker came back on a different kind of line"
    return ""


class _Lookup:
    def __init__(self, items: list[Item]) -> None:
        self.items = items
        self.exact = {squeeze(x.text): x for x in reversed(items)}
        self.words: dict[str, list[int]] = defaultdict(list)
        self.sizes = [len(x.text.split()) for x in items]
        for i, x in enumerate(items):
            for word in set(x.text.casefold().split()):
                self.words[word].append(i)

    def closer(self, item: Item, text: str) -> str:
        """Why the text seems to belong to another item, or nothing."""
        twin = self.exact.get(text)
        if twin is not None and text and text != squeeze(item.text):
            return f"This is the original text of another item: {twin.described}"
        if not text or closeness(text, item.text) > _FAR:
            return ""
        words = set(text.casefold().split())
        shared = Counter(
            i for w in words if len(self.words.get(w, ())) <= _COMMON for i in self.words.get(w, ())
        )
        for i, _ in shared.most_common(3):
            other = self.items[i]
            if other.key != item.key and closeness(text, other.text) >= _NEAR:
                return f"This is closer to the text of another item: {other.described}"
        return ""
