"""Runs the extraction rule against PDFs made with the real Classic template."""

from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest
import typst
from check_helpers import EDU, dates, entry, found, resume, section

from modular_resume.checks.engine import run_checks
from modular_resume.checks.rules.extraction import PLUGIN
from modular_resume.interfaces import CheckContext, Renderer
from modular_resume.schema import EntryCategory, LayoutSettings, RenderInput, ResolvedDocument

TEMPLATE = Path(__file__).parents[3] / "templates" / "classic"


class ClassicRenderer:
    name_version = "test"

    def pdf(self, document: ResolvedDocument, *, timestamp: int) -> bytes:
        data = RenderInput(document=document, timestamp=timestamp).model_dump_json()
        return typst.compile(
            TEMPLATE / "template.typ",
            font_paths=[TEMPLATE / "fonts"],
            ignore_system_fonts=True,
            sys_inputs={"data": data},
        )


RENDERER = cast(Renderer, ClassicRenderer())


def sample(pages: int = 1, date_format: str = "month_yyyy") -> ResolvedDocument:
    jobs = [
        entry(
            *[f"Planned route {n}-{b} with the experience team in 2019" for b in range(4)],
            organization=f"Caf\u00e9 {n} & Sons, a rather long organization name",
            title="Senior Program Analyst, Affiliate Office",
            when=dates((2010 + n, 3), (2011 + n, 4)),
        )
        for n in range(6 * pages)
    ]
    school = entry(
        organization="Three Rivers University",
        title="Master of Public Policy",
        category=EDU,
        when=dates(None, (2027, 5)),
    )
    project = entry(organization="", title="Bus Stop Map", category=EntryCategory.project)
    return resume(
        section(school, title="Education"),
        section(*jobs),
        section(project, title="Selected Projects"),
        layout=LayoutSettings.model_validate({"page_limit": 1, "date_format": date_format}),
    )


@pytest.mark.parametrize("date_format", ["mon_yyyy", "month_yyyy", "mm_yyyy", "yyyy"])
def test_classic_template_reads_back(date_format: str) -> None:
    assert found(sample(date_format=date_format), "text_extraction", renderer=RENDERER) == []


def test_page_breaks_do_not_confuse_it() -> None:
    report = run_checks(sample(pages=2), renderer=RENDERER, preset=None, dismissals=[])
    found_ids = {f.rule_id for f in report.findings}
    assert "page_limit" in found_ids and "text_extraction" not in found_ids


def problems(text: str, document: ResolvedDocument) -> list[str]:
    context = SimpleNamespace(document=document, preset=None, page_count=1, extracted_text=text)
    return [f.excerpt for f in PLUGIN.run(cast(CheckContext, context))]


def test_reports_what_is_missing_or_misplaced() -> None:
    one = entry(organization="Alder Bank", title="Teller", when=dates(2015, 2017))
    two = entry(organization="Birch Clinic", title="Nurse", when=dates(2018, 2020))
    document = resume(section(one, two))
    head = "Rowan Lind rowan@example.com EXPERIENCE "
    good = "Alder Bank 2015 - 2017 Teller Birch Clinic 2018 - 2020 Nurse"
    assert problems(head + good, document) == []
    assert problems(good, document) == ["Rowan Lind", "rowan@example.com", "Experience"]
    assert problems(head + good.replace("Teller", ""), document) == ["Alder Bank"]
    assert problems(head + good.replace("Birch Clinic", ""), document) == ["Birch Clinic"]
    swapped = "Birch Clinic 2018 - 2020 Nurse Alder Bank 2015 - 2017 Teller"
    assert problems(head + swapped, document) == ["Birch Clinic"]


def test_a_location_on_the_right_is_looked_for() -> None:
    document = sample()
    document.layout.location_place = "right"
    for placed in document.sections[1].entries:
        placed.content.location = "Pittsburgh, PA"
    assert found(document, "text_extraction", renderer=RENDERER) == []

    job = entry(organization="Alder Bank", title="Teller", when=dates(2015, 2017))
    job.content.location = "Erie, PA"
    text = "Rowan Lind rowan@example.com EXPERIENCE Alder Bank Teller 2015 - 2017"
    beside = resume(section(job))
    right = resume(section(job), layout=LayoutSettings(location_place="right"))
    assert problems(text, beside) == []
    assert problems(text, right) == ["Alder Bank"]
    assert problems(text.replace("Bank", "Bank Erie, PA"), right) == []
    right.sections[0].condensed = True
    assert problems(text, right) == []
