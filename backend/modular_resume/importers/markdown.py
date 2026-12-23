"""Reads Markdown: this app's own format without loss, and other files by their layout."""

from __future__ import annotations

import codecs
import re
from collections.abc import Iterator

from .. import markdown_grammar as g
from ..interfaces import InvalidInputError
from ..schema import (
    EntryCategory,
    EntryContent,
    ImportDraft,
    ImportEntry,
    ImportSection,
    Link,
    ProfileContent,
    SectionKind,
    SkillContent,
    SourceLine,
)
from ._fields import heading_role, is_known_heading
from ._lines import Cell, Line, Run, clean
from ._structure import build_draft, check_draft

MAX_CHARACTERS = 1_000_000
MAX_LINE = 10_000  # the time to read a line can grow with the square of its length
MAX_LINES = 5000  # for files in no known format, where each line is weighed against others


class MarkdownImporter:
    format = "markdown"
    extensions = (".md", ".markdown")

    def parse(self, filename: str, data: bytes) -> ImportDraft:
        lines = _decode(data).split("\n")
        _, skip = g.front_matter(lines)
        if any(lines[i].strip().startswith("format:") for i in skip):
            return _OwnFormat(filename, lines, skip).draft()
        longest = next((i for i, x in enumerate(lines, 1) if len(x) > MAX_LINE), None)
        if longest is not None:
            raise InvalidInputError(
                f"Line {longest} of this file is too long to be part of a resume. "
                "Break it into shorter lines or remove it, and import again"
            )
        found = list(_layout_lines(lines))
        if len(found) > MAX_LINES:
            raise InvalidInputError(
                "This Markdown file is too long to be a resume. Import only the resume"
            )
        if not any(x.text and not x.skip for x in found):
            raise InvalidInputError("This Markdown file has no text to read")
        # `build_draft` names the formats that share it; Markdown brings the same kind of lines.
        draft = build_draft(found, filename=filename, format="docx", warnings=[])
        return draft.model_copy(update={"format": "markdown"})


def _decode(data: bytes) -> str:
    encoding = "utf-8-sig"
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        encoding = "utf-16"
    try:
        text = data.decode(encoding)
    except UnicodeDecodeError as error:
        raise InvalidInputError(
            "The text encoding of this file is not UTF-8. "
            "Open it in a text editor, save it again as UTF-8 and import that"
        ) from error
    if "\0" in text:
        raise InvalidInputError(
            "This file holds data that is not text. Save the resume again as Markdown and retry"
        )
    if len(text) > MAX_CHARACTERS:
        raise InvalidInputError(
            "This Markdown file is too long to be a resume. Import only the resume"
        )
    if not text.strip():
        raise InvalidInputError("This Markdown file is empty. Choose the file with your resume")
    return text.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")


# This app's own format

_PROFILE = {"Headline": "headline", "Email": "email", "Phone": "phone", "Location": "location"}
_ENTRY = {
    "Descriptor": "descriptor",
    "Location": "location",
    "URL": "url",
    "Scope": "scope_line",
    "Unfinished wording": "unfinished_wording",
}


class _OwnFormat:
    def __init__(self, filename: str, lines: list[str], skip: set[int]) -> None:
        self.source = {i + 1: x for i, x in enumerate(lines) if x.strip()}
        body = [(i + 1, "" if i in skip else x) for i, x in enumerate(lines)]
        self.passages = g.read_passages(body)
        self.draft_ = ImportDraft(
            filename=filename,
            format="markdown",
            source=[SourceLine(number=n, text=x) for n, x in self.source.items()],
            profile=ProfileContent(name=""),
            # The lines above the name describe the file itself.
            profile_source_lines=sorted(i + 1 for i in skip if lines[i].strip()),
        )
        self.named = False
        self.section: ImportSection | None = None
        self.entry: ImportEntry | None = None
        self.filled: set[str] = set()
        self.origins = 0

    def draft(self) -> ImportDraft:
        draft = self.draft_
        for p in self.passages:
            if p.kind == "rule":
                self._warn(
                    "The cover letter in this file was not imported. "
                    "Its lines are listed as unassigned"
                )
                break
            owner = self._read(p)
            if owner is not None:
                owner += p.lines
        if not draft.profile.name:
            draft.uncertain_profile_fields.append("name")
            self._warn("The file has no name in its first heading")
        if self.origins:
            self._warn(
                f"{self.origins} bullets name the job they are from. An import cannot keep that "
                "link, so connect those bullets to their entries afterwards"
            )
        used = {*draft.profile_source_lines}
        for section in draft.sections:
            used |= {*section.source_lines}
            used |= {n for e in section.entries for n in e.source_lines}
        draft.unassigned = [n for n in self.source if n not in used]
        check_draft(draft)
        return draft

    def _warn(self, text: str) -> None:
        self.draft_.warnings.append(text)

    def _read(self, p: g.Passage) -> list[int] | None:
        """Returns the list of source lines to add to, or None to leave the text unassigned."""
        if p.kind == "heading":
            return self._heading(p)
        if p.kind == "quote":
            is_notice = p.value.startswith("Keep the marker in braces")
            return self.draft_.profile_source_lines if is_notice else None
        if self.entry is not None:
            return self._entry_line(self.entry, p)
        if self.section is not None:
            return self._section_line(self.section, p)
        field = g.as_field(p)
        return self._profile_line(field) if field else None

    def _heading(self, p: g.Passage) -> list[int]:
        if p.level == 1 and not self.named and self.section is None:
            self.named = True
            self.draft_.profile.name = g.plain(p.value)
            return self.draft_.profile_source_lines
        if p.level < 3 or self.section is None:
            self._open(g.plain(p.value) if p.level < 3 else "", SectionKind.text)
        assert self.section is not None  # noqa: S101  opened above
        if p.level < 3:
            return self.section.source_lines
        self.section.kind = SectionKind.entries
        title, organization = g.split_pair(g.drop_strong(p.value))
        self.entry = ImportEntry(content=EntryContent(title=title, organization=organization))
        self.section.entries.append(self.entry)
        self.filled = set()
        return self.entry.source_lines

    def _open(self, title: str, kind: SectionKind) -> ImportSection:
        self.section = ImportSection(title=title, kind=kind)
        self.entry = None
        self.draft_.sections.append(self.section)
        return self.section

    def _profile_line(self, p: g.Passage) -> list[int] | None:
        profile = self.draft_.profile
        if p.name == "Link":
            label, url = g.split_pair(g.drop_strong(p.value))
            if not self._allowed(url):
                return None
            profile.links.append(Link(label=label, url=url))
        elif p.name in _PROFILE and not getattr(profile, _PROFILE[p.name]):
            setattr(profile, _PROFILE[p.name], g.plain(p.value))
        else:
            return None
        return self.draft_.profile_source_lines

    def _allowed(self, address: str) -> bool:
        if g.has_safe_scheme(address):
            return True
        self._warn(
            f"The address '{address[:80]}' was left out. Links can use http, https or mailto"
        )
        return False

    def _entry_line(self, entry: ImportEntry, p: g.Passage) -> list[int] | None:
        if p.kind == "bullet":
            entry.bullets.append(self._bullet(p))
            return entry.source_lines
        field = g.as_field(p)
        if field is None or field.name in self.filled:
            return None
        content, text = entry.content, g.plain(field.value)
        name = content.title or content.organization
        if field.name == "Detail":
            content.details.append(text)
            return entry.source_lines
        if field.name in g.STUDY_FIELDS:
            content.study.append(g.read_study(field.name, g.drop_strong(field.value)))
            return entry.source_lines
        if field.name == "Dates":
            try:
                content.dates = g.read_dates(text)
            except ValueError:
                entry.uncertain_fields.append("dates")
                self._warn(f"The dates '{text[:80]}' of '{name}' were not understood. Add them")
                return None
        elif field.name == "Status":
            try:
                content.status = g.read_status(text)
            except ValueError:
                entry.uncertain_fields.append("status")
                self._warn(
                    f"The status '{text[:80]}' of '{name}' is not known. Choose expected, "
                    "completed or not completed"
                )
                return None
        elif field.name == "Category":
            if text not in list(EntryCategory):
                self._warn(f"The category '{text[:80]}' of '{name}' is not known. Choose one")
                return None
            content.category = EntryCategory(text)
        elif field.name in _ENTRY and (field.name != "URL" or self._allowed(text)):
            setattr(content, _ENTRY[field.name], text)
        else:
            return None
        self.filled.add(field.name)
        return entry.source_lines

    def _section_line(self, section: ImportSection, p: g.Passage) -> list[int]:
        if p.kind == "skill":
            items = g.split_skill_items(g.drop_strong(p.value))
            section.skills.append(SkillContent(label=g.unescape(p.name), items=items))
            section.kind = SectionKind.text if section.texts else SectionKind.skills
            return section.source_lines
        kind = SectionKind.bullets if p.kind == "bullet" else SectionKind.text
        if section.texts and section.kind is not kind:
            # The texts of one section are either all bullets or all paragraphs.
            section = self._open("", kind)
        section.kind = kind
        section.texts.append(self._bullet(p) if p.kind == "bullet" else self._paragraph(p))
        return section.source_lines

    def _bullet(self, p: g.Passage) -> str:
        text, origin = g.split_pair(g.drop_strong(p.value))
        self.origins += bool(origin)
        return text

    def _paragraph(self, p: g.Passage) -> str:
        return "" if p.whole == g.EMPTY else g.plain(p.whole)


# Other Markdown: one `Line` for each line of the file, sized like a printed page

_INLINE = re.compile(
    r"\\[^\w\s]|!?\[(?P<label>[^\[\]\n]{1,300})\]\(<?(?P<url>[^()\[\]\s<>]{1,2000})>?\)"
    r"|<(?P<auto>(?:https?://|mailto:)[^\s<>]{1,2000})>|\*\*|__|\*|_|`"
)
_FENCE = re.compile(r"(?:`{3,}|~{3,})[^`]*")
_UNDERLINE = re.compile(r"=+|-+")
_SIZES = {1: 18.0, 2: 14.0, 3: 12.0}
_NAME_SIZE, _BODY_SIZE = 24.0, 10.0
_FULL = 60  # a shorter line was ended on purpose, not wrapped


def _layout_lines(lines: list[str]) -> Iterator[Line]:
    header = _yaml_header(lines)
    body = [(i, "" if i < header else x) for i, x in enumerate(lines)]
    for x in lines[:header]:
        if x.strip():
            yield _skipped(x)
    first_heading = True
    contact = True  # contact details may stand above the first section, or in one of their own
    after_blank, above = True, ""
    in_bullet = False
    for i, raw in body:
        text = raw.strip()
        if not text:
            after_blank, above, in_bullet = True, "", False
            continue
        below = body[i + 1][1].strip() if i + 1 < len(body) else ""
        passage = g.read_passages([(i, text)])
        p = passage[0] if passage else None
        underlined = _UNDERLINE.fullmatch(below) and len(below) > 2 and p and p.kind == "text"
        if p is None or p.kind == "rule" or _is_mark(text, above):
            yield _skipped(text)
        elif p.kind == "heading" or underlined:
            level = p.level or (1 if below.startswith("=") else 2)
            line = _line(p.value or text, contact, heading=True, size=_SIZES.get(level, 11.0))
            if first_heading and level == 1 and not is_known_heading(line.text):
                line.heading, line.size = False, _NAME_SIZE
            elif level < 3:
                contact = heading_role(line.text) == "contact"
            elif not line.style[0]:
                line.cells = [Cell(tuple(_bold(r) for r in c.runs)) for c in line.cells]
            line.break_before = level > 2
            first_heading = False
            yield line
            in_bullet = False
        elif p.kind == "bullet" or g.without_glyph(text) != text:
            value = p.value if p.kind == "bullet" else g.without_glyph(text)
            yield _line(value, contact, bullet=True) if value else _skipped(text)
            in_bullet = bool(value)
        else:
            quoted = text.lstrip("> ") if p.kind == "quote" else text
            line = _line(quoted or text, contact)
            if in_bullet:
                line.wrapped = line.hanging = True
            else:
                line.wrapped = not after_blank and len(above) >= _FULL and above[-1] != "\\"
            yield line
        after_blank, above = False, text


def _bold(run: Run) -> Run:
    return Run(run.text, True, run.italic)


def _is_mark(text: str, above: str) -> bool:
    """Lines that only draw: code fences, heading underlines and table rules."""
    return bool(
        _FENCE.fullmatch(text)
        or (above and len(text) > 2 and _UNDERLINE.fullmatch(text))
        or ({"|", "-"} <= set(text) <= set("|:- \t"))
    )


def _yaml_header(lines: list[str]) -> int:
    """The number of lines in a block of settings at the top, as site generators use."""
    if lines[0].strip() != "---":
        return 0
    for i, line in enumerate(lines[1:60], 1):
        if line.strip() == "---":
            return i + 1
        if not re.match(r"\s*(?:[\w-]+:|- |#|$)|\s+\S", line):
            return 0
    return 0


def _skipped(text: str) -> Line:
    return Line(cells=[Cell((Run(text),))], size=_BODY_SIZE, skip=True)


def _line(
    text: str, contact: bool, *, heading: bool = False, bullet: bool = False,
    size: float = _BODY_SIZE,
) -> Line:  # fmt: skip
    links: list[tuple[str, str]] = []
    text = text.removesuffix("\\").rstrip()
    parts = [text] if bullet else g.split_unescaped(text.strip("|"), "|")
    cells = [Cell(tuple(_runs(x.strip(), links if contact else None))) for x in parts]
    cells = [c for c in cells if c.text]
    if not cells:
        return _skipped(text)
    return Line(cells=cells, size=size, bullet=bullet, heading=heading, links=links)


def _runs(text: str, links: list[tuple[str, str]] | None) -> Iterator[Run]:
    """Splits at emphasis. Marks without a partner stay in the text."""
    found = list(_INLINE.finditer(text))
    paired = _pairs(text, found)
    bold = italic = False
    last = 0
    for i, m in enumerate(found):
        mark = m.group()
        if m["url"] or m["auto"]:
            shown = _link(m, links)
        elif mark.startswith("\\"):
            shown = mark[1:]
        elif i not in paired:
            continue
        else:
            shown = ""
        yield Run(g.unescape(text[last : m.start()]), bold, italic)
        if shown:
            yield Run(shown, bold, italic)
        elif len(mark) == 2:
            bold = not bold
        elif mark != "`":
            italic = not italic
        last = m.end()
    yield Run(g.unescape(text[last:]), bold, italic)


def _link(m: re.Match[str], links: list[tuple[str, str]] | None) -> str:
    """Contact lines keep addresses beside the text; elsewhere the address joins the text."""
    label, url = m["label"] or m["auto"], m["url"] or m["auto"]
    label = g.plain(label.removeprefix("mailto:")).strip("*_`")
    address = url.removeprefix("mailto:")
    if links is not None and url.startswith(("http://", "https://", "mailto:")):
        links.append((clean(label), url))
        return label
    bare = re.sub(r"^https?://|/$", "", address)
    return label if bare in label else f"{label} ({address})"


def _pairs(text: str, found: list[re.Match[str]]) -> set[int]:
    opened: dict[str, int] = {}
    paired: set[int] = set()
    for i, m in enumerate(found):
        mark = m.group()
        if mark not in ("**", "__", "*", "_", "`"):
            continue
        before, after = text[m.start() - 1 : m.start()], text[m.end() : m.end() + 1]
        word = "_" in mark  # snake_case is a name, not emphasis
        closes = bool(before) and not before.isspace() and not (word and after.isalnum())
        opens = bool(after) and not after.isspace() and not (word and before.isalnum())
        if closes and mark in opened:
            paired |= {opened.pop(mark), i}
        elif opens:
            opened[mark] = i
    return paired


PLUGIN = MarkdownImporter()
