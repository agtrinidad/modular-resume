"""Separates the returned document from what a chat reply puts around it."""

from __future__ import annotations

import re
from typing import NamedTuple

from .. import markdown_grammar as g
from ..interfaces import InvalidInputError

MAX_CHARACTERS = 1_000_000
_FENCE = re.compile(r"\s*(?:`{3,}|~{3,})[\w-]*\s*")
_STRUCTURE = re.compile(r"\s*#{1,6}(?:\s|$)|.*(?<!\\)\{#[a-z]-", re.DOTALL)
_MARKED = re.compile(r"(?<!\\)\{#[a-z]-[0-9a-z]+\}")


class Reply(NamedTuple):
    export_id: str | None
    lines: list[tuple[int, str]]
    around: list[str]  # text outside a code block that holds the document


def read_reply(text: str) -> Reply:
    if len(text) > MAX_CHARACTERS:
        raise InvalidInputError(
            "This text is too long to review. Paste only the resume, up to 1,000,000 characters"
        )
    text = text.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")
    lines, around = _unfenced(lines)
    lines = _unquoted(lines)
    export_id, skip = g.front_matter(lines)
    # Skipped lines stay as blanks, so the text on either side is not joined.
    kept = [(i, "" if i in skip else line) for i, line in enumerate(lines)]
    return Reply(export_id, kept, around)


def _unquoted(lines: list[str]) -> list[str]:
    """Some replies quote the whole document, which puts '>' before every line."""
    if not any(re.match(r"\s*>\s*#{1,6}\s", line) for line in lines):
        return lines
    return [re.sub(r"^\s*> ?", "", line) for line in lines]


def _unfenced(lines: list[str]) -> tuple[list[str], list[str]]:
    fences = [i for i, line in enumerate(lines) if _FENCE.fullmatch(line)]
    if not fences:
        return lines, []
    parts: list[tuple[bool, list[str]]] = []
    start, inside = 0, False
    for i in [*fences, len(lines)]:
        parts.append((inside, lines[start:i]))
        start, inside = i + 1, not inside
    # Without a document inside, the marks are strays and everything counts.
    whole = any(inside and any(map(_STRUCTURE.match, part)) for inside, part in parts)
    kept: list[str] = []
    around: list[str] = []
    for inside, part in parts:
        said = "\n".join(part).strip()
        if inside or not whole or _MARKED.search(said):
            kept += [*part, ""]
        elif said:
            around.append(said)
    return kept, around
