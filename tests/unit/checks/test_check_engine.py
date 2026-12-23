import io
from typing import Any, cast

import pytest
from check_helpers import bullets, entry, resume, section
from pypdf import PdfWriter

from modular_resume.checks import engine
from modular_resume.checks.engine import rule_infos, run_checks
from modular_resume.interfaces import Renderer
from modular_resume.schema import (
    Dismissal,
    DocumentType,
    LayoutSettings,
    LetterBody,
    ResolvedSection,
    SectionKind,
)

PDF_RULES = {"page_limit", "text_extraction"}


class FakeRenderer:
    name_version = "fake 1"

    def __init__(self, pages: int = 1, error: Exception | None = None) -> None:
        self.pages, self.error, self.calls = pages, error, 0

    def pdf(self, document: object, *, timestamp: int) -> bytes:
        self.calls += 1
        if self.error:
            raise self.error
        writer = PdfWriter()
        for _ in range(self.pages):
            writer.add_blank_page(612, 792)
        out = io.BytesIO()
        writer.write(out)
        return out.getvalue()


def fake(**options: Any) -> tuple[FakeRenderer, Renderer]:
    renderer = FakeRenderer(**options)
    return renderer, cast(Renderer, renderer)


DOCUMENT = resume(section(entry("Responsible for intake")))


def test_infos_are_unique_and_plain() -> None:
    infos = rule_infos()
    assert len({i.id for i in infos}) == len(infos) >= 17
    for info in infos:
        text = f"{info.name} {info.explanation}".lower()
        assert not any(word in text for word in ("\u2014", "score", "ats compatible"))


def test_pdf_is_rendered_once() -> None:
    fake_renderer, renderer = fake()
    report = run_checks(DOCUMENT, renderer=renderer, preset=None, dismissals=[])
    assert fake_renderer.calls == 1
    assert set(report.rules_run) >= PDF_RULES


def test_pdf_is_not_rendered_for_linkedin() -> None:
    fake_renderer, renderer = fake()
    document = resume(section(entry("Led a team")), type=DocumentType.linkedin)
    run_checks(document, renderer=renderer, preset=None, dismissals=[])
    assert fake_renderer.calls == 0


@pytest.mark.parametrize("broken", [None, RuntimeError("fault"), ValueError("fault")])
def test_other_rules_survive_without_a_pdf(broken: Exception | None) -> None:
    renderer = fake(error=broken)[1] if broken else None
    report = run_checks(DOCUMENT, renderer=renderer, preset=None, dismissals=[])
    assert not PDF_RULES & set(report.rules_run)
    assert "weak_phrase" in {f.rule_id for f in report.findings}


def test_one_failing_rule_does_not_stop_the_rest(monkeypatch: pytest.MonkeyPatch) -> None:
    def explode(_: object) -> list[Any]:
        raise ValueError("fault")

    rules = engine._rules()
    broken = engine.CheckRule(rules[0].info, explode)
    monkeypatch.setattr(engine, "_rules", lambda: (broken, *rules[1:]))
    report = run_checks(DOCUMENT, renderer=None, preset=None, dismissals=[])
    assert broken.info.id not in report.rules_run
    assert "weak_phrase" in report.rules_run


def test_dismissed_findings_stay_but_are_marked() -> None:
    document = resume(section(entry("Responsible for intake", "Responsible for filing")))
    dismissal = Dismissal(document_id="d", rule_id="weak_phrase", item_id="Responsible for intake")
    report = run_checks(document, renderer=None, preset=None, dismissals=[dismissal])
    marks = {f.item_id: f.dismissed for f in report.findings if f.rule_id == "weak_phrase"}
    assert marks == {"Responsible for intake": True, "Responsible for filing": False}


def test_errors_come_first() -> None:
    document = resume(section(entry("Responsible for intake", "Responsible for intake.")))
    report = run_checks(document, renderer=None, preset=None, dismissals=[])
    severities = [f.severity.value for f in report.findings]
    assert severities[0] == "error"
    assert "error" not in severities[severities.index("suggestion") :]


def test_two_pages_pass_unless_the_user_set_a_lower_limit() -> None:
    renderer = fake(pages=2)[1]

    def limit_findings(limit: int | None) -> list[str]:
        document = resume(layout=LayoutSettings(page_limit=limit))
        report = run_checks(document, renderer=renderer, preset=None, dismissals=[])
        return [f.message for f in report.findings if f.rule_id == "page_limit"]

    assert limit_findings(2) == limit_findings(None) == []
    assert "limit is 1" in limit_findings(1)[0]


def test_empty_documents_of_every_type() -> None:
    for kind in DocumentType:
        report = run_checks(resume(type=kind), renderer=None, preset=None, dismissals=[])
        assert report.findings == []


def test_letters_get_writing_checks_but_not_resume_ones() -> None:
    letter = LetterBody(paragraphs=["I am writing about my recieved offer and various roles"])
    document = resume(type=DocumentType.cover_letter, letter=letter)
    report = run_checks(document, renderer=None, preset=None, dismissals=[])
    assert {(f.rule_id, f.field) for f in report.findings} == {
        ("spelling", "letter.paragraphs.0"),
        ("weak_phrase", "letter.paragraphs.0"),
    }


def test_award_bullets_are_not_judged_as_work() -> None:
    awards = ResolvedSection(
        id="a", kind=SectionKind.bullets, title="Honors and Awards", bullets=bullets("Dean's List")
    )
    report = run_checks(resume(awards), renderer=None, preset=None, dismissals=[])
    assert report.findings == []
