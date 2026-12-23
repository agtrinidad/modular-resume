"""Makes Typst's SVG safe to insert into the interface's own page.

Typst draws text as outlines, so the only user text that survives in the markup is a link
address. Typst also escapes quotes inside attributes, which keeps these patterns reliable.
"""

from __future__ import annotations

import html
import re

_ANCHOR = re.compile(r"<a\b[^\"<>]*(?:\"[^\"]*\"[^\"<>]*)*>")
# These start with fixed text because a page has thousands of glyphs and Python finds
# fixed text far faster than a pattern.
_HREF = re.compile(r"href=\"([^\"]*)\"")
_EXTERNAL = re.compile(r"href=\"(?!#|data:image/)[^\"]*\"")
_SAFE = re.compile(r"(?:https?://|mailto:)[^\s\x00-\x1f]+", re.IGNORECASE)


def _anchor(match: re.Match[str]) -> str:
    found = _HREF.search(match.group())
    url = html.unescape(found.group(1)) if found else ""
    if not _SAFE.fullmatch(url):
        return "<a>"
    # A new tab, so that a click never replaces the editor.
    return f'<a href="{html.escape(url)}" target="_blank" rel="noopener noreferrer">'


def safe_page(svg: str, page: int) -> str:
    """Prefixes ids with the page number, because pages share glyph ids."""
    parts: list[str] = []
    end = 0
    for anchor in _ANCHOR.finditer(svg):
        parts += [_inner(svg[end : anchor.start()], page), _anchor(anchor)]
        end = anchor.end()
    return "".join([*parts, _inner(svg[end:], page)])


def _inner(markup: str, page: int) -> str:
    markup = _EXTERNAL.sub('href="#"', markup)
    for start in (' id="', 'href="#', '="url(#'):
        markup = markup.replace(start, f"{start}p{page}-")
    return markup
