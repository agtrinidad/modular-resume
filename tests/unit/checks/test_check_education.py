import datetime
from typing import Any, cast

import pytest
from check_helpers import EDU, dates, entry, found, resume, section

from modular_resume.checks.engine import run_checks
from modular_resume.checks.rules import dates as date_rules
from modular_resume.interfaces import Renderer
from modular_resume.presets import BUILT_IN
from modular_resume.schema import (
    EntryStatus,
    FormatPreset,
    LayoutSettings,
    Severity,
    StudyKind,
    StudyPart,
    TemplateInfo,
)

STUDENT = BUILT_IN[0]
FORMAT_ONLY = {"gpa_scale", "newest_first", "degree_date_range"}


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(date_rules, "today", lambda: datetime.date(2026, 6, 15))


def test_format_rules_run_only_when_the_format_asks() -> None:
    def ran(preset: FormatPreset | None) -> set[str]:
        report = run_checks(resume(), renderer=None, preset=preset, dismissals=[])
        return FORMAT_ONLY & set(report.rules_run)

    assert ran(None) == ran(FormatPreset(name="Mine")) == set()
    assert ran(STUDENT) == set(STUDENT.checks) == FORMAT_ONLY


def test_an_expected_date_passes_only_after_its_month_ends(monkeypatch: Any) -> None:
    degree = entry(category=EDU, when=dates(None, (2026, 6)))
    degree.content.status = EntryStatus.expected
    document = resume(section(degree))
    assert found(document, "expected_date_passed") == []
    monkeypatch.setattr(date_rules, "today", lambda: datetime.date(2026, 7, 1))
    assert [f.field for f in found(document, "expected_date_passed")] == ["status"]


def test_no_education_rule_is_an_error() -> None:
    old = entry(category=EDU, when=dates((2016, 8), (2020, 5)))
    old.content.study = [StudyPart(kind=StudyKind.gpa, text="5.1/4.0")]
    left = entry(category=EDU, when=dates((2021, 8), (2023, 5)))
    left.content.status, left.content.unfinished_wording = EntryStatus.not_completed, "[degree]"
    report = run_checks(resume(section(old, left)), renderer=None, preset=STUDENT, dismissals=[])
    assert {f.rule_id for f in report.findings} >= {
        "gpa_above_scale", "unfinished_wording", "newest_first", "degree_date_range",
    }  # fmt: skip
    assert Severity.error not in {f.severity for f in report.findings}


def test_an_earned_degree_may_show_only_a_year() -> None:
    job, degree = (
        entry(when=dates((2020, 1), (2021, 2))),
        entry(category=EDU, when=dates(None, 2019)),
    )
    assert found(resume(section(job, degree)), "date_precision") == []
    degree.content.status = EntryStatus.expected
    assert len(found(resume(section(job, degree)), "date_precision")) == 1


def test_built_in_format_accepts_usual_names_and_extra_sections() -> None:
    placed = [
        section(entry(category=EDU), title="Academic Background"),
        section(entry(), title="Leadership & Activities"),
        section(entry(), title="Work Experience"),
        section(entry(), title="Publications"),
    ]
    findings = found(resume(*placed), "section_order", STUDENT)
    assert [f.section_id for f in findings] == ["Work Experience"]
    strict = STUDENT.model_copy(update={"built_in": False})
    assert len(found(resume(*placed), "section_order", strict)) == 4


def test_missing_section_is_an_error_only_in_your_own_format() -> None:
    wanted = {"required_sections": ["Skills"]}
    for built_in, severity in ((True, Severity.suggestion), (False, Severity.error)):
        preset = STUDENT.model_copy(update={**wanted, "built_in": built_in})
        assert [f.severity for f in found(resume(), "required_sections", preset)] == [severity]


class Templates:
    def __init__(self, *supports: str) -> None:
        self.info = TemplateInfo(
            id="classic", version="1", name="Plain", description="", document_types=["resume"],
            fonts=[], layout_minimums=LayoutSettings(), supports=list(supports),
        )  # fmt: skip

    def templates(self) -> list[TemplateInfo]:
        return [self.info]


def test_a_template_that_leaves_things_out_is_named() -> None:
    degree = entry(category=EDU)
    degree.content.status = EntryStatus.expected
    degree.content.study = [StudyPart(kind=StudyKind.minor, text="Music")]
    document = resume(section(degree), layout=LayoutSettings(location_place="right"))

    def missing(*supports: str) -> int:
        renderer = cast(Renderer, Templates(*supports))
        return len(found(document, "template_support", renderer=renderer))

    assert missing() == 3
    assert missing("study") == 1
    assert missing("study", "location_right") == 0
    assert found(resume(section(entry())), "template_support") == []
