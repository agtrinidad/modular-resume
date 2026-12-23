"""Vague phrases and first-person pronouns."""

from __future__ import annotations

import re

from ...interfaces import CheckContext
from ...schema import CheckCategory, Finding, Severity
from ._shared import ALL_TYPES, CV, RESUME, CheckRule, prose, quoted, rule_info

_DUTY = "This names a duty. What did you do as part of it?"
_ROLE = "This leaves your own part unclear. What did you do?"
_VAGUE = "This is vague. Could you name what you mean?"
_FILLER = "This word can usually go without changing the meaning."
_TRAIT = "This is a trait anyone can claim. Would an example show it better?"

# Phrases that open a bullet. Elsewhere they often describe someone else, as in
# "trained the staff responsible for intake".
_OPENERS = (
    (r"responsible for|accountable for|in charge of|tasked with|duties included?", _DUTY),
    (r"helped (?:out )?with|worked on|assisted with|involved in|familiar with", _ROLE),
)
_ANYWHERE = (
    (r"(?:was|were|been|being) (?:responsible for|in charge of|tasked with|involved in)", _DUTY),
    (r"a (?:wide )?(?:variety|range) of|various|many different|etc|and so on|stuff", _VAGUE),
    (r"successfully|effectively", _FILLER),
    (
        r"team[- ]player|hard[- ]?working|hard worker|detail[- ]oriented|self[- ]starter|"
        r"go[- ]getter|(?:results|goal)[- ](?:driven|oriented)|think(?:ing)? outside the box|"
        r"synerg(?:y|ies|istic)|proven track record|highly motivated|people person",
        _TRAIT,
    ),
)
_OPENER_PATTERNS = [(re.compile(rf"\W*({p})\b", re.IGNORECASE), why) for p, why in _OPENERS]
_PATTERNS = [(re.compile(rf"\b({p})\b", re.IGNORECASE), why) for p, why in _ANYWHERE]
_QUOTED = re.compile(r'"[^"]*"|\u201c[^\u201d]*\u201d')


def _blank_quotes(text: str) -> str:
    """Quoted names keep their own wording. Same length, so offsets still match."""
    return _QUOTED.sub(lambda m: " " * len(m.group()), text)


def weak_phrases(text: str) -> list[tuple[str, str]]:
    plain = _blank_quotes(text)
    found = [(m.group(1), why) for p, why in _OPENER_PATTERNS if (m := p.match(plain))]
    return found + [(m.group(1), why) for p, why in _PATTERNS if (m := p.search(plain))]


def _weak(context: CheckContext) -> list[Finding]:
    return [
        WEAK_PHRASE.finding(
            f"{quoted(phrase)}: {why}",
            section=piece.section,
            item_id=piece.item_id,
            field=piece.field,
            excerpt=phrase,
        )
        for piece in prose(context.document)
        for phrase, why in weak_phrases(piece.text)
    ]


WEAK_PHRASE = CheckRule(
    rule_info(
        "weak_phrase",
        "Vague wording",
        "Finds phrases that hide what you did or that could describe anyone, such as "
        "'responsible for' and 'various'.",
        CheckCategory.writing,
        Severity.suggestion,
        ALL_TYPES,
    ),
    _weak,
)

# "Phase I trial" and "Level I center" use a numeral, not a pronoun.
_NUMERAL_BEFORE = re.compile(
    r"(?:phase|level|type|class|title|grade|tier|stage|part|category|war|division|section|"
    r"appendix|unit|group|volume|chapter|article|engineer|analyst|technician|specialist|calculus|"
    r"algebra|physics|chemistry|biology)\s+$",
    re.IGNORECASE,
)
_PRONOUN = re.compile(
    r"(?<![\w&/.-])(I(?:['\u2019](?:m|ve|d|ll))?|[Mm]y|[Mm]yself|[Mm]ine|me|[Ww]e(?:['\u2019]\w+)?|"
    r"us|[Oo]urs?)(?![\w&/-])"
)


def first_person(text: str) -> str | None:
    plain = _blank_quotes(text)
    for match in _PRONOUN.finditer(plain):
        word, before = match.group(1), plain[: match.start()]
        starts = not before.strip() or before.rstrip().endswith((".", ":", ";", "!", "?"))
        after = plain[match.end() :].lstrip()
        if word.startswith("I"):
            previous = before.split()[-1] if before.split() else ""
            numeral = _NUMERAL_BEFORE.search(before) or (previous[:1].isupper() and not starts)
            if (numeral and not previous.endswith(",")) or after.startswith("."):
                continue
        elif word[0].isupper() and (not starts or after[:1].isupper()):
            continue  # A name such as Our House Shelter.
        if word == "mine" and re.search(r"\b(?:a|an|the|coal|gold|copper|\w+ed)\s+$", before):
            continue
        return word
    return None


def _pronouns(context: CheckContext) -> list[Finding]:
    return [
        FIRST_PERSON.finding(
            f"This uses {quoted(word)}. Resumes usually leave the pronoun out, "
            "because the reader knows it is about you.",
            section=piece.section,
            item_id=piece.item_id,
            field=piece.field,
            excerpt=word,
        )
        for piece in prose(context.document)
        if (word := first_person(piece.text))
    ]


FIRST_PERSON = CheckRule(
    rule_info(
        "first_person",
        "First-person pronouns",
        "Finds I, my, we and similar words in resumes and CVs, where they are usually left out. "
        "Letters and LinkedIn text are not checked, because they read well in the first person.",
        CheckCategory.writing,
        Severity.suggestion,
        [RESUME, CV],
    ),
    _pronouns,
)

PLUGINS = [WEAK_PHRASE, FIRST_PERSON]
