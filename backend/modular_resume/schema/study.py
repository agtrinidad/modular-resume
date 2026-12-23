"""What was studied, whether it was finished, and the words that say so.

Every output takes its wording from `print_study`, so a PDF, a text file and a comparison can never
disagree about whether a degree was earned.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from enum import StrEnum
from typing import TYPE_CHECKING

from pydantic import Field

from ._base import Model, new_id

if TYPE_CHECKING:
    from .library import EntryContent


class StudyKind(StrEnum):
    major = "major"
    minor = "minor"
    concentration = "concentration"
    gpa = "gpa"
    honors = "honors"
    coursework = "coursework"
    thesis = "thesis"
    other = "other"


class StudyPart(Model):
    """One line under a degree. Its id lets a document hide it without copying the entry."""

    id: str = Field(default_factory=new_id)
    kind: StudyKind
    label: str = Field(
        default="", description="The user's own word, such as Track. Empty uses the usual one"
    )
    text: str = Field(description="As typed. Never split, converted or rounded")
    in_progress: bool = False


class EntryStatus(StrEnum):
    """Chosen by the user. Never worked out from today's date, or an old file would change."""

    not_stated = "not_stated"
    completed = "completed"
    expected = "expected"
    not_completed = "not_completed"


class PrintedStudy(Model):
    title: str = Field(default="", description="The degree or title line, with its clarifier")
    lines: list[str] = Field(default_factory=list)
    before_date: str = Field(default="", description="Printed before the dates, or alone")
    after_date: str = ""


DEGREE = "[degree]"
UNFINISHED = f"Coursework toward {DEGREE}"
NO_DEGREE = "Attended, no degree completed"

# Changing one of these is a different claim about the person. Hiding one is not.
CLAIMS = frozenset(
    {
        StudyKind.major,
        StudyKind.minor,
        StudyKind.concentration,
        StudyKind.gpa,
        StudyKind.honors,
    }
)
_SUBJECTS = {
    StudyKind.major: ("Major", "Majors"),
    StudyKind.minor: ("Minor", "Minors"),
    StudyKind.concentration: ("Concentration", "Concentrations"),
}
_LABELS = {StudyKind.gpa: "GPA", StudyKind.coursework: "Coursework", StudyKind.thesis: "Thesis"}


def _already_labelled(part: StudyPart) -> bool:
    """'Minor in Statistics' typed into the Minor field keeps its own words."""
    names = _SUBJECTS.get(part.kind, (_LABELS.get(part.kind, ""),))
    words = [w for w in (part.label, *names) if w]
    return any(re.match(rf"{re.escape(w)}(?:\s+in\b|\s*:)", part.text, re.I) for w in words) or (
        part.kind is StudyKind.gpa and re.search(r"\bGPA\b", part.text, re.I) is not None
    )


def _line(group: list[StudyPart]) -> str:
    first = group[0]
    kind = first.kind
    courses = kind is StudyKind.coursework
    texts = [
        p.text.strip() + (" (in progress)" if p.in_progress and not courses else "") for p in group
    ]
    if _already_labelled(first):
        return texts[0]
    joined = (", " if courses else "; ").join(texts)
    label = first.label.strip().rstrip(":")
    if kind in _SUBJECTS and not label:
        one, many = _SUBJECTS[kind]
        return f"{one} in {joined}" if len(group) == 1 else f"{many}: {joined}"
    label = label or _LABELS.get(kind, "")
    if courses and first.in_progress:
        label += " in progress"
    return f"{label}: {joined}" if label else joined


def _groups(parts: Iterable[StudyPart]) -> list[list[StudyPart]]:
    """Two minors share a line. Each group stands where its first part was placed."""
    groups: list[list[StudyPart]] = []
    alone = {StudyKind.gpa, StudyKind.honors, StudyKind.thesis, StudyKind.other}
    for part in parts:
        if not part.text.strip():
            continue
        courses = part.kind is StudyKind.coursework
        for group in groups:
            other = group[0]
            if (
                part.kind not in alone
                and (other.kind, other.label.strip()) == (part.kind, part.label.strip())
                and (not courses or other.in_progress == part.in_progress)
                and not _already_labelled(part)
                and not _already_labelled(other)
            ):
                group.append(part)
                break
        else:
            groups.append([part])
    return groups


def print_study(content: EntryContent, *, compact: bool = False) -> PrintedStudy:
    clarifier = f" ({content.descriptor})" if content.descriptor else ""
    title = content.title + clarifier
    dates, status = content.dates, content.status
    before = after = ""
    if status is EntryStatus.not_completed:
        wording = content.unfinished_wording.strip() or UNFINISHED
        # Without a degree there is nothing to be working toward, but the line must still say so.
        title = NO_DEGREE if DEGREE in wording and not title else wording.replace(DEGREE, title)
        if dates.end is not None and dates.start is None:
            before = "Until"  # A bare end date reads as a graduation.
    elif status is EntryStatus.expected and not dates.present:
        if dates.end is None:
            before = "In progress since" if dates.start else "In progress"
        elif dates.start is None:
            before = "Expected"
        else:
            after = "(expected)"
    lines: list[str] = []
    marks_at: int | None = None
    for group in _groups(content.study):
        line, kind = _line(group), group[0].kind
        if compact and kind in _SUBJECTS and title:
            title += f", {line}"
        elif compact and kind in {StudyKind.gpa, StudyKind.honors}:
            if marks_at is None:
                marks_at = len(lines)
                lines.append(line)
            else:
                lines[marks_at] += f" | {line}"
        else:
            lines.append(line)
    return PrintedStudy(title=title, lines=lines, before_date=before, after_date=after)


def with_status(dates: str, printed: PrintedStudy) -> str:
    """Dates already written out, with the words that say whether the degree was earned."""
    return " ".join(x for x in (printed.before_date, dates, printed.after_date) if x)


def _claims(content: EntryContent) -> set[tuple[str, str, str, bool]]:
    return {
        (p.kind.value, p.label.strip(), p.text.strip(), p.in_progress)
        for p in content.study
        if p.kind in CLAIMS and p.text.strip()
    }


def _said(content: EntryContent) -> tuple[EntryStatus, str]:
    unfinished = content.status is EntryStatus.not_completed
    return content.status, content.unfinished_wording.strip() if unfinished else ""


def changed_facts(new: EntryContent, old: EntryContent) -> list[str]:
    """Facts that `new` states differently. Leaving a minor out is a choice, not a change."""
    changed = [f for f in ("dates", "organization", "title") if getattr(new, f) != getattr(old, f)]
    if _said(new) != _said(old):
        changed.append("status")
    if not _claims(new) <= _claims(old):
        changed.append("study")
    return changed
