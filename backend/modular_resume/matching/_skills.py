"""Concepts the matcher can look for, from the skill list and from the user's own terms."""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

from ._words import Text, singular, stem

_ACRONYM = re.compile(r"[A-Z]{2,}s?")


@dataclass(frozen=True)
class NameWord:
    """One word of a name, with the rule for what counts as the same word."""

    lower: str
    stem: str | None = None  # Set for everyday words, which also match in their other forms.
    plural_of: str | None = None  # Set for acronyms: "API" and "APIs".

    def accepts(self, lower: str) -> bool:
        if lower == self.lower or (self.stem is not None and stem(lower) == self.stem):
            return True
        return self.plural_of is not None and lower in (self.plural_of, self.plural_of + "s")

    @property
    def key(self) -> str:
        return stem(self.plural_of or self.lower)


@dataclass(frozen=True)
class Name:
    text: str
    words: tuple[NameWord, ...]
    mark: str = ""  # "^", "?" or "~", explained at the top of skills.txt


@dataclass(frozen=True)
class Concept:
    """One skill with all its names. The first name is the main one."""

    key: tuple[str, ...]
    names: tuple[Name, ...] = field(compare=False)
    tool: bool = field(default=False, compare=False)
    not_in: tuple[tuple[str, ...], ...] = field(default=(), compare=False)


def make_name(text: str, *, typed: bool = False) -> Name:
    """`typed` names come from a user or a posting, where a capital may only be a habit."""
    mark, text = (text[0], text[1:]) if text[0] in "^?~" else ("", text)
    words = []
    for word in Text(text).words:
        if _ACRONYM.fullmatch(word.text):
            words.append(NameWord(word.lower, plural_of=word.text.rstrip("s").lower()))
        elif word.text.islower() or (typed and word.text.istitle()):
            words.append(NameWord(word.lower, stem=stem(word.lower)))
        else:
            words.append(NameWord(word.lower))
    if typed and len(words) == 1 and len(text) <= 4 and text.isupper():
        mark = "^"  # "IT", "OR" and "CART" must not match "it", "or" and "cart".
    return Name(text, tuple(words), mark)


class Index:
    """Finds the names that can start at a word without trying them all."""

    def __init__(self, concepts: Iterable[Concept]) -> None:
        self.starts: defaultdict[str, list[tuple[Concept, Name]]] = defaultdict(list)
        for concept in concepts:
            for name in concept.names:
                self.starts[name.words[0].key].append((concept, name))


class Skills:
    """The skill list, plus a way to turn any typed term into a concept."""

    def __init__(self, concepts: list[Concept]) -> None:
        self.concepts = concepts
        self.index = Index(concepts)
        # "dbt" the program and "DBT" the therapy differ only in capitals.
        self._by_spelling = {n.text: c for c in concepts for n in c.names if n.mark == "^"}
        self._by_words: dict[tuple[str, ...], Concept] = {}
        self._by_stems: dict[tuple[str, ...], Concept] = {}
        for concept in concepts:
            for name in concept.names:
                self._by_words.setdefault(tuple(w.lower for w in name.words), concept)
                if all(w.stem or w.plural_of for w in name.words):
                    self._by_stems.setdefault(tuple(w.key for w in name.words), concept)

    def concept_for(self, term: str) -> Concept | None:
        """None when the term has no letters or digits to look for."""
        text = Text(term.strip())
        # A lone "&" is a word only between spaces, so at either end it would vanish or come back
        # depending on where the term is cut.
        solid = [n for n, word in enumerate(text.words) if word.text != "&"]
        if not solid:
            return None
        start, end = solid[0], solid[-1] + 1
        known = (
            self._by_spelling.get(text.span(start, end))
            or self._by_words.get(text.lowers(start, end))
            or self._by_stems.get(text.stems(start, end))
        )
        if known:
            return known
        name = make_name(text.span(start, end), typed=True)
        return Concept(("typed", *(word.key for word in name.words)), (name,))


def _read_line(line: str, tool: bool) -> Concept:
    line, _, others = line.partition(" -- not ")
    main, _, aliases = line.partition(" = ")
    names = [make_name(text.strip()) for text in (main, *aliases.split(", ")) if text.strip()]
    not_in = tuple(Text(o).lowers(0, None) for o in others.split(", ") if o)
    return Concept((names[0].text,), tuple(names), tool, not_in)


@cache
def skills() -> Skills:
    concepts, tool = [], False
    for line in Path(__file__).with_name("skills.txt").read_text("utf-8").splitlines():
        if line.startswith("["):
            tool = line.startswith("[tools:")
        elif line and not line.startswith("#"):
            concepts.append(_read_line(line, tool))
    return Skills(concepts)


def same_noun(name: Name, lower: str) -> bool:
    return singular(lower) == singular(name.words[0].lower)
