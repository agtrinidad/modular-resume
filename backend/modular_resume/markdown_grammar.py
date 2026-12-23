"""The `modular-resume/1` Markdown grammar, shared by the writer and the reader.

A document is a list of blocks. Each logical line is one of:

    # Name                          exactly one, always present
    > notice                        instructions for a language model; readers skip it
    ## Section title {#s-ab12}
    ### Title | Organization {#e-ab12}
    - bullet {#b-ab12}              '- text | origin' when the bullet names where it is from
    **Label:** one, two {#k-ab12}   a skill line; 'Skills: one, two' when it has no label
    Field: value                    only the names in PROFILE_FIELDS, ENTRY_FIELDS, LETTER_FIELDS
    Minor: text                     a part of a degree, one line each, in printed order. Any name in
                                    STUDY_FIELDS, 'Minor in progress: text' while it is under way,
                                    and 'Concentration: Track | text' when the user has another word
    Status: expected                or completed or not completed. Left out when nothing is stated
    ---                             the cover letter follows
    anything else                   a paragraph {#t-ab12}

Rules that keep it unambiguous:
- User text is escaped with CommonMark backslashes, so an unescaped mark is always grammar.
- `|`, `{#` and, inside skill lines, `,` separate only when unescaped.
- A paragraph that would read as 'Field: value' has its colon escaped.
- A line break inside text is a backslash at the end of the line. In headings and fields,
  and for spaces at the edge of a line, a numeric entity such as `&#10;` is used.
- An empty paragraph or list item is EMPTY.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Iterable
from typing import Literal, NamedTuple

from .schema import DateRange, EntryStatus, PartialDate, StudyKind, StudyPart

FORMAT = "modular-resume/1"
EMPTY = "<!-- empty -->"
LETTER_RULE = "---"
NOTICE = "> Keep the marker in braces at the end of each line, such as {#b-ab12}, so that edits can be matched."

PROFILE_FIELDS = ("Headline", "Email", "Phone", "Location", "Link")
_STUDY_NAMES = {kind: kind.value.capitalize() for kind in StudyKind} | {
    StudyKind.gpa: "GPA",
    StudyKind.other: "Other study",
}
# Name to (kind, in progress)
STUDY_FIELDS = {name: (kind, False) for kind, name in _STUDY_NAMES.items()} | {
    f"{name} in progress": (kind, True) for kind, name in _STUDY_NAMES.items()
}
ENTRY_FIELDS = (
    "Category", "Dates", "Status", "Unfinished wording", "Descriptor", "Location", "URL", "Scope",
    "Detail", *STUDY_FIELDS,
)  # fmt: skip
LETTER_FIELDS = ("Date", "To", "Salutation", "Closing")
SKILLS_FIELD = "Skills"
FIELDS = frozenset((*PROFILE_FIELDS, *ENTRY_FIELDS, *LETTER_FIELDS, SKILLS_FIELD))

AliasKind = Literal["s", "e", "b", "t", "k"]  # section, entry, bullet, text, skill

_FIELD = re.compile(rf"({'|'.join(sorted(FIELDS))}):(?: (.*))?", re.DOTALL)
_FIELD_LIKE = re.compile(rf"({'|'.join(sorted(FIELDS))}):(?=\s|$)")
_MARKER = re.compile(r"(?:^| )(?<!\\)\{#([sebtk]-[0-9a-z]+)\}$")
_SKILL = re.compile(r"\*\*((?:[^\\*]|\\.)*):\*\*(?: (.*))?", re.DOTALL)
_INLINE = re.compile(r"[\\`*_\[\]<>|~]|\{(?=#)|&(?=#|\w+;)|(?<!\S)#(?=#*(?:\s|$))")
_LINE_START = re.compile(r"(?=[#>+=-])|^\d{1,9}(?=[.)])")
_UNSAFE = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f\u2028\u2029]")
_PUNCTUATION = r"""[!"#$%&'()*+,\-./:;<=>?@\[\\\]^_`{|}~]"""
_ESCAPE = re.compile(rf"\\({_PUNCTUATION})|&#(\d+);")


# Writing


def escape(text: str) -> str:
    """For headings, fields and skill labels: one line, whatever the text holds."""
    text = _INLINE.sub(lambda m: "\\" + m.group(), text)
    return _edges(_controls(text).replace("\n", "&#10;"))


def escape_block(text: str, indent: str = "") -> str:
    """For paragraphs and bullets, which may hold line breaks."""
    body = text.rstrip("\n")
    lines = []
    for line in body.split("\n"):
        line = _INLINE.sub(lambda m: "\\" + m.group(), line)
        start = _LINE_START.match(line)
        if start:
            line = f"{line[: start.end()]}\\{line[start.end() :]}"
        lines.append(_edges(_controls(line)))
    lines[0] = (
        _FIELD_LIKE.sub(r"\1\:", lines[0], count=1) if _FIELD_LIKE.match(lines[0]) else lines[0]
    )
    # A backslash needs a following line, so breaks at the very end are entities.
    return f"\\\n{indent}".join(lines) + "&#10;" * (len(text) - len(body))


def escape_item(text: str) -> str:
    return escape(text).replace(",", "\\,") if text else EMPTY


def _controls(text: str) -> str:
    return _UNSAFE.sub(lambda m: f"&#{ord(m.group())};", text)


def _edges(line: str) -> str:
    """Markdown drops spaces at the edges of a line, so write those as entities."""
    inner = line.strip()
    if inner == line:
        return line
    lead = line[: len(line) - len(line.lstrip())] if inner else line
    trail = line[len(lead) + len(inner) :]

    def coded(space: str) -> str:
        return "".join(f"&#{ord(c)};" for c in space)

    return coded(lead) + inner + coded(trail)


def field(name: str, value: str) -> str:
    return f"{name}: {value}" if value else f"{name}:"


def study_name(part: StudyPart) -> str:
    return _STUDY_NAMES[part.kind] + (" in progress" if part.in_progress else "")


def study_line(part: StudyPart) -> str:
    label = f"{escape(part.label)} | " if part.label else ""
    return field(study_name(part), (label + escape(part.text)).rstrip())


def heading(level: int, *parts: str) -> str:
    """Parts are already escaped. An empty second part leaves out the bar."""
    text = parts[0]
    if len(parts) > 1 and parts[1]:
        text = f"{text} | {parts[1]}".strip()
    return f"{'#' * level} {text}".rstrip()


def skill_line(label: str, items: list[str]) -> str:
    listed = ", ".join(map(escape_item, items))
    lead = f"**{escape(label)}:**" if label else f"{SKILLS_FIELD}:"
    return f"{lead} {listed}".rstrip()


def with_marker(line: str, alias: str | None) -> str:
    return f"{line} {{#{alias}}}" if alias else line


def show_dates(dates: DateRange) -> str:
    """'2023-06 to present', '2021 to 2023', 'from 2021', '2023-05' (an end only) or 'present'."""
    start, end = _show(dates.start), "present" if dates.present else _show(dates.end)
    if start:
        return f"{start} to {end}" if end else f"from {start}"
    return end


def _show(date: PartialDate | None) -> str:
    if date is None:
        return ""
    return f"{date.year:04}" + (f"-{date.month:02}" if date.month else "")


# Reading


class Block(NamedTuple):
    """One logical line. `value` is still escaped; use `unescape` or a `split_` helper."""

    kind: Literal["h1", "h2", "h3", "bullet", "skill", "field", "rule", "notice", "text"]
    value: str
    name: str = ""  # the field name, or the escaped skill label
    alias: str = ""


def unescape(text: str) -> str:
    text = re.sub(r"\\\n *", "\n", text)
    return _ESCAPE.sub(lambda m: m[1] or _character(m), text)


def _character(entity: re.Match[str]) -> str:
    """Numbers that name no character, or half of one, stay as they were typed."""
    code = int(entity[2]) if len(entity[2]) < 9 else -1
    if not 0 <= code <= 0x10FFFF or 0xD800 <= code <= 0xDFFF:
        return entity.group()
    return chr(code)


def read_block(line: str) -> Block:
    """Classifies one logical line, as `logical_lines` returns them."""
    if line.startswith(">"):
        return Block("notice", line[1:].strip())
    if line == LETTER_RULE:
        return Block("rule", "")
    alias = ""
    marker = _MARKER.search(line)
    if marker:
        alias, line = marker[1], line[: marker.start()]
    for mark, kind in _LEADS:
        if line == mark or line.startswith(mark + " "):
            value = line[len(mark) + 1 :]
            return Block(kind, "" if value == EMPTY else value, alias=alias)
    skill = _SKILL.fullmatch(line)
    if skill:
        return Block("skill", skill[2] or "", skill[1], alias)
    named = _FIELD.fullmatch(line)
    if named and named[1] == SKILLS_FIELD:
        return Block("skill", named[2] or "", "", alias)
    if named:
        return Block("field", named[2] or "", named[1], alias)
    return Block("text", "" if line == EMPTY else line, alias=alias)


_LEADS: tuple[tuple[str, Literal["h1", "h2", "h3", "bullet"]], ...] = (
    ("###", "h3"),
    ("##", "h2"),
    ("#", "h1"),
    ("-", "bullet"),
)


def logical_lines(body: str) -> list[str]:
    """Lines of the text after the front matter, with escaped line breaks kept inside."""
    found: list[list[str]] = []
    joined = False
    for line in body.split("\n"):
        if joined:
            found[-1].append(line)
        elif line.strip():
            found.append([line])
        else:
            continue
        joined = _breaks(line)
    return ["\n".join(lines) for lines in found]


def _breaks(line: str) -> bool:
    """Ends in an unescaped backslash, which is a line break inside the text."""
    return (len(line) - len(line.rstrip("\\"))) % 2 == 1


def split_unescaped(text: str, mark: str) -> list[str]:
    """Splits at a one-character mark, skipping escaped ones."""
    parts, current, skip = [], "", False
    for c in text:
        if c == mark and not skip:
            parts.append(current)
            current = ""
            continue
        current += c
        skip = c == "\\" and not skip
    return [*parts, current]


def split_pair(value: str) -> tuple[str, str]:
    """(title, organization) of an entry, (label, address) of a link, (text, origin) of a bullet."""
    first, *rest = split_unescaped(value, "|")
    first = first.strip(" ")
    second = unescape(rest[0].strip(" ")) if rest else ""
    return "" if first == EMPTY else unescape(first), second


def read_study(name: str, value: str) -> StudyPart:
    """`name` is one of STUDY_FIELDS. The part gets a new id."""
    kind, in_progress = STUDY_FIELDS[name]
    first, *rest = split_unescaped(value, "|")
    label = unescape(first.strip(" ")) if rest else ""
    # Only the first bar counts, so one that lost its escape stays in the text.
    text = unescape("|".join(rest).strip(" ") if rest else value)
    return StudyPart(kind=kind, label=label, text=text, in_progress=in_progress)


def show_status(status: EntryStatus) -> str:
    return status.value.replace("_", " ")


def read_status(value: str) -> EntryStatus:
    """Raises ValueError for a word that is not a status."""
    return EntryStatus(value.strip().casefold().replace(" ", "_"))


def split_skill_items(value: str) -> list[str]:
    if not value:
        return []
    items = [x.strip(" ") for x in split_unescaped(value, ",")]
    return ["" if x == EMPTY else unescape(x) for x in items]


def read_dates(value: str) -> DateRange:
    """Raises ValueError when the text is not in the form `show_dates` writes."""
    if not value:
        return DateRange()
    start, _, end = value.partition(" to ")
    if value.startswith("from "):
        return DateRange(start=_read(value[5:]))
    if not end:
        start, end = "", value
    present = end == "present"
    return DateRange(
        start=_read(start) if start else None, end=None if present else _read(end), present=present
    )


def _read(text: str) -> PartialDate:
    found = re.fullmatch(r"(\d{4})(?:-(\d{2}))?", text.strip())
    if found is None:
        raise ValueError(f"'{text}' is not a date such as 2024-06 or 2024")
    return PartialDate(year=int(found[1]), month=int(found[2]) if found[2] else None)


# Reading text that people or language models have changed


class Passage(NamedTuple):
    """One logical line of a changed text. The text is still escaped, without its markers."""

    kind: Literal["heading", "bullet", "skill", "field", "quote", "rule", "text"]
    value: str  # without the mark in front
    whole: str  # with it, for text that only looks like grammar because it lost an escape
    raw: str  # with the markers too
    level: int = 0
    name: str = ""  # the field name, or the escaped skill label
    markers: tuple[str, ...] = ()
    lines: tuple[int, ...] = ()


_ANY_MARKER = re.compile(r" ?(\\?)\{#([^\s{}\\]{1,40})\\?\} ?")
_ONLY_MARKER = re.compile(r"\\?\{#[^\s{}\\]{1,40}\}")
_ENDS_IN_MARKER = re.compile(r"(?<!\\)\{#[^\s{}\\]{1,40}\}$")
_LOOSE_SKILL = re.compile(r"\*\*((?:[^\\*]|\\.)+?)(?::\*\*|\*\*:)(?:\s+(.*))?", re.DOTALL)
_RULE = re.compile(r"([-*_])(?: ?\1){2,}")
_HEADING = re.compile(r"(#{1,6})(?:\s+(.*))?", re.DOTALL)
_GLYPH = re.compile(r"[\u2022\u25e6\u25aa\u2023]\s+")  # the writer leaves these unescaped
_BULLET = re.compile(r"(?:[-*+]|\d{1,3}[.)])(?:\s+(.*))?", re.DOTALL)
_STARTS = re.compile(
    rf"#{{1,6}}(?:\s|$)|[-*+\u2022\u25e6\u25aa\u2023](?:\s|$)|\d{{1,3}}[.)]\s|>|\{{#"
    rf"|\*\*(?:[^\\*]|\\.)+?(?::\*\*|\*\*:)|(?:{'|'.join(sorted(FIELDS))}):(?:\s|$)"
)
# After an escaped line break only these end the text: the writer escapes them there.
_STARTS_ANYWAY = re.compile(r"#{1,6}(?:\s|$)|[-*+](?:\s|$)|>")
_STRONG = re.compile(r"\\.|\*\*|__", re.DOTALL)


def read_passages(lines: Iterable[tuple[int, str]], known: Collection[str] = ()) -> list[Passage]:
    """Groups numbered lines, rejoining wrapped text and accepting other Markdown styles.

    Reads what `escape` and its relatives wrote without loss. `known` holds markers to accept
    even when their braces were escaped.
    """
    groups: list[tuple[list[str], list[int]]] = []
    is_open = joined = False
    for number, line in lines:
        line = line.strip()
        if not line:
            is_open = joined = False
            continue
        if joined and not _STARTS_ANYWAY.match(line):
            groups[-1][0].append("\n" + line)
            groups[-1][1].append(number)
        elif is_open and _continues(line, groups):
            groups[-1][0].append(" " + line.removeprefix(">").lstrip())
            groups[-1][1].append(number)
        else:
            groups.append(([line], [number]))
        joined = _breaks(line)
        first = groups[-1][0][0]
        is_open = not (
            _ENDS_IN_MARKER.search(line[-50:]) or first.startswith("#") or _RULE.fullmatch(first)
        ) or (first.startswith("#") and len(groups[-1][0]) == 1 and "{#" not in line)
    passages = [_passage("".join(parts), numbers, known) for parts, numbers in groups]
    return _attach([p for p in passages if p.whole or p.markers])


def _continues(line: str, groups: list[tuple[list[str], list[int]]]) -> bool:
    if _ONLY_MARKER.fullmatch(line):
        # A marker above a line belongs to that line, so the next marker starts another one.
        return len(groups) < 2 or not _ONLY_MARKER.fullmatch("".join(groups[-2][0][:2]))
    if groups[-1][0][0].startswith(("#", ">")):
        return line.startswith(">") and groups[-1][0][0].startswith(">")
    return not (_STARTS.match(line) or _RULE.fullmatch(line))


def _passage(raw: str, numbers: list[int], known: Collection[str]) -> Passage:
    markers: list[str] = []

    def take(m: re.Match[str]) -> str:
        if m[1] and m[2] not in known:
            return m.group()
        markers.append(m[2])
        return " "

    whole = _ANY_MARKER.sub(take, raw).strip()
    if _breaks(whole):
        whole = whole[:-1].rstrip()
    found = tuple(dict.fromkeys(markers))
    lines = tuple(numbers)

    def make(kind: _PassageKind, value: str | None, level: int = 0, name: str = "") -> Passage:
        value = (value or "").strip()
        # In a skill line the same comment is one empty item, not an empty list.
        value = "" if value == EMPTY and kind != "skill" else value
        return Passage(kind, value, whole, raw, level, name, found, lines)

    if whole.startswith(">"):
        return make("quote", whole[1:])
    if _RULE.fullmatch(whole):
        return make("rule", "")
    if m := _HEADING.fullmatch(whole):
        return make("heading", m[2], level=len(m[1]))
    if m := _LOOSE_SKILL.fullmatch(whole):
        return make("skill", m[2], name=m[1])
    if m := _BULLET.fullmatch(whole):
        return make("bullet", m[1])
    if found and found[0].startswith("b") and _GLYPH.match(whole):
        return make("bullet", _GLYPH.sub("", whole))
    if m := _FIELD.fullmatch(whole):
        return make("skill", m[2]) if m[1] == SKILLS_FIELD else make("field", m[2], name=m[1])
    return make("text", whole)


_PassageKind = Literal["heading", "bullet", "skill", "field", "quote", "rule", "text"]


def _attach(passages: list[Passage]) -> list[Passage]:
    """Gives a marker on a line of its own to the line above it, or else to the one below."""
    found: list[Passage] = []
    waiting: Passage | None = None
    for p in passages:
        if waiting is not None:
            if _fits(waiting, p):
                p = _joined(waiting, p)
            else:
                found.append(waiting)
            waiting = None
        if p.markers and not p.whole:
            if found and _fits(p, found[-1]):
                found[-1] = _joined(found[-1], p)
            else:
                waiting = p
            continue
        found.append(p)
    return [*found, waiting] if waiting else found


def _fits(marker: Passage, p: Passage) -> bool:
    if p.markers:
        return False
    if marker.markers[0][:1] in ("s", "e"):
        return p.kind == "heading" and p.level > 1
    return p.kind in ("bullet", "skill", "text")


def _joined(first: Passage, second: Passage) -> Passage:
    text = first if first.whole else second
    return text._replace(
        markers=first.markers + second.markers,
        raw=f"{first.raw} {second.raw}",
        lines=first.lines + second.lines,
    )


def without_glyph(text: str) -> str:
    """'\u2022 text' may be a restyled bullet or a paragraph that starts that way."""
    return _GLYPH.sub("", text, count=1) if _GLYPH.match(text) else text


def as_field(p: Passage) -> Passage | None:
    """The field in '**Dates:** 2021' or '- Dates: 2021', which are common restylings."""
    if p.kind == "bullet":
        p = _passage(p.value, list(p.lines), ())
    if p.kind == "skill" and unescape(p.name) in FIELDS:
        return p._replace(kind="field", name=unescape(p.name))
    return p if p.kind == "field" else None


def drop_strong(text: str) -> str:
    """Removes ** and __ around emphasized words, from text that is still escaped."""
    cut: list[int] = []
    opened: dict[str, int] = {}
    for m in _STRONG.finditer(text):
        mark = m.group()
        if mark.startswith("\\"):
            continue
        before, after = text[m.start() - 1 : m.start()], text[m.end() : m.end() + 1]
        inside = mark == "__"  # snake__case is a name, not emphasis
        closes = bool(before) and not before.isspace() and not (inside and after.isalnum())
        opens = bool(after) and not after.isspace() and not (inside and before.isalnum())
        if closes and mark in opened and opened[mark] + 2 < m.start():
            cut += [opened.pop(mark), m.start()]
        elif opens:
            opened[mark] = m.start()
    if not cut:
        return text
    pieces, last = [], 0
    for at in sorted(cut):
        pieces.append(text[last:at])
        last = at + 2
    return "".join([*pieces, text[last:]])


def plain(text: str) -> str:
    """The words of a passage, without escapes and added emphasis."""
    return unescape(drop_strong(text))


_SCHEME = re.compile(r"([A-Za-z][A-Za-z0-9+.-]*):(?!\d)")  # 'localhost:8000' has a port


def has_safe_scheme(address: str) -> bool:
    """Links may use http, https or mailto, or leave the scheme out."""
    scheme = _SCHEME.match(address.strip())
    return scheme is None or scheme[1].casefold() in ("http", "https", "mailto")


def front_matter(lines: list[str]) -> tuple[str | None, set[int]]:
    """(export id, indexes of the lines to skip). Models often lose part of these lines."""
    export_id, skip = None, set()
    for i, line in enumerate(lines):
        line = line.strip()
        if _HEADING.match(line):
            break
        named = re.fullmatch(r"export:\s*[\"']?([\w-]{1,64})[\"']?", line)
        if named or re.fullmatch(r"format:\s*[\"']?modular-resume/\S{1,10}", line):
            export_id = named[1] if named and export_id is None else export_id
            skip.add(i)
            skip |= {j for j in (i - 1, i + 1) if 0 <= j < len(lines) and _is_fence(lines[j])}
    return export_id, skip


def _is_fence(line: str) -> bool:
    return bool(_RULE.fullmatch(line.strip()))
