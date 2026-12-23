"""Writes the fictional sample resume used by 'Try the sample' and by tests."""

from pathlib import Path

from modular_resume.schema import (
    DateRange,
    EntryCategory,
    EntryContent,
    ImportDraft,
    ImportEntry,
    ImportSection,
    Link,
    PartialDate,
    ProfileContent,
    SectionKind,
    SkillContent,
)


def when(start: tuple[int, int] | None, end: tuple[int, int] | None) -> DateRange:
    return DateRange(
        start=PartialDate(year=start[0], month=start[1]) if start else None,
        end=PartialDate(year=end[0], month=end[1]) if end else None,
        present=start is not None and end is None,
    )


draft = ImportDraft(
    id="sample",
    filename="sample",
    format="json_resume",
    source=[],
    profile=ProfileContent(
        name="Rowan Okafor-Lind",
        email="rowan@example.com",
        phone="(555) 555-0142",
        location="Pittsburgh, PA",
        links=[Link(label="example.com/rowan", url="https://example.com/rowan")],
    ),
    sections=[
        ImportSection(
            title="Education",
            kind=SectionKind.entries,
            entries=[
                ImportEntry(
                    content=EntryContent(
                        category=EntryCategory.education,
                        organization="Three Rivers University",
                        title="Master of Public Policy, Data Analytics",
                        dates=when(None, (2027, 5)),
                        details=["GPA: 3.8/4.0"],
                    )
                ),
                ImportEntry(
                    content=EntryContent(
                        category=EntryCategory.education,
                        organization="Lakeshore College",
                        title="Bachelor of Arts in Sociology",
                        dates=when(None, (2022, 5)),
                    )
                ),
            ],
        ),
        ImportSection(
            title="Experience",
            kind=SectionKind.entries,
            entries=[
                ImportEntry(
                    content=EntryContent(
                        organization="Fernhill Housing Trust",
                        title="Program Analyst",
                        dates=when((2024, 6), None),
                    ),
                    bullets=[
                        "Built a weekly dashboard in SQL and Tableau that 14 caseworkers use to plan visits",
                        "Interviewed 32 tenants and turned their feedback into 5 changes to the intake form",
                        "Cut the time to prepare the board report from 3 days to 1 by scripting the data pull",
                    ],
                ),
                ImportEntry(
                    content=EntryContent(
                        organization="Marlowe Community Library",
                        title="Outreach Coordinator",
                        dates=when((2022, 7), (2024, 5)),
                    ),
                    bullets=[
                        "Ran 26 evening workshops on job search skills for adults returning to work",
                        "Recruited and trained 9 volunteers to staff a new help desk",
                        "Wrote the grant application that funded the second year of the program",
                    ],
                ),
            ],
        ),
        ImportSection(
            title="Projects",
            kind=SectionKind.entries,
            entries=[
                ImportEntry(
                    content=EntryContent(
                        category=EntryCategory.project,
                        title="Bus Stop Access Map",
                        dates=when(None, (2026, 4)),
                    ),
                    bullets=[
                        "Mapped walking distance to 1,900 stops in Python to show where shelters are missing"
                    ],
                )
            ],
        ),
        ImportSection(
            title="Skills",
            kind=SectionKind.skills,
            skills=[
                SkillContent(label="Tools", items=["Python", "SQL", "Tableau", "Excel"]),
                SkillContent(label="Languages", items=["Spanish (working proficiency)"]),
            ],
        ),
    ],
)

target = Path(__file__).resolve().parents[1] / "fixtures" / "sample" / "import-draft.json"
target.write_text(draft.model_dump_json(indent=1) + "\n", encoding="utf-8")
print(target)
