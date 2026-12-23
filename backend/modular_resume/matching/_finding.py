"""Finds concepts in one text, with extra care for names that are also everyday words."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass

from ._skills import Concept, Index, Name, skills
from ._words import Text, stem

_LIST_MARKS = frozenset(",/;|()\u2022\u00b7&+")
_CONJUNCTIONS = frozenset({"and", "or"})
_BEFORE = frozenset({"in", "with", "using", "via", "like", "as"})
_LINKS = frozenset({"to", "for", "is", "on", "that", "which", "when", "at", "by"})
_LEVELS = frozenset({"advanced", "intermediate", "basic", "expert", "strong"})
_AFTER = frozenset(
    "programming language languages developer developers programmer code script scripts scripting "
    "package packages spreadsheet spreadsheets database databases formulas macros workbook "
    "workbooks certification certified ehr emr skills".split()
)
# Words that make the next one a verb: "able to Excel", "you will Excel".
_VERB_FOLLOWS = frozenset({"to", "will", "can", "we", "you", "i", "they", "who", "not"})
_VERB_PRECEDES = frozenset({"in", "at", "to", "as", "off", "out", "when", "under", "quickly"})
# "Work with R. Alder" names a person, "Work with R. You will" does not.
_INITIAL = re.compile(
    r"\.\s+(?!(?:You|We|The|This|A|An|Our|Must|Strong|Experience|Knowledge)\b)[A-Z]"
)
_SENTENCE_END = (".", "!", "?", ":", "\u2022")
_LONGEST_NAME = 4
# "word, excel and access" in lowercase: each is doubtful alone, together they are programs.
_OFFICE = frozenset({"word", "excel", "outlook", "access"})


@dataclass(frozen=True)
class Match:
    concept: Concept
    name: Name
    start: int
    end: int


def find(text: Text, index: Index) -> Iterator[Match]:
    """Every match in reading order, overlapping ones included."""
    for start in range(len(text.words)):
        yield from _starting_at(text, start, index)


def _starting_at(text: Text, start: int, index: Index) -> Iterator[Match]:
    found = _known(text, start) if index is skills().index else _candidates(text, start, index)
    for match in found:
        if _believable(text, match):
            yield match


def _candidates(text: Text, start: int, index: Index) -> Iterator[Match]:
    word = text.words[start]
    for concept, name in index.starts.get(stem(word.lower), ()):
        end = start + len(name.words)
        if end > len(text.words):
            continue
        if not all(
            w.accepts(t.lower) for w, t in zip(name.words, text.words[start:end], strict=True)
        ):
            continue
        if not text.joined(start, end, slashes="/" in name.text):
            continue
        if any(text.lowers(start, start + len(other)) == other for other in concept.not_in):
            continue
        yield Match(concept, name, start, end)


def _known(text: Text, start: int) -> list[Match]:
    """Candidates from the skill list, kept because words in a long list vouch for each other."""
    if start not in text.known:
        text.known[start] = list(_candidates(text, start, skills().index))
    return text.known[start]


def _believable(text: Text, match: Match) -> bool:
    mark = match.name.mark
    if not mark:
        return True
    if mark == "^":
        return text.span(match.start, match.end) in (match.name.text, match.name.text + "s")
    if _attached(text, match):
        return False
    return _clear_by_itself(text, match) or any(
        _vouched(text, match, step, _LONGEST_NAME) for step in (-1, 1)
    )


def _attached(text: Text, match: Match) -> bool:
    """Part of something longer, as in 'C-suite', 'Go-to-market' or 'R's'."""
    first, last = text.words[match.start].start, text.words[match.end - 1].end
    before = text.raw[max(0, first - 1) : first]
    after = text.raw[last : last + len("-based")]
    if before and before in "-.&'\u2019":
        return True
    return after[:1] != "" and after[0] in "-&'\u2019" and after != "-based"


def _ends_item(text: Text, end: int) -> bool:
    """Nothing but a list mark, a conjunction or the end follows."""
    if end == len(text.words) or text.gap(end - 1).strip():
        return True
    return text.words[end].lower in _CONJUNCTIONS


def _clear_by_itself(text: Text, match: Match) -> bool:
    start, end = match.start, match.end
    opens = start == 0 or bool(text.gap(start - 1).strip())
    labelled = start > 0 and text.gap(start - 1).strip() == ":"
    alone = len(text.words) == end - start
    if opens and _ends_item(text, end) and (text.listed or labelled or alone):
        return True
    before = text.words[start - 1].lower if start and not opens else ""
    after = "" if _ends_item(text, end) else text.words[end].lower
    written = text.span(start, end)
    capital = written == match.name.text
    if match.name.mark == "~":
        if not capital:
            return False
        # Only one-letter names and Go: "in Access Services" and "with Julia" are not tools.
        ends = _ends_item(text, end) or after in _LINKS
        if before != "in" and _INITIAL.match(text.raw, text.words[end - 1].end):
            return False
        short = len(written) <= 2 and before in _BEFORE and ends
        office = written.lower() in _OFFICE and before in _BEFORE | {"on", "of"}
        return after in _AFTER or short or (office and _ends_item(text, end))
    if after in _AFTER or (before in _BEFORE | _LEVELS and _ends_item(text, end)):
        return True
    if not capital or (before in _VERB_FOLLOWS and not _ends_item(text, end)):
        return False
    starts_sentence = start == 0 or text.gap(start - 1).rstrip().endswith(_SENTENCE_END)
    if starts_sentence or text.mostly_capitals:
        return text.raw[text.words[end - 1].end :].lstrip()[:1] == "("
    return not (before in _CONJUNCTIONS and after in _VERB_PRECEDES)


def _vouched(text: Text, match: Match, step: int, left: int) -> bool:
    """Next to a known tool in a list, looking one way: 'Python, R and Go'."""
    if not left:
        return False
    capital = text.span(match.start, match.end) == match.name.text
    if not capital and not _ends_item(text, match.end):
        return False  # "use Python and go home"
    edge = _neighbor(text, match, step)
    if edge is None:
        return False
    starts = range(max(0, edge - _LONGEST_NAME + 1), edge + 1) if step < 0 else (edge,)
    for start in starts:
        for other in _known(text, start):
            if not other.concept.tool or (step < 0 and other.end != edge + 1):
                continue
            if other.name.mark not in ("?", "~"):
                return _believable(text, other)
            if {text.words[match.start].lower, text.words[start].lower} <= _OFFICE:
                return True
            if _clear_by_itself(text, other) or _vouched(text, other, step, left - 1):
                return True
    return False


def _neighbor(text: Text, match: Match, step: int) -> int | None:
    """The nearest word of the list item before or after this one."""
    at = match.start - 1 if step < 0 else match.end
    separated = False
    while 0 <= at < len(text.words):
        gap = text.gap(at if step < 0 else at - 1).strip()
        if gap and not set(gap) <= _LIST_MARKS:
            return None
        separated = separated or bool(gap)
        if text.words[at].lower not in _CONJUNCTIONS:
            return at if separated else None
        separated = True
        at += step
    return None


def longest(matches: Iterator[Match]) -> list[Match]:
    """Drops matches inside or across a longer one, so 'SQL Server' is not also 'SQL'."""
    kept: list[Match] = []
    taken: set[int] = set()
    for match in sorted(matches, key=lambda m: (m.start - m.end, m.start)):
        words = range(match.start, match.end)
        if taken.isdisjoint(words):
            taken.update(words)
            kept.append(match)
    return sorted(kept, key=lambda m: m.start)
