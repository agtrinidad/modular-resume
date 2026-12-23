"""What the rules have in common: the rule type, scoping and word handling."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field

from ...interfaces import CheckContext
from ...schema import (
    CheckCategory,
    DocumentType,
    EntryCategory,
    Finding,
    PartialDate,
    ResolvedBullet,
    ResolvedDocument,
    ResolvedEntry,
    ResolvedSection,
    RuleInfo,
    Severity,
)

RESUME, CV = DocumentType.resume.value, DocumentType.cv.value
LETTER, LINKEDIN = DocumentType.cover_letter.value, DocumentType.linkedin.value
ALL_TYPES = [RESUME, CV, LETTER, LINKEDIN]
PRINTED = [RESUME, CV, LETTER]
WITH_ENTRIES = [RESUME, CV, LINKEDIN]

# Bullets under these describe work someone did. Degrees, awards and the rest are not judged
# as if they were jobs.
WORK_LIKE = frozenset({EntryCategory.work, EntryCategory.project, EntryCategory.volunteering})
_OTHER_SECTIONS = re.compile(
    r"\b(education|awards?|hono[u]?rs?|certifications?|licen[sc]es?|publications?|presentations?|"
    r"skills?|interests?|hobbies|languages?|coursework|courses|training|memberships?|"
    r"affiliations?|references|summary|profile|patents?|tools)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class CheckRule:
    info: RuleInfo
    check: Callable[[CheckContext], list[Finding]]
    needs_pdf: bool = False
    applies: Callable[[ResolvedDocument], bool] = field(default=lambda document: True)

    def run(self, context: CheckContext) -> list[Finding]:
        return self.check(context)

    def finding(
        self,
        message: str,
        *,
        section: ResolvedSection | None = None,
        item_id: str | None = None,
        field: str | None = None,
        excerpt: str = "",
    ) -> Finding:
        return Finding(
            rule_id=self.info.id,
            severity=self.info.severity,
            category=self.info.category,
            message=message,
            section_id=section.id if section else None,
            item_id=item_id,
            field=field,
            excerpt=excerpt,
        )


def rule_info(
    id: str,
    name: str,
    explanation: str,
    category: CheckCategory,
    severity: Severity,
    document_types: list[str],
    *,
    version: int = 1,
    needs_format: bool = False,
    experimental: bool = False,
) -> RuleInfo:
    return RuleInfo(
        id=id,
        version=version,
        name=name,
        explanation=explanation,
        category=category,
        severity=severity,
        document_types=document_types,
        needs_format=needs_format,
        experimental=experimental,
    )


@dataclass(frozen=True)
class PlacedBullet:
    section: ResolvedSection
    entry: ResolvedEntry | None
    bullet: ResolvedBullet

    @property
    def text(self) -> str:
        return self.bullet.text.strip()


def printed_bullets(document: ResolvedDocument) -> Iterator[PlacedBullet]:
    for section in document.sections:
        if section.condensed:
            continue  # Condensed entries print on one line, without their bullets.
        for entry in section.entries:
            for bullet in entry.bullets:
                yield PlacedBullet(section, entry, bullet)
        for bullet in section.bullets:
            yield PlacedBullet(section, None, bullet)


def work_bullets(document: ResolvedDocument) -> Iterator[PlacedBullet]:
    for placed in printed_bullets(document):
        if not placed.text or _OTHER_SECTIONS.search(placed.section.title):
            continue
        if placed.entry is None or placed.entry.content.category in WORK_LIKE:
            yield placed


@dataclass(frozen=True)
class Prose:
    """Any stretch of running text, with where it came from."""

    text: str
    section: ResolvedSection | None = None
    item_id: str | None = None
    field: str | None = None


def prose(document: ResolvedDocument) -> Iterator[Prose]:
    for placed in printed_bullets(document):
        yield Prose(placed.text, placed.section, placed.bullet.item_id)
    for section in document.sections:
        for text in section.texts:
            yield Prose(text.text, section, text.item_id)
    if document.letter is not None:
        for number, paragraph in enumerate(document.letter.paragraphs):
            yield Prose(paragraph, field=f"letter.paragraphs.{number}")


def entries(document: ResolvedDocument) -> Iterator[tuple[ResolvedSection, ResolvedEntry]]:
    for section in document.sections:
        for entry in section.entries:
            yield section, entry


def entry_name(entry: ResolvedEntry) -> str:
    return entry.content.organization or entry.content.title or "This entry"


MONTHS = (
    "January", "February", "March", "April", "May", "June", "July", "August", "September",
    "October", "November", "December",
)  # fmt: skip


def show_date(date: PartialDate) -> str:
    return f"{MONTHS[date.month - 1]} {date.year}" if date.month else str(date.year)


WORD = re.compile(r"[^\W\d_]+(?:['\u2019-][^\W\d_]+)*")


def words(text: str) -> list[str]:
    return WORD.findall(text)


def comparable(text: str) -> str:
    """Letters and digits only, so punctuation and case never hide a match."""
    return " ".join(re.findall(r"\w+", text.casefold()))


def quoted(text: str, limit: int = 60) -> str:
    return f'"{text}"' if len(text) <= limit else f'"{text[:limit].rstrip()}..."'
