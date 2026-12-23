"""Finds skills the list does not know, in sentences such as 'experience with X, Y and Z'.

Strict on purpose: a missed phrase can be added by hand, a wrong one costs trust.
"""

from __future__ import annotations

import re
from collections.abc import Iterator

_TRIGGER = re.compile(
    r"\b(?:experienced?|expertise|proficien(?:cy|t)|knowledge|familiar(?:ity)?|skill(?:s|ed)?"
    r"|competen(?:ce|cy|t)|understanding|background|training|trained|certifi(?:ed|cation)"
    r"|versed|exposure|comfort(?:able)?)\s+(?:with|in|of|using|to)\s+",
    re.IGNORECASE,
)
_STOP = re.compile(
    r"[.;:()\u2013\u2014]|\b(?:is|are|was|be|been|to|for|at|from|that|which|who|while|when|where|by|within"
    r"|as|plus|required|preferred|expected|helpful|essential|desired|desirable|welcome|needed|a plus"
    r"|through|across|on|into|we|you|your|our|their|its|if|with|in|would|will|can|must|has|have)\b",
    re.IGNORECASE,
)
_BETWEEN = re.compile(
    r"\s*,\s*(?:(?:and|or)\b\s*)?|\s+(?:and/or|and|or|&|including|such as|like)\s+|\s*/\s*",
    re.IGNORECASE,
)
# The last word that makes "[something] ..." the name of a skill or a field.
_SKILL_ENDINGS = frozenset(
    "analysis assessment assessments planning design modeling modelling writing reporting research "
    "evaluation accounting auditing regulations regulation compliance law laws policy procurement "
    "maintenance repair installation inspection inspections engineering coordination therapy "
    "instruction testing programming estimating scheduling sampling logistics statistics "
    "fabrication restoration conservation surveillance enforcement litigation cataloging".split()
)
_GENERIC = frozenset(
    "a an the any all some other various multiple several different new current modern latest "
    "strong solid good excellent great deep broad basic advanced working general related relevant "
    "similar equivalent specific complex large small high low successful effective efficient "
    "professional proven practical hands-on prior previous daily weekly quality key major minor "
    "local state federal national international internal external personal leading managing "
    "conducting performing using building developing supporting providing preparing handling "
    "overall detailed ongoing direct timely appropriate applicable company team industry".split()
)
_NOT_NAMES = frozenset(
    "english american united states federal state county city university college company "
    "monday tuesday wednesday thursday friday saturday sunday january february march april may "
    "june july august september october november december bachelor bachelors master masters "
    "senior junior director manager department office agency program midwest northeast south "
    "north east west i you we".split()
)
_LONGEST_LIST = 400
_NAME_WORD = re.compile(r"[A-Z][\w+#.]*|\d+(?:\.\d+)?")
_PLAIN_WORD = re.compile(r"[A-Za-z][a-z]+(?:-[a-z]+)*")

# "Degree in economics or a related field" names subjects, not skills.
_DEGREE = re.compile(
    r"(?:\b(?:degree|diploma|bachelor'?s?|master'?s?|doctorate|major(?:ing)?|minor)|\bph\.?d\.?"
    r"|\b[BM]\.?(?:A|S|Sc)\.?)\s+(?:degree\s+)?in\s+(?P<subjects>.+?)"
    r"(?=\bor (?:an? )?(?:closely )?(?:related|similar|equivalent|relevant|other)\b|[;.(]"
    r"|\b(?:with|plus|required|preferred|and \d|or \d|\d+\+?|experience)\b|$)",
    re.IGNORECASE,
)


_NOT_ASKED = re.compile(
    r"\b(?:no|without)\s[^,;.]{1,60}?\b(?:needed|required|necessary)\b"
    r"|(?:^|(?<=[,;.]))[^,;.]{1,200}\b(?:not|n't)\s(?:needed|required|necessary)\b",
    re.IGNORECASE,
)


def only_what_is_asked(sentence: str) -> str:
    """Blanks degree subjects and skills the posting says it does not need.

    Every other position stays the same, so matches still line up with the sentence.
    """
    text = sentence.replace("\u2019", "'")
    spans = [match.span("subjects") for match in _DEGREE.finditer(text)]
    spans += [match.span() for match in _NOT_ASKED.finditer(text)]
    for start, end in spans:
        sentence = sentence[:start] + "|".ljust(end - start) + sentence[end:]
    return sentence


def skill_phrases(sentence: str, *, capitals_tell: bool) -> Iterator[tuple[int, int]]:
    """Positions of likely skills. `capitals_tell` is False in lines set in capitals."""
    for trigger in _TRIGGER.finditer(sentence):
        start = trigger.end()
        limit = min(len(sentence), start + _LONGEST_LIST)
        stop = _STOP.search(sentence, start, limit)
        end = stop.start() if stop else limit
        for between in [*_BETWEEN.finditer(sentence, start, end), None]:
            item_end = between.start() if between else end
            if found := _skill_in(sentence, start, item_end, capitals_tell):
                yield found
            if between:
                start = between.end()


def _skill_in(sentence: str, start: int, end: int, capitals_tell: bool) -> tuple[int, int] | None:
    words = [(m[0], m.start()) for m in re.finditer(r"\S+", sentence[start:end])]
    if len(words) > 6:
        return None
    if capitals_tell and 0 < len(words) <= 3 and _is_name([word for word, _ in words]):
        return start + words[0][1], start + words[-1][1] + len(words[-1][0])
    while words and words[0][0].lower() in _GENERIC:
        words.pop(0)
    if not 2 <= len(words) <= 4:
        return None
    if not all(_PLAIN_WORD.fullmatch(word) for word, _ in words):
        return None
    if words[-1][0].lower() not in _SKILL_ENDINGS:
        return None
    if any(word.lower() in _GENERIC for word, _ in words):
        return None
    return start + words[0][1], start + words[-1][1] + len(words[-1][0])


def _is_name(words: list[str]) -> bool:
    return all(_NAME_WORD.fullmatch(w) for w in words) and not any(
        w.lower().rstrip(".") in _NOT_NAMES or w.isdigit() for w in words[:1]
    )
