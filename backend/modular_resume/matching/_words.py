"""Splits text into words and gives each word the form that its variants share."""

from __future__ import annotations

import re
import unicodedata
from functools import cache, cached_property
from pathlib import Path
from typing import Any, NamedTuple

# Names such as C++, C#, .NET, Node.js and R&D are one word, so that "C", "NET" and "R" are never
# found inside them.
_TOKEN = re.compile(
    r"(?<![\w.])\.NET\b|(?<![^\W_])(?:C\+\+|[CF]\#)(?![^\W_])|(?<=\s)&(?=\s)"
    r"|[^\W_]+(?:[.&][^\W_]+)*",
    re.IGNORECASE,
)
_INSIDE_NAME = re.compile(r"[\s\-\u2010\u2011'\u2019]{1,3}")
_UNCHANGED = frozenset({"sales", "news", "series", "species", "means", "aws", "kubernetes", "sas"})


class Word(NamedTuple):
    text: str
    lower: str
    start: int
    end: int


class Text:
    """One sentence, bullet or field, split into words once."""

    def __init__(self, raw: str, *, listed: bool = False) -> None:
        self.raw = unicodedata.normalize("NFC", raw)
        self.known: dict[int, list[Any]] = {}  # `_finding` keeps what it found at each word.
        self.listed = listed  # A line of skills, where a bare "R" can only be the language.
        self.words = [
            Word(m[0], "and" if m[0] == "&" else m[0].lower(), m.start(), m.end())
            for m in _TOKEN.finditer(self.raw)
        ]

    @cached_property
    def mostly_capitals(self) -> bool:
        """True for headings and capitalized lines, where a capital says nothing about a word."""
        long = [w.text for w in self.words if len(w.text) > 3]
        shouted = sum(w.isupper() for w in long)
        titled = sum(w[0].isupper() for w in long)
        return bool(long) and (shouted * 2 > len(long) or (len(long) > 2 and titled == len(long)))

    def gap(self, index: int) -> str:
        """What stands between this word and the next."""
        return self.raw[self.words[index].end : self.words[index + 1].start]

    def joined(self, start: int, end: int, *, slashes: bool = False) -> bool:
        """Only spaces and hyphens inside, so 'data, analysis' is not 'data analysis'."""
        return all(
            _INSIDE_NAME.fullmatch(gap) or (slashes and gap.strip() == "/")
            for gap in map(self.gap, range(start, end - 1))
        )

    def span(self, start: int, end: int) -> str:
        return " ".join(self.raw[self.words[start].start : self.words[end - 1].end].split())

    def lowers(self, start: int, end: int | None) -> tuple[str, ...]:
        return tuple(word.lower for word in self.words[start:end])

    def stems(self, start: int, end: int) -> tuple[str, ...]:
        return tuple(stem(word.lower) for word in self.words[start:end])


def _regular_forms(verb: str) -> set[str]:
    if verb.endswith("e"):
        return {verb, verb + "s", verb + "d", verb[:-1] + "ing"}
    if verb.endswith("y") and verb[-2] not in "aeiou":
        return {verb, verb[:-1] + "ies", verb[:-1] + "ied", verb + "ing"}
    plural = "es" if verb.endswith(("s", "x", "ch", "sh")) else "s"
    return {verb, verb + plural, verb + "ed", verb + "ing"}


@cache
def _verbs() -> dict[str, str]:
    # A list instead of suffix rules: rules would join "rating" to "rate" but also to "rat".
    found: dict[str, str] = {}
    for line in Path(__file__).with_name("verbs.txt").read_text("utf-8").splitlines():
        if line and not line.startswith("#"):
            verb, *others = line.split()
            found |= dict.fromkeys(_regular_forms(verb) | set(others), verb)
    return found


def singular(word: str) -> str:
    if len(word) < 4 or word in _UNCHANGED or word.endswith(("ss", "us", "sis", "ics")):
        return word
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith(("sses", "shes", "ches", "xes")):
        return word[:-2]
    return word[:-1] if word.endswith("s") else word


@cache
def _known_stem(word: str) -> str:
    base = singular(word)
    return _verbs().get(word) or _verbs().get(base) or base


def stem(word: str) -> str:
    if len(word) > 40:
        return word  # Not a word anyone looks for, and not worth remembering.
    return _known_stem(word)
