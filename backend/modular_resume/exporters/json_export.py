"""Everything in the exported document as JSON, plus a mapping to JSON Resume (jsonresume.org)."""

from __future__ import annotations

import json
from typing import Any

from ..schema import (
    EntryCategory,
    ExportedFile,
    ExportFormat,
    PartialDate,
    ResolvedDocument,
    ResolvedEntry,
    SectionKind,
)

FORMAT = "modular-resume-document"
VERSION = 1


class JsonExporter:
    format = ExportFormat.json

    def export(self, document: ResolvedDocument, filename_stem: str) -> ExportedFile:
        return ExportedFile(
            filename=f"{filename_stem}.json",
            media_type="application/json",
            data=to_json(document).encode(),
        )


def to_json(document: ResolvedDocument) -> str:
    # The title is the user's private name for the document, such as "Second choice, Acme".
    body = document.model_dump(mode="json", exclude={"title"})
    whole = {"format": FORMAT, "version": VERSION, "document": body}
    return json.dumps(whole, ensure_ascii=False, indent=2) + "\n"


def from_json(text: str) -> ResolvedDocument:
    """Reads what `to_json` wrote. ValueError for another format or version."""
    whole = json.loads(text)
    if not isinstance(whole, dict) or whole.get("format") != FORMAT:
        raise ValueError("Not a Modular Resume document")
    if whole.get("version") != VERSION:
        raise ValueError(f"Written by another version of the format: {whole.get('version')}")
    return ResolvedDocument.model_validate({"title": "", **whole["document"]})


def to_json_resume(document: ResolvedDocument) -> dict[str, Any]:
    """Maps to JSON Resume 1.0. Section titles, layout and letters have no place there."""
    root: dict[str, Any] = {
        "$schema": "https://raw.githubusercontent.com/jsonresume/resume-schema/v1.0.0/schema.json"
    }
    summary = [t.text for s in document.sections if s.kind is SectionKind.text for t in s.texts]
    basics = _basics(document, summary)
    if basics:
        root["basics"] = basics
    for section in document.sections:
        for entry in section.entries:
            key, row = _entry(entry)
            root.setdefault(key, []).append(row)
        for skill in section.skills:
            row = {"name": skill.content.label, "keywords": skill.content.items}
            root.setdefault("skills", []).append(_filled(row))
        if section.bullets:
            # Bullets shown without an employer still belong to the person's work.
            row = {"name": section.title, "highlights": [b.text for b in section.bullets]}
            root.setdefault("projects", []).append(row)
    return root


def _basics(document: ResolvedDocument, summary: list[str]) -> dict[str, Any]:
    p = document.profile
    if p is None:
        return _filled({"summary": "\n\n".join(summary)})
    # The format wants a city and a region, and one text cannot be split reliably otherwise.
    city, _, region = p.location.partition(", ")
    return _filled(
        {
            "name": p.name,
            "label": p.headline,
            "email": p.email,
            "phone": p.phone,
            "url": p.links[0].url if p.links else "",
            "summary": "\n\n".join(summary),
            "location": _filled({"city": city, "region": region}),
            "profiles": [_filled({"network": x.label, "url": x.url}) for x in p.links[1:]],
        }
    )


def _entry(entry: ResolvedEntry) -> tuple[str, dict[str, Any]]:
    c = entry.content
    highlights = [b.text for b in entry.bullets]
    span = {"startDate": _iso(c.dates.start), "endDate": _iso(c.dates.end)}
    prose = "\n".join(x for x in (c.scope_line, *c.details) if x)
    title = f"{c.title} ({c.descriptor})" if c.descriptor else c.title
    # These four hold one date and no highlights, so their bullets join the summary.
    single = {"summary": "\n".join(x for x in (prose, *highlights) if x), "url": c.url}
    day = _iso(c.dates.end or c.dates.start)
    match c.category:
        case EntryCategory.education:
            gpa = next((d for d in c.details if d.upper().startswith("GPA:")), "")
            others = [d for d in c.details if d != gpa]
            row = {
                "institution": c.organization,
                "studyType": title,
                "score": gpa[4:].strip(),
                "courses": [*others, *highlights],
                "url": c.url,
                **span,
            }
            return "education", _filled(row)
        case EntryCategory.award:
            row = {"title": title, "awarder": c.organization, "date": day, **single}
            return "awards", _filled({**row, "url": ""})
        case EntryCategory.certification:
            return "certificates", _filled(
                {"name": title, "issuer": c.organization, "date": day, "url": c.url}
            )
        case EntryCategory.publication:
            row = {"name": title, "publisher": c.organization, "releaseDate": day, **single}
            return "publications", _filled(row)
        case EntryCategory.volunteering:
            row = {"organization": c.organization, "position": title, "url": c.url, **span}
            return "volunteer", _filled({**row, "summary": prose, "highlights": highlights})
        case EntryCategory.project:
            row = {"name": title, "entity": c.organization, "description": prose, "url": c.url}
            return "projects", _filled({**row, **span, "highlights": highlights})
        case _:
            row = {"name": c.organization, "position": title, "location": c.location, "url": c.url}
            return "work", _filled({**row, **span, "summary": prose, "highlights": highlights})


def _iso(date: PartialDate | None) -> str:
    if date is None:
        return ""
    return f"{date.year}-{date.month:02}" if date.month else str(date.year)


def _filled(row: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in row.items() if v not in ("", [], {}, None)}


PLUGIN = JsonExporter()
