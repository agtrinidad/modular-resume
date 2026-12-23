"""Fictional documents and PDF helpers for the renderer tests."""

from __future__ import annotations

import io
from typing import Any

import pdfplumber

from modular_resume.schema import (
    BulletContent,
    DateRange,
    EntryContent,
    LayoutSettings,
    Link,
    PartialDate,
    ProfileContent,
    ResolvedBullet,
    ResolvedDocument,
    ResolvedEntry,
    ResolvedSection,
    ResolvedSkill,
    ResolvedText,
    SkillContent,
    TextContent,
    new_id,
)

PROFILE = ProfileContent(
    name="Rowan Okafor-Lind",
    email="rowan@example.com",
    phone="(555) 555-0142",
    location="Pittsburgh, PA",
    links=[Link(label="example.com/rowan", url="https://example.com/rowan")],
)


def bullet(text: str, origin: str = "") -> ResolvedBullet:
    return ResolvedBullet(
        item_id=new_id(), library_id="b", content=BulletContent(text=text), text=text, origin=origin
    )


def text(value: str) -> ResolvedText:
    return ResolvedText(
        item_id=new_id(), library_id="t", content=TextContent(text=value), text=value
    )


def skill(label: str, *items: str) -> ResolvedSkill:
    content = SkillContent(label=label, items=list(items))
    return ResolvedSkill(item_id=new_id(), library_id="s", content=content)


def dates(start: tuple[int, int] | None = None, end: tuple[int, int] | None = None) -> DateRange:
    def part(value: tuple[int, int] | None) -> PartialDate | None:
        return PartialDate(year=value[0], month=value[1]) if value else None

    return DateRange(start=part(start), end=part(end), present=bool(start) and not end)


def entry(*bullets: str, **fields: Any) -> ResolvedEntry:
    return ResolvedEntry(
        item_id=new_id(),
        library_id="e",
        content=EntryContent(**fields),
        bullets=[bullet(b) for b in bullets],
    )


def section(title: str, *content: Any, condensed: bool = False) -> ResolvedSection:
    lists: dict[type, tuple[str, str]] = {
        ResolvedEntry: ("entries", "entries"),
        ResolvedBullet: ("bullets", "bullets"),
        ResolvedText: ("text", "texts"),
        ResolvedSkill: ("skills", "skills"),
    }
    kind, field = lists[type(content[0])]
    return ResolvedSection.model_validate(
        {"id": new_id(), "kind": kind, "title": title, "condensed": condensed, field: list(content)}
    )


def document(*sections: ResolvedSection, **fields: Any) -> ResolvedDocument:
    layout = LayoutSettings(**fields.pop("layout", {}))
    values = {"type": "resume", "title": "Internal", "template_id": "classic", "profile": PROFILE}
    return ResolvedDocument(**{**values, "layout": layout, "sections": sections, **fields})


def work(count: int, bullets: int = 4) -> ResolvedSection:
    """`count` jobs. Ten jobs with four bullets fill a little over one page."""
    return section(
        "Experience",
        *(
            entry(
                *(
                    f"Job {i} task {j} mapped 1,900 stops in Python to show missing shelters"
                    for j in range(bullets)
                ),
                organization=f"Fernhill Trust {i}",
                title="Program Analyst",
                dates=dates((2020, 9), (2022, 5)),
            )
            for i in range(count)
        ),
    )


def pages(pdf: bytes) -> list[Any]:
    return list(pdfplumber.open(io.BytesIO(pdf)).pages)


def lines(page: Any) -> list[dict[str, Any]]:
    """Printed runs, top to bottom: text, left, right, baseline from the page top, font, size."""
    found: dict[float, list[Any]] = {}
    for char in page.chars:
        found.setdefault(round(float(page.height) - char["matrix"][5], 2), []).append(char)
    return [
        {
            "text": "".join(c["text"] for c in chars),
            "x0": min(c["x0"] for c in chars if c["text"].strip()),
            "x1": max(c["x1"] for c in chars if c["text"].strip()),
            "baseline": baseline,
            "font": chars[0]["fontname"],
            "size": chars[0]["size"],
            "chars": chars,
        }
        for baseline, chars in sorted(found.items())
    ]
