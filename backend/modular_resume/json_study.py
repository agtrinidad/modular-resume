"""How a degree is written in JSON Resume, shared by the writer and the reader.

JSON Resume has one field each for the degree, its area, a score and courses. What does not fit,
such as a minor or whether the degree was finished, goes under KEY beside them. Other programs
skip that key, and the format allows it.
"""

from __future__ import annotations

import re
from typing import Any

from pydantic import Field, ValidationError

from .schema import (
    EntryCategory,
    EntryContent,
    EntryStatus,
    Model,
    StudyKind,
    StudyPart,
    print_study,
)

KEY = "modularResume"
_EXPECTED = re.compile(r"(?:^|(?<=\S) )\(expected\)$", re.IGNORECASE)
_GPA_DETAIL = re.compile(r"GPA(?::\s*|\s+)(?=\d)", re.IGNORECASE)
# Every other category shares the 'work' list.
_NOT_WORK = {
    EntryCategory.education,
    EntryCategory.project,
    EntryCategory.volunteering,
    EntryCategory.award,
    EntryCategory.certification,
    EntryCategory.publication,
}


class ExtraPart(Model):
    """A study part without its id, which means nothing outside the app."""

    kind: StudyKind
    label: str = ""
    text: str
    in_progress: bool = False


class Extra(Model):
    title: str | None = Field(default=None, description="When studyType says it differently")
    descriptor: str = ""
    location: str = ""
    scope_line: str = ""
    details: list[str] = Field(default_factory=list)
    highlights: list[str] = Field(default_factory=list)
    study: list[ExtraPart] = Field(default_factory=list)
    status: EntryStatus = EntryStatus.not_stated
    unfinished_wording: str = ""
    current: bool = Field(default=False, description="The end date is left out on purpose")

    def parts(self) -> list[StudyPart]:
        return [StudyPart(**p.model_dump()) for p in self.study]


def standard(content: EntryContent) -> dict[str, Any]:
    """The fields every JSON Resume reader knows. An unearned degree never reads as earned."""
    title = f"{content.title} ({content.descriptor})" if content.descriptor else content.title
    if content.status is EntryStatus.not_completed:
        title = print_study(content).title
    elif content.status is EntryStatus.expected and not _EXPECTED.search(title):
        title = f"{title} (expected)".strip()
    of = {kind: [p for p in content.study if p.kind is kind] for kind in StudyKind}
    grades = sorted(of[StudyKind.gpa], key=lambda p: bool(p.label))
    score = grades[0].text if grades else ""
    if not score:
        found = (d[m.end() :] for d in content.details if (m := _GPA_DETAIL.match(d)))
        score = next(found, "")
    courses = [
        p.text + (" (in progress)" if p.in_progress else "") for p in of[StudyKind.coursework]
    ]
    return {
        "studyType": title,
        "area": "; ".join(p.text for p in of[StudyKind.major]),
        "score": score,
        "courses": courses,
    }


def write_extra(content: EntryContent, bullets: list[str]) -> dict[str, Any]:
    """Empty when the usual fields already say everything."""
    # A job without an end date is current in JSON Resume. Elsewhere that has to be said.
    open_ended = content.dates.present and content.category in _NOT_WORK
    extra = Extra(
        study=[ExtraPart(**p.model_dump(exclude={"id"})) for p in content.study],
        status=content.status,
        unfinished_wording=content.unfinished_wording
        if content.status is EntryStatus.not_completed
        else "",
        current=open_ended,
    )
    if content.category is EntryCategory.education:
        extra.descriptor, extra.location = content.descriptor, content.location
        extra.scope_line, extra.details = content.scope_line, content.details
        extra.highlights = bullets
        written = standard(content)["studyType"]
        if written != content.title or _EXPECTED.search(written):
            extra.title = content.title
    return extra.model_dump(mode="json", exclude_defaults=True)


def read_degree(study_type: str) -> tuple[str, bool]:
    """(the degree, whether the text calls it expected)"""
    title = _EXPECTED.sub("", study_type)
    return title, title != study_type


def read_extra(value: object) -> Extra | None:
    """None when somebody changed it into something unreadable."""
    try:
        return Extra.model_validate(value)
    except ValidationError:
        return None
