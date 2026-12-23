"""Turns lines with layout cues into an ImportDraft.

Every source line ends up in exactly one place: in the `source_lines` of whatever used it,
or in `unassigned`. `check_draft` enforces that, and `_demote` moves a line to `unassigned`
when part of its text did not reach any field.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Literal

from ..schema import (
    EntryCategory,
    EntryStatus,
    ImportDraft,
    ImportSection,
    Link,
    ProfileContent,
    SectionKind,
    SkillContent,
    SourceLine,
)
from ._dates import find_date
from ._entries import (
    LONGEST_HEADER,
    Joined,
    category_for,
    group_lines,
    line_date,
    parse_section,
)
from ._fields import (
    CONTACT_LABEL,
    EMAIL,
    PHONE,
    URL,
    heading_role,
    is_known_heading,
    is_place,
    is_remote,
    join_places,
    split_place,
)
from ._lines import Line, clean
from ._study import source_words

_PROSE = 80  # longer lines above the first heading are a summary, not a headline


@dataclass
class _Section:
    title: str
    role: str
    heading: Line | None
    lines: list[Line] = field(default_factory=list)


def build_draft(
    lines: list[Line],
    *,
    filename: str,
    format: Literal["pdf", "docx"],
    warnings: list[str],
) -> ImportDraft:
    lines = [x for x in lines if x.text]
    for number, line in enumerate(lines, 1):
        line.number = number
    live = [x for x in lines if not x.skip]
    headings = _find_headings(live)
    preamble, sections = _split_sections(live, headings)

    words = Counter(w.lower() for x in lines for w in re.findall(r"[\w-]+", x.text))
    joiner = _Joiner(words)
    draft = ImportDraft(
        filename=filename,
        format=format,
        source=[SourceLine(number=x.number, text=x.source_text, page=x.page) for x in lines],
        profile=ProfileContent(name=""),
        warnings=warnings,
    )
    contact = [x for s in sections if s.role == "contact" for x in s.lines]
    prose = _read_profile(draft, preamble, contact)
    for s in sections:
        if s.role == "contact" and s.heading:
            draft.profile_source_lines.append(s.heading.number)
    if prose:
        texts, used = _texts(_logical(prose), joiner)
        draft.sections.append(
            ImportSection(title="", kind=SectionKind.text, texts=texts, source_lines=used)
        )
        draft.warnings.append(
            "The text above the first heading was imported without a section title"
        )
    for section in sections:
        if section.role != "contact":
            draft.sections.append(_read_section(section, joiner, draft.warnings))
    if not sections:
        draft.warnings.append(
            "No section headings were found. Sort the lines yourself, or give each section a "
            "heading such as Experience or Education and import again"
        )
    draft.profile_source_lines.sort()
    _demote(draft, {x.number: x for x in lines})
    check_draft(draft)
    return draft


# Headings


def _find_headings(lines: list[Line]) -> set[int]:
    def possible(x: Line) -> bool:
        text = x.text.rstrip(":")
        return (
            not x.bullet
            and len([c for c in x.cells if c.text]) == 1
            and len(text) <= 50
            and len(text.split()) <= 7
            and not re.search(r"[@\d|]|[.,;]$", text)
            and any(c.isalpha() for c in text)
        )

    candidates = [x for x in lines if possible(x)]
    known = [x for x in candidates if is_known_heading(x.text)]
    sizes = Counter[float]()
    for x in lines:
        sizes[round(x.size * 2) / 2] += len(x.text)
    body = sizes.most_common(1)[0][0] if sizes else 0

    def stands_out(x: Line) -> bool:
        size, _, caps, underlined, styled = x.signature
        return caps or underlined or styled or size > body

    common = Counter(x.signature for x in known).most_common(1)
    if not common:
        first_name = max(candidates, key=lambda x: x.size, default=None)
        return {
            x.number for x in candidates if x is not first_name and stands_out(x) and x.style[0]
        }
    usual, count = common[0]
    chosen = set()
    for x in candidates:
        same = (*x.signature[:3], x.heading) == (*usual[:3], usual[4])
        if is_known_heading(x.text):
            # A bold 'Languages' under a larger 'SKILLS' is a label, not a section.
            keep = same or count < 2 or (stands_out(x) and x.signature[0] >= usual[0])
        else:
            keep = same and stands_out(x)
        if keep:
            chosen.add(x.number)
    return chosen


def _split_sections(lines: list[Line], headings: set[int]) -> tuple[list[Line], list[_Section]]:
    preamble: list[Line] = []
    sections: list[_Section] = []
    largest = max((x.size for x in lines if x.number not in headings), default=0)
    in_preamble = True
    for line in lines:
        if line.number in headings:
            title = line.text.rstrip(":").strip()
            sections.append(_Section(title, heading_role(title), line))
            in_preamble = False
            continue
        if line.stream_start and line.size == largest and line.page in (1, None):
            # Beside a sidebar, the name can open the second column.
            in_preamble = in_preamble or not any(x.size == largest for x in preamble)
        if in_preamble:
            preamble.append(line)
        else:
            sections[-1].lines.append(line)
    return preamble, sections


# Profile


def _read_profile(draft: ImportDraft, preamble: list[Line], contact: list[Line]) -> list[Line]:
    """Fills the profile and returns prose lines that belong to an untitled summary."""
    profile, used, uncertain = (
        draft.profile,
        draft.profile_source_lines,
        draft.uncertain_profile_fields,
    )
    named = [x for x in preamble if _may_be_name(x.cells[0].text)]
    name_line = max(named, key=lambda x: x.size, default=None)
    prose: list[Line] = []
    named_until = -1
    if name_line is None:
        uncertain.append("name")
        draft.warnings.append("No name was found at the top of the file")
    elif not any(x.size < name_line.size for x in preamble + contact):
        uncertain.append("name")
    for line in [*preamble, *contact]:
        cells = [c.text for c in line.cells]
        if line is name_line:
            profile.name = cells.pop(0)
            used.append(line.number)
            named_until = line.number
            if not cells:
                continue
        text = "  ".join(cells)
        if line.number == named_until + 1 and name_line and _continues_name(name_line, line):
            profile.name += f" {text}"
            used.append(line.number)
            continue
        if len(text) > _PROSE and not EMAIL.search(text) and not URL.search(text):
            prose.append(line)
            continue
        if prose and line.wrapped and prose[-1].number == line.number - 1:
            prose.append(line)
            continue
        used.append(line.number)
        _read_contact(line, cells, profile, uncertain)
    return prose


def _continues_name(name: Line, line: Line) -> bool:
    """A large name can wrap when contact details share its line."""
    return line.size == name.size > 13 and len(line.cells) == 1 and _may_be_name(line.text)


def _may_be_name(text: str) -> bool:
    return (
        0 < len(text.split()) <= 6
        and not re.search(r"[\d@|:/]", text)
        and not is_place(text)
        and not is_known_heading(text)
    )


def _read_contact(
    line: Line, cells: list[str], profile: ProfileContent, uncertain: list[str]
) -> None:
    text = " | ".join(cells)
    for label, url in line.links:
        address = url.removeprefix("mailto:").split("?")[0]
        if url.startswith("mailto:"):
            profile.email = profile.email or address
        elif url.startswith(("http://", "https://")) and label and label in text:
            _add_link(profile, label, url)
            text = text.replace(label, " | ", 1)
    for found in EMAIL.findall(text):
        if not profile.email:
            profile.email = found
        if profile.email == found:
            text = text.replace(found, " | ", 1)
    for found in URL.findall(text):
        found = found.rstrip(".,)")
        _add_link(profile, found, found)
        text = text.replace(found, " | ", 1)
    phone = PHONE.search(text)
    if phone and not profile.phone:
        profile.phone = phone.group().strip()
        text = text.replace(phone.group(), " | ", 1)
    for piece in re.split(r"[|•·◦⋅;]|\s{2,}", CONTACT_LABEL.sub(" ", text)):
        piece = piece.strip(" ,\u2013\u2014-")
        if not piece or is_known_heading(piece):
            continue
        rest, place = split_place(piece)
        if place and not profile.location:
            profile.location = place
        elif is_remote(piece) and profile.location:
            profile.location = join_places(profile.location, place, text)
        elif (
            not profile.headline and line.number and len(piece.split()) <= 12 and not rest.isdigit()
        ):
            profile.headline = piece
            uncertain.append("headline")


def _add_link(profile: ProfileContent, label: str, url: str) -> None:
    full = url if url.lower().startswith(("http://", "https://")) else f"https://{url}"
    if all(link.url != full for link in profile.links):
        profile.links.append(Link(label=label, url=full))


# Sections


class _Joiner:
    """Rejoins wrapped lines, deciding whether a hyphen at the end belongs to the word."""

    def __init__(self, words: Counter[str]) -> None:
        self.words = words

    def __call__(self, lines: list[Line]) -> tuple[str, bool]:
        text, guessed = lines[0].text, False
        for line in lines[1:]:
            nxt = line.text
            half = re.search(r"([\w-]*[^\W\d_])[-\u2010]$", text)
            if half and nxt[:1].islower():
                other = re.match(r"\w+", nxt)
                assert other  # noqa: S101  nxt starts with a letter
                keep, sure = self._keeps_hyphen(half[1].lower(), other.group().lower())
                guessed = guessed or not sure
                text = (text if keep else text[:-1]) + nxt
            elif half and nxt[:1].isalnum():
                text += nxt
            else:
                text = f"{text} {nxt}"
        return text, guessed

    def _keeps_hyphen(self, a: str, b: str) -> tuple[bool, bool]:
        """(keep, whether this document or the dictionary settles it)"""
        if self.words[f"{a}-{b}"]:
            return True, True
        if self.words[a + b] or _is_word(a + b):
            return False, True
        return True, False


def _is_word(word: str) -> bool:
    global _speller
    if _speller is None:
        from spellchecker import SpellChecker

        _speller = SpellChecker()
    return bool(_speller.known([word]))  # type: ignore[attr-defined]


_speller: object | None = None  # loading the dictionary takes a moment, so wait until needed


def _logical(lines: list[Line]) -> list[Joined]:
    """Rejoins wrapped bullets and paragraphs."""
    found: list[list[Line]] = []
    for line in lines:
        if found and not line.bullet and _continues(found[-1], line):
            found[-1].append(line)
        else:
            found.append([line])
    return [(" ".join(x.text for x in group), group) for group in found]


def _continues(group: list[Line], line: Line) -> bool:
    above = group[-1]
    if line.break_before or len(line.cells) > 1:
        return False
    if group[0].bullet:
        return line.hanging or (line.wrapped and line.style == above.style)
    # A date inside a full line of prose does not end the paragraph.
    prose = len(above.text) > LONGEST_HEADER and len(above.cells) == 1
    return line.wrapped and line.style == above.style and (prose or line_date(above) is None)


def _read_section(section: _Section, joiner: _Joiner, warnings: list[str]) -> ImportSection:
    items = _logical(section.lines)
    result = ImportSection(title=section.title, kind=_kind(section, items))
    if section.heading:
        result.source_lines.append(section.heading.number)
    if result.kind is SectionKind.entries:
        groups, _ = group_lines(items, category_for(section.title))
        for draft in parse_section(section.title, groups, joiner):
            result.entries.append(draft.entry)
            if draft.dropped_season:
                name = draft.entry.content.title or draft.entry.content.organization
                warnings.append(f"Only the year was kept from the season in the dates of '{name}'")
    elif result.kind is SectionKind.skills:
        result.skills = _skills(items, joiner)
        result.source_lines += [x.number for _, ls in items for x in ls]
    else:
        texts, used = _texts(items, joiner)
        result.texts = texts
        result.source_lines += used
    return result


def _kind(section: _Section, items: list[Joined]) -> SectionKind:
    first = [lines[0] for _, lines in items]
    bulleted = [x for x in first if x.bullet]
    all_bullets = bool(first) and len(bulleted) == len(first)
    loose = SectionKind.bullets if all_bullets else SectionKind.text
    if section.role == "text":
        return loose
    if section.role == "skills":
        return SectionKind.skills
    if section.role == "entries":
        if all_bullets:
            return SectionKind.bullets
        paragraphs = not bulleted and all(
            len(text) > LONGEST_HEADER and len(lines[0].cells) == 1 for text, lines in items
        )
        return SectionKind.text if items and paragraphs else SectionKind.entries
    # Awards or an unfamiliar title: entries only when set out like entries.
    if all_bullets:
        return SectionKind.bullets
    set_apart = any(len(x.cells) > 1 and line_date(x) for x in first)
    headed = bool(bulleted) and bool(first) and not first[0].bullet
    if set_apart or headed:
        return SectionKind.entries
    if section.role == "unknown":
        if any((d := line_date(x)) and d[1].is_range for x in first):
            return SectionKind.entries
        if first and all(re.match(r"[^:,;]{1,40}:\s+\S.*,", x.text) for x in first):
            return SectionKind.skills
    return SectionKind.text


def _texts(items: list[Joined], joiner: _Joiner) -> tuple[list[str], list[int]]:
    texts = [joiner(lines)[0] for _, lines in items]
    return texts, [x.number for _, lines in items for x in lines]


def _skills(items: list[Joined], joiner: _Joiner) -> list[SkillContent]:
    found: list[SkillContent] = []
    pending = open_list = False  # a label alone on its line; a list printed one per line
    for _, lines in items:
        first = lines[0]
        label, text = _skill_label(first, joiner(lines)[0])
        if label:
            found.append(SkillContent(label=label, items=split_items(text)))
            pending, open_list = not text, not text
            continue
        single = len(split_items(text)) == 1
        if pending or (single and open_list and found):
            found[-1].items += split_items(text)
            pending = False
        else:
            found.append(SkillContent(items=split_items(text)))
            open_list = single
    return found


def _skill_label(line: Line, text: str) -> tuple[str, str]:
    if len(line.cells) > 1:
        label = line.cells[0].text
        return label.rstrip(": "), text[len(label) :].strip(" :")
    lead = ""
    for run in line.runs:
        if not run.bold:
            break
        lead += run.text
    lead = clean(lead)
    if lead and text.startswith(lead) and "," not in lead:
        return lead.rstrip(": "), text[len(lead) :].strip(" :\u2013\u2014-")
    named = re.match(r"([^:,;()]{1,40}):\s+(.+)", text)
    if named:
        return named[1].strip(), named[2]
    return "", text


def split_items(text: str) -> list[str]:
    """Splits a list at commas, leaving 'Excel (pivot tables, macros)' whole."""
    outside = re.sub(r"\([^)]*\)", "", text)
    marks = ";" if ";" in outside else "|•·" if re.search("[|•·]", outside) else ","
    items, depth, current = [], 0, ""
    for c in text:
        depth += (c == "(") - (c == ")")
        if c in marks and depth <= 0:
            items.append(current)
            current = ""
        else:
            current += c
    return [x for x in (i.strip() for i in [*items, current]) if x]


# The promise: nothing disappears without being listed


_JOINING = {"at", "with", "for", "@"}  # dropped between a title and an employer


def _letters(text: str) -> str:
    return "".join(c for c in text if c.isalnum()).casefold()


def _demote(draft: ImportDraft, lines: dict[int, Line]) -> None:
    """Lists a line as unassigned when some of its words are missing from its owner."""

    def survives(number: int, content: str, dated: bool, degree: bool = False) -> bool:
        line = lines[number]
        for cell in line.cells:
            text = cell.text
            found = find_date(text, degree=degree) if dated else None
            if found:
                text = text[: found.start] + " " + text[found.end :]
            if any(_letters(w) not in content for w in text.split() if w not in _JOINING):
                return False
        return True

    p = draft.profile
    held = [
        p.name,
        p.headline,
        p.email,
        p.phone,
        p.location,
        *(f"{x.label} {x.url}" for x in p.links),
    ]
    held.append("contact information details personal email phone mobile cell tel telephone address "
                "location linkedin github website portfolio web")  # fmt: skip
    content = _letters("\n".join(held))
    draft.profile_source_lines = [
        n for n in draft.profile_source_lines if survives(n, content, False)
    ]
    for section in draft.sections:
        own = [section.title, *section.texts]
        own += [f"{s.label} {' '.join(s.items)}" for s in section.skills]
        content = _letters("\n".join(own))
        section.source_lines = [n for n in section.source_lines if survives(n, content, False)]
        for entry in section.entries:
            c = entry.content
            content = _letters(
                "\n".join(
                    [c.organization, c.title, c.location, *c.details, *entry.bullets]
                    + [source_words(p) for p in c.study]
                    + ["in progress" if c.status is EntryStatus.expected else ""]
                )
            )
            has_dates = c.dates.present or c.dates.start is not None or c.dates.end is not None
            degree = c.category is EntryCategory.education
            entry.source_lines = [
                n for n in entry.source_lines if survives(n, content, has_dates, degree)
            ]
    used = assigned_lines(draft)
    draft.unassigned = [n for n in sorted(lines) if n not in used]


def assigned_lines(draft: ImportDraft) -> set[int]:
    used = set(draft.profile_source_lines)
    for section in draft.sections:
        used.update(section.source_lines)
        for entry in section.entries:
            used.update(entry.source_lines)
    return used


def check_draft(draft: ImportDraft) -> None:
    """Every source line is used or listed as unassigned, never both and never neither."""
    used, listed = assigned_lines(draft), set(draft.unassigned)
    every = {x.number for x in draft.source}
    if used | listed != every or used & listed or len(every) != len(draft.source):
        raise AssertionError(f"Import lost track of lines {sorted(every ^ (used | listed))}")
