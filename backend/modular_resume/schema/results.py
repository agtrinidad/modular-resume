"""Results passed between modules and to the interface."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import Field

from ._base import Model, new_id
from .document import LayoutSettings, ResolvedDocument, SectionKind
from .library import EntryContent, ProfileContent, SkillContent
from .tailoring import ExternalScore


class PageSpot(Model):
    """Where one field starts on the page, in points from the top left corner."""

    page: int = Field(description="Counted from 1")
    x: float
    y: float
    item_id: str | None = None
    section_id: str | None = None
    field: str


class Preview(Model):
    pages: list[str] = Field(description="One SVG string per page")
    page_count: int
    page_limit: int | None
    overflow_lines: int = Field(description="Approximate lines past the limit; 0 when it fits")
    fill_percent: float = Field(description="How full the last page is")
    spots: list[PageSpot] = Field(
        default_factory=list, description="In reading order. Empty when the template marks none"
    )


class FitSuggestion(Model):
    item_id: str
    text: str
    lines_saved: int
    cut_words: int = Field(
        default=0, description="Cutting this many words saves the lines; 0 means hide the bullet"
    )


class FitResult(Model):
    fits: bool
    layout: LayoutSettings
    changes: list[str] = Field(
        description="Plain descriptions, such as 'Side margins 0.60 to 0.50 in'"
    )
    suggestions: list[FitSuggestion] = Field(
        default_factory=list, description="Bullets the user could hide. Never applied automatically"
    )


class TemplateInfo(Model):
    id: str
    version: str
    name: str
    description: str
    document_types: list[str]
    fonts: list[str]
    layout_minimums: LayoutSettings
    supports: list[str] = Field(
        default_factory=list,
        description="Features the template prints: study, location_right, title_first",
    )


class FormatPreset(Model):
    id: str = Field(default_factory=new_id)
    name: str
    template_id: str = "classic"
    layout: LayoutSettings = Field(default_factory=LayoutSettings)
    section_order: list[str] = Field(default_factory=list, description="Expected section titles")
    required_sections: list[str] = Field(default_factory=list)
    description: str = ""
    built_in: bool = Field(default=False, description="Ships with the app and cannot be changed")
    checks: list[str] = Field(
        default_factory=list, description="Ids of rules that run only with this format"
    )


class Severity(StrEnum):
    error = "error"
    suggestion = "suggestion"
    note = "note"  # private and neutral, such as a date gap


class CheckCategory(StrEnum):
    writing = "writing"
    layout = "layout"
    facts = "facts"
    extraction = "extraction"


class RuleInfo(Model):
    id: str
    version: int
    name: str
    explanation: str = Field(description="What the rule looks for and why, in plain words")
    category: CheckCategory
    severity: Severity
    document_types: list[str]
    needs_format: bool = Field(
        default=False, description="Runs only when the chosen format lists it"
    )
    experimental: bool = False


class Finding(Model):
    rule_id: str
    severity: Severity
    category: CheckCategory
    message: str
    section_id: str | None = None
    item_id: str | None = None
    field: str | None = None
    excerpt: str = Field(default="", description="Exact text that triggered the rule")
    dismissed: bool = False


class CheckReport(Model):
    """Open items only. Deliberately has no score."""

    ruleset_version: str
    findings: list[Finding]
    rules_run: list[str]


class Dismissal(Model):
    document_id: str
    rule_id: str
    item_id: str | None = None
    reason: str = ""


class SourceLine(Model):
    number: int
    text: str
    page: int | None = None


class ImportEntry(Model):
    content: EntryContent
    bullets: list[str] = Field(default_factory=list)
    source_lines: list[int] = Field(default_factory=list)
    uncertain_fields: list[str] = Field(default_factory=list)


class ImportSection(Model):
    title: str
    kind: SectionKind
    entries: list[ImportEntry] = Field(default_factory=list)
    texts: list[str] = Field(
        default_factory=list, description="Summary paragraphs or loose bullets"
    )
    skills: list[SkillContent] = Field(default_factory=list)
    source_lines: list[int] = Field(default_factory=list)


class ImportDraft(Model):
    """Staged import. Nothing reaches the library until it is committed."""

    id: str = Field(default_factory=new_id)
    filename: str
    format: Literal["pdf", "docx", "json_resume", "markdown"]
    source: list[SourceLine]
    profile: ProfileContent
    profile_source_lines: list[int] = Field(default_factory=list)
    uncertain_profile_fields: list[str] = Field(default_factory=list)
    sections: list[ImportSection] = Field(default_factory=list)
    unassigned: list[int] = Field(
        default_factory=list, description="Source line numbers not used anywhere above"
    )
    warnings: list[str] = Field(default_factory=list)


class ExportFormat(StrEnum):
    pdf = "pdf"
    docx = "docx"
    markdown = "markdown"
    text = "text"
    json = "json"


class ExportedFile(Model):
    filename: str
    media_type: str
    data: bytes


class SnapshotInfo(Model):
    id: str
    document_id: str
    label: str = ""
    format: ExportFormat
    filename: str
    sha256: str
    renderer: str = Field(description="Renderer name and version")
    template_id: str
    template_version: str
    ruleset_version: str
    created_at: datetime
    external_score: ExternalScore | None = None


class VerifyResult(Model):
    original_intact: bool
    rerender_matches: bool | None = Field(description="None when the format is not re-rendered")
    message: str


class MarkdownExport(Model):
    text: str
    markers: bool
    export_id: str
    withheld: list[str] = Field(description="Field names left out, such as 'phone'")
    warnings: list[str] = Field(description="Contact details found inside other text, for example")


class RenderInput(Model):
    """Everything needed to reproduce a render later."""

    document: ResolvedDocument
    timestamp: int = Field(description="Fixed Unix time stamped into the PDF")
