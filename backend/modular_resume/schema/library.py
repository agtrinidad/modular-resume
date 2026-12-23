"""Library content: written once, referenced by many documents."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import Field, model_validator

from ._base import Model, new_id
from .study import EntryStatus, StudyPart


class PartialDate(Model):
    """A date that keeps the precision the user gave. Never invent a month."""

    year: int = Field(ge=1900, le=2100)
    month: int | None = Field(default=None, ge=1, le=12)


class DateRange(Model):
    start: PartialDate | None = None
    end: PartialDate | None = None
    present: bool = False

    @model_validator(mode="after")
    def _present_has_no_end(self) -> DateRange:
        if self.present and self.end is not None:
            raise ValueError("A range that is still current cannot have an end date")
        return self


class Link(Model):
    label: str = ""
    url: str


class EntryCategory(StrEnum):
    work = "work"
    education = "education"
    project = "project"
    award = "award"
    certification = "certification"
    publication = "publication"
    volunteering = "volunteering"
    training = "training"
    career_break = "career_break"
    other = "other"


class Phrasing(Model):
    """An alternate wording of the same claim, optionally for one direction."""

    id: str = Field(default_factory=new_id)
    text: str
    direction_id: str | None = None


class ProfileContent(Model):
    kind: Literal["profile"] = "profile"
    name: str
    headline: str = ""
    email: str = ""
    phone: str = ""
    location: str = ""
    links: list[Link] = Field(default_factory=list)


class EntryContent(Model):
    """organization, title, dates, status and study are facts: see FACT_FIELDS."""

    kind: Literal["entry"] = "entry"
    category: EntryCategory = EntryCategory.work
    organization: str = ""
    title: str = ""
    descriptor: str = Field(default="", description="Optional clarifier printed beside the title")
    location: str = ""
    dates: DateRange = Field(default_factory=DateRange)
    url: str = ""
    scope_line: str = Field(default="", description="Team size, budget or region")
    details: list[str] = Field(
        default_factory=list, description="Short unbulleted lines that have no field of their own"
    )
    study: list[StudyPart] = Field(
        default_factory=list, description="Majors, minors, GPA and the like, in printed order"
    )
    status: EntryStatus = EntryStatus.not_stated
    unfinished_wording: str = Field(
        default="",
        description="For not_completed: replaces 'Coursework toward [degree]'. [degree] is optional",
    )


class BulletContent(Model):
    kind: Literal["bullet"] = "bullet"
    text: str
    phrasings: list[Phrasing] = Field(default_factory=list)


class TextContent(Model):
    """An unbulleted paragraph: a summary, coursework or an award line."""

    kind: Literal["text"] = "text"
    text: str
    phrasings: list[Phrasing] = Field(default_factory=list)


class SkillContent(Model):
    """One skill line, such as 'Languages: Python, SQL'."""

    kind: Literal["skill"] = "skill"
    label: str = ""
    items: list[str] = Field(default_factory=list)


LibraryContent = Annotated[
    ProfileContent | EntryContent | BulletContent | TextContent | SkillContent,
    Field(discriminator="kind"),
]

FACT_FIELDS = frozenset({"organization", "title", "dates", "study", "status", "unfinished_wording"})


class LibraryItemInput(Model):
    content: LibraryContent
    parent_id: str | None = Field(default=None, description="For a bullet: its entry")
    tags: list[str] = Field(default_factory=list)
    evidence_note: str = Field(default="", description="Private. Never leaves in a shared export")


class LibraryItem(LibraryItemInput):
    id: str
    revision: int = Field(ge=1)
    archived: bool = False
    created_at: datetime
    updated_at: datetime


class LibraryRevision(Model):
    item_id: str
    revision: int
    content: LibraryContent
    created_at: datetime
