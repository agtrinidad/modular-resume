"""Finds the terms of a job posting and where the document or the library has them."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Literal

from ..schema import JobTerm, LibraryItem, ResolvedDocument, TermHit, TermPlace, TermReport
from ._extracting import terms_of
from ._finding import Match, find
from ._places import Place, document_places, excerpt, library_texts
from ._posting import read_posting
from ._skills import Concept, Index, skills
from ._words import Text

_Key = tuple[str, ...]
_Kind = Literal["exact", "inflected", "alias"]
_BEST_FIRST: tuple[_Kind, ...] = ("exact", "inflected", "alias")


def match_posting(
    posting: str,
    *,
    direction_terms: list[str],
    added_terms: list[str],
    ignored_terms: list[str],
    document: ResolvedDocument,
    library: list[LibraryItem],
) -> TermReport:
    read = read_posting(posting)
    direction, added = _concepts(direction_terms), _concepts(added_terms)
    concepts: dict[_Key, Concept] = {}
    terms: dict[_Key, JobTerm] = {}
    wanted = [concept for concept, _ in (*direction, *added)]
    for found in terms_of(read, wanted):
        concepts[found.concept.key] = found.concept
        terms[found.concept.key] = JobTerm(
            term=found.term,
            source="posting",
            sentence=found.sentence.text,
            heading=found.sentence.heading,
            mentions=found.mentions,
        )
    sources: tuple[tuple[Literal["direction", "added"], list[tuple[Concept, str]]], ...] = (
        ("direction", direction),
        ("added", added),
    )
    for source, listed in sources:
        for concept, typed in listed:
            if concept.key not in terms:
                concepts[concept.key] = concept
                terms[concept.key] = JobTerm(term=typed, source=source, mentions=0)

    ignored = [
        typed for concept, typed in _concepts(ignored_terms) if terms.pop(concept.key, None)
    ]
    _add_places(terms, concepts, document)
    _add_library(terms, concepts, library)
    return TermReport(
        terms=list(terms.values()), ignored=ignored, skipped_headings=read.skipped_headings
    )


def _concepts(typed: Iterable[str]) -> list[tuple[Concept, str]]:
    """Each concept once, with the words the user typed for it."""
    found: dict[_Key, tuple[Concept, str]] = {}
    for term in typed:
        if concept := skills().concept_for(term):
            found.setdefault(concept.key, (concept, " ".join(term.split())))
    return list(found.values())


def _add_places(
    terms: dict[_Key, JobTerm], concepts: dict[_Key, Concept], document: ResolvedDocument
) -> None:
    index = Index(concepts[key] for key in terms)
    for place in document_places(document):
        for key, (match, kind) in _best_matches(place.text, index, terms).items():
            terms[key].places.append(_term_place(place, match, kind))


def _term_place(place: Place, match: Match, kind: _Kind) -> TermPlace:
    return TermPlace(
        section_id=place.section_id,
        item_id=place.item_id,
        excerpt=excerpt(place.text, match.start, match.end),
        written=place.text.span(match.start, match.end),
        match=kind,
    )


def _add_library(
    terms: dict[_Key, JobTerm], concepts: dict[_Key, Concept], library: list[LibraryItem]
) -> None:
    missing = {key: term for key, term in terms.items() if not term.places}
    if not missing:
        return
    index = Index(concepts[key] for key in missing)
    for item in library:
        if item.archived:
            continue
        seen: set[_Key] = set()
        for text in library_texts(item):
            for key, (match, _) in _best_matches(text, index, missing).items():
                if key not in seen:
                    seen.add(key)
                    shown = excerpt(text, match.start, match.end)
                    missing[key].in_library.append(TermHit(library_id=item.id, excerpt=shown))


def _best_matches(
    text: Text, index: Index, terms: dict[_Key, JobTerm]
) -> dict[_Key, tuple[Match, _Kind]]:
    """One match per term: the one closest to the way the term is written."""
    best: dict[_Key, tuple[Match, _Kind]] = {}
    for match in find(text, index):
        key = match.concept.key
        kind = _kind(text, match, Text(terms[key].term))
        if key not in best or _BEST_FIRST.index(kind) < _BEST_FIRST.index(best[key][1]):
            best[key] = match, kind
    return best


def _kind(text: Text, match: Match, term: Text) -> _Kind:
    size = len(term.words)
    if text.lowers(match.start, match.end) == term.lowers(0, size):
        return "exact"
    if text.stems(match.start, match.end) == term.stems(0, size):
        return "inflected"
    return "alias"


