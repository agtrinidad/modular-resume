"""Classic must keep matching the reference PDF. The numbers were measured from one.

A failure here means the template no longer reproduces the layout users rely on: fix the
template, not the numbers.
"""

from __future__ import annotations

from itertools import pairwise

import pytest
from render_samples import dates, document, entry, lines, pages, section, text

from modular_resume.render.typst_renderer import TypstRenderer

LINE = 11.925
GAP = 10.6
HEADING_TO_LINE = 12.21
FIRST_HEADING = 93.47


@pytest.fixture(scope="module")
def page(renderer: TypstRenderer):
    doc = document(
        section(
            "Education",
            entry(
                organization="Three Rivers University",
                title="Master of Public Policy",
                location="Pittsburgh, PA",
                dates=dates(None, (2027, 5)),
            ),
            entry(
                "Built a weekly dashboard that caseworkers use to plan visits and to follow up on "
                "every open request across all four of the regional offices near the river",
                "Interviewed 32 tenants",
                organization="Lakeshore College",
                title="Office Affiliate",
                dates=dates((2020, 9), (2022, 5)),
            ),
        ),
        section("Awards", text("First line of plain text")),
        section("More", text("Last line")),
    )
    found = pages(renderer.pdf(doc, timestamp=1))
    assert len(found) == 1
    return found[0]


def near(value: float):
    return pytest.approx(value, abs=0.5)


def test_page_is_us_letter(page):
    assert (float(page.width), float(page.height)) == (612, 792)


def test_baselines_of_the_header_and_first_section(page):
    found = lines(page)
    assert [r["text"].strip() for r in found[:3]] == [
        "Rowan Okafor-Lind",
        "Pittsburgh, PA | rowan@example.com | (555) 555-0142 | example.com/rowan",
        "EDUCATION",
    ]
    first = FIRST_HEADING + HEADING_TO_LINE
    second = first + 2 * LINE + GAP
    expected = [54.65, 69.15, FIRST_HEADING, first, first + LINE]
    expected += [second + n * LINE for n in range(5)]
    assert [r["baseline"] for r in found[:10]] == [near(v) for v in expected]


def test_gaps_between_sections(page):
    at = {r["text"].strip(): r["baseline"] for r in lines(page)}
    # A heading is one point larger than the text, so its own line is 1.325 pt taller.
    to_heading = LINE + GAP + 1.04
    awards = at["•Interviewed 32 tenants"] + to_heading
    assert at["AWARDS"] == pytest.approx(awards, abs=0.1)
    plain = at["First line of plain text"]
    assert at["First line of plain text"] - at["AWARDS"] == pytest.approx(HEADING_TO_LINE, abs=0.1)
    assert at["MORE"] == pytest.approx(plain + to_heading + 0.75, abs=0.1)


def test_rule_under_the_header(page):
    rule = page.lines[0]
    assert rule["linewidth"] == pytest.approx(0.75)
    assert rule["top"] == near(72.1)
    assert (rule["x0"], rule["x1"]) == (near(34.5), near(576.75))


def test_headings_are_bold_underlined_capitals(page):
    headings = [r for r in lines(page) if r["text"].strip() in ("EDUCATION", "AWARDS", "MORE")]
    assert len(headings) == 3
    for heading, underline in zip(headings, page.lines[1:], strict=True):
        assert heading["size"] == pytest.approx(10)
        assert heading["font"].endswith("PTSerif-Bold")
        assert underline["x0"] == near(heading["x0"])
        assert underline["x1"] == near(heading["x1"])
        assert 0 < underline["top"] - heading["baseline"] < 2


def test_horizontal_positions(page):
    found = lines(page)
    marks = [c for r in found for c in r["chars"] if c["text"] == "•"]
    assert [c["x0"] for c in marks] == [near(37.1)] * 2
    follows = [r["chars"][1]["x0"] for r in found if r["text"].startswith("•")]
    assert follows == [near(54.7)] * 2
    assert next(r for r in found if r["text"].startswith("offices near"))["x0"] == near(54.7)
    dated = [r for r in found if "2027" in r["text"] or "2022" in r["text"]]
    assert [r["x1"] for r in dated] == [near(576)] * 2
    name = found[0]
    assert (name["x0"] + name["x1"]) / 2 == near(306)


def test_organization_is_bold_and_its_city_is_not(page):
    line = next(r for r in lines(page) if r["text"].startswith("Three Rivers"))
    bold = "".join(c["text"] for c in line["chars"] if c["fontname"].endswith("Bold"))
    assert bold == "Three Rivers University"


def test_kerning_and_ligatures_are_off(renderer: TypstRenderer):
    found = pages(renderer.pdf(document(section("S", text("AVAVA office AV A"))), timestamp=1))
    chars = lines(found[0])[-1]["chars"]
    assert "".join(c["text"] for c in chars) == "AVAVA office AV A"
    steps = [b["x0"] - a["x0"] for a, b in pairwise(chars[:5])]
    assert steps == pytest.approx([c["width"] for c in chars[:4]], abs=0.01)
