"""Reads the text layer of a PDF as positioned lines."""

from __future__ import annotations

import io
import re
from collections import Counter
from dataclasses import dataclass, field
from statistics import median
from typing import Any

import pdfplumber
from pdfminer.pdfdocument import PDFPasswordIncorrect
from pdfminer.pdfexceptions import PDFException
from pdfplumber.utils.exceptions import PdfminerException

from ..interfaces import InvalidInputError
from ..schema import ImportDraft
from ._dates import find_date
from ._fields import is_known_heading, is_place
from ._lines import BULLET_GLYPHS, TYPED_BULLETS, Cell, Line, Run, clean
from ._structure import build_draft

MAX_PAGES = 40
MIN_CHARACTERS = 40
BAND = 0.08  # share of the page height where running headers and footers sit
_PAGE_NUMBER = re.compile(r"(?:.*\bpage\s*)?\d{1,2}(?:\s*(?:of|/)\s*\d{1,2})?", re.IGNORECASE)
_CID = re.compile(r"\(cid:\d+\)")

DAMAGED = "This PDF could not be opened. It may be damaged. Export it again and retry"
LOCKED = "This PDF is password protected. Save a copy without a password and import that"
SCANNED = (
    "This PDF has no text to read, so it is probably a scan or an image. "
    "Import the original Word file, or export the PDF again from the program that made it"
)
UNREADABLE = (
    "The fonts in this PDF do not say which letters they show, so its text cannot be read. "
    "Import the original Word file, or export the PDF again with embedded fonts"
)

Word = dict[str, Any]


@dataclass
class _Row:
    words: list[Word]
    page: int
    stream_start: bool = False
    line: Line | None = None

    @property
    def x0(self) -> float:
        return float(self.words[0]["x0"])

    @property
    def x1(self) -> float:
        return float(self.words[-1]["x1"])

    @property
    def top(self) -> float:
        return float(min(w["top"] for w in self.words))

    @property
    def base(self) -> float:
        return float(median(w["bottom"] for w in self.words))

    @property
    def text(self) -> str:
        return " ".join(w["text"] for w in self.words)


@dataclass
class _Part:
    """One column, or a full-width band, of one page."""

    rows: list[_Row]
    right: float  # where a line is full
    column: int = 0  # 0 full width, 1 left, 2 right
    gutter: float = 0


@dataclass
class _Page:
    number: int
    width: float
    height: float
    words: list[Word]
    rules: list[Word]
    links: list[Word]
    parts: list[_Part] = field(default_factory=list)


class PdfImporter:
    format = "pdf"
    extensions = (".pdf",)

    def parse(self, filename: str, data: bytes) -> ImportDraft:
        warnings: list[str] = []
        pages = _read_pages(data, warnings)
        skipped = _running_rows(pages)
        for page in pages:
            page.parts = _parts(page)
        lines = _lines(pages)
        for row in skipped:
            row.line = _line(row)
            row.line.skip = True
            lines.append(row.line)
        return build_draft(lines, filename=filename, format="pdf", warnings=warnings)


def _read_pages(data: bytes, warnings: list[str]) -> list[_Page]:
    pages: list[_Page] = []
    images = characters = unreadable = 0
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            if len(pdf.pages) > MAX_PAGES:
                raise InvalidInputError(
                    f"This PDF has more than {MAX_PAGES} pages. Import only the pages of the resume"
                )
            for number, source in enumerate(pdf.pages, 1):
                # Bold is sometimes faked by printing each letter twice.
                page = source.dedupe_chars(tolerance=0.6)
                words = page.extract_words(
                    x_tolerance_ratio=0.15, extra_attrs=["fontname", "size"], use_text_flow=False
                )
                if not words and page.images:
                    images += 1
                characters += sum(len(w["text"]) for w in words)
                unreadable += sum(len(_CID.findall(w["text"])) for w in words)
                rules = [
                    r for r in [*page.lines, *page.rects] if r["height"] < 2.5 and r["width"] > 8
                ]
                pages.append(
                    _Page(
                        number, float(page.width), float(page.height), words, rules, page.hyperlinks
                    )
                )
                source.close()
    except InvalidInputError:
        raise
    except PDFPasswordIncorrect as error:
        raise InvalidInputError(LOCKED) from error
    except (PdfminerException, PDFException) as error:
        locked = isinstance(error.args[0] if error.args else None, PDFPasswordIncorrect)
        raise InvalidInputError(LOCKED if locked else DAMAGED) from error
    except Exception as error:  # pdfminer raises many kinds of error on broken files
        raise InvalidInputError(DAMAGED) from error
    if not pages:
        raise InvalidInputError(DAMAGED)
    if unreadable * 8 > characters * 0.3 and unreadable > 20:
        raise InvalidInputError(UNREADABLE)
    if characters < MIN_CHARACTERS:
        raise InvalidInputError(SCANNED)
    if images:
        warnings.append(f"{images} of {len(pages)} pages are images without text and were not read")
    if unreadable:
        warnings.append("Some characters have no known letter. Look for '(cid' in the source lines")
    return pages


def _rows(words: list[Word], page: int) -> list[_Row]:
    """Groups words that share a line, allowing for different sizes side by side."""
    rows: list[_Row] = []
    for word in sorted(words, key=lambda w: (w["bottom"], w["x0"])):
        for row in reversed(rows[-4:]):
            tallest = max(row.words, key=lambda w: float(w["bottom"] - w["top"]))
            shared = min(tallest["bottom"], word["bottom"]) - max(tallest["top"], word["top"])
            height = min(tallest["bottom"] - tallest["top"], word["bottom"] - word["top"])
            clear = all(word["x0"] >= w["x1"] - 1 or word["x1"] <= w["x0"] + 1 for w in row.words)
            if shared > height * 0.55 and clear:
                row.words.append(word)
                break
        else:
            rows.append(_Row([word], page))
    for row in rows:
        row.words.sort(key=lambda w: w["x0"])
    return sorted(rows, key=lambda r: r.base)


def _running_rows(pages: list[_Page]) -> list[_Row]:
    """Takes page numbers and repeated headers out of the pages."""
    banded: list[tuple[_Page, _Row]] = []
    for page in pages:
        for row in _rows(page.words, page.number):
            if row.base < page.height * BAND or row.top > page.height * (1 - BAND):
                banded.append((page, row))

    def key(row: _Row) -> str:
        return re.sub(r"\d+", "#", row.text)

    counts = Counter(key(row) for _, row in banded)
    sizes = [(w["size"], w["x0"], w["text"]) for w in pages[0].words]
    biggest = max((s for s, _, _ in sizes), default=0)
    name = {t for s, _, t in sizes if s == biggest}
    skipped = []
    for page, row in banded:
        words = {w["text"] for w in row.words}
        repeats = page.number > 1 and (counts[key(row)] > 1 or (name <= words and len(words) < 12))
        if repeats or _PAGE_NUMBER.fullmatch(row.text):
            skipped.append(row)
            ids = {id(w) for w in row.words}
            page.words = [w for w in page.words if id(w) not in ids]
    return skipped


# Columns


def _parts(page: _Page) -> list[_Part]:
    if not page.words:
        return []
    left_edge = min(w["x0"] for w in page.words)
    far = max(w["x1"] for w in page.words)
    mirrored = page.width - left_edge
    plain = _rows(page.words, page.number)
    rows = _margin_headings(plain)
    found = _find_gutter(page) if rows is plain else None
    if found is None:
        return [_Part(rows, _full_at(rows, mirrored))]
    x, y0, y1 = found
    above = [w for w in page.words if w["bottom"] <= y0 + 1]
    below = [w for w in page.words if w["top"] >= y1 - 1]
    inside = [w for w in page.words if y0 + 1 < w["bottom"] and w["top"] < y1 - 1]
    left = [w for w in inside if w["x1"] <= x]
    right = [w for w in inside if w["x1"] > x]
    parts = []
    for words, column, edge in (
        (above, 0, mirrored),
        (left, 1, min(w["x0"] for w in right) - 30),
        (right, 2, max(far, mirrored)),
        (below, 0, mirrored),
    ):
        if words:
            rows = _rows(words, page.number)
            rows[0].stream_start = True
            parts.append(_Part(rows, _full_at(rows, edge), column, x))
    return parts


def _margin_headings(rows: list[_Row]) -> list[_Row]:
    """Moves section names printed in the left margin onto lines of their own."""
    margin = min(r.x0 for r in rows)

    def split_at(row: _Row) -> int:
        """Index of the first word after a wide gap."""
        pairs = zip(row.words, row.words[1:], strict=False)
        gaps = [b["x0"] - a["x1"] > max(a["size"] * 1.6, 10) for a, b in pairs]
        return gaps.index(True) + 1 if True in gaps else len(row.words)

    beside: list[_Row] = []
    for row in rows:
        lead = " ".join(w["text"] for w in row.words[: split_at(row)])
        if row.x0 < margin + 2 and is_known_heading(lead):
            if split_at(row) == len(row.words):
                return rows  # headings have their own lines, so this is a table of skills
            beside.append(row)
    starts = [r.words[split_at(r)]["x0"] for r in beside]
    if len(beside) < 2 or max(starts) - min(starts) > 3:
        return rows
    look = (beside[0].words[0]["size"], beside[0].words[0]["fontname"])
    aside = [
        w for r in rows for w in r.words if w["x1"] < starts[0] - 3 and r.base >= beside[0].base
    ]
    if sum((w["size"], w["fontname"]) == look for w in aside) < len(aside) * 0.8:
        return rows  # a real column has more than section names in it
    found: list[_Row] = []
    heading: _Row | None = None
    for row in rows:
        cut = next((i for i, w in enumerate(row.words) if w["x1"] > starts[0] - 3), len(row.words))
        left, right = row.words[:cut], row.words[cut:]
        if left and all((w["size"], w["fontname"]) == look for w in left):
            if heading and row.base - heading.base < look[0] * 1.6:
                heading.words += left  # 'RELEVANT' above 'EXPERIENCE'
            else:
                heading = _Row(left, row.page)
                found.append(heading)
            if right:
                found.append(_Row(right, row.page))
        else:
            found.append(row)
    return found


def _full_at(rows: list[_Row], fallback: float) -> float:
    """Text that fills its lines shows the real edge; otherwise assume even margins."""
    longest = max(r.x1 for r in rows)
    near = sum(r.x1 > longest - (longest - rows[0].x0) * 0.06 and _is_prose(r) for r in rows)
    return longest if near >= 4 else max(longest, fallback)


def _is_prose(row: _Row) -> bool:
    return len(row.words) > 4 and all(
        b["x0"] - a["x1"] < b["size"] * 1.6 for a, b in zip(row.words, row.words[1:], strict=False)
    )


def _find_gutter(page: _Page) -> tuple[float, float, float] | None:
    """(x, top, bottom) of the tallest empty strip with real text on both sides."""
    top = min(w["top"] for w in page.words)
    bottom = max(w["bottom"] for w in page.words)
    best: tuple[float, float, float, float] | None = None
    for step in range(int(page.width * 0.22), int(page.width * 0.78), 3):
        x = float(step)
        crossing = sorted(
            (w["top"], w["bottom"]) for w in page.words if w["x0"] < x + 4 and w["x1"] > x - 4
        )
        start = top
        for a, b in [*crossing, (bottom, bottom)]:
            if a - start > (bottom - top) * 0.35 and (best is None or a - start > best[0] + 2):
                if _two_columns(page, x, start, a):
                    best = (a - start, x, start, a)
            start = max(start, b)
    return best[1:] if best else None


def _two_columns(page: _Page, x: float, y0: float, y1: float) -> bool:
    inside = [w for w in page.words if w["top"] >= y0 - 1 and w["bottom"] <= y1 + 1]
    for side in ([w for w in inside if w["x1"] <= x], [w for w in inside if w["x0"] >= x]):
        rows = _rows(side, page.number)
        if len(rows) < 6:
            return False
        # A strip of dates or places beside each entry belongs to the entry, not to a column.
        small = sum(is_place(r.text) or _is_date(r.text) for r in rows)
        if small > len(rows) * 0.4:
            return False
        starts = Counter(round(r.x0 / 4) for r in rows)
        if starts.most_common(1)[0][1] < len(rows) * 0.3:
            return False
    return True


def _is_date(text: str) -> bool:
    found = find_date(text)
    return found is not None and found.end - found.start >= len(text.strip(" ()"))


# Lines


def _lines(pages: list[_Page]) -> list[Line]:
    lines: list[Line] = []
    for stream in _streams([part for page in pages for part in page.parts]):
        previous: _Row | None = None
        previous_part: _Part | None = None
        marker_x = text_x = 0.0
        in_bullet = False
        spacing = _usual_spacing(stream)
        margin = min(r.x0 for part in stream for r in part.rows)
        for part in stream:
            for row in part.rows:
                page = pages[row.page - 1]
                start = row.x0
                line = _line(row, page)
                row.line = line
                if not line.cells:
                    continue
                line.stream_start = row.stream_start and (previous is None)
                if previous is not None and previous_part is not None:
                    same_page = previous.page == row.page and previous_part is part
                    line.break_before = same_page and row.base - previous.base > spacing * 1.3
                    first = row.words[0]
                    room = previous_part.right - previous.x1 - first["size"] * 0.25
                    line.wrapped = first["x1"] - first["x0"] > room - 1 and (
                        previous.line is not None and len(previous.line.cells) == 1
                    )
                if line.bullet:
                    marker_x, text_x, in_bullet = start, row.x0, True
                else:
                    line.hanging = (
                        in_bullet
                        and abs(row.x0 - text_x) <= 2.5
                        and text_x > marker_x + 3
                        and text_x > margin + 3
                    )
                    in_bullet = in_bullet and (line.hanging or line.wrapped)
                lines.append(line)
                previous, previous_part = row, part
    return lines


def _streams(parts: list[_Part]) -> list[list[_Part]]:
    """Reading order. A column that continues on the next page is read before its neighbour."""
    streams: list[list[_Part]] = []
    waiting: list[_Part] = []

    def flush() -> None:
        for column in (1, 2):
            found = [p for p in waiting if p.column == column]
            if found:
                streams.append(found)
        waiting.clear()

    for part in parts:
        if part.column:
            if waiting and abs(waiting[0].gutter - part.gutter) > 25:
                flush()
            waiting.append(part)
            continue
        flush()
        if streams and not streams[-1][-1].column:
            streams[-1].append(part)
        else:
            streams.append([part])
    flush()
    return streams


def _usual_spacing(stream: list[_Part]) -> float:
    """The tight line spacing. The lower third ignores the gaps between entries."""
    steps = sorted(
        b.base - a.base
        for part in stream
        for a, b in zip(part.rows, part.rows[1:], strict=False)
        if b.base - a.base > 2
    )
    return steps[len(steps) // 3] if steps else 1000


def _line(row: _Row, page: _Page | None = None) -> Line:
    bullet = _take_bullet(row)
    cells: list[list[Run]] = []
    previous: Word | None = None
    for word in row.words:
        gap = word["x0"] - previous["x1"] if previous else 0
        if previous is None or gap > max(word["size"] * 1.6, 10):
            cells.append([])
        font = word["fontname"].lower()
        run = Run(
            (" " if cells[-1] and (gap > word["size"] * 0.12 or gap < -2) else "") + word["text"],
            bold=any(k in font for k in ("bold", "black", "heavy", "semibold", "demi")),
            italic=any(k in font for k in ("italic", "oblique")),
            underline=page is not None and _underlined(row, page),
        )
        last = cells[-1][-1] if cells[-1] else None
        if last and (last.bold, last.italic) == (run.bold, run.italic):
            cells[-1][-1] = Run(last.text + run.text, last.bold, last.italic, last.underline)
        else:
            cells[-1].append(run)
        previous = word
    line = Line(
        cells=[c for runs in cells if (c := Cell(tuple(runs))).text],
        page=row.page,
        size=row.words[0]["size"] if row.words else 0,
        bullet=bullet,
    )
    if page is not None:
        line.links = [
            (clean(t), h["uri"]) for h in page.links if h.get("uri") and (t := _under(row, h))
        ]
    return line


def _take_bullet(row: _Row) -> bool:
    """Drops the marker so that the row starts where its text starts."""
    first = row.words[0]
    text = first["text"]
    alone = len(row.words) > 1 and (text in TYPED_BULLETS or _CID.fullmatch(text))
    if text[0] in BULLET_GLYPHS or alone:
        rest = "" if alone else text.lstrip(BULLET_GLYPHS)
        if rest:
            row.words[0] = {**first, "text": rest}
        elif len(row.words) > 1:
            row.words.pop(0)
        else:
            return False
        return True
    return False


def _underlined(row: _Row, page: _Page) -> bool:
    """Rules as wide as the text, perhaps broken around descenders. Wider ones are dividers."""
    height = row.base - row.top
    drawn = sum(
        r["width"]
        for r in page.rules
        if row.top + height * 0.6 < r["top"] < row.base + 2.5
        and r["x0"] > row.x0 - 6
        and r["x1"] < row.x1 + 6
    )
    return bool(drawn > (row.x1 - row.x0) * 0.6)


def _under(row: _Row, link: Word) -> str:
    inside = [
        w["text"]
        for w in row.words
        if link["x0"] - 1 <= (w["x0"] + w["x1"]) / 2 <= link["x1"] + 1
        and link["top"] - 2 <= (w["top"] + w["bottom"]) / 2 <= link["bottom"] + 2
    ]
    return " ".join(inside)


PLUGIN = PdfImporter()
