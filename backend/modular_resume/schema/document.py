"""Documents: ordered references into the library, plus layout."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import Field, model_validator

from ._base import Model, new_id
from .library import (
    BulletContent,
    EntryCategory,
    EntryContent,
    LibraryContent,
    ProfileContent,
    SkillContent,
    TextContent,
)
from .study import PrintedStudy, print_study


class DocumentType(StrEnum):
    resume = "resume"
    cv = "cv"
    cover_letter = "cover_letter"
    linkedin = "linkedin"


class SectionKind(StrEnum):
    text = "text"  # unbulleted paragraphs: summary, coursework, awards
    entries = "entries"
    bullets = "bullets"  # hybrid layout: bullets from any entry
    skills = "skills"


class LayoutSettings(Model):
    paper: Literal["us-letter", "a4"] = "us-letter"
    font: str = "PT Serif"
    font_size_pt: float = Field(default=9.0, ge=8, le=13)
    line_spacing: float = Field(
        default=1.0, ge=0.9, le=1.5, description="Multiple of the font's natural line height"
    )
    section_spacing_pt: float = Field(
        default=8, ge=0, le=24, description="Height of a blank line set at this font size"
    )
    entry_spacing_pt: float = Field(
        default=8, ge=0, le=24, description="Height of a blank line set at this font size"
    )
    margin_x_in: float = Field(default=0.5, ge=0.4, le=1.5)
    margin_y_in: float = Field(default=0.5, ge=0.4, le=1.5)
    date_format: Literal["mon_yyyy", "month_yyyy", "mm_yyyy", "yyyy"] = "month_yyyy"
    page_limit: int | None = Field(default=1, ge=1, le=30)
    location_place: Literal["beside", "right"] = Field(
        default="beside", description="right: on its own side of the page, with the dates below it"
    )
    study_style: Literal["lines", "compact"] = Field(
        default="lines", description="compact: majors and minors continue the degree line"
    )


class DocItem(Model):
    """One placed piece of library content.

    shared: shows the latest library revision.
    edited: shows `override`; `source_revision` is the revision it diverged from.
    """

    id: str = Field(default_factory=new_id)
    library_id: str
    mode: Literal["shared", "edited"] = "shared"
    source_revision: int = Field(ge=1)
    override: LibraryContent | None = None
    facts_confirmed: bool = Field(
        default=False, description="Required when an override changes a fact field"
    )
    phrasing_id: str | None = None
    visible: bool = True
    show_origin: bool = Field(default=False, description="Bullets sections: print 'at Employer'")
    hidden_parts: list[str] = Field(
        default_factory=list,
        description="Study parts left out here. Ids that no longer exist are ignored",
    )
    children: list[DocItem] = Field(default_factory=list, description="Bullets under an entry")


class DocSection(Model):
    id: str = Field(default_factory=new_id)
    kind: SectionKind
    title: str
    visible: bool = True
    condensed: bool = Field(default=False, description="One line per entry, no bullets")
    condensed_location: bool = Field(default=False, description="Print location in those lines")
    title_first: bool = Field(default=False, description="Lead with the title, then organization")
    items: list[DocItem] = Field(default_factory=list)


class LetterBody(Model):
    recipient_lines: list[str] = Field(default_factory=list)
    date_text: str = ""
    salutation: str = ""
    paragraphs: list[str] = Field(default_factory=list)
    closing: str = "Sincerely,"


class DocumentInput(Model):
    type: DocumentType = DocumentType.resume
    title: str = Field(description="Internal name. Never used in exported file names")
    template_id: str = "classic"
    layout: LayoutSettings = Field(default_factory=LayoutSettings)
    profile: DocItem | None = None
    sections: list[DocSection] = Field(default_factory=list)
    letter: LetterBody | None = None
    direction_id: str | None = None
    application_id: str | None = None
    preset_id: str | None = Field(
        default=None, description="The format checks compare with. A deleted one counts as none"
    )


class Document(DocumentInput):
    id: str
    version: int = Field(ge=1, description="Optimistic lock: send back the version you loaded")
    archived: bool = False
    created_at: datetime
    updated_at: datetime


class DocumentSummary(Model):
    id: str
    type: DocumentType
    title: str
    version: int
    updated_at: datetime
    last_exported_at: datetime | None = None
    changed_since_export: bool = False
    direction_id: str | None = None
    application_id: str | None = None


class ItemUse(DocumentSummary):
    """A document that contains one library item."""

    keeps_own_text: bool = Field(
        description="True when a library edit does not reach this document: every copy is edited"
    )


# Resolved form: what renderers, exporters and checks consume. No library access needed.


class ResolvedBullet(Model):
    item_id: str
    library_id: str
    content: BulletContent
    text: str
    origin: str = ""


class ResolvedEntry(Model):
    item_id: str
    library_id: str
    content: EntryContent
    bullets: list[ResolvedBullet] = Field(default_factory=list)
    printed: PrintedStudy = Field(
        default_factory=PrintedStudy, description="Filled in by ResolvedDocument"
    )


class ResolvedText(Model):
    item_id: str
    library_id: str
    content: TextContent
    text: str


class ResolvedSkill(Model):
    item_id: str
    library_id: str
    content: SkillContent


class ResolvedSection(Model):
    id: str
    kind: SectionKind
    title: str
    condensed: bool = False
    condensed_location: bool = False
    title_first: bool = False
    entries: list[ResolvedEntry] = Field(default_factory=list)
    bullets: list[ResolvedBullet] = Field(default_factory=list)
    texts: list[ResolvedText] = Field(default_factory=list)
    skills: list[ResolvedSkill] = Field(default_factory=list)


class ItemStatus(Model):
    """Drives the Shared / Edited here labels."""

    item_id: str
    library_id: str
    mode: Literal["shared", "edited"]
    used_in: int = Field(description="Number of documents using this library item")
    shared_changed: bool = Field(description="Library text changed since this copy was edited")


class ResolvedDocument(Model):
    """Visible content only. Never contains tags or evidence notes."""

    type: DocumentType
    title: str
    template_id: str
    layout: LayoutSettings
    profile: ProfileContent | None = None
    sections: list[ResolvedSection] = Field(default_factory=list)
    letter: LetterBody | None = None

    @model_validator(mode="after")
    def _words_for_study(self) -> ResolvedDocument:
        """Stored with the export, so a later change of wording cannot alter an old PDF."""
        compact = self.layout.study_style == "compact"
        for section in self.sections:
            for entry in section.entries:
                if entry.printed == PrintedStudy():
                    entry.printed = print_study(entry.content, compact=compact)
        return self


SECTION_FOR_CATEGORY: dict[EntryCategory, str] = {
    EntryCategory.work: "Experience",
    EntryCategory.education: "Education",
    EntryCategory.project: "Projects",
    EntryCategory.award: "Awards",
    EntryCategory.certification: "Certifications",
    EntryCategory.publication: "Publications",
    EntryCategory.volunteering: "Volunteering",
    EntryCategory.training: "Training",
    EntryCategory.career_break: "Experience",
    EntryCategory.other: "Additional",
}
