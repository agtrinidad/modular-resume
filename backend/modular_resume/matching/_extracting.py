"""Collects the terms of a posting, one per concept, in posting order."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from ._finding import Match, find, longest
from ._headings import kind_of
from ._phrases import only_what_is_asked, skill_phrases
from ._posting import Posting, Sentence
from ._skills import Concept, Index, same_noun, skills
from ._words import Text


@dataclass
class Found:
    concept: Concept
    term: str
    sentence: Sentence
    mentions: int = 0


def terms_of(posting: Posting, wanted: Iterable[Concept]) -> list[Found]:
    """`wanted` are the user's own terms, looked for even when the skill list lacks them."""
    texts = [(s, Text(only_what_is_asked(s.text))) for s in posting.sentences]
    extra = {c.key: c for c in wanted if c.key[0] == "typed"}
    known = [_known_matches(text) for _, text in texts]
    for (sentence, text), matches in zip(texts, known, strict=True):
        about_job = kind_of(sentence.heading) == "searched"
        extra |= {c.key: c for c in _new_phrases(text, matches, about_job)}
    index = Index(extra.values())

    found: dict[tuple[str, ...], Found] = {}
    for (sentence, text), matches in zip(texts, known, strict=True):
        for match in sorted([*matches, *find(text, index)], key=lambda m: (m.start, m.end)):
            entry = found.setdefault(
                match.concept.key, Found(match.concept, _written(text, match), sentence)
            )
            entry.mentions += 1
    return list(found.values())


def _known_matches(text: Text) -> list[Match]:
    return longest(match for match in find(text, skills().index) if not _only_a_verb(text, match))


def _only_a_verb(text: Text, match: Match) -> bool:
    """'Flexible schedule' in a posting does not ask for scheduling. In a resume,
    'scheduled 40 interviews' does show it, so this holds for postings only."""
    lower = text.words[match.start].lower
    word = match.name.words[0]
    alone = len(match.name.words) == 1 and word.stem is not None
    return alone and lower != word.lower and not same_noun(match.name, lower)


def _new_phrases(text: Text, matches: list[Match], about_job: bool) -> Iterable[Concept]:
    spans = skill_phrases(text.raw, about_job=about_job, capitals_tell=not text.mostly_capitals)
    for start, end in spans:
        inside = [n for n, w in enumerate(text.words) if w.start < end and w.end > start]
        if any(match.start in inside or match.end - 1 in inside for match in matches):
            continue  # The skill list already covers it.
        if concept := skills().concept_for(text.raw[start:end]):
            if concept.key[0] == "typed":
                yield concept


def _written(text: Text, match: Match) -> str:
    """The posting's own spelling, unless its capitals say nothing about the word."""
    written = text.span(match.start, match.end)
    everyday = all(word.stem for word in match.name.words)
    for name in match.concept.names:
        if not everyday and name.text.lower() == written.lower():
            return name.text  # Product names and acronyms keep their usual capitals.
    if everyday and (text.mostly_capitals or (match.start == 0 and written[1:].islower())):
        return written.lower()
    return written
