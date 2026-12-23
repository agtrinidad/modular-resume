"""What is printed for each kind of content, read back the way other software reads it."""

from __future__ import annotations

import io

import pypdf
import pytest
from render_samples import (
    PROFILE,
    bullet,
    dates,
    document,
    entry,
    lines,
    pages,
    section,
    skill,
    text,
    work,
)

from modular_resume.interfaces import InvalidInputError
from modular_resume.schema import DateRange, LetterBody, Link, PartialDate, ProfileContent


def printed(renderer, doc) -> list[str]:
    return [
        line for page in pages(renderer.pdf(doc, timestamp=1)) for line in _text(page).split("\n")
    ]


def _text(page) -> str:
    return page.extract_text() or ""


def links(pdf: bytes) -> list[str]:
    return [
        note.get_object()["/A"]["/URI"]
        for page in pypdf.PdfReader(io.BytesIO(pdf)).pages
        for note in page.get("/Annots") or []
    ]


def test_text_reads_back_in_order_in_two_libraries(renderer):
    doc = document(
        section("Summary", text("Analyst for housing programs")),
        section(
            "Experience",
            entry(
                "First task",
                "Second task",
                organization="Fernhill Trust",
                location="Erie, PA",
                title="Analyst",
                descriptor="contract",
                scope_line="Team of 4",
                details=["Reported to the director"],
                dates=dates((2024, 6)),
            ),
        ),
        section("Highlights", bullet("Ran 26 workshops", origin="Marlowe Library")),
        section("Skills", skill("Tools", "Python", "SQL"), skill("", "Spanish")),
        profile=ProfileContent(name="Zoe\u0308 Žižek-Muñoz", email="zoe@example.com"),
    )
    expected = [
        "Zoë Žižek-Muñoz",
        "zoe@example.com",
        "SUMMARY",
        "Analyst for housing programs",
        "EXPERIENCE",
        "Fernhill Trust, Erie, PA June 2024 - Present",
        "Analyst (contract)",
        "Team of 4",
        "Reported to the director",
        "• First task",
        "• Second task",
        "HIGHLIGHTS",
        "• Ran 26 workshops (at Marlowe Library)",
        "SKILLS",
        "Tools: Python, SQL",
        "Spanish",
    ]
    assert printed(renderer, doc) == expected
    reader = pypdf.PdfReader(io.BytesIO(renderer.pdf(doc, timestamp=1)))
    squashed = "".join(reader.pages[0].extract_text().split())
    assert squashed == "".join("".join(expected).split())


def test_empty_document_is_one_blank_page(renderer):
    preview = renderer.preview(document(profile=None))
    assert (preview.page_count, preview.overflow_lines, preview.fill_percent) == (1, 0, 0)
    assert printed(renderer, document(profile=ProfileContent(name=""))) == [""]


@pytest.mark.parametrize(
    ("format", "expected"),
    [
        ("month_yyyy", "September 2020 - May 2022"),
        ("mon_yyyy", "Sep 2020 - May 2022"),
        ("mm_yyyy", "09/2020 - 05/2022"),
        ("yyyy", "2020 - 2022"),
    ],
)
def test_date_formats(renderer, format, expected):
    item = entry(organization="Org", dates=dates((2020, 9), (2022, 5)))
    doc = document(section("S", item), profile=None, layout={"date_format": format})
    assert printed(renderer, doc)[-1] == f"Org {expected}"


@pytest.mark.parametrize(
    ("range", "expected"),
    [
        (DateRange(start=PartialDate(year=2020), end=PartialDate(year=2022)), "2020 - 2022"),
        (DateRange(start=PartialDate(year=2020), end=PartialDate(year=2020)), "2020"),
        (DateRange(end=PartialDate(year=2027, month=12)), "December 2027"),
        (DateRange(present=True), "Present"),
    ],
)
def test_partial_dates_never_gain_a_month(renderer, range, expected):
    doc = document(section("S", entry(organization="Org", dates=range)), profile=None)
    assert printed(renderer, doc)[-1] == f"Org {expected}"


def test_entry_without_an_organization_keeps_its_title_and_city(renderer):
    doc = document(section("S", entry(title="Bus Map", location="Erie")), profile=None)
    assert printed(renderer, doc) == ["S", "Bus Map, Erie"]


def test_condensed_entries_take_one_line(renderer):
    items = [
        entry("Hidden", organization="Fernhill", title="Analyst", dates=dates(None, (2022, 5))),
        entry(title="Volunteer"),
    ]
    doc = document(section("S", *items, condensed=True), profile=None)
    assert printed(renderer, doc) == ["S", "Fernhill, Analyst May 2022", "Volunteer"]


def test_user_text_is_never_typst_source(renderer):
    hostile = '#panic("x") *b* $y$ <document-end> \\ // [z] @ref'
    doc = document(section(hostile, text(hostile)), profile=ProfileContent(name=hostile))
    assert printed(renderer, doc) == [hostile, hostile.upper(), hostile]


def test_only_safe_links_are_live(renderer):
    urls = [
        "https://example.com/a",
        "example.com/me",
        "javascript:alert(1)",
        "file:///c:/x",
        "https://example.com/" + "a" * 9000,
    ]
    profile = PROFILE.model_copy(update={"links": [Link(label="L", url=u) for u in urls]})
    assert links(renderer.pdf(document(profile=profile), timestamp=1)) == [
        "mailto:rowan@example.com",
        "https://example.com/a",
        "https://example.com/me",
    ]


def test_long_unbroken_text_stays_on_the_page(renderer):
    word = "W" * 300
    item = entry(word, organization=word, title=word, dates=dates((2020, 9), (2022, 5)))
    doc = document(section("S", item, entry(title=word)), section("T", text(word)))
    chars = [c for p in pages(renderer.pdf(doc, timestamp=1)) for c in p.chars]
    assert sum(c["text"] == "W" for c in chars) == 5 * 300
    assert max(c["x1"] for c in chars) <= 576.5


def test_a4(renderer):
    page = pages(renderer.pdf(document(work(2), layout={"paper": "a4"}), timestamp=1))[0]
    assert (float(page.width), float(page.height)) == pytest.approx((595.28, 841.89), abs=0.01)
    assert max(c["x1"] for c in page.chars) == pytest.approx(559.3, abs=0.5)


def test_long_cv_never_strands_a_heading_or_employer(renderer):
    doc = document(work(34), type="cv", layout={"page_limit": None})
    found = pages(renderer.pdf(doc, timestamp=1))
    assert len(found) >= 4
    for page in found[:-1]:
        assert lines(page)[-1]["text"].startswith("•")


def test_long_list_of_one_line_entries_fills_the_first_page(renderer):
    items = [entry(title=f"Award {n}", dates=dates(None, (2020, 5))) for n in range(80)]
    first = pages(renderer.pdf(document(section("Awards", *items)), timestamp=1))[0]
    assert lines(first)[-1]["baseline"] > 720


def test_letter(renderer):
    letter = LetterBody(
        recipient_lines=["Hiring Committee", "Fernhill Trust"],
        date_text="May 4, 2026",
        salutation="Dear Committee,",
        paragraphs=["First paragraph.", "Second paragraph."],
    )
    doc = document(type="cover_letter", letter=letter)
    assert printed(renderer, doc)[2:] == [
        "May 4, 2026",
        "Hiring Committee",
        "Fernhill Trust",
        "Dear Committee,",
        "First paragraph.",
        "Second paragraph.",
        "Sincerely,",
        "Rowan Okafor-Lind",
    ]


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("محمد", "Arabic characters"),
        ("山田 Taro", "Chinese, Japanese or Korean characters"),
        ("שרה", "Hebrew characters"),
        ("Rowan \U0001f9ff", "the character \U0001f9ff"),
    ],
)
def test_text_the_font_lacks_is_refused(renderer, name, expected):
    doc = document(profile=ProfileContent(name=name))
    for call in (renderer.preview, lambda d: renderer.pdf(d, timestamp=1)):
        with pytest.raises(InvalidInputError, match=f"fonts cannot print {expected}.*your name"):
            call(doc)


@pytest.mark.parametrize(
    "value",
    ["Nguyễn Thị Ánh Quế", "Ĝŵĩŋ Ǻșț", "Ελένη Παπαδοπούλου", "Ґанна Ӣқ", "→ ✓ ➢ ▪ ● ◦ ★ ✉ ☎"],
)
def test_fallback_fonts_fill_gaps_without_moving_lines(renderer, value):
    def positions(middle):
        body = section("S", bullet("Before"), bullet(middle), bullet("After"))
        doc = document(body, section("T", text(middle), text("Last")), profile=None)
        pdf = renderer.pdf(doc, timestamp=1)
        return pdf, [r["baseline"] for r in lines(pages(pdf)[0])]

    pdf, with_fallback = positions(value)
    assert with_fallback == positions("Plain")[1]
    found = pages(pdf)[0].extract_text().split("\n")
    assert found[2] == f"• {value}" and found[5] == value
    assert value in pypdf.PdfReader(io.BytesIO(pdf)).pages[0].extract_text()


def test_fallback_name_keeps_the_header_height(renderer):
    def baselines(name):
        doc = document(work(1), profile=PROFILE.model_copy(update={"name": name}))
        return [r["baseline"] for r in lines(pages(renderer.pdf(doc, timestamp=1))[0])]

    assert baselines("Nguyễn Ελένη") == baselines("Rowan")


def test_cyrillic_and_pasted_characters_print(renderer):
    doc = document(
        section("S", text("a\u2010b\tc\x01\u200bd\r\ne")), profile=ProfileContent(name="Ольга")
    )
    assert printed(renderer, doc) == ["Ольга", "S", "a-b cd", "e"]


def test_unknown_font_and_template_are_explained(renderer):
    with pytest.raises(InvalidInputError, match=r"font Nope\. Choose PT Serif"):
        renderer.preview(document(layout={"font": "Nope"}))
    with pytest.raises(InvalidInputError, match="not installed"):
        renderer.pdf(document(template_id="../classic"), timestamp=1)
