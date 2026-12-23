"""Aiming documents at a goal: directions, applications, job terms, versions and Markdown edits."""

from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum
from typing import Literal

from pydantic import Field

from .document import ResolvedDocument
from .library import Model


class DirectionInput(Model):
    """A kind of work the user is aiming for, such as 'Data analyst, public sector'."""

    name: str = Field(min_length=1)
    summary_id: str | None = Field(default=None, description="Library text used as the summary")
    section_order: list[str] = Field(
        default_factory=list, description="Section titles that come first, in this order"
    )
    key_terms: list[str] = Field(
        default_factory=list,
        max_length=500,
        description="Looked for along with the terms of a posting",
    )


class Direction(DirectionInput):
    id: str
    version: int = Field(ge=1, description="Optimistic lock: send back the version you loaded")
    created_at: datetime
    updated_at: datetime


class ApplicationInput(Model):
    company: str = Field(min_length=1)
    role: str = ""
    deadline: date | None = None
    url: str = ""
    posting: str = Field(default="", max_length=100_000)
    notes: str = ""
    direction_id: str | None = None
    added_terms: list[str] = Field(default_factory=list, max_length=500)
    ignored_terms: list[str] = Field(default_factory=list, max_length=500)


class Application(ApplicationInput):
    id: str
    version: int = Field(ge=1, description="Optimistic lock: send back the version you loaded")
    archived: bool = False
    created_at: datetime
    updated_at: datetime


class TermPlace(Model):
    """Where a term appears in the document."""

    section_id: str | None = None
    item_id: str | None = Field(default=None, description="'profile' for the contact details")
    excerpt: str
    written: str = Field(description="The words as the document has them")
    match: Literal["exact", "inflected", "alias"]


class TermHit(Model):
    """A library item that has a term the document lacks."""

    library_id: str
    excerpt: str


class JobTerm(Model):
    term: str
    source: Literal["posting", "direction", "added"]
    sentence: str = Field(default="", description="The posting sentence it was found in")
    heading: str = Field(default="", description="The posting heading above that sentence")
    mentions: int = 1
    places: list[TermPlace] = Field(default_factory=list)
    in_library: list[TermHit] = Field(
        default_factory=list, description="Filled only when `places` is empty"
    )


class TermReport(Model):
    """What was found, never a percentage or a prediction."""

    terms: list[JobTerm]
    ignored: list[str] = Field(description="Terms the user hid that the posting still contains")
    skipped_headings: list[str] = Field(
        description="Parts of the posting not searched, such as benefits and legal text"
    )


class DocumentVersion(Model):
    """A saved state of one document, named by the user."""

    id: str
    document_id: str
    name: str
    created_at: datetime


class CompareSide(Model):
    kind: Literal["document", "version", "export"]
    id: str


class DiffPart(Model):
    text: str
    change: Literal["same", "added", "removed"]


class CompareStatus(StrEnum):
    same = "same"
    changed = "changed"
    left_only = "left_only"
    right_only = "right_only"


class CompareRow(Model):
    kind: Literal["profile", "section", "entry", "bullet", "text", "skill", "letter"]
    status: CompareStatus
    moved: bool = Field(default=False, description="In both, in a different place")
    section: str = Field(description="Title of the section it is in")
    under: str = Field(default="", description="The entry a bullet belongs to")
    left: str = ""
    right: str = ""
    parts: list[DiffPart] = Field(
        default_factory=list, description="Word by word, for changed rows"
    )
    facts_differ: bool = Field(
        default=False, description="An organization, title or date is not the same"
    )


class Comparison(Model):
    left_title: str
    right_title: str
    rows: list[CompareRow]
    layout_changes: list[str]


class JargonWord(Model):
    word: str = Field(min_length=1)
    instead: str = Field(default="", description="A plainer way to say it")


class ExternalScore(Model):
    """A score another service gave an exported file. The user types it in."""

    source: str = Field(default="VMock", min_length=1)
    score: float = Field(ge=0, le=1000)
    out_of: float = Field(default=100, gt=0, le=1000)
    recorded_at: datetime | None = Field(default=None, description="Set by the server")


class MarkdownRecord(Model):
    """What a marked Markdown export contained, kept so edits can be matched later."""

    export_id: str
    document_id: str
    aliases: dict[str, str] = Field(description="Marker to item id, or section id for 's-' markers")
    original: ResolvedDocument


class MarkdownChange(Model):
    """One field whose returned text differs from the document. Applied only when accepted."""

    item_id: str = Field(description="Section id when `field` is 'section_title'")
    field: str = Field(
        description="'text', 'section_title', 'label', 'items', or an entry field such as 'title'"
    )
    label: str = Field(description="What it belongs to, such as 'Analyst, Moss Agency'")
    before: str = Field(description="The document now")
    after: str = Field(description="The returned text")
    value: object = Field(
        description="The new field value: text, a list of text, or a date range object"
    )
    parts: list[DiffPart]
    highlights: list[str] = Field(
        default_factory=list, description="Changed names, dates and numbers to check"
    )
    is_fact: bool = Field(default=False, description="Changes an organization, title or date")
    changed_since_export: bool = Field(
        default=False, description="The document was edited too, so the user picks one"
    )
    exported: str = Field(default="", description="The text as it was exported")
    suspicious: str = Field(
        default="", description="Why the match may be wrong, such as swapped markers"
    )
    preselected: bool = Field(
        default=True, description="False for facts, names, numbers, conflicts and doubtful matches"
    )


class MarkdownUnplaced(Model):
    """Returned text with no certain match. The user places it or leaves it out."""

    kind: Literal["section", "entry", "bullet", "text", "skill"]
    text: str
    reason: str
    section_id: str | None = Field(default=None, description="Known section it was returned under")
    entry_id: str | None = Field(default=None, description="Known entry it was returned under")


class MarkdownReview(Model):
    """A pasted text compared with the document. Nothing has been changed yet."""

    changes: list[MarkdownChange]
    unplaced: list[MarkdownUnplaced]
    not_returned: list[str] = Field(description="Labels of items missing from the text. Kept as is")
    unchanged: int
    matched_by_marker: bool = Field(
        description="False when the text came without markers this document knows"
    )
    warnings: list[str]
