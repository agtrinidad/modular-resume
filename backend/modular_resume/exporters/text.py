"""Plain text for application forms that strip formatting."""

from __future__ import annotations

from ..schema import (
    DateRange,
    ExportedFile,
    ExportFormat,
    PartialDate,
    ResolvedBullet,
    ResolvedDocument,
    ResolvedEntry,
    ResolvedSection,
    with_status,
)

_MONTHS = (
    "January February March April May June July August September October November December".split()
)
Style = str  # one of LayoutSettings.date_format


class TextExporter:
    format = ExportFormat.text

    def export(self, document: ResolvedDocument, filename_stem: str) -> ExportedFile:
        return ExportedFile(
            filename=f"{filename_stem}.txt",
            media_type="text/plain; charset=utf-8",
            data=to_text(document).encode(),
        )


def to_text(document: ResolvedDocument) -> str:
    blocks: list[list[str]] = []
    profile = document.profile
    if profile is not None:
        links = [
            f"{x.label}: {x.url}" if x.label and x.label not in x.url else x.url
            for x in profile.links
        ]
        contact = [profile.location, profile.email, profile.phone, *links]
        blocks.append([profile.name, profile.headline, " | ".join(x for x in contact if x)])
    for section in document.sections:
        blocks += _section(section, document.layout.date_format)
    letter = document.letter
    if letter is not None:
        blocks += [[letter.date_text], letter.recipient_lines, [letter.salutation]]
        blocks += [[p] for p in letter.paragraphs]
        blocks.append([letter.closing, profile.name if profile else ""])
    kept = [[line.strip() for line in block if line.strip()] for block in blocks]
    return "\n\n".join("\n".join(block) for block in kept if block) + "\n"


def _section(section: ResolvedSection, style: Style) -> list[list[str]]:
    title = [section.title.upper()]
    if section.condensed:
        return [title + [_condensed(e, section, style) for e in section.entries]]
    if section.entries:
        first, *rest = [_entry(e, section, style) for e in section.entries]
        return [title + first, *rest]
    lines = [_bullet(b) for b in section.bullets]
    lines += [t.text for t in section.texts]
    for skill in section.skills:
        items = ", ".join(skill.content.items)
        lines.append(f"{skill.content.label}: {items}" if skill.content.label else items)
    return [title + lines]


def _entry(entry: ResolvedEntry, section: ResolvedSection, style: Style) -> list[str]:
    c = entry.content
    # The place belongs to the organization, on whichever line that is.
    lead, *rest = [x for x in (c.organization, entry.printed.title) if x] or [""]
    heads = [", ".join(x for x in (lead, c.location) if x), *rest]
    return [
        *(reversed(heads) if section.title_first else heads),
        with_status(show_range(c.dates, style), entry.printed),
        c.url,
        c.scope_line,
        *entry.printed.lines,
        *c.details,
        *map(_bullet, entry.bullets),
    ]


def _condensed(entry: ResolvedEntry, section: ResolvedSection, style: Style) -> str:
    c = entry.content
    names = [c.organization, entry.printed.title]
    if section.title_first:
        names.reverse()
    place = c.location if section.condensed_location else ""
    dates = with_status(show_range(c.dates, style), entry.printed)
    return ", ".join(x for x in (*names, place, dates) if x)


def _bullet(bullet: ResolvedBullet) -> str:
    return f"- {bullet.text} ({bullet.origin})" if bullet.origin else f"- {bullet.text}"


def show_range(dates: DateRange, style: Style) -> str:
    end = "Present" if dates.present else _show(dates.end, style)
    return " - ".join(dict.fromkeys(x for x in (_show(dates.start, style), end) if x))


def _show(date: PartialDate | None, style: Style) -> str:
    if date is None:
        return ""
    if date.month is None or style == "yyyy":
        return str(date.year)
    if style == "mm_yyyy":
        return f"{date.month:02}/{date.year}"
    name = _MONTHS[date.month - 1]
    return f"{name[:3] if style == 'mon_yyyy' else name} {date.year}"


PLUGIN = TextExporter()
