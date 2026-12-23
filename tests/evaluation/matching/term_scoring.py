"""Reads the labelled postings and counts what the matcher gets right.

Each case has the posting, then:
--- terms    what a careful reader would list; "a | b" are spellings that both count
--- resume   numbered lines of a fictional resume; a "Skills:" style line is a skill item
--- matches  term: the resume lines that show it

A term is right only when its text is one of the labelled spellings. Hyphens and case are ignored.
"""

from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from modular_resume.matching.engine import match_posting
from modular_resume.schema import (
    BulletContent,
    DocumentType,
    LayoutSettings,
    ResolvedBullet,
    ResolvedDocument,
    ResolvedSection,
    ResolvedSkill,
    SectionKind,
    SkillContent,
    TermReport,
)

SKILL_LABELS = ("Skills", "Tools", "Languages")


@dataclass
class Case:
    name: str
    posting: str
    terms: list[set[str]]
    resume: list[str]
    matches: set[tuple[str, int]]


@dataclass
class Score:
    right: int = 0
    wrong: list[str] = field(default_factory=list)
    missed: list[str] = field(default_factory=list)

    @property
    def precision(self) -> float:
        return self.right / max(1, self.right + len(self.wrong))

    @property
    def recall(self) -> float:
        return self.right / max(1, self.right + len(self.missed))

    def __str__(self) -> str:
        found, labelled = self.right + len(self.wrong), self.right + len(self.missed)
        return (
            f"precision {self.precision:.3f} ({self.right}/{found}), "
            f"recall {self.recall:.3f} ({self.right}/{labelled})"
        )


def same(text: str) -> str:
    return " ".join(text.lower().replace("-", " ").split())


def read_cases(name: str) -> Iterator[Case]:
    content = Path(__file__).with_name(name).read_text("utf-8")
    for block in content.split("\n=== ")[1:]:
        posting, rest = block.split("\n--- terms\n")
        terms, rest = rest.split("\n--- resume\n")
        resume, matches = rest.split("\n--- matches\n")
        title, posting = posting.split("\n", 1)
        pairs = (line.rsplit(": ", 1) for line in matches.split("\n") if line.strip())
        yield Case(
            title,
            posting,
            [{same(term) for term in line.split("|")} for line in terms.split("\n")],
            resume.split("\n"),
            {(same(term), int(n)) for term, lines in pairs for n in lines.split(",")},
        )


def resume_document(lines: list[str]) -> ResolvedDocument:
    bullets, skills = [], []
    for number, line in enumerate(lines, 1):
        label, _, items = line.partition(": ")
        if label in SKILL_LABELS:
            skill = SkillContent(label=label, items=items.split(", "))
            skills.append(ResolvedSkill(item_id=str(number), library_id="l", content=skill))
        else:
            bullet = BulletContent(text=line)
            bullets.append(
                ResolvedBullet(item_id=str(number), library_id="l", content=bullet, text=line)
            )
    return ResolvedDocument(
        type=DocumentType.resume,
        title="Case",
        template_id="classic",
        layout=LayoutSettings(),
        sections=[
            ResolvedSection(id="b", kind=SectionKind.bullets, title="Work", bullets=bullets),
            ResolvedSection(id="s", kind=SectionKind.skills, title="Skills", skills=skills),
        ],
    )


def report_for(case: Case) -> TermReport:
    return match_posting(
        case.posting,
        direction_terms=[],
        added_terms=[],
        ignored_terms=[],
        document=resume_document(case.resume),
        library=[],
    )


def score(cases: list[Case]) -> tuple[Score, Score]:
    """(extracted terms, places in the resume)"""
    terms, places = Score(), Score()
    for case in cases:
        report = report_for(case)
        unseen = list(case.terms)
        for term in report.terms:
            label = next((names for names in unseen if same(term.term) in names), None)
            if label is None:
                terms.wrong.append(f"{case.name}: {term.term} <- {term.sentence}")
                continue
            unseen.remove(label)
            terms.right += 1
            expected = {n for name, n in case.matches if name in label}
            found = {int(place.item_id or 0) for place in term.places}
            places.right += len(found & expected)
            places.wrong += [
                f"{case.name}: {term.term} in {case.resume[n - 1]!r}" for n in found - expected
            ]
        terms.missed += [f"{case.name}: {' | '.join(sorted(names))}" for names in unseen]
        reported = {
            (same(term.term), int(place.item_id or 0))
            for term in report.terms
            for place in term.places
        }
        for name, n in sorted(case.matches):
            spellings = next((names for names in case.terms if name in names), {name})
            if not any((spelling, n) in reported for spelling in spellings):
                places.missed.append(f"{case.name}: {name} in {case.resume[n - 1]!r}")
    return terms, places
