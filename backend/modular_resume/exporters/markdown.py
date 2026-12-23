"""Writes a document as Markdown that people and language models can edit.

See `markdown_grammar` for the format. Layout, alternate wordings and private notes stay out.
"""

from __future__ import annotations

import secrets

from .. import markdown_grammar as g
from ..schema import (
    EntryStatus,
    ExportedFile,
    ExportFormat,
    LetterBody,
    MarkdownExport,
    ProfileContent,
    ResolvedBullet,
    ResolvedDocument,
    ResolvedEntry,
    ResolvedSection,
)
from ._contact_patterns import EMAIL, PHONE, URL

_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"  # no characters that look alike


def to_markdown(
    document: ResolvedDocument, *, markers: bool, include_contact: bool
) -> MarkdownExport:
    return to_markdown_with_map(document, markers=markers, include_contact=include_contact)[0]


def to_markdown_with_map(
    document: ResolvedDocument, *, markers: bool, include_contact: bool
) -> tuple[MarkdownExport, dict[str, str]]:
    """Also returns alias to item id (section id for `s-` aliases). Empty without markers."""
    writer = _Writer(markers)
    export_id = secrets.token_hex(8)
    blocks = [f"---\nformat: {g.FORMAT}\nexport: {export_id}\n---"]
    profile = document.profile
    withheld = [] if include_contact or profile is None else _contact_fields(profile)
    blocks += _profile(profile, include_contact)
    if markers:
        blocks.append(g.NOTICE)
    for section in document.sections:
        blocks += writer.section(section)
    if document.letter is not None:
        blocks += _letter(document.letter)
    warnings = [] if include_contact else _stray_contacts(document)
    return (
        MarkdownExport(
            text="\n\n".join(blocks) + "\n",
            markers=markers,
            export_id=export_id,
            withheld=withheld,
            warnings=warnings,
        ),
        writer.aliases,
    )


class _Writer:
    def __init__(self, markers: bool) -> None:
        self.markers = markers
        self.aliases: dict[str, str] = {}

    def mark(self, line: str, kind: g.AliasKind, item_id: str) -> str:
        """Aliases are random for each export, so internal ids never leave the app."""
        if not self.markers:
            return line
        while True:
            alias = f"{kind}-" + "".join(secrets.choice(_ALPHABET) for _ in range(4))
            if alias not in self.aliases:
                self.aliases[alias] = item_id
                return g.with_marker(line, alias)

    def section(self, section: ResolvedSection) -> list[str]:
        blocks = [self.mark(g.heading(2, g.escape(section.title)), "s", section.id)]
        for entry in section.entries:
            blocks += self.entry(entry)
        if section.bullets:
            blocks.append("\n".join(map(self.bullet, section.bullets)))
        for text in section.texts:
            blocks.append(self.mark(g.escape_block(text.text) or g.EMPTY, "t", text.item_id))
        for skill in section.skills:
            line = g.skill_line(skill.content.label, skill.content.items)
            blocks.append(self.mark(line, "k", skill.item_id))
        return blocks

    def entry(self, entry: ResolvedEntry) -> list[str]:
        c = entry.content
        # Wording left over from another status is not part of the document.
        unfinished = c.status is EntryStatus.not_completed
        title = g.heading(3, g.escape(c.title), g.escape(c.organization))
        blocks = [self.mark(title, "e", entry.item_id)]
        values = [
            ("Category", c.category.value),
            ("Dates", g.show_dates(c.dates)),
            ("Status", "" if c.status is EntryStatus.not_stated else g.show_status(c.status)),
            ("Unfinished wording", c.unfinished_wording if unfinished else ""),
            ("Descriptor", c.descriptor),
            ("Location", c.location),
            ("URL", c.url),
            ("Scope", c.scope_line),
        ]
        lines = [g.field(name, g.escape(value)) for name, value in values if value]
        lines += map(g.study_line, c.study)
        lines += [g.field("Detail", g.escape(detail)) for detail in c.details]
        blocks.append("\n".join(lines))
        if entry.bullets:
            blocks.append("\n".join(map(self.bullet, entry.bullets)))
        return blocks

    def bullet(self, bullet: ResolvedBullet) -> str:
        text = g.escape_block(bullet.text, indent="  ") or g.EMPTY
        if bullet.origin:
            text += f" | {g.escape(bullet.origin)}"
        return self.mark(f"- {text}", "b", bullet.item_id)


def _profile(profile: ProfileContent | None, include_contact: bool) -> list[str]:
    if profile is None:
        return ["#"]
    lines = [g.field("Headline", g.escape(profile.headline))] if profile.headline else []
    if include_contact:
        contact = (
            ("Email", profile.email),
            ("Phone", profile.phone),
            ("Location", profile.location),
        )
        lines += [g.field(name, g.escape(value)) for name, value in contact if value]
        lines += [
            g.field("Link", f"{g.escape(x.label)} | {g.escape(x.url)}".strip())
            for x in profile.links
        ]
    name = g.heading(1, g.escape(profile.name))
    return [name, "\n".join(lines)] if lines else [name]


def _letter(letter: LetterBody) -> list[str]:
    lines = [g.field("Date", g.escape(letter.date_text))] if letter.date_text else []
    lines += [g.field("To", g.escape(x)) for x in letter.recipient_lines]
    if letter.salutation:
        lines.append(g.field("Salutation", g.escape(letter.salutation)))
    blocks = [g.LETTER_RULE, "\n".join(lines)] if lines else [g.LETTER_RULE]
    blocks += [g.escape_block(p) or g.EMPTY for p in letter.paragraphs]
    return [*blocks, g.field("Closing", g.escape(letter.closing))]


def _contact_fields(profile: ProfileContent) -> list[str]:
    names = ("email", "phone", "location", "links")
    return [name for name in names if getattr(profile, name)]


def _stray_contacts(document: ResolvedDocument) -> list[str]:
    """Contact details typed into other text are exported, so point them out."""
    places: list[tuple[str, list[str]]] = []
    if document.profile:
        places.append(("the headline", [document.profile.headline]))
    for section in document.sections:
        texts = [section.title, *(t.text for t in section.texts)]
        texts += [b.text for b in section.bullets]
        texts += [x for k in section.skills for x in (k.content.label, *k.content.items)]
        for entry in section.entries:
            c = entry.content
            texts += [c.title, c.organization, c.descriptor, c.location, c.url, c.scope_line]
            unfinished = c.status is EntryStatus.not_completed
            texts += [c.unfinished_wording if unfinished else ""]
            texts += [*(x for p in c.study for x in (p.label, p.text))]
            texts += [*c.details, *(b.text for b in entry.bullets)]
        places.append((f"the section '{section.title}'", texts))
    if document.letter:
        x = document.letter
        texts = [*x.recipient_lines, x.salutation, *x.paragraphs, x.closing]
        places.append(("the letter", texts))
    known = []
    if document.profile:
        p = document.profile
        known = [v for v in (p.email, p.phone, *(x.url for x in p.links)) if len(v) > 4]
    warnings: list[str] = []
    for place, texts in places:
        for name, pattern in (
            ("An email address", EMAIL),
            ("A phone number", PHONE),
            ("A web address", URL),
        ):
            found = [m.group() for t in texts for m in pattern.finditer(t)]
            for value in dict.fromkeys(found):
                warnings.append(f"{name} appears in {place}: {value}")
        for value in known:
            if any(value in t for t in texts) and not any(value in w for w in warnings):
                warnings.append(f"A contact detail appears in {place}: {value}")
    return warnings


class MarkdownExporter:
    format = ExportFormat.markdown

    def export(self, document: ResolvedDocument, filename_stem: str) -> ExportedFile:
        text = to_markdown(document, markers=False, include_contact=True).text
        return ExportedFile(
            filename=f"{filename_stem}.md",
            media_type="text/markdown; charset=utf-8",
            data=text.encode(),
        )


PLUGIN = MarkdownExporter()
