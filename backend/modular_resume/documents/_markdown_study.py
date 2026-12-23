"""Matches returned majors, minors and grades with the parts a degree already has.

A part keeps its id through an edit, so that it stays hidden or shown where it was. Nothing is
removed: a part that did not come back is kept and reported, and one that is hidden here never
left the document.
"""

from __future__ import annotations

from collections import defaultdict, deque
from collections.abc import Callable, Hashable
from dataclasses import dataclass, field

from .. import markdown_grammar as g
from ..schema import EntryContent, StudyPart, changed_facts
from ._markdown_readings import readings, reads_as, squeeze


@dataclass
class StudyResult:
    parts: list[StudyPart] | None = None  # the whole new list, or None when nothing changed
    missing: list[StudyPart] = field(default_factory=list)
    unread: list[tuple[str, str]] = field(default_factory=list)  # (text, reason)
    moved: bool = False


def described(part: StudyPart) -> str:
    """'Concentration (Track): Policy'"""
    label = f" ({part.label})" if part.label else ""
    return f"{g.study_name(part)}{label}: {part.text}"


def is_claim_change(new: list[StudyPart], old: list[StudyPart]) -> bool:
    return bool(changed_facts(EntryContent(study=new), EntryContent(study=old)))


def compare_study(
    fields: list[g.Passage],
    full: list[StudyPart],
    hidden: set[str],
    original: list[StudyPart] | None,
) -> StudyResult:
    """`full` holds the parts of today with the hidden ones. `original` is what was exported."""
    return _Study(full, hidden, original).run(fields)


class _Study:
    def __init__(
        self, full: list[StudyPart], hidden: set[str], original: list[StudyPart] | None
    ) -> None:
        self.full, self.hidden = full, hidden
        self.by_id = {p.id: p for p in full}
        self.exported = {p.id for p in original or ()}
        if original is None:
            self.exported = {p.id for p in full if p.id not in hidden}
        self.order = [p.id for p in original or ()]
        self.forms: dict[Hashable, list[StudyPart]] = defaultdict(list)
        # The text of today comes first, then the text as it was exported.
        for part in [*full, *(original or ())]:
            self.forms[_form(g.study_name(part), _whole(part))].append(part)
        self.changed: dict[str, StudyPart] = {}
        self.added: list[tuple[str | None, StudyPart]] = []  # (id of the part before it, part)
        self.result = StudyResult()

    def run(self, fields: list[g.Passage]) -> StudyResult:
        new: list[tuple[int, StudyPart]] = []
        places: list[str | None] = [None] * len(fields)
        used: set[str] = set()
        for i, p in enumerate(fields):
            known = self._known(p)
            if not known:
                part = g.read_study(p.name, g.drop_strong(p.value))
                if part.text.strip():
                    new.append((i, part))
                continue
            unused = (x for x in known if x.id not in used)
            free = min(unused, key=lambda x: x.id in self.hidden, default=None)
            if free is None:
                self._unread(p, "The entry came back with this line more than once")
            elif free.id in self.hidden and free.id not in self.exported:
                self._unread(p, "It is hidden in this document. Show it there to use it")
            else:
                used.add(free.id)
                places[i] = free.id
        for i, found in self._pair(new, used).items():
            places[i] = found
        self._add(new, places)
        self._finish([x for x in places if x in self.by_id])
        return self.result

    def _unread(self, p: g.Passage, reason: str) -> None:
        self.result.unread.append((g.plain(p.whole), reason))

    def _known(self, p: g.Passage) -> list[StudyPart]:
        for text in readings(p.value):
            found = self.forms.get(_form(p.name, text), ())
            same = [x for x in found if reads_as(p.value, _whole(x))]
            if same:
                return same
        return []

    def _pair(self, new: list[tuple[int, StudyPart]], used: set[str]) -> dict[int, str]:
        """Finds the part each new text replaces, by the surest likeness first."""
        found: dict[int, str] = {}
        likenesses: tuple[Callable[[StudyPart], Hashable], ...] = (
            lambda p: squeeze(p.text).casefold(),
            lambda p: (p.kind, squeeze(p.label).casefold()),
            lambda p: p.kind,
        )
        for likeness in likenesses:
            waiting: dict[Hashable, deque[str]] = defaultdict(deque)
            for old in self.full:
                if old.id not in used and old.id not in self.hidden and old.id in self.exported:
                    waiting[likeness(old)].append(old.id)
            for i, part in new:
                if i not in found and (ids := waiting.get(likeness(part))):
                    found[i] = ids.popleft()
                    used.add(found[i])
        return found

    def _add(self, new: list[tuple[int, StudyPart]], places: list[str | None]) -> None:
        for i, part in new:
            old = places[i]
            if old is not None:
                self.changed[old] = part.model_copy(update={"id": old})
        before: str | None = None
        parts = dict(new)
        for i, place in enumerate(places):
            if place in self.by_id:
                before = place
            elif i in parts:
                self.added.append((before, parts[i]))

    def _finish(self, returned: list[str | None]) -> None:
        seen = set(returned)
        expected = seen | self.hidden
        self.result.missing = [
            p
            for p in self.full
            if p.id not in expected and p.id in self.exported and p.text.strip()
        ]
        orders = [p.id for p in self.full], self.order
        self.result.moved = all(returned != [x for x in ids if x in seen] for ids in orders)
        if not self.changed and not self.added:
            return
        after: dict[str | None, list[StudyPart]] = defaultdict(list)
        for before, part in self.added:
            after[before].append(part)
        parts = list(after[None])
        for part in self.full:
            parts += [self.changed.get(part.id, part), *after[part.id]]
        self.result.parts = parts


def _whole(part: StudyPart) -> str:
    return f"{part.label} | {part.text}" if part.label else part.text


def _form(name: str, text: str) -> Hashable:
    return name, squeeze(text)
