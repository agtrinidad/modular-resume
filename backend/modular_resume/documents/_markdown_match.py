"""Finds which item each returned line belongs to: by marker, then by identical text.

Nothing is matched by similarity. A line without a certain place is kept as `Loose`.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Literal

from .. import markdown_grammar as g
from ._markdown_changes import Returned, compare, is_same_heading
from ._markdown_doubts import find_doubts
from ._markdown_items import ENTRY_FIELDS, Item, Key
from ._markdown_readings import cut_origin, readings, squeeze

LooseKind = Literal["section", "entry", "bullet", "text", "skill"]
_KINDS: dict[str, LooseKind] = {
    "s": "section", "e": "entry", "b": "bullet", "t": "text", "k": "skill",
    "bullet": "bullet", "skill": "skill",
}  # fmt: skip
NO_MATCH = "It has no marker, and no text in this place is identical"
NO_PLACE = "It has no marker, and the heading above it was not recognized"


@dataclass
class Loose:
    """Returned text that has no certain place."""

    kind: LooseKind
    parts: list[str]
    reason: str
    section_id: str | None = None
    entry_id: str | None = None


@dataclass
class Matches:
    returned: dict[Key, Returned] = field(default_factory=dict)
    loose: list[Loose] = field(default_factory=list)
    ambiguous: set[Key] = field(default_factory=set)
    aside: list[g.Passage] = field(default_factory=list)  # name, contact details and headline
    by_marker: bool = False
    by_text_despite_marker: bool = False
    moved: bool = False


def match(
    passages: list[g.Passage],
    aliases: dict[str, str],
    current: dict[Key, Item],
    original: dict[Key, Item],
    names: set[str],
) -> Matches:
    """`names` are the names on the document, now and at export."""
    return _Matcher(passages, aliases, current, original, names).run()


class _Matcher:
    def __init__(
        self,
        passages: list[g.Passage],
        aliases: dict[str, str],
        current: dict[Key, Item],
        original: dict[Key, Item],
        names: set[str],
    ) -> None:
        self.passages = passages
        self.keys: dict[str, Key] = {a: (a.startswith("s"), i) for a, i in aliases.items()}
        self.current, self.original, self.names = current, original, names
        self.out = Matches()
        counts = Counter(m for p in passages for m in p.markers if m in self.keys)
        self.repeated = {m for m, n in counts.items() if n > 1}
        reserved = {self.keys[m] for m in counts}
        self.pool = _Pool(current, original, reserved)
        self.places = {key: i for i, key in enumerate(original or current)}
        self.furthest = -1
        marked = [(p.markers[0], p) for p in passages if self._certain(p)]
        self.doubts = find_doubts(
            [(self._known(self.keys[m]), p) for m, p in marked if self.keys[m] in current],
            list((original or current).values()),
        )
        entry_levels = [p.level for m, p in marked if m.startswith("e") and p.level]
        self.entry_level = min(entry_levels, default=3)
        self.name_seen = False
        # Where the walk is. `lost` is an unmatched entry that collects its own fields.
        self.section: Item | None = None
        self.entry: Item | None = None
        self.lost: Loose | None = None
        self.collecting: Returned | None = None  # the matched entry that gets the fields
        self.in_body = False

    def run(self) -> Matches:
        for i, p in enumerate(self.passages):
            if p.kind == "rule":
                continue
            item, reason = self._by_marker(p)
            if item is not None:
                self._accept(item, p, self.doubts.get(item.key, ""))
            elif p.kind == "heading":
                self._heading(p, i, reason)
            else:
                self._line(p, reason)
        return self.out

    # Markers

    def _certain(self, p: g.Passage) -> bool:
        return len(p.markers) == 1 and p.markers[0] in self.keys.keys() - self.repeated

    def _known(self, key: Key) -> Item:
        return self.original.get(key) or self.current[key]

    def _by_marker(self, p: g.Passage) -> tuple[Item | None, str]:
        known = [m for m in p.markers if m in self.keys]
        self.out.by_marker = self.out.by_marker or bool(known)
        if not p.markers or not self.keys:
            return None, ""
        if not known:
            return None, f"Its marker, {p.markers[0]}, is not from this export"
        if len(p.markers) > 1:
            self.out.ambiguous |= {self.keys[m] for m in known}
            return None, "It came back with more than one marker, so its place is not certain"
        key = self.keys[known[0]]
        found = self.current.get(key)
        if known[0] in self.repeated:
            self.out.ambiguous.add(key)
            owner = found or self.original.get(key)
            whose = f" of {owner.described}" if owner else ""
            return None, f"The marker{whose} came back on more than one line"
        if found is None:
            return None, "It is no longer in the document"
        return found, ""

    # Lines and headings

    def _accept(self, item: Item, p: g.Passage, suspicious: str = "") -> None:
        returned = Returned(item, p, suspicious)
        self.out.returned[item.key] = returned
        self.pool.free.discard(item.key)
        place = self.places.get(item.key, self.furthest)
        self.out.moved = self.out.moved or place < self.furthest
        self.furthest = max(self.furthest, place)
        if item.kind in "se":
            # What follows a doubtful heading has no certain place either.
            self.in_body, self.lost = True, None
            self.entry = item if item.kind == "e" and not suspicious else None
            if item.kind == "s":
                self.section = item if not suspicious else None
            if item.kind == "e":
                self.collecting = returned
                return
            self.collecting = None
            return
        if p.kind == "heading":
            self.in_body = True
            self.entry = self.lost = self.collecting = None
            return
        here = self.entry or (None if self.lost else self.section)
        if here is not None:
            homes = {x.parent for x in (item, self.original.get(item.key)) if x}
            self.out.moved = self.out.moved or here.key not in homes

    def _heading(self, p: g.Passage, at: int, reason: str) -> None:
        if not p.markers and not self.name_seen and self._is_name(p):
            self.name_seen = True
            self.out.aside.append(p)
            return
        uncertain = any(m in self.keys for m in p.markers)
        if not uncertain:
            # The level only says what to try first: models shift levels.
            if p.level >= self.entry_level:
                found = self._entry_like(p, at) or self._section_like(p)
            else:
                found = self._section_like(p) or self._entry_like(p, at)
            if found is not None:
                self.out.by_text_despite_marker |= bool(p.markers and self.keys)
                self._accept(found, p)
                return
        self.in_body, self.entry, self.collecting = True, None, None
        letter = p.markers[0][:1] if p.markers else ""
        is_entry = letter == "e" or (letter != "s" and p.level >= self.entry_level)
        loose = self._loose(p, reason or NO_MATCH, _KINDS["e" if is_entry else "s"])
        if is_entry:
            self.lost = loose
        else:
            self.section = self.lost = None

    def _is_name(self, p: g.Passage) -> bool:
        words = {squeeze(x) for x in readings(p.value)}
        if words & self.names:
            return True
        if p.level != 1 or self.in_body:
            return False
        # A document without a profile still starts with a bare '#', which is no untitled section.
        return not p.value or not self.pool.all(None, words, "s")

    def _section_like(self, p: g.Passage) -> Item | None:
        found = self.pool.all(None, {squeeze(x) for x in readings(p.value)}, "s")
        return next((x for x in found if self._is_exact(Returned(x, p))), None)

    def _entry_like(self, p: g.Passage, at: int) -> Item | None:
        words = {
            squeeze(" ".join(g.plain(x) for x in g.split_unescaped(p.value, "|"))),
            squeeze(g.plain(p.value)),
        }
        place = self.section.key if self.section else None
        found = [
            x
            for x in self.pool.all(place, words, "e")
            if is_same_heading(p.value, x, self.original.get(x.key))
        ]
        if len(found) > 1:
            fields = self._fields_below(at)
            exact = [x for x in found if self._is_exact(Returned(x, p, "", fields))]
            found = exact[:1] if place else exact
        return found[0] if len(found) == 1 else None

    def _fields_below(self, at: int) -> list[g.Passage]:
        found = []
        for p in self.passages[at + 1 : at + 40]:
            if p.kind == "heading":
                break
            as_field = None if p.markers else g.as_field(p)
            if as_field is not None:
                found.append(as_field)
        return found

    def _is_exact(self, returned: Returned) -> bool:
        key = returned.item.key
        found = compare(returned, self.current[key], self.original.get(key))
        return not (found.edits or found.unread or found.missing)

    def _line(self, p: g.Passage, reason: str) -> None:
        if p.kind != "field" and not any(m in self.keys for m in p.markers):
            place = self.entry or (None if self.lost else self.section)
            words = {squeeze(x) for raw in _tries(p) for x in readings(raw)}
            found = self._identical(p, place.key if place else None, words)
            if found is not None:
                self.out.by_text_despite_marker |= bool(p.markers and self.keys)
                self._accept(found, p)
                return
        field_line = None if p.markers else g.as_field(p)
        if field_line is not None and self._field(field_line):
            return
        if not self.in_body and not p.markers and p.kind == "text":
            self.out.aside.append(p)
            return
        self._loose(p, reason or (NO_MATCH if self.entry or self.section else NO_PLACE))

    def _identical(self, p: g.Passage, place: Key | None, words: set[str]) -> Item | None:
        """The search ignores spacing, so the comparison decides what is identical.

        Without a known place, only text that occurs once is certain enough.
        """
        found = (x for x in self.pool.all(place, words, "btk") if self._is_exact(Returned(x, p)))
        first = next(found, None)
        return first if place or next(found, None) is None else None

    def _field(self, p: g.Passage) -> bool:
        if p.name in ENTRY_FIELDS and (self.collecting or self.lost):
            if self.collecting:
                self.collecting.fields.append(p)
            elif self.lost:
                self.lost.parts.append(g.plain(p.whole))
            return True
        if p.name in g.PROFILE_FIELDS and (not self.in_body or p.name != "Location"):
            self.out.aside.append(p)
            return True
        return False

    def _loose(self, p: g.Passage, reason: str, kind: LooseKind | None = None) -> Loose:
        letter = p.markers[0][:1] if p.markers else ""
        raw = p.value if p.kind in ("heading", "bullet", "quote") else p.whole
        text = g.plain(raw) or g.plain(p.whole) or p.raw
        entry = self.entry if kind not in ("section", "entry") else None
        section = self.section if kind != "section" else None
        section_id = section.id if section else entry.section_id if entry else None
        if kind is None:
            kind = _KINDS.get(p.kind) or _KINDS.get(letter if letter in "btk" else "", "text")
        if g.without_glyph(text) != text:
            kind, text = "bullet", g.without_glyph(text)
        loose = Loose(kind, [text], reason, section_id, entry.id if entry else None)
        self.out.loose.append(loose)
        return loose


def _tries(p: g.Passage) -> Iterator[str]:
    if p.kind == "skill":
        # An empty item is written as a comment, which is not part of its text.
        yield p.whole.replace(g.EMPTY, "")
        return
    yield p.value
    yield p.whole
    yield g.without_glyph(p.value)
    if "|" in p.value:
        yield cut_origin(p.value)


class _Pool:
    """Items without a marker in the text, found by identical text."""

    def __init__(
        self, current: dict[Key, Item], original: dict[Key, Item], reserved: set[Key]
    ) -> None:
        self.current = current
        self.free = {key for key in current if key not in reserved}
        self.places: dict[tuple[Key | None, str, bool], list[Key]] = defaultdict(list)
        # The text of today comes first, then the text as it was exported.
        for form in (current, original):
            for key, item in form.items():
                if key not in self.free:
                    continue
                for text in _texts(item):
                    for parent in (item.parent, None):
                        keys = self.places[parent, text, item.kind in "se"]
                        if key not in keys[-1:]:
                            keys.append(key)

    def all(self, parent: Key | None, words: set[str], kinds: str) -> list[Item]:
        found = [
            key
            for text in words
            for key in self.places.get((parent, text, kinds in "se"), ())
            if key in self.free and self.current[key].kind in kinds
        ]
        return [self.current[key] for key in dict.fromkeys(found)]


def _texts(item: Item) -> set[str]:
    texts = {squeeze(item.text)}
    if item.kind == "k" and not item.values["label"]:
        texts.add(squeeze(item.text.removeprefix(f"{g.SKILLS_FIELD}: ")))
    return texts
