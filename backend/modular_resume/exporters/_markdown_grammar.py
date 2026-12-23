"""The `modular-resume/1` Markdown grammar, shared by the writer and the reader.

A document is a list of blocks. Each logical line is one of:

    # Name                          exactly one, always present
    > notice                        instructions for a language model; readers skip it
    ## Section title {#s-ab12}
    ### Title | Organization {#e-ab12}
    - bullet {#b-ab12}              '- text | origin' when the bullet names where it is from
    **Label:** one, two {#k-ab12}   a skill line; 'Skills: one, two' when it has no label
    Field: value                    only the names in PROFILE_FIELDS, ENTRY_FIELDS, LETTER_FIELDS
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

import html
import re
from typing import Literal, NamedTuple

from ..schema import DateRange, PartialDate

FORMAT = "modular-resume/1"
EMPTY = "<!-- empty -->"
LETTER_RULE = "---"
NOTICE = "> Keep the marker in braces at the end of each line, such as {#b-ab12}, so that edits can be matched."

PROFILE_FIELDS = ("Headline", "Email", "Phone", "Location", "Link")
ENTRY_FIELDS = ("Category", "Dates", "Descriptor", "Location", "URL", "Scope", "Detail")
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
    return _ESCAPE.sub(lambda m: m[1] or html.unescape(chr(int(m[2]))), text)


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
    found: list[str] = []
    joined = False
    for line in body.split("\n"):
        if joined:
            found[-1] += "\n" + line
        elif line.strip():
            found.append(line)
        else:
            continue
        slashes = len(line) - len(line.rstrip("\\"))
        joined = slashes % 2 == 1
    return found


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
