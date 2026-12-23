"""Recognises an opening verb without a language model.

A word counts as a non-verb only on positive evidence. Unknown words pass, because a missed
suggestion costs less than telling someone their correct sentence is wrong.
"""

from __future__ import annotations

import re
from functools import lru_cache

from ._shared import words

# Regular verbs in base form. Ones that also look like nouns or adjectives matter most here.
_REGULAR = """
accelerate accept achieve acquire act activate adapt address adjust administer adopt advance
advertise advise advocate align allocate amend analyze analyse answer appoint appraise approve
arbitrate arrange assemble assess assign assist attain attend attract audit author authorize
automate award balance bargain benchmark bill boost brief budget calculate calibrate campaign
canvass care catalog categorize certify chair champion change chart check clarify classify clean
clear climb close coach code collaborate collect combine command commission communicate compare
compile complete compose compute conceive conduct configure connect conserve consolidate construct
consult contact contract contribute control convert convince cook coordinate copy correct
correspond counsel craft create critique cultivate curate customize debug decorate decrease define
delegate deliver demonstrate deploy describe design detail detect determine develop devise diagnose
direct discharge discover dispatch dispense display distribute diversify document double draft
earn edit educate elect elevate eliminate enable enact encourage enforce engage engineer enhance
enlarge enlist enroll ensure establish estimate evaluate examine exceed execute exhibit expand
expedite experiment explain explore export extend extract fabricate facilitate file film finance
finish fix float focus forecast form formulate foster frame fulfill fund furnish gain gather
generate govern grade graduate graft greet guide handle harvest head heighten help highlight hire
host hunt identify illustrate implement import improve improvise incorporate increase index
influence inform initiate innovate inspect inspire install instigate institute instruct insure
integrate intercept interpret interview introduce invent inventory invest investigate invite issue
join judge kick label land launch lay lecture lessen level leverage license lift liaise lobby
localize log lower machine maintain manage manufacture map market master maximize measure mediate
mend mentor merge migrate minimize mobilize model moderate modernize modify monitor motivate mount
move multiply navigate negotiate network normalize nurse nurture observe obtain offer open operate
optimize orchestrate order organize organise orient originate outline outperform outsource overhaul
own pack package paint participate partner perform persuade petition photograph pilot pioneer place
plan plant play plumb police polish position pour practice precept predict prepare prescribe present
preserve preside price print prioritize probe process procure produce profile program project
promote proofread propose protect prototype provide provision prune publicize publish purchase
pursue qualify quantify query question raise rank rate reach realize rebrand rebuild recommend
reconcile record recover recruit rectify recycle redesign reduce refer refine refactor reform
refresh refurbish register regulate rehabilitate reinforce relieve relocate remodel remove render
renegotiate renew renovate reorder reorganize repair replace replenish report represent request
rescue research resolve respond restock restore restructure retain retire retrieve revamp review
revise revitalize route sample sand save scale schedule scan scope score screen script sculpt
secure segment select serve service sew shadow shape ship shorten showcase simplify simulate sketch
slash solder solicit solve sort source spearhead specify sponsor spot stabilize staff stage standardize
start steer stock streamline strengthen structure study submit succeed suggest summarize supervise
supply support surpass survey sustain synthesize tabulate tackle tailor target taste tend test
time titrate tour trace track trade train transcribe transfer transform transition translate
transport treat triage trim triple troubleshoot tune tutor unify unite update upgrade use utilize
vaccinate validate value verify visit visualize volunteer wait waive warehouse weigh weld widen wire
work yield coauthor co-author cofound co-found colead co-lead co-create position
"""
_IRREGULAR = """
beat bid bind bring broadcast build buy catch choose cut deal draw drive feed fight find fly forge
found gave get give go grew grow held hold keep kept lead lay led let made make meet met oversaw
oversee paid pay put ran read rebuild rebuilt rewrite rewrote ride rode run sang saw sell send sent
set shoot shot shrink shrank sing sold speak spend spent spin split spoke spun stand stood strive
strove swap swept take taught teach tell think thought threw told took undertake undertook win withdrew
won write wrote beaten bought brought built caught chose dealt drew drove fed fought found flew
forged got went laid left lent lost melted knit led sought seek spread stuck struck tore wore wove woven
began begin broke did do ate drank slept swam underwent undergo upheld uphold
"""
_NOT_VERBS = frozenset(
    """
a an the my our i we he she they this these those various several many some all any both each
responsible accountable tasked involved familiar fluent proficient skilled experienced seasoned
accomplished dedicated detail-oriented detailed hardworking hard-working results-driven
results-oriented self-taught self-motivated self-starter go-getter motivated passionate trusted
certified licensed registered advanced talented gifted bilingual compassionate reliable
duty duties role roles job tasks experience expertise knowledge ability strong excellent
member president treasurer secretary captain founder co-founder cofounder owner officer lead-in
assistant associate manager supervisor director coordinator analyst engineer developer electrician
technician teacher tutor-in-residence intern trainee apprentice volunteer-coordinator consultant
advisor adviser specialist representative ambassador liaison executive leader contact contributor
former current primary main key sole senior junior head-of part-time full-time daily weekly monthly
quarterly yearly annual ongoing ad in on at as for with during through by from over under within
above about among across since until after before when while once charge safety people team
teams customer customers client clients sales finance carpentry data software hardware dean's
winner finalist recipient runner-up co-captain cocaptain
""".split()
)
# "lead", "volunteer", "contact" and "head" are verbs or nouns: only the next word tells.
_ROLE_NOUN_NEXT = re.compile(
    r"^(?:volunteer|lead|head|contact|nurse|coach|sponsor|model|host|captain|guide|judge)\s+"
    r"(?:for|of|on|to|at|in|with)\b"
    r"|^teaching\s+(?:assistant|fellow)\b"
    r"|^volunteer\s+\w+\s+(?:at|for|in|with)\b"
    r"|^(?:lead|head|assistant|staff|charge|nurse)\s+"
    r"(?:\w+\s+)?(?:nurse|cook|chef|engineer|teacher|developer|analyst|designer|coach|technician)\b",
    re.IGNORECASE,
)
_NOUN_ENDING = re.compile(
    r"(?:tion|sion|ness|ity|ship|ance|ence|ism|ist|ment|ous|ful|able|ible|ian)$"
)
_LABEL = re.compile(r"^[^:.;!?]{2,45}:\s+(?=\S)")
# "I repaired" has a verb; the pronoun is reported by its own rule.
_LEADING_PRONOUN = re.compile(r"^(?:I|We)\s+(?=[a-z]+ed\b)", re.IGNORECASE)
_ED_ADJECTIVES = frozenset({"need", "speed", "seed", "breed", "indeed", "hundred", "naked"})


def _forms(base: str) -> set[str]:
    forms = {base, f"{base}s", f"{base}ed", f"{base}ing"}
    if base.endswith("e"):
        forms |= {f"{base}d", f"{base[:-1]}ing"}
    elif base.endswith("y") and base[-2] not in "aeiou":
        forms |= {f"{base[:-1]}ied", f"{base[:-1]}ies"}
    elif base.endswith(("s", "x", "z", "ch", "sh")):
        forms.add(f"{base}es")
    elif base[-1] not in "aeiouwxy" and base[-2] in "aeiou":
        forms |= {f"{base}{base[-1]}ed", f"{base}{base[-1]}ing"}
    return forms


@lru_cache(maxsize=1)
def _verb_bases() -> dict[str, str]:
    known = {form: base for base in _REGULAR.split() for form in _forms(base)}
    known.update({word: word for word in _IRREGULAR.split()})
    return known


def _without_lead_in(text: str) -> str:
    """'Forecasting: built a model' opens with 'built' for our purposes."""
    return _LEADING_PRONOUN.sub("", _LABEL.sub("", text.strip(), count=1))


def opening(text: str) -> tuple[str, str]:
    """The first meaningful word as written, and the bullet from that word on."""
    rest = _without_lead_in(text)
    match = re.match(r"\W*([\w'\u2019-]+)", rest)
    if match is None:
        return "", rest
    word = match.group(1)
    adverb = word.lower().endswith("ly") and word.lower() not in _NOT_VERBS
    if adverb and word.lower() not in _verb_bases():
        following = re.match(r"\W*[\w'\u2019-]+\W+([\w'\u2019-]+)", rest)
        if following:
            return following.group(1), rest[following.start(1) :]
    return word, rest[match.start(1) :]


def opening_verb(text: str) -> str | None:
    """Base form of the opening verb, for counting repeats. None when it is not recognised."""
    word = opening(text)[0].lower()
    return _verb_bases().get(word) or (word if word.endswith("ed") and len(word) > 4 else None)


def opens_without_verb(text: str) -> bool:
    word, rest = opening(text)
    lowered = word.lower().replace("\u2019", "'")
    if not lowered:
        return False
    if lowered[0].isdigit():
        return True
    if _ROLE_NOUN_NEXT.match(rest) or lowered in _NOT_VERBS:
        return True
    if lowered in _verb_bases() or lowered.endswith("ing"):
        return False
    if re.match(r"(?:re|co|pre|un|out|over|up)-?", lowered) and lowered.endswith("ed"):
        return False
    if lowered.endswith("ed"):
        return lowered in _ED_ADJECTIVES
    if (word.isupper() and len(word) > 1) or "&" in rest.split()[0]:
        return True
    return len(lowered) > 5 and _NOUN_ENDING.search(lowered) is not None


def word_count(text: str) -> int:
    return len([w for w in text.split() if words(w) or any(c.isdigit() for c in w)])
