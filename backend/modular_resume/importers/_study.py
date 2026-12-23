"""Finds majors, minors, grades and similar parts of a degree in the text around it.

Only a clause that names itself counts, such as 'Minor in Music' or 'GPA: 3.8/4.0'. Text that
could mean something else is left where it was.
"""

from __future__ import annotations

import re

from ..schema import StudyKind, StudyPart
from ._fields import is_place, org_score, title_score

LONGEST = 1000  # a longer line is prose

_NUMBER = r"\d{1,3}(?:[.,]\d{1,3})?"
_GRADE = rf"{_NUMBER}%?(?: ?(?:/|out of|on) ?{_NUMBER})?(?: ?\([^()]{{1,40}}\))?"
_AVERAGE = r"(?:cumulative |overall |major |minor |final |weighted |unweighted |undergraduate |graduate )?(?:gpa|g\.p\.a\.)"
_GPA = re.compile(rf"(?P<label>{_AVERAGE}) ?[:=-]? ?(?P<text>{_GRADE})", re.IGNORECASE)
_GPA_LAST = re.compile(rf"{_GRADE} {_AVERAGE}", re.IGNORECASE)
_SUBJECT = re.compile(
    r"(?P<label>(?P<kind>(?:double |dual |joint )?majors?|(?:double )?minors?|concentrations?"
    r"|speciali[sz]ations?|tracks?|emphas[ie]s|focus))(?: in |: ?)(?P<text>\S.*)",
    re.IGNORECASE,
)
_COURSES = re.compile(
    r"(?P<label>(?:(?:relevant|selected|key|related|graduate|undergraduate|advanced|major|core) )?"
    r"course(?:s|work)?)(?P<now> in progress)?: ?(?P<text>\S.*)",
    re.IGNORECASE,
)
_THESIS = re.compile(
    r"(?P<label>(?:(?:senior|honou?rs|master['\u2019]?s|doctoral|undergraduate) )?(?:thesis|dissertation))"
    r": ?(?P<text>\S.*)",
    re.IGNORECASE,
)
_HONORS = re.compile(r"(?P<label>(?:latin |academic )?honou?rs): ?(?P<text>\S.*)", re.IGNORECASE)
_DISTINCTION = re.compile(
    r"(?:graduated )?(?:(?:summa |magna )?cum laude"
    r"|with (?:high |higher |highest |great |first[- ]class )?(?:honou?rs|distinction))"
    r"|dean['\u2019]?s list|phi beta kappa",
    re.IGNORECASE,
)
_USUAL = {"major", "minor", "concentration", "coursework", "thesis", "gpa", "g.p.a."}
_FREE = {StudyKind.coursework, StudyKind.thesis}
_LISTS = {StudyKind.major, StudyKind.minor, StudyKind.concentration, *_FREE}


def read_part(text: str) -> StudyPart | None:
    """The part that this whole text names. Never splits it: 'History and Physics' is one minor."""
    text = text.strip()
    if len(text) > LONGEST:
        return None
    if _GPA_LAST.fullmatch(text):
        return StudyPart(kind=StudyKind.gpa, text=text)
    if _DISTINCTION.fullmatch(text):
        return StudyPart(kind=StudyKind.honors, text=text)
    if found := _SUBJECT.fullmatch(text):
        name = found["kind"].lower()
        kind = (
            StudyKind.major
            if "major" in name
            else StudyKind.minor
            if "minor" in name
            else StudyKind.concentration
        )
        return _part(kind, found)
    for kind, pattern in (
        (StudyKind.gpa, _GPA),
        (StudyKind.coursework, _COURSES),
        (StudyKind.thesis, _THESIS),
        (StudyKind.honors, _HONORS),
    ):
        if found := pattern.fullmatch(text):
            return _part(kind, found, in_progress=bool(found.groupdict().get("now")))
    return None


def _part(kind: StudyKind, found: re.Match[str], *, in_progress: bool = False) -> StudyPart:
    label = found["label"]
    label = "" if label.lower() in _USUAL else label
    return StudyPart(kind=kind, label=label, text=found["text"], in_progress=in_progress)


def take_parts(text: str, *, in_heading: bool = True) -> tuple[str, list[StudyPart]]:
    """(the text without its study clauses, the parts found).

    A comma can also belong to the words of a minor, so a piece after one stays with it. In a
    heading it can start the next field instead, when it reads as a school, a degree or a place.
    """
    if len(text) > LONGEST:
        return text, []
    pieces = re.split(r"([,;] )", text)
    kept, parts = "", list[StudyPart]()
    open_part: StudyPart | None = None  # takes the pieces that name nothing themselves
    for i in range(0, len(pieces), 2):
        piece, mark = pieces[i], pieces[i - 1] if i else ""
        part = read_part(piece)
        if part is not None and not (open_part and _belongs(part, open_part)):
            parts.append(part)
            open_part = part if part.kind in _LISTS or _is_list(part) else None
        elif open_part and not (in_heading and _names_a_field(piece)):
            open_part.text += mark + piece
        else:
            kept += (mark if kept else "") + piece
            open_part = None
    return kept, parts


def _is_list(part: StudyPart) -> bool:
    return part.kind is StudyKind.honors and bool(part.label)


def _belongs(part: StudyPart, above: StudyPart) -> bool:
    """'Honors: Dean's List, Phi Beta Kappa' is one list, and a course can be named after a focus."""
    if above.kind is StudyKind.honors:
        return part.kind is StudyKind.honors and not part.label
    return part.kind is StudyKind.concentration and above.kind in _FREE


def _names_a_field(text: str) -> bool:
    return bool(org_score(text) or title_score(text) or is_place(text))


def read_line(text: str) -> tuple[str, list[StudyPart]]:
    """The same for a line under the heading. Without certainty the whole line stays."""
    if len(text) > LONGEST:
        return text, []
    left: list[str] = []
    parts: list[StudyPart] = []
    for piece in re.split(r"\s*[|•·]\s*", text):
        rest, found = take_parts(piece, in_heading=False)
        if rest:
            left.append(piece)
        else:
            parts += found
    return (" | ".join(left), parts) if parts else (text, [])


def opens_with_part(text: str) -> bool:
    """'Minor in Music, expected May 2025' belongs to the degree above it."""
    return read_part(re.split(r"[,;] |\s*[|•·]\s*", text, maxsplit=1)[0]) is not None


def source_words(part: StudyPart) -> str:
    """Every word a source line can have lost to this part."""
    return f"{part.kind} {part.label} in {part.text} G.P.A. {'in progress' if part.in_progress else ''}"
