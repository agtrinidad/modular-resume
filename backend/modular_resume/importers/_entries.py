"""Groups the lines of one section into entries and names their fields."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace

from ..schema import (
    DateRange,
    EntryCategory,
    EntryContent,
    EntryStatus,
    ImportEntry,
    StudyPart,
)
from ._dates import FoundDate, find_date, has_goal_word
from ._fields import (
    DETAIL,
    has_degree,
    is_place,
    join_places,
    org_score,
    split_place,
    title_score,
)
from ._lines import Cell, Line, Run, clean
from ._study import opens_with_part, read_line, take_parts

LONGEST_HEADER = 110
_SPLIT = re.compile(r"\s+[|•·\u2013\u2014-]\s+|\s*\|\s*")
_EDGES = " :,|•·\u2013\u2014-"

# The words stay in the title, and say that the degree is not finished.
_STUDYING = re.compile(r"\b(?:candidate|pursuing)\b", re.IGNORECASE)

_CATEGORIES = [
    (EntryCategory.project, r"project"),  # before education: 'Academic Projects'
    (EntryCategory.education, r"education|academic"),
    (EntryCategory.volunteering, r"volunteer|community|service|civic"),
    (EntryCategory.award, r"award|hono|fellowship|scholarship|grant|achievement|accomplishment"),
    (EntryCategory.certification, r"certif|licens"),
    (EntryCategory.publication, r"publication|presentation|patent|conference"),
    (EntryCategory.training, r"training|course"),
    (EntryCategory.work, r"experience|employment|history|intern|appointment|work|military"),
]


def category_for(title: str) -> EntryCategory:
    lowered = title.lower()
    return next((c for c, words in _CATEGORIES if re.search(words, lowered)), EntryCategory.other)


def line_date(line: Line, *, degree: bool = False) -> tuple[int, FoundDate] | None:
    """(cell index, date) when the line reads as part of an entry heading."""
    if line.bullet or len(line.text) > LONGEST_HEADER * 1.5:
        return None
    found = [(i, d) for i, c in enumerate(line.cells) if (d := find_date(c.text, degree=degree))]
    return max(found, key=lambda x: x[1].is_range, default=None)


@dataclass
class Group:
    header: list[Line] = field(default_factory=list)
    bullets: list[tuple[str, list[Line]]] = field(default_factory=list)
    trailing: list[Line] = field(default_factory=list)  # details printed after the bullets
    used: list[int] = field(default_factory=list)


@dataclass
class Part:
    text: str
    style: tuple[bool, bool]


@dataclass
class Draft:
    entry: ImportEntry
    title_style: tuple[bool, bool] | None = None
    org_style: tuple[bool, bool] | None = None
    dropped_season: bool = False


Joined = tuple[str, list[Line]]


def _only_a_goal(line: Line, *, degree: bool) -> bool:
    """'Expected graduation: May 2027' alone on its line is the date of the degree above."""
    found = line_date(line, degree=degree)
    if found is None or found[1].status is not EntryStatus.expected:
        return False
    at, date = found
    text = line.cells[at].text
    rest = text[: date.start] + text[date.end :]
    return not (rest.strip(_EDGES + "().") or any(c.text for c in line.cells if c.text != text))


def group_lines(
    items: list[Joined], category: EntryCategory = EntryCategory.other
) -> tuple[list[Group], list[Line]]:
    """Splits logical lines into entries. Also returns bullets that precede any entry."""
    groups: list[Group] = []
    strays: list[Line] = []
    degree = category is EntryCategory.education
    for text, lines in items:
        line = lines[0]
        if line.bullet:
            if groups:
                groups[-1].bullets.append((text, lines))
            else:
                strays.extend(lines)
        elif not groups or (
            not _continues_entry(line, groups[-1], category) and _starts_entry(line, groups[-1])
        ):
            groups.append(Group(header=_unwrap(lines)))
        elif groups[-1].bullets and not _only_a_goal(line, degree=degree):
            groups[-1].trailing.extend(lines)
        else:
            groups[-1].header.extend(_unwrap(lines))
        if groups:
            groups[-1].used += [x.number for x in lines]
    return groups, strays


def _unwrap(lines: list[Line]) -> list[Line]:
    """Rejoins a long title or employer that wrapped, when the text shows that it did."""
    found = lines[:1]
    for line in lines[1:]:
        above = found[-1]
        open_ended = above.text.endswith((",", "-", "&")) or line.text[:1].islower()
        if (open_ended or any(line.style)) and not DETAIL.match(found[0].text):
            space = "" if above.text.endswith("-") else " "
            runs = (*above.cells[-1].runs, Run(space), *line.cells[0].runs)
            found[-1] = replace(above, cells=[*above.cells[:-1], Cell(runs), *line.cells[1:]])
        else:
            found.append(line)
    return found


def _continues_entry(line: Line, group: Group, category: EntryCategory) -> bool:
    degree = category is EntryCategory.education
    if _only_a_goal(line, degree=degree):
        # Where dates are printed above each entry, this one opens the next entry.
        return not _is_only_a_date(group.header[0])
    return degree and opens_with_part(line.text)


def _is_only_a_date(line: Line) -> bool:
    found = find_date(line.text, degree=True)
    return found is not None and not (line.text[: found.start] + line.text[found.end :]).strip(
        _EDGES + "()."
    )


def _starts_entry(line: Line, group: Group) -> bool:
    dated = line_date(line) is not None
    detail = bool(DETAIL.match(line.text)) and not dated
    if group.bullets:
        return not (detail and not line.style[0])
    if detail:
        return False
    had_date = any(line_date(x) for x in group.header)
    if dated and had_date:
        return True
    first = group.header[0]
    if line.break_before and (had_date or len(group.header) > 1):
        return True
    return had_date and line.lead == first.lead and any(first.lead) and len(group.header) > 1


def parse_section(
    title: str, groups: list[Group], join: Callable[[list[Line]], tuple[str, bool]]
) -> list[Draft]:
    category = category_for(title)
    read = [_read_header(g, category) for g in groups]
    # Layout is consistent within a section, so clear entries settle the unclear ones.
    margin = sum(_order(h.parts[0].text, h.parts[1].text) for h in read if len(h.parts) > 1)
    drafts: list[Draft] = []
    for group, header in zip(groups, read, strict=True):
        previous = drafts[-1] if drafts else None
        drafts.append(_entry(group, header, category, margin, previous, join))
    return drafts


@dataclass
class Header:
    parts: list[Part] = field(default_factory=list)
    place: str = ""
    place_guess: Part | None = None  # right-hand text that may be a place or a title
    date: FoundDate | None = None
    details: list[list[Line]] = field(default_factory=list)
    asides: list[str] = field(default_factory=list)  # labelled text found between the fields
    study: list[StudyPart] = field(default_factory=list)
    status: EntryStatus = EntryStatus.not_stated
    unread_goal: bool = False  # a word such as 'expected' that no date took in


def _read_header(group: Group, category: EntryCategory) -> Header:
    header = Header()
    degree = category is EntryCategory.education
    for line in group.header:
        dated = line_date(line, degree=degree) if header.date is None else None
        if degree and dated and opens_with_part(line.cells[dated[0]].text):
            dated = None  # 'Minor in Music, expected May 2025' dates the minor
        if header.date is not None and _only_a_goal(line, degree=degree):
            header.status = EntryStatus.expected
            header.details.append([line])
            continue
        detail = DETAIL.match(line.text) and dated is None
        full = len(header.parts) >= 2 and dated is None and not _is_places(line)
        prose = len(line.text) > LONGEST_HEADER and dated is None
        if prose or (header.parts and (detail or full)):
            if line.wrapped and header.details:
                header.details[-1].append(line)
            else:
                header.details.append([line])
            continue
        for i, cell in enumerate(line.cells):
            runs = cell.runs
            if dated and dated[0] == i:
                header.date = dated[1]
                runs = _without(runs, dated[1].start, dated[1].end)
            pieces = _parts(runs)
            clauses = degree and any(read_line(p.text)[1] for p in pieces)
            if header.parts and dated is None and not clauses and _is_one_phrase(line, pieces):
                # 'Master of Public Policy - Data Analytics' under a school is one title.
                pieces = [Part(clean(line.text), pieces[0].style)]
            elif degree:
                pieces = _join_degree(pieces, clean("".join(r.text for r in runs)))
            for part in pieces:
                if degree:
                    part = _without_study(part, header)
                    if not part.text:
                        continue
                rest, place = split_place(part.text)
                if (
                    not place
                    and i > 0
                    and header.parts
                    and not header.place
                    and _may_be_place(rest)
                ):
                    header.place_guess = header.place_guess or part
                if place and not header.place:
                    header.place = place
                elif place and not rest:
                    header.place = join_places(header.place, place, cell.text)
                else:
                    rest = part.text
                if rest:
                    header.parts.append(Part(rest, part.style))
    if header.place_guess and not header.place and len(header.parts) > 2:
        header.parts.remove(header.place_guess)
        header.place = header.place_guess.text
    else:
        header.place_guess = None
    return header


def _is_places(line: Line) -> bool:
    pieces = [p for c in line.cells for p in _SPLIT.split(c.text) if p.strip()]
    return bool(pieces) and all(map(is_place, pieces))


def _join_degree(pieces: list[Part], source: str) -> list[Part]:
    """'Master of Public Policy - Data Analytics': a field of study is no school."""
    found: list[Part] = []
    for part in pieces:
        above = found[-1] if found else None
        if above and has_degree(above.text) and not _names_itself(part.text):
            between = re.escape(above.text) + r"\s+[\u2013\u2014-]\s+" + re.escape(part.text)
            joined = re.search(between, source)
            if joined:
                found[-1] = Part(joined.group(), above.style)
                continue
        found.append(part)
    return found


def _names_itself(text: str) -> bool:
    return bool(org_score(text) or split_place(text)[1] or read_line(text)[1])


def _without_study(part: Part, header: Header) -> Part:
    """Moves clauses such as ', Minor in Music' out of a field, and labelled text beside it."""
    if re.fullmatch(r"\(?in progress\)?", part.text, re.IGNORECASE):
        header.status = EntryStatus.expected
        return Part("", part.style)
    text, found = take_parts(part.text)
    header.study += found
    if has_goal_word(text):
        header.unread_goal = True
        if not org_score(text) and not has_degree(text):
            header.asides.append(text)
            return Part("", part.style)
    if text and DETAIL.match(text) and not org_score(text) and not has_degree(text):
        header.asides.append(text)
        text = ""
    return Part(text, part.style)


def _is_one_phrase(line: Line, pieces: list[Part]) -> bool:
    """Whether dashes on this line are punctuation and not separators between fields."""
    return (
        len(line.cells) == 1
        and len(pieces) > 1
        and len({p.style for p in pieces}) == 1
        and not re.search(r"[|•·]", line.text)
        and not any(is_place(p.text) or split_place(p.text)[1] for p in pieces)
    )


def _may_be_place(text: str) -> bool:
    return len(text.split()) <= 4 and text[:1].isupper() and not org_score(text) + title_score(text)


def _without(runs: tuple[Run, ...], start: int, end: int) -> tuple[Run, ...]:
    """Cuts a span measured on the cleaned text out of the runs."""
    kept: list[Run] = []
    at = 0
    for index, run in enumerate(runs):
        joined = clean("".join(r.text for r in runs[: index + 1]))
        text = joined[at:]
        a, b = max(start - at, 0), max(end - at, 0)
        kept.append(Run(text[:a] + text[b:], run.bold, run.italic, run.underline))
        at = len(joined)
    return tuple(kept)


def _parts(runs: tuple[Run, ...]) -> list[Part]:
    """Splits where the weight or slant changes and at separators."""
    spans: list[Part] = []
    for run in runs:
        style = (run.bold, run.italic)
        if spans and (spans[-1].style == style or not run.text.strip(_EDGES + "()")):
            spans[-1].text += run.text
        else:
            spans.append(Part(run.text, style))
    # A word broken across runs is one part: 'Fern' + 'hill' is not two fields.
    merged: list[Part] = []
    for span in spans:
        if merged and merged[-1].text[-1:].isalnum() and span.text[:1].isalnum():
            merged[-1].text += span.text
        else:
            merged.append(span)
    found: list[Part] = []
    for span in merged:
        for piece in _SPLIT.split(span.text):
            text = clean(piece).strip(_EDGES)
            if found:
                text = re.sub(r"^(?:at|with|for|@) ", "", text)  # 'Accountant at Moss and Rye'
            if text.strip("()[]. "):
                found.append(Part(_balanced(text), span.style))
    return found


def _balanced(text: str) -> str:
    """Drops the bracket left behind when a date in brackets is cut out."""
    text = re.sub(r"\(\s*\)", "", text).strip()
    if text.count("(") > text.count(")") and text.endswith("("):
        text = text[:-1]
    if text.count(")") > text.count("(") and text.startswith(")"):
        text = text[1:]
    return text.strip(_EDGES)


def _order(first: str, second: str) -> int:
    """Positive when the first text reads as the organization and the second as the title."""
    return org_score(first) - title_score(first) + title_score(second) - org_score(second)


def _split_one(text: str, category: EntryCategory) -> tuple[str, str, bool]:
    """(organization, title, guessed) from a single text."""
    pieces = text.split(", ")
    best: tuple[int, str, str] = (0, "", "")
    for cut in range(1, len(pieces)):
        a, b = ", ".join(pieces[:cut]), ", ".join(pieces[cut:])
        if title_score(a) and org_score(b) and _order(b, a) >= best[0]:
            best = (_order(b, a), b, a)  # the latest cut keeps the organization short
        elif org_score(a) and title_score(b) and _order(a, b) > best[0]:
            best = (_order(a, b), a, b)
    if best[0] > 0:
        return best[1], best[2], False
    at = re.fullmatch(r"(.+?) at (.+)", text)
    if at and title_score(at[1]):
        return at[2], at[1], False
    if category is EntryCategory.work and len(pieces) == 2 and not org_score(text):
        return pieces[1], pieces[0], True
    if category in (EntryCategory.work, EntryCategory.education, EntryCategory.volunteering):
        margin = org_score(text) - title_score(text)
        return (text, "", margin == 0) if margin >= 0 else ("", text, False)
    return "", text, False


def _entry(
    group: Group,
    header: Header,
    category: EntryCategory,
    margin: int,
    previous: Draft | None,
    join: Callable[[list[Line]], tuple[str, bool]],
) -> Draft:
    uncertain: set[str] = set()
    degree = category is EntryCategory.education
    organization = title = ""
    org_style = title_style = None
    parts, extra = header.parts, header.parts[2:]
    place = header.place
    if len(parts) == 1:
        only = parts[0]
        inherits = (
            previous is not None
            and previous.entry.bullets
            and previous.entry.content.organization
            and only.style == previous.title_style != previous.org_style
            and org_score(only.text) == 0
        )
        if inherits and previous is not None:
            # A second role under the same employer, printed without repeating its name.
            organization, title = previous.entry.content.organization, only.text
            place = place or previous.entry.content.location
            org_style, title_style = previous.org_style, only.style
            uncertain.add("organization")
        else:
            organization, title, guessed = _split_one(only.text, category)
            org_style = title_style = only.style
            if guessed:
                uncertain |= {"organization", "title"}
    elif parts and category is EntryCategory.project and not any(org_score(p.text) for p in parts):
        # 'Trail Finder | Python, Flask' names a project and its tools, not an employer.
        title, title_style, extra = parts[0].text, parts[0].style, parts[1:]
    elif degree and (pair := _school_and_degree(parts)):
        org, role = pair
        organization, title = org.text, role.text
        org_style, title_style = org.style, role.style
        extra = [p for p in parts if p is not org and p is not role]
    elif parts:
        lead = _order(parts[0].text, parts[1].text)
        if lead == 0:
            uncertain |= {"organization", "title"}
            lead = margin
        org, role = (parts[0], parts[1]) if lead >= 0 else (parts[1], parts[0])
        organization, title = org.text, role.text
        org_style, title_style = org.style, role.style
        if degree and not org_score(organization):
            uncertain.add("organization")
    details = [*(p.text for p in extra), *header.asides]
    if details:
        uncertain.add("details")
    study = list(header.study)
    for lines in [*header.details, *_paragraphs(group.trailing)]:
        text, guessed = join(lines)
        if degree:
            header.unread_goal |= has_goal_word(text) and not opens_with_part(text)
            text, found = read_line(text)
            study += found
        if text:
            details.append(text)
        if guessed:
            uncertain.add("details")
    if header.place_guess:
        uncertain.add("location")
    if header.date is None or header.date.guessed:
        uncertain.add("dates")
    elif not header.date.is_range and category in (EntryCategory.work, EntryCategory.volunteering):
        uncertain.add("dates")  # one date on a job could be its start or its end
    status = header.date.status if header.date else EntryStatus.not_stated
    if status is EntryStatus.not_stated:
        status = header.status
    if degree and status is EntryStatus.not_stated and _STUDYING.search(title):
        status = EntryStatus.expected
    if study:
        uncertain.add("study")
        if not title:
            uncertain.add("title")
    if header.unread_goal:
        uncertain |= {"dates", "status"}
    if status is not EntryStatus.not_stated:
        uncertain.add("status")
    bullets = []
    for _, lines in group.bullets:
        text, guessed = join(lines)
        bullets.append(text)
        if guessed:
            uncertain.add("bullets")
    return Draft(
        entry=ImportEntry(
            content=EntryContent(
                category=category,
                organization=organization,
                title=title,
                location=place,
                dates=header.date.dates if header.date else DateRange(),
                details=details,
                study=study,
                status=status,
            ),
            bullets=bullets,
            source_lines=sorted(group.used),
            uncertain_fields=sorted(uncertain),
        ),
        title_style=title_style,
        org_style=org_style,
        dropped_season=bool(header.date and header.date.season),
    )


def _school_and_degree(parts: list[Part]) -> tuple[Part, Part] | None:
    """The two fields when each names itself, whatever stands between them."""
    school = next((p for p in parts if org_score(p.text) > 0 and not has_degree(p.text)), None)
    title = next((p for p in parts if has_degree(p.text)), None)
    return (school, title) if school and title else None


def _paragraphs(lines: list[Line]) -> list[list[Line]]:
    found: list[list[Line]] = []
    for line in lines:
        if line.wrapped and found:
            found[-1].append(line)
        else:
            found.append([line])
    return found
