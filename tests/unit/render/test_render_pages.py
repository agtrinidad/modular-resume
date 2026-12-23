"""Preview pages, fitting, and repeatable output."""

from __future__ import annotations

import re
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

import pytest
from render_samples import PROFILE, dates, document, entry, section, skill, work

from modular_resume.render._svg import safe_page
from modular_resume.render.typst_renderer import TypstRenderer
from modular_resume.schema import LayoutSettings, Link, ProfileContent


def test_pdf_is_identical_for_identical_input(renderer):
    doc = document(work(3))
    first = renderer.pdf(doc, timestamp=1_700_000_000)
    renderer.preview(document(work(9)))
    assert renderer.pdf(doc, timestamp=1_700_000_000) == first
    assert TypstRenderer().pdf(doc, timestamp=1_700_000_000) == first
    assert renderer.pdf(doc, timestamp=1_700_000_001) != first
    assert b"/CreationDate(D:20231114221320Z)" in first
    assert b"/StructTreeRoot" in first


def test_threads_can_share_a_renderer(renderer):
    docs = [document(work(n)) for n in (1, 9)] * 10
    expected = [renderer.preview(d) for d in docs[:2]] * 10
    with ThreadPoolExecutor(8) as pool:
        assert list(pool.map(renderer.preview, docs)) == expected


def test_overflow_and_fill(renderer):
    fits = renderer.preview(document(work(3)))
    assert (fits.page_count, fits.overflow_lines) == (1, 0)
    assert 20 < fits.fill_percent < 60
    over = renderer.preview(document(work(12)))
    assert over.page_count == len(over.pages) == 2
    assert 10 < over.overflow_lines < 30
    two = renderer.preview(document(work(12), layout={"page_limit": 2}))
    unlimited = renderer.preview(document(work(12), layout={"page_limit": None}))
    assert two.overflow_lines == unlimited.overflow_lines == 0


def test_pages_can_share_one_web_page(renderer):
    pages = renderer.preview(document(work(12))).pages
    seen: set[str] = set()
    for page in pages:
        ET.fromstring(page)
        ids = re.findall(r'\bid="([^"]+)"', page)
        assert len(ids) == len(set(ids)) and not seen & set(ids)
        assert set(re.findall(r'href="#([^"]+)"', page)) <= set(ids)
        seen |= set(ids)


def test_hostile_links_cannot_add_markup(renderer):
    urls = [
        'https://example.com/"onload="alert(1)<script>alert(1)</script>',
        "https://example.com/'><img/src=x/onerror=alert(1)>#gABC",
        "javascript:alert(1)",
        "JaVaScRiPt:alert(1)",
        "data:text/html,x",
    ]
    links = [Link(label=u, url=u) for u in urls]
    page = renderer.preview(
        document(
            section("S", entry(organization="<script>x</script>", url=urls[0])),
            profile=PROFILE.model_copy(update={"links": links, "name": "<img onerror=x>"}),
        )
    ).pages[0]
    allowed = {"svg", "path", "g", "use", "defs", "symbol", "a", "rect"}
    for node in ET.fromstring(page).iter():
        assert node.tag.rpartition("}")[2] in allowed
        for key, value in node.attrib.items():
            name = key.rpartition("}")[2]
            assert not name.startswith("on")
            if name == "href":
                assert re.match(r"#p1-|https://example\.com/|mailto:rowan@example\.com$", value)


def test_external_references_are_removed():
    svg = (
        '<svg><a xlink:href="javascript:x"><g/></a><image xlink:href="https://x.example/a.png"/>'
        '<image href="data:image/png;base64,AA"/><g clip-path="url(#c1)"/></svg>'
    )
    assert safe_page(svg, 2) == (
        '<svg><a><g/></a><image xlink:href="#p2-"/>'
        '<image href="data:image/png;base64,AA"/><g clip-path="url(#p2-c1)"/></svg>'
    )


def test_fit_leaves_a_fitting_document_alone(renderer):
    for doc in (document(work(3)), document(work(30), layout={"page_limit": None})):
        result = renderer.fit(doc)
        assert result.fits and result.layout == doc.layout
        assert not result.changes and not result.suggestions


def test_fit_starts_with_spacing_and_changes_no_more_than_needed(renderer):
    doc = document(work(10, bullets=3))
    assert renderer.preview(doc).page_count == 2
    result = renderer.fit(doc)
    fitted = result.layout
    assert result.fits
    assert (fitted.font_size_pt, fitted.margin_x_in, fitted.line_spacing) == (9, 0.5, 1)
    assert result.changes[0].startswith("Space between sections 8 to ")
    assert renderer.preview(doc.model_copy(update={"layout": fitted})).page_count == 1
    looser = fitted.model_copy(
        update={
            "section_spacing_pt": fitted.section_spacing_pt + 0.5,
            "entry_spacing_pt": fitted.entry_spacing_pt + 0.5,
        }
    )
    assert renderer.preview(doc.model_copy(update={"layout": looser})).page_count == 2


def test_fit_respects_the_minimums(renderer):
    minimums = renderer.templates()[0].layout_minimums
    doc = document(work(10), layout={"font_size_pt": 9.5, "margin_x_in": 0.6})
    result = renderer.fit(doc)
    assert result.fits
    assert any(c.startswith("Side margins 0.60 to 0.") for c in result.changes)
    for field in ("font_size_pt", "line_spacing", "section_spacing_pt", "entry_spacing_pt"):
        assert getattr(result.layout, field) >= getattr(minimums, field)
    # A value the user already set lower is not raised.
    tight = document(work(11), layout={"font_size_pt": 8, "entry_spacing_pt": 1})
    assert renderer.fit(tight).layout.font_size_pt == 8


def test_fit_suggests_small_cuts_then_bullets_without_figures(renderer):
    spill = "Mapped the walking distance to every stop"
    while _fill(renderer, spill) == _fill(renderer, "x"):
        spill += " again"
    doc = document(work(20), section("More", entry(spill, "Cut costs by 12%", "Short")))
    result = renderer.fit(doc)
    ids = [b.item_id for b in doc.sections[1].entries[0].bullets]
    cut, hide = result.suggestions[0], [s for s in result.suggestions if not s.cut_words]
    assert not result.fits
    assert (cut.item_id, cut.cut_words, cut.lines_saved) == (ids[0], 1, 1)
    assert hide[0].item_id == ids[0]


def _fill(renderer, value: str) -> float:
    return renderer.preview(document(section("A", entry(value)))).fill_percent


def test_spots_point_at_each_field(renderer):
    doc = document(
        section("Work", entry("One", organization="Moss", title="Analyst", dates=dates((2020, 1)))),
        section("Skills", skill("Tools", "SQL")),
        profile=ProfileContent(name="Rowan Lind", email="rowan@example.com", phone="555-0100"),
    )
    spots = renderer.preview(doc).spots
    job = doc.sections[0].entries[0]
    assert [s.field for s in spots] == [
        "name", "email", "phone", "title", "organization", "dates", "title", "text", "title", "items",
    ]  # fmt: skip
    assert spots[1].y == spots[2].y and spots[1].x < spots[2].x
    assert spots[3].section_id == doc.sections[0].id and spots[3].item_id is None
    assert spots[4].item_id == job.item_id and spots[4].y == spots[5].y
    assert spots[7].item_id == job.bullets[0].item_id
    assert [s.y for s in spots] == sorted(s.y for s in spots)


def test_spots_follow_the_page(renderer):
    preview = renderer.preview(document(work(30)))
    pages = [s.page for s in preview.spots]
    assert pages == sorted(pages) and set(pages) == set(range(1, preview.page_count + 1))


def test_fit_suggests_the_longest_bullets_when_nothing_fits(renderer):
    long = "Mapped the walking distance to every stop in the county " * 5
    doc = document(work(20), section("More", entry(long, "Short", organization="Marlowe")))
    result = renderer.fit(doc)
    assert not result.fits
    assert result.layout == doc.layout
    assert not result.changes
    best = next(s for s in result.suggestions if not s.cut_words)
    assert (best.text, best.lines_saved) == (long, 3)
    assert best.item_id == doc.sections[1].entries[0].bullets[0].item_id


@pytest.mark.parametrize("jobs", [14, 24])
def test_fit_is_quick(renderer, jobs):
    doc = document(work(jobs))
    renderer.preview(doc)
    started = time.perf_counter()
    renderer.fit(doc)
    assert time.perf_counter() - started < 1.5


def test_classic_minimums(renderer):
    info = renderer.templates()[0]
    assert info.id == "classic"
    assert info.layout_minimums == LayoutSettings(
        font_size_pt=8.5,
        line_spacing=0.95,
        section_spacing_pt=4,
        entry_spacing_pt=3,
        margin_x_in=0.4,
        margin_y_in=0.4,
    )
