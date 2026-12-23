"""Points out changed numbers, dates and names, which a model may have made up."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator

_OPENING = "([{\"'\u201c\u2018*_"
_CLOSING = ".,;:!?)]}\"'\u201d\u2019*_\u2026"
_SIGNS = frozenset("%$€£¥₱")
_NUMBER_WORDS = frozenset(
    "two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen"
    " seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety hundred"
    " hundreds thousand thousands million millions billion billions trillion dozen dozens half"
    " twice double doubled doubling triple tripled tripling quadrupled percent percentage".split()
)
_MONTHS = frozenset(
    "January February March April May June July August September October November December"
    " Jan Feb Mar Apr Jun Jul Aug Sep Sept Oct Nov Dec".split()
)
_ABBREVIATED = frozenset("dr mr ms mrs st inc co corp ltd no vs e.g i.e u.s prof".split())


def changed_facts(
    before: str, after: str, *, every_word: bool = False, listed: bool = False
) -> tuple[list[str], bool]:
    """(what to check, whether a number changed).

    `every_word` counts all words as facts, as in a job title. `listed` says that the text is a
    list, where a capital letter means a name even at the start.
    """
    old, new = list(_words(before, listed)), list(_words(after, listed))
    numbers = _numbers_changed([w for w, _ in old], [w for w, _ in new])
    names = _names_changed(old, new, every_word)
    wanted = {*numbers, *names}
    found = [w for w, _ in [*old, *new] if w in wanted]
    if every_word and not found and before != after:
        found = [after or before]
    return list(dict.fromkeys(found)), bool(numbers)


def _words(text: str, listed: bool) -> Iterator[tuple[str, bool]]:
    """(word without punctuation, whether a capital letter there is only for the sentence)"""
    text = text.replace("\u2013", "-").replace("\u2014", " ").replace("\u2212", "-")
    for line in text.split("\n"):
        starts = not listed
        for chunk in line.split():
            word = chunk.lstrip(_OPENING).rstrip(_CLOSING)
            word = word.removesuffix("'s").removesuffix("\u2019s")
            head, dash, tail = word.partition("-")
            if dash and _is_number(head) and tail[:2].isalpha() and len(tail) > 1:
                yield head, starts  # '20-person' and '20 people' hold the same number
                word = tail
            if word:
                yield word, starts
            ends = chunk.rstrip("\"')\u201d\u2019").endswith((".", "!", "?", ":"))
            starts = ((ends and word.casefold() not in _ABBREVIATED) or not word) and not listed


def _is_number(word: str) -> bool:
    return (
        any(c.isnumeric() for c in word)
        or word in _SIGNS
        or word in _MONTHS
        or any(part in _NUMBER_WORDS for part in word.casefold().split("-"))
    )


def _numbers_changed(old: list[str], new: list[str]) -> set[str]:
    a = [w for w in old if _is_number(w)]
    b = [w for w in new if _is_number(w)]
    first, second = (Counter(w.casefold() for w in x) for x in (a, b))
    differ = (first - second) + (second - first)
    if differ:
        return {w for w in [*a, *b] if w.casefold() in differ}
    # The same numbers in another order can swap '10 dogs and 20 cats'.
    return {w for x, y in zip(a, b, strict=True) if x.casefold() != y.casefold() for w in (x, y)}


def _names_changed(
    old: list[tuple[str, bool]], new: list[tuple[str, bool]], every_word: bool
) -> set[str]:
    counts = [Counter(w.casefold() for w, _ in side) for side in (old, new)]
    forms = [{w for w, _ in side} for side in (old, new)]
    found = set()
    for side, other in ((old, 1), (new, 0)):
        for word, starts in side:
            if not (every_word or _is_name(word, starts)):
                continue
            key = word.casefold()
            if counts[1 - other][key] > counts[other][key]:
                found.add(word)
            elif word not in forms[other] and (every_word or key in forms[other]):
                found.add(word)  # 'us' became 'US'
    return found


def _is_name(word: str, starts: bool) -> bool:
    if word == "I" or not any(c.isalpha() for c in word):
        return False
    return any(c.isupper() for c in word[1:]) or (word[0].isupper() and not starts)
