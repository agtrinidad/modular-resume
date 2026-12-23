"""Text that a real university-format export contained in this shape, rewritten as fiction."""

from modular_resume.importers._entries import category_for
from modular_resume.importers._lines import Cell, Line, Run
from modular_resume.importers._structure import build_draft
from modular_resume.schema import EntryCategory, SectionKind


def line(*cells: str, bold: bool = False, size: float = 9, wrapped: bool = False) -> Line:
    found = Line(cells=[Cell((Run(c, bold, False, False),)) for c in cells], size=size)
    found.wrapped = wrapped
    return found


def test_a_dash_inside_a_degree_is_not_a_separator() -> None:
    draft = build_draft(
        [
            line("Rowan Example", bold=True, size=18),
            line("EDUCATION", bold=True, size=10),
            line("Three Rivers University", "May 2027", bold=True),
            line("Master of Science in Public Policy - Data Analytics"),
            line("GPA: 3.8/4.0"),
        ],
        filename="r.pdf",
        format="pdf",
        warnings=[],
    )
    content = draft.sections[0].entries[0].content
    assert content.title == "Master of Science in Public Policy - Data Analytics"
    assert [p.text for p in content.study] == ["3.8/4.0"] and not content.details


def test_project_paragraphs_stay_paragraphs() -> None:
    first = (
        "BUS STOP STUDY (10/2025): Developed a Python report on a public infrastructure project "
        "(2,300+ sites), performing cohort"
    )
    draft = build_draft(
        [
            line("Rowan Example", bold=True, size=18),
            line("ACADEMIC PROJECTS", bold=True, size=10),
            line(first),
            line("analysis across 195 neighborhoods and modeling weekly use", wrapped=True),
        ],
        filename="r.pdf",
        format="pdf",
        warnings=[],
    )
    section = draft.sections[0]
    assert section.kind is SectionKind.text
    assert section.texts == [f"{first} analysis across 195 neighborhoods and modeling weekly use"]


def test_academic_projects_are_projects() -> None:
    assert category_for("Academic Projects") is EntryCategory.project
