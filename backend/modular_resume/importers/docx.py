"""Reads Word files through python-docx, which keeps the tabs, sizes and styles mammoth drops."""

from __future__ import annotations

import io
import re
import zipfile
from collections.abc import Iterator
from typing import Any

import docx
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph
from docx.text.run import Run as WordRun

from ..interfaces import InvalidInputError
from ..schema import ImportDraft
from ._dates import find_date
from ._lines import Cell, Line, Run, take_marker
from ._structure import build_draft

MAX_UNPACKED = 80 * 1024 * 1024
MAX_FILES = 3000
MAX_LINES = 5000
DAMAGED = "This Word file could not be opened. It may be damaged. Save it again as .docx and retry"
OLD = (
    "This is an older .doc file or has a password. "
    "Open it in Word, save a copy as .docx without a password, and import that"
)
UNSAFE = "This Word file has unusual contents and was not opened. Copy its text into a new file and import that"
EMPTY = "This Word file has no text to read. If the resume is a picture, import a version with text"

Spans = list[Run]


class DocxImporter:
    format = "docx"
    extensions = (".docx",)

    def parse(self, filename: str, data: bytes) -> ImportDraft:
        _guard(data)
        try:
            document = docx.Document(io.BytesIO(data))
            reader = _Reader(document)
            lines = reader.read()
        except InvalidInputError:
            raise
        except Exception as error:  # python-docx raises many kinds of error on broken files
            raise InvalidInputError(DAMAGED) from error
        if not any(x.text for x in lines):
            raise InvalidInputError(EMPTY)
        return build_draft(lines, filename=filename, format="docx", warnings=reader.warnings)


def _guard(data: bytes) -> None:
    """Refuses files that unpack to something huge or that declare XML entities."""
    if data.startswith(b"\xd0\xcf\x11\xe0"):
        raise InvalidInputError(OLD)
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            files = archive.infolist()
            # Reading a member never returns more than its declared size, so this is a real limit.
            if len(files) > MAX_FILES or sum(f.file_size for f in files) > MAX_UNPACKED:
                raise InvalidInputError(UNSAFE)
            for f in files:
                if f.filename.lower().endswith((".xml", ".rels")):
                    head = archive.read(f).replace(b"\0", b"")  # also catches UTF-16
                    if b"<!DOCTYPE" in head or b"<!ENTITY" in head:
                        raise InvalidInputError(UNSAFE)
    except InvalidInputError:
        raise
    except Exception as error:
        raise InvalidInputError(DAMAGED) from error


class _Reader:
    def __init__(self, document: Any) -> None:
        self.document = document
        self.warnings: list[str] = []
        self.boxes: list[Any] = []
        self.blank = False
        styles = document.styles.element
        size = styles.find(f"{qn('w:docDefaults')}//{qn('w:rPrDefault')}//{qn('w:sz')}")
        self.default_size = int(size.get(qn("w:val"))) / 2 if size is not None else 10.0

    def read(self) -> list[Line]:
        lines = self._page_headers()
        self.blank = False
        body = list(self._blocks(self.document.element.body))
        lines += body
        lines += self._outside()
        if len(lines) > MAX_LINES:
            raise InvalidInputError(
                "This Word file is too long to be a resume. Import only the resume"
            )
        return lines

    def _page_headers(self) -> list[Line]:
        """Names and contact details often sit in the page header."""
        found: list[Line] = []
        for section in self.document.sections:
            for part in (section.first_page_header, section.header):
                if part.is_linked_to_previous:
                    continue
                for line in self._blocks(part._element):
                    if line.text and all(line.text != x.text for x in found):
                        found.append(line)
        if found:
            self.warnings.append("The page header was read as contact details. Check the profile")
        return found

    def _outside(self) -> list[Line]:
        """Text that is not part of the body flow is listed for the user to place."""
        places: list[tuple[str, list[Line]]] = []
        boxed: list[Line] = []
        # Reading a box can reveal another box inside it.
        while self.boxes:
            boxed += self._blocks(self.boxes.pop(0))
        places.append(("text boxes", boxed))
        footers = [
            line
            for section in self.document.sections
            for part in (section.first_page_footer, section.footer)
            if not part.is_linked_to_previous
            for line in self._blocks(part._element)
        ]
        places.append(("the page footer", footers))
        for kind in ("footnotes", "endnotes", "comments"):
            notes: list[Line] = []
            for rel in self.document.part.rels.values():
                if rel.reltype.endswith("/" + kind) and not rel.is_external:
                    from docx.oxml import parse_xml

                    root = parse_xml(rel.target_part.blob)
                    for note in root:
                        notes += self._blocks(note)
            places.append((kind, notes))
        found: list[Line] = []
        for name, lines in places:
            lines = [x for x in lines if x.text]
            for line in lines:
                line.skip = True
            if lines:
                self.warnings.append(
                    f"Text in {name} was not placed. Find it under the unassigned lines"
                )
            found += lines
        return found

    # Blocks

    def _blocks(self, parent: Any) -> Iterator[Line]:
        for child in parent:
            tag = child.tag
            if tag == qn("w:p"):
                yield from self._paragraph(child)
            elif tag == qn("w:tbl"):
                yield from self._table(child)
            elif tag in _TRANSPARENT:
                yield from self._blocks(child)

    def _paragraph(self, element: Any) -> list[Line]:
        paragraph = Paragraph(element, self.document._body)
        rows, links = self._spans(paragraph)
        style = paragraph.style
        name = (style.name or "").lower() if style is not None else ""
        listed = _is_listed(paragraph)
        spaced = self.blank or _space_before(paragraph) >= 6
        lines: list[Line] = []
        for cells in rows:
            if not lines and cells:
                marked = _strip_marker(cells)
                listed = listed or marked
            kept = [c for runs in cells if (c := Cell(tuple(runs))).text]
            if not kept:
                continue
            line = Line(
                cells=kept,
                size=self._size(paragraph),
                bullet=listed and not lines,
                hanging=listed and bool(lines),
                heading=name.startswith("heading") or _outline(paragraph),
                break_before=spaced and not lines,
                links=links if not lines else [],
            )
            lines.append(line)
        self.blank = not lines
        if len(lines) > 1:
            for line in lines:
                line.links = [x for x in links if x[0] and x[0] in line.text]
        return lines

    def _spans(self, paragraph: Any) -> tuple[list[list[Spans]], list[tuple[str, str]]]:
        """Runs grouped into cells (at tabs) and rows (at line breaks)."""
        rows: list[list[Spans]] = [[[]]]
        links: list[tuple[str, str]] = []

        def add(text: str, run: Any) -> None:
            if text:
                spans = rows[-1][-1]
                new = Run(text, bool(run.bold), bool(run.italic), bool(run.underline))
                if spans and spans[-1].text and _same_look(spans[-1], new):
                    spans[-1] = Run(spans[-1].text + text, new.bold, new.italic, new.underline)
                else:
                    spans.append(new)

        def walk(parent: Any) -> None:
            for child in parent:
                tag = child.tag
                if tag == qn("w:r"):
                    read_run(child)
                elif tag == qn("w:hyperlink"):
                    text = "".join(t.text or "" for t in child.iter(qn("w:t")))
                    target = child.get(qn("r:id"))
                    if target and target in paragraph.part.rels:
                        links.append(
                            (" ".join(text.split()), paragraph.part.rels[target].target_ref)
                        )
                    walk(child)
                elif tag in _TRANSPARENT:
                    walk(child)

        def read_run(element: Any) -> None:
            run = _Look(element, paragraph)
            for child in element:
                tag = child.tag
                if tag == qn("w:t"):
                    add(child.text or "", run)
                elif tag in (qn("w:tab"), qn("w:ptab")):
                    rows[-1].append([])
                elif tag in (qn("w:br"), qn("w:cr")):
                    rows.append([[]])
                elif tag == qn("w:noBreakHyphen"):
                    add("-", run)
                elif tag == qn("w:sym"):
                    code = child.get(qn("w:char")) or ""
                    add(chr(int(code, 16)) if re.fullmatch("[0-9A-Fa-f]{4}", code) else "", run)
                elif tag in (qn("w:drawing"), qn("w:pict"), _ALTERNATE):
                    self._collect_boxes(child)

        walk(paragraph._p)
        return rows, links

    def _collect_boxes(self, element: Any) -> None:
        # The fallback copy repeats the same words for older versions of Word.
        choice = element.find(_CHOICE) if element.tag == _ALTERNATE else None
        root = choice if choice is not None else element
        found = list(root.iter(qn("w:txbxContent")))
        self.boxes += [b for b in found if not any(a in found for a in b.iterancestors())]

    def _size(self, paragraph: Any) -> float:
        for run in paragraph.runs:
            if run.text.strip() and run.font.size is not None:
                return float(run.font.size.pt)
        style = paragraph.style
        while style is not None:
            if style.font.size is not None:
                return float(style.font.size.pt)
            style = style.base_style
        return self.default_size

    # Tables

    def _table(self, table: Any) -> Iterator[Line]:
        for index, row in enumerate(_rows_of(table)):
            cells = [[x for x in self._blocks(cell) if x.text] for cell in _cells_of(row)]
            self.blank = False
            cells = [c for c in cells if c]
            if len(cells) < 2:
                for only in cells:
                    yield from only
                continue
            sidebar = _is_sidebar(cells)
            if sidebar:
                for cell in cells:
                    cell[0].stream_start = True
                    yield from cell
            else:
                yield from _zip_cells(cells, starts=index == 0)


class _Look:
    """Bold, italic and underline of a run, including what its styles say."""

    def __init__(self, element: Any, paragraph: Any) -> None:
        run = WordRun(element, paragraph)
        self.bold = self._resolve(run, paragraph, "bold")
        self.italic = self._resolve(run, paragraph, "italic")
        self.underline = self._resolve(run, paragraph, "underline")

    @staticmethod
    def _resolve(run: Any, paragraph: Any, name: str) -> bool:
        if getattr(run, name) is not None:
            return bool(getattr(run, name))
        for style in (run.style, paragraph.style):
            while style is not None:
                value = getattr(style.font, name)
                if value is not None:
                    return bool(value)
                style = style.base_style
        return False


_TRANSPARENT = {
    qn(t)
    for t in (
        "w:sdt",
        "w:sdtContent",
        "w:ins",
        "w:smartTag",
        "w:customXml",
        "w:moveTo",
        "w:fldSimple",
    )
}
_MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
_ALTERNATE, _CHOICE = f"{_MC}AlternateContent", f"{_MC}Choice"


def _same_look(a: Run, b: Run) -> bool:
    return (a.bold, a.italic, a.underline) == (b.bold, b.italic, b.underline)


def _strip_marker(cells: list[Spans]) -> bool:
    """Removes a typed bullet such as '•<tab>text' or '- text'."""
    whole = " ".join("".join(r.text for r in runs) for runs in cells)
    is_bullet, _ = take_marker(whole)
    if not is_bullet:
        return False
    for runs in cells:
        for i, run in enumerate(runs):
            if run.text.strip():
                rest = run.text.lstrip()[1:].lstrip()
                runs[i] = Run(rest, run.bold, run.italic, run.underline)
                return True
    return False


def _is_listed(paragraph: Any) -> bool:
    if "list" in (getattr(paragraph.style, "name", "") or "").lower():
        return True
    elements = [paragraph._p.pPr]
    style = paragraph.style
    while style is not None:
        elements.append(style.element.pPr)
        style = style.base_style
    for properties in elements:
        numbering = properties.find(qn("w:numPr")) if properties is not None else None
        if numbering is not None:
            number = numbering.find(qn("w:numId"))
            return number is not None and number.get(qn("w:val")) != "0"
    return False


def _outline(paragraph: Any) -> bool:
    properties = paragraph._p.pPr
    level = properties.find(qn("w:outlineLvl")) if properties is not None else None
    return level is not None and level.get(qn("w:val")) in ("0", "1", "2")


def _space_before(paragraph: Any) -> float:
    space = paragraph.paragraph_format.space_before
    return float(space.pt) if space is not None else 0


def _rows_of(table: Any) -> Iterator[Any]:
    for child in table:
        if child.tag == qn("w:tr"):
            yield child
        elif child.tag in _TRANSPARENT:
            yield from _rows_of(child)


def _cells_of(row: Any) -> Iterator[Any]:
    for child in row:
        if child.tag == qn("w:tc"):
            yield child
        elif child.tag in _TRANSPARENT:
            yield from _cells_of(child)


def _is_sidebar(cells: list[list[Line]]) -> bool:
    """Page columns hold long, unrelated text; layout rows hold dates beside an entry."""
    long = [c for c in cells if len(c) > 3 or any(x.bullet or x.heading for x in c)]
    return len(long) > 1


def _zip_cells(cells: list[list[Line]], *, starts: bool) -> Iterator[Line]:
    """Puts 'Employer' and '2020 to 2022' back on one line."""
    depth = max(len(c) for c in cells)
    first_dates = all(find_date(x.text) for x in cells[0])
    for i in range(depth):
        parts = [c[i] for c in cells if i < len(c)]
        lead = next((p for p in parts if p.bullet), parts[0])
        if len(parts) > 1 and not any(p.bullet for p in parts):
            lead = parts[1] if first_dates and parts[0] is cells[0][i] else parts[0]
        merged = Line(
            cells=[cell for p in parts for cell in p.cells],
            size=lead.size,
            bullet=lead.bullet,
            hanging=lead.hanging,
            heading=lead.heading,
            break_before=starts and i == 0,
            links=[x for p in parts for x in p.links],
        )
        yield merged


PLUGIN = DocxImporter()
