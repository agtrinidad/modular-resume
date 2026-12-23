"""Likely typos in lowercase English words."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable
from functools import lru_cache

from spellchecker import SpellChecker

from ...interfaces import CheckContext
from ...schema import CheckCategory, Finding, ResolvedDocument, Severity
from ._shared import ALL_TYPES, CheckRule, Prose, entries, prose, quoted, rule_info, words

MIN_LENGTH = 5
# Below this the suggested word is too rare to be a convincing correction.
MIN_FREQUENCY = 3e-7
_ALLOWED = frozenset(
    """
analytics backend frontend dataset datasets ecommerce programme programmes realtime roadmap
roadmaps workflow workflows onboarding offboarding upskilling reskilling telehealth informatics
influencer influencers intubation intubated vlogging
genomic genomics proteomics bioinformatics charrette paralegal paralegals geospatial postdoc
""".split()
)
_SUFFIXES = ("s", "es", "d", "ed", "r", "er", "ers", "ing", "ly", "able", "ability", "ation")
_PREFIXES = ("anti", "bio", "co", "cyber", "de", "geo", "hydro", "inter", "micro", "mis", "multi",
             "neuro", "non", "out", "over", "post", "pre", "re", "sub", "tele", "un", "under", "up")  # fmt: skip
# A token touching a digit or symbol is a code, address, file name or handle.
_CLEAN_TOKEN = re.compile(
    r"[(\[\"'\u201c\u2018]*([^\W\d_]+(?:['\u2019]s)?)[)\]\"'\u201d\u2019.,;:!?]*"
)


@lru_cache(maxsize=1)
def _checker() -> SpellChecker:
    return SpellChecker(language="en", distance=1)


def _common(word: str) -> bool:
    checker = _checker()
    return word in checker and float(checker.word_usage_frequency(word)) > 1e-6


def _known(word: str) -> bool:
    checker = _checker()
    if word in _ALLOWED or word in checker:
        return True
    american = word.replace("isation", "ization").replace("ise", "ize").replace("ising", "izing")
    american = american.replace("our", "or").replace("ysi", "yzi").replace("yse", "yze")
    american = re.sub(r"tre(s?)$", r"ter\1", american)
    if american != word and american in checker:
        return True
    for suffix in _SUFFIXES:
        stem = word.removesuffix(suffix)
        if stem != word and len(stem) > 3 and (stem in checker or stem in _ALLOWED):
            return True
    for prefix in _PREFIXES:
        rest = word.removeprefix(prefix)
        if rest != word and len(rest) > 3 and rest in checker:
            return True
    return any(_common(word[:i]) and _common(word[i:]) for i in range(3, len(word) - 2))


@lru_cache(maxsize=4096)
def correction(word: str) -> str | None:
    """A likely correction for a lowercase word, or None when the word looks intended."""
    if len(word) < MIN_LENGTH or not word.isascii() or _known(word):
        return None
    checker = _checker()
    options = checker.candidates(word) or set()
    scored = [(float(checker.word_usage_frequency(option)), option) for option in options]
    if not scored:
        return None
    frequency, best = max(scored)
    return best if frequency >= MIN_FREQUENCY else None


def _own_terms(document: ResolvedDocument, pieces: Iterable[Prose]) -> set[str]:
    """Words the user clearly means: names, skills, and anything written more than once."""
    names: list[str] = (
        [document.profile.name, document.profile.location] if document.profile else []
    )
    for _, entry in entries(document):
        names += [entry.content.organization, entry.content.location, entry.content.descriptor]
        names += [part.text for part in entry.content.study]
    for section in document.sections:
        for skill in section.skills:
            names += [skill.content.label, *skill.content.items]
    terms = {word.lower() for name in names for word in words(name)}
    counts = Counter(word.lower() for piece in pieces for word in words(piece.text))
    return terms | {word for word, count in counts.items() if count > 1}


def misspellings(
    text: str, own_terms: set[str] | frozenset[str] = frozenset()
) -> list[tuple[str, str]]:
    found = []
    for position, token in enumerate(text.split()):
        match = _CLEAN_TOKEN.fullmatch(token)
        if match is None:
            continue
        word = re.sub(r"['\u2019]s$", "", match.group(1))
        # Capitals mark names and acronyms, except in the first word.
        plain = word.islower() or (position == 0 and word[1:].islower())
        if not plain or word.lower() in own_terms:
            continue
        better = correction(word.lower())
        if better:
            found.append((word, better.capitalize() if word[0].isupper() else better))
    return found


def _run(context: CheckContext) -> list[Finding]:
    pieces = list(prose(context.document))
    own_terms = _own_terms(context.document, pieces)
    return [
        PLUGIN.finding(
            f"{quoted(word)} may be misspelled. Did you mean {quoted(better)}?",
            section=piece.section,
            item_id=piece.item_id,
            field=piece.field,
            excerpt=word,
        )
        for piece in pieces
        for word, better in misspellings(piece.text, own_terms)
    ]


PLUGIN = CheckRule(
    rule_info(
        "spelling",
        "Spelling",
        "Looks up lowercase words in an English word list on this computer. Names, acronyms, "
        "links, your skills and anything you use more than once are skipped.",
        CheckCategory.writing,
        Severity.suggestion,
        ALL_TYPES,
    ),
    _run,
)
