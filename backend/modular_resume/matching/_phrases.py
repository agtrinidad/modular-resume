"""Finds skills the list does not know, such as 'kiln maintenance' or 'GD&T'.

Strict on purpose: a missed phrase can be added by hand, a wrong one costs trust.
"""

from __future__ import annotations

import re
from collections.abc import Iterator

Span = tuple[int, int]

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
    r"\s*,\s*(?:(?:and|or)\b\s*)?|\s+(?:and/or|and|or|&|including|such as|like)\s+", re.IGNORECASE
)
# "[something] analysis" names a skill in any sentence about the job.
_SKILL_ENDINGS = frozenset(
    "analysis assessment management planning design modeling modelling writing research evaluation "
    "accounting auditing procurement maintenance repair installation inspection engineering "
    "therapy testing programming estimating scheduling sampling fabrication restoration tracking "
    "production monitoring molding machining processing forecasting development review control "
    "selection reconciliation surveying photography remediation abatement editing".split()
)
# These need "knowledge of" or similar before them: "follow company policy" is not a skill.
_KNOWN_SUBJECTS = frozenset(
    "assessments reporting regulations regulation compliance law laws policy inspections "
    "coordination instruction logistics statistics conservation surveillance enforcement "
    "litigation cataloging dynamics standards".split()
)
_GENERIC = frozenset(
    "a an the any all some other various multiple several different new current modern latest "
    "strong solid good excellent great deep broad basic advanced working general related relevant "
    "similar equivalent specific complex large small high low successful effective efficient "
    "professional proven practical hands-on prior previous daily weekly monthly quarterly annual "
    "quality key major minor local state federal national international internal external personal "
    "overall detailed ongoing direct timely appropriate applicable company team industry time "
    "career self office business final first regular routine full senior continued further "
    "this these those each every no not own more most such same and or of in on for to with by "
    "from as at into we you your our their its it is are be will can may must".split()
)
_VERBS = frozenset(
    "own owns run runs lead leads leading support supports supporting help helps drive drives "
    "ensure ensures assist assists provide provides providing perform performs performing conduct "
    "conducts conducting oversee oversees make makes use uses using take takes join work works "
    "working participate contribute deliver handle handles handling execute complete completes "
    "partner manage manages managing improve improves guide guides build builds building develop "
    "developing create creates creating maintain maintains coordinate coordinates prepare prepares "
    "preparing set shape teach learn do does including include includes needs need through "
    "doing own bring carry follow follows know knows write writes keep keeps give gives".split()
)
_NOT_NAMES = frozenset(
    "english american united states federal state county city university college company "
    "monday tuesday wednesday thursday friday saturday sunday january february march april may "
    "june july august september october november december bachelor bachelors master masters "
    "senior junior director manager department office agency program midwest northeast south "
    "north east west i you we".split()
)
_NOT_SKILL_LETTERS = frozenset(
    "USA CEO CFO CTO COO CIO EVP SVP AVP PTO EOE EEO EEOC LLC LLP INC EST PST CST MST EDT PDT "
    "PHD GED GPA FAQ RSVP ASAP NYC NGO NGOS USD FTE FTES TBD III VII NOT AND THE FOR WITH MUST "
    "YOU ALL ANY ARE OUR WILL ONLY PLUS ADA CPR DEI RFP".split()
)
_NAME_WORD = re.compile(r"[A-Z][\w+#.&]*(?:/[A-Z]{2,4})?|\d+(?:\.\d+)?")
# FMEA, GD&T, QA/QC and QLab: letters nobody writes by accident.
_LETTERS = re.compile(
    r"(?<![\w&/@.'\u2019-])(?:[A-Z]{3,8}|[A-Z]{1,3}&[A-Z]{1,3}|[A-Z]{2,4}/[A-Z]{2,4}"
    r"|[A-Z]+[a-z]+[A-Z][A-Za-z]*|[A-Z]{2,}[a-z]{2,})(?![\w&/@'\u2019-]|\.\w)"
)
_PLAIN_WORD = re.compile(r"[A-Za-z][a-z]+(?:-[a-z]+)*")
_WORD_OR_MARK = re.compile(r"[^\s,;:()/]+|[,;:()/]")
_LONGEST_LIST = 400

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


def skill_phrases(sentence: str, *, about_job: bool, capitals_tell: bool) -> Iterator[Span]:
    """Positions of likely skills.

    `about_job` is True under headings such as Requirements, where a bare acronym is a skill and
    not a company. `capitals_tell` is False in lines set in capitals.
    """
    yield from _asked_for(sentence, capitals_tell)
    yield from _named_by_ending(sentence)
    if about_job and capitals_tell:
        for match in _LETTERS.finditer(sentence):
            if match[0].upper() not in _NOT_SKILL_LETTERS:
                yield match.span()


def _asked_for(sentence: str, capitals_tell: bool) -> Iterator[Span]:
    """The list after 'experience with', 'knowledge of' and the like."""
    for trigger in _TRIGGER.finditer(sentence):
        start = trigger.end()
        limit = min(len(sentence), start + _LONGEST_LIST)
        stop = _STOP.search(sentence, start, limit)
        end = stop.start() if stop else limit
        for between in [*_BETWEEN.finditer(sentence, start, end), None]:
            item_end = between.start() if between else end
            words = [m.span() for m in re.compile(r"\S+").finditer(sentence, start, item_end)]
            texts = [sentence[a:b] for a, b in words]
            named = capitals_tell and 0 < len(words) <= 3 and _is_name(texts)
            if named or _is_subject(texts):
                yield _without_generic(texts, words)
            if between:
                start = between.end()


def _is_name(words: list[str]) -> bool:
    first = words[0].lower().rstrip(".")
    known = first in _NOT_NAMES or words[0].isdigit() or words[0].upper() in _NOT_SKILL_LETTERS
    return not known and all(_NAME_WORD.fullmatch(word) for word in words)


def _is_subject(words: list[str]) -> bool:
    specific = [word for word in words if word.lower() not in _GENERIC]
    if not 2 <= len(specific) <= 4 or specific != words[len(words) - len(specific) :]:
        return False
    if specific[0].lower() in _VERBS or not all(map(_PLAIN_WORD.fullmatch, specific)):
        return False
    return specific[-1].lower() in _KNOWN_SUBJECTS


def _without_generic(words: list[str], spans: list[Span]) -> Span:
    first = next((n for n, word in enumerate(words) if word.lower() not in _GENERIC), 0)
    return spans[first][0], spans[-1][1]


def _named_by_ending(sentence: str) -> Iterator[Span]:
    """Up to three plain words before an ending: 'Run finite element analysis'."""
    words = [(match[0], match.span()) for match in _WORD_OR_MARK.finditer(sentence)]
    for last, (ending, (_, end)) in enumerate(words):
        if ending.rstrip(".").lower() not in _SKILL_ENDINGS:
            continue
        first = last
        while first and last - first < 3 and _describes(words[first - 1][0], first - 1):
            first -= 1
        if first < last:
            yield words[first][1][0], end - (len(ending) - len(ending.rstrip(".")))


def _describes(word: str, position: int) -> bool:
    lower = word.lower()
    if not _PLAIN_WORD.fullmatch(word) or lower in _GENERIC or lower in _VERBS:
        return False
    # A capital inside a sentence belongs to a name: "Fernhollow management".
    return position == 0 or word.islower()
