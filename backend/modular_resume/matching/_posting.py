"""Turns a pasted posting into the sentences worth searching, each with its heading."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass, field

from ._headings import break_inline, kind_of

_BULLET = re.compile(
    r"(?:[\u2022\u00b7\u25aa\u25ab\u25e6\u2023\u25cf\u25cb\u25a0\u25a1\u2013\u2014*+\u27a2\u2713\u2714\u25ba-]"
    r"|\(?\d{1,2}[.)]|o(?=\s))\s+"
)
_INLINE_BULLET = re.compile(r"\s[\u2022\u00b7\u25aa\u25cf\u25e6\u25a0]\s*")
_SYMBOLS = re.compile(r"(?:[\u2190-\u2bff\U0001f000-\U0001faff]\ufe0f?\s*)+")  # emoji as bullets
_MARKDOWN_HEADING = re.compile(r"(#{1,6})\s+(.*)")
_BOLD_LINE = re.compile(r"(\*\*|__|\*|_)(?=\S)([^*]+)(?<=\S)\1(:?)")
_LINK = re.compile(r"\[([^\[\]]*)\]\([^()\s]*\)")
_MARKS = re.compile(r"\*\*|__|`|(?<!\w)[*_](?=\w)|(?<=[\w.,:])[*_](?!\w)")
_INVISIBLE = re.compile("[\u00ad\u200b-\u200d\u2060\ufeff]")
_RUN_IN = re.compile(r"([^:]{2,60}):\s+(\S.*)")
_SENTENCE_BREAK = re.compile(r"(?<=[.!?])[\"')\u201d]?\s+(?=[\"'(\u201c]?[A-Z0-9])")
_ABBREVIATION = re.compile(
    r"(?:\b(?:e\.g|i\.e|etc|inc|vs|sr|jr|dr|mr|ms|mrs|st|no|approx|incl|dept|est|[a-z])"
    r"|\b[A-Z]\.[A-Z])\.$",
    re.IGNORECASE,
)
# Offers, legal text and contact lines that stand outside a part of their own.
_NOT_THE_JOB = re.compile(
    r"equal[ -](?:employment[ -])?opportunity|regardless of|without regard to|discriminat"
    r"|protected (?:class|status|veteran|characteristic)|reasonable accommodation|401\s?\(?k"
    r"|\bsalary (?:range|is|for)|\$\s?\d[\d,.]*k?\s*(?:an?\b|per\b|/|to \$|[-\u2013]|hourly|annual)"
    r"|\bpaid (?:time off|holidays|vacation|parental)|parental leave|\bPTO\b"
    r"|\b(?:health|medical|dental|vision|life)\b.{0,40}\b(?:insurance|coverage|vision|benefits)\b"
    r"|tuition (?:reimbursement|assistance|support|help)|^we (?:also )?offer\b|benefits include"
    r"|\bwe(?:'ll| will) (?:pay|cover|reimburse)\b"
    r"|\bto apply\b|^apply\b|\bsend (?:a|an|your|us)\b|background check|e-verify|\bvisas?\b"
    r"|\S@\S|https?://|\bwww\.",
    re.IGNORECASE,
)
_FLAT_LINE = 250
_WRAP_LENGTH = 45


@dataclass(frozen=True)
class Sentence:
    text: str
    heading: str = ""


@dataclass
class Posting:
    sentences: list[Sentence] = field(default_factory=list)
    skipped_headings: list[str] = field(default_factory=list)


@dataclass
class _Line:
    text: str
    bullet: bool = False
    style: str = ""  # "#2", "bold", "inline", or empty for plain text
    after_blank: bool = True
    before_blank: bool = False


def _clean(text: str) -> str:
    text = _INVISIBLE.sub("", _LINK.sub(r"\1", text))
    return " ".join(_MARKS.sub("", text).split())


def _parse(raw: str) -> list[_Line]:
    text = raw.strip()
    if heading := _MARKDOWN_HEADING.fullmatch(text):
        return [_Line(_clean(heading[2].rstrip("# ")), style=f"#{len(heading[1])}")]
    if bold := _BOLD_LINE.fullmatch(text):
        return [_Line(_clean(bold[2] + bold[3]), style="bold")]
    if symbols := _SYMBOLS.match(text):
        body = _clean(text[symbols.end() :])
        if kind_of(body) != "unknown":
            return [_Line(body, style="symbol")]
        if len(body) < _FLAT_LINE:
            return [_Line(body, bullet=True)]
    marker = _BULLET.match(text)
    body = _clean(text[marker.end() :] if marker else text)
    if len(body) < _FLAT_LINE and not _INLINE_BULLET.search(body):
        return [_Line(body, bullet=marker is not None)]
    return [
        _Line(piece.strip(), bullet=number > 0, style="inline" if heading_ else "")
        for number, part in enumerate(_INLINE_BULLET.split(body))
        for piece, heading_ in break_inline(part)
    ]


def _lines(posting: str) -> list[_Line]:
    text = unicodedata.normalize("NFC", posting)
    lines: list[_Line] = []
    blank = True
    for raw in text.splitlines():
        parsed = [line for line in _parse(raw) if line.text]
        if not parsed:
            blank = True
            if lines:
                lines[-1].before_blank = True
            continue
        parsed[0].after_blank = blank
        for line in parsed[1:]:
            line.after_blank = False
        blank = False
        if lines and _continues(lines[-1], parsed[0]):
            lines[-1].text += " " + parsed.pop(0).text
        lines += parsed
    return lines


def _continues(line: _Line, following: _Line) -> bool:
    """A sentence broken by a hard line wrap."""
    if following.after_blank or following.bullet or following.style or line.style:
        return False
    if line.text.endswith((".", "!", "?", ":", ";")):
        return False
    return len(line.text) >= _WRAP_LENGTH and not following.text[0].isupper()


def _heading_style(line: _Line) -> str:
    """How this line shows that it is a heading, or nothing when it is not one."""
    text, words = line.text, line.text.split()
    if line.style.startswith("#") or line.style == "inline":
        return line.style
    if len(words) > 10 or len(text) > 80 or text.endswith((".", ",", ";")):
        return ""
    if line.style:
        return line.style
    known = kind_of(text) != "unknown"
    if line.bullet:
        return "colon" if known and text.endswith(":") else ""
    if text.endswith(":"):
        return "colon"
    if text.isupper() and (known or len(words) > 1):
        return "capitals"
    if not text[0].isupper():
        return ""
    if known and len(words) <= 7:
        return "plain"
    return "plain" if line.after_blank and not line.before_blank and len(words) <= 6 else ""


class _Reader:
    """Walks the lines and keeps track of whether this part of the posting is searched."""

    def __init__(self) -> None:
        self.posting = Posting()
        self.heading = ""
        self.skip_style = ""  # Style of the heading that opened a skipped part.
        self.skip_line = False  # A 'Salary: $70,000' line only skips its own paragraph.

    def read(self, line: _Line) -> None:
        if self.skip_line and line.after_blank:
            self.skip_line = False
        style = _heading_style(line)
        if style:
            self._open(line, style)
            return
        if run_in := _RUN_IN.fullmatch(line.text):
            label, content = run_in[1], run_in[2]
            kind = kind_of(label)
            if kind == "skipped":
                self._skip(label)
                self.skip_line = True
                return
            if kind == "searched":
                self._search(label)
                self._add(content)
                return
        self._add(line.text)

    def _skip(self, heading: str) -> None:
        if heading not in self.posting.skipped_headings:
            self.posting.skipped_headings.append(heading)

    def _search(self, heading: str) -> None:
        self.heading, self.skip_style, self.skip_line = heading, "", False

    def _open(self, line: _Line, style: str) -> None:
        text = line.text.rstrip(": ")
        kind = kind_of(text)
        if kind == "skipped":
            self._skip(text)
            self.skip_style, self.skip_line = style, False
            return
        if kind == "unknown":
            if self.skip_style and not self._same_level(style, line):
                return
            if not self.skip_line:
                self.skip_style = ""
                self._add(text)  # A job title or a one-line skill can look like a heading.
        elif style == "plain" and not self.skip_style:
            self._add(text)
        self._search(text)

    def _same_level(self, style: str, line: _Line) -> bool:
        """An unknown heading ends a skipped part only when it looks like the one before."""
        if style.startswith("#") and self.skip_style.startswith("#"):
            return style <= self.skip_style
        return style == self.skip_style and line.after_blank and not line.before_blank

    def _add(self, text: str) -> None:
        if self.skip_style or self.skip_line:
            return
        for sentence in _sentences(text):
            if not _NOT_THE_JOB.search(sentence):
                self.posting.sentences.append(Sentence(sentence, self.heading))


def _sentences(text: str) -> Iterator[str]:
    start = 0
    for match in _SENTENCE_BREAK.finditer(text):
        if _ABBREVIATION.search(text[max(0, match.start() - 12) : match.start()]):
            continue
        yield text[start : match.start()].strip()
        start = match.end()
    if rest := text[start:].strip():
        yield rest


def read_posting(posting: str) -> Posting:
    reader = _Reader()
    for line in _lines(posting):
        reader.read(line)
    return reader.posting
