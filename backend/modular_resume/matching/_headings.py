"""Decides what kind of part a posting heading opens."""

from __future__ import annotations

import re
from typing import Literal

Kind = Literal["searched", "skipped", "unknown"]

_ABOUT_JOB = r"(?:the |this |your |our )?(?:role|job|position|opportunity|work|team|internship|project|you)\b"

_SKIPPED = re.compile(
    rf"about (?!{_ABOUT_JOB}).+"
    r"|who we are|what we do|life at .+|working at .+|(?:the )?company (?:overview|profile|background)"
    r"|our (?:company|story|mission|values|culture|history|vision|purpose|promise|commitment)\b.*"
    r"|(?:mission|vision|values|culture)(?: and (?:mission|vision|values|culture))*"
    r"|why (?!you(?:'re| are) (?:a |right)|this (?:role|job)).+"
    r"|what (?:we|you'll|you will|you can expect to|you) (?:offer|give|provide|get|receive|enjoy)\b.*"
    r"|the (?:good|fun) stuff|rate|hourly rate"
    r"|what's in it for you|(?:we|also) offer.*|offered|perks\b.*|in return"
    r"|how to (?:apply|be considered)|(?:ready )?to (?:apply|be considered)|apply(?: now| today| here)?"
    r"|(?:our |the )?(?:hiring|interview|interviewing|recruitment|selection|application) "
    r"(?:process|steps|timeline|instructions|deadline|details|information)"
    r"|next steps|(?:the )?fine print|contact(?: us| information)?|questions"
    r"|.*\bequal (?:employment )?opportunity\b.*|equal employment|eeoc?(?: statement)?"
    r"|e-verify.*|background checks?|(?:reasonable )?accommodations?(?: statement)?"
    r"|(?:.* )?(?:privacy|legal|accommodation|diversity|inclusion|salary|pay|eeoc?) "
    r"(?:notice|statement|policy|information|transparency|disclosure|range|disclaimer)"
    r"|(?:legal|disclaimers?|privacy)"
)
_SEARCHED = re.compile(
    rf"about {_ABOUT_JOB}.*"
    r"|(?:what|who|how) you\b.*|you(?:'ll| will| have| bring| are|'re)(?: \w+){0,2}|your(?: \w+){1,3}"
    r"|(?:the|this) (?:role|job|position|opportunity|work)"
    r"|what (?:we(?:'re| are) (?:looking|seeking)|we (?:look|need)|the (?:job|role)) ?.*"
    r"|(?:must|nice|good)[ -](?:to[ -])?ha(?:ve|ves)|bonus(?: points| skills)?|needed|pluses"
    r"|day[ -]to[ -]day|a day in the life|how you'll make an impact"
)
_SKIP_WORDS = frozenset(
    "benefits benefit perks compensation salary pay wage wages rewards remuneration pto "
    "diversity equity inclusion belonging".split()
)
_SEARCH_WORDS = frozenset(
    "responsibilities duties requirements qualifications skills experience education knowledge "
    "competencies certifications certification functions accountabilities abilities technologies "
    "tools description summary overview licenses licensure expertise background stack".split()
)
_FILLER = frozenset(
    "a an and or the our your of for with to in is are job role position total full other "
    "company employee package packages range rate details key core primary minimum preferred "
    "basic required desired additional essential main principal technical tech general "
    "commitment work professional specific ideal candidate".split()
)
_MOST_WORDS, _LONGEST = 10, 100

_MULTI = (
    r"about (?:the (?:role|job|position|team|company)|this (?:role|job|position)|us|you)"
    r"|who (?:we|you) are|what (?:you'll|you will) (?:do|be doing|need|bring|get|learn)"
    r"|what (?:you need|you bring|you get|we offer|we do|we're looking for|we are looking for)"
    r"|(?:key|core|primary|job|main) (?:responsibilities|duties)"
    r"|(?:minimum|preferred|basic|required|desired) (?:qualifications|skills|experience)"
    r"|(?:job|position|role) (?:summary|description|overview)|the (?:role|opportunity)"
    r"|nice to haves?|must haves?|bonus points|how to apply|to apply|why join us"
    r"|(?:compensation|pay|salary) and benefits|benefits and (?:perks|compensation)"
    r"|equal (?:employment )?opportunity|our (?:commitment to [a-z]+|mission|values|culture|story)"
)
_SINGLE = (
    r"responsibilities|duties|requirements|qualifications|overview|summary|skills|tools"
    r"|benefits|perks|compensation|salary|pay"
)
_INLINE_LABEL = re.compile(rf"(?<!\w)(?P<label>{_MULTI}|{_SINGLE})(?P<colon>\s?:)?(?=\s|$)", re.I)
_SINGLE_ONLY = re.compile(_SINGLE, re.IGNORECASE)
_NOT_A_HEADING_BEFORE = re.compile(
    r"\s+(?:administration|analysts?|analysis|managers?|management|specialists?|equity|programs?)\b",
    re.IGNORECASE,
)


def _plain(heading: str) -> str:
    text = heading.lower().replace("\u2019", "'").replace("&", " and ").replace("/", " and ")
    return " ".join(re.sub(r"[^\w\s'-]", " ", text).split())


def kind_of(heading: str) -> Kind:
    text = _plain(heading)
    words = text.split()
    if not words or len(words) > _MOST_WORDS or len(text) > _LONGEST:
        return "unknown"
    if _SKIPPED.fullmatch(text):
        return "skipped"
    if _SEARCHED.fullmatch(text):
        return "searched"
    named = set(words) - _FILLER
    if named and named <= _SKIP_WORDS:
        return "skipped"
    if named and named <= _SEARCH_WORDS:
        return "searched"
    return "unknown"


def break_inline(line: str) -> list[tuple[str, bool]]:
    """Cuts a posting pasted as one block at its headings: (text, is a heading)."""
    pieces: list[tuple[str, bool]] = []
    done = 0
    for match in _INLINE_LABEL.finditer(line):
        if not _opens_part(line, match):
            continue
        pieces += [(line[done : match.start()], False), (match["label"], True)]
        done = match.end()
    pieces.append((line[done:], False))
    return [(text.strip(), heading) for text, heading in pieces if text.strip()]


def _opens_part(line: str, match: re.Match[str]) -> bool:
    label = match["label"]
    if not label[0].isupper():
        return False
    if match["colon"]:
        return True
    rest = line[match.end() :]
    follows = rest.lstrip()[:1]
    if follows and not (
        follows.isupper() or follows.isdigit() or follows in ("\u2022", "-", "*", "$")
    ):
        return False
    if _NOT_A_HEADING_BEFORE.match(rest):
        return False
    before = line[: match.start()].rstrip()
    if not before or before[-1] in ".!?:)\u2022":
        return True
    # Without a full stop before it, a single word such as "Skills" is more likely prose.
    if _SINGLE_ONLY.fullmatch(label):
        return False
    return sum(word[0].isupper() for word in label.split()) * 2 >= len(label.split())
