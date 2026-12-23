"""File handling: damaged, locked, hostile and unusual files."""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

import docx
import pypdf
import pytest
import typst
from docx.oxml.ns import qn

from modular_resume.importers.docx import PLUGIN as WORD
from modular_resume.importers.json_resume import PLUGIN as JSON
from modular_resume.importers.pdf import PLUGIN as PDF
from modular_resume.interfaces import InvalidInputError
from modular_resume.registry import discover

FILES = Path(__file__).resolve().parents[3] / "fixtures" / "imports" / "files"


def test_importers_are_discovered() -> None:
    assert [p.format for p in discover("modular_resume.importers")] == [
        "docx",
        "json_resume",
        "markdown",
        "pdf",
    ]


# PDF


def pdf_from(tmp_path: Path, source: str) -> bytes:
    path = tmp_path / "x.typ"
    path.write_text(source, encoding="utf-8")
    return typst.compile(str(path), ignore_system_fonts=True)


def locked(password: str) -> bytes:
    writer = pypdf.PdfWriter(clone_from=str(FILES / "pdf-classic-tobias.pdf"))
    writer.encrypt(user_password=password, owner_password="owner", algorithm="RC4-128")
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


@pytest.mark.parametrize(
    ("data", "words"),
    [
        (b"", "damaged"),
        (b"not a pdf at all", "damaged"),
        ((FILES / "pdf-classic-tobias.pdf").read_bytes()[:3000], "damaged"),
    ],
)
def test_damaged_pdfs(data, words) -> None:
    with pytest.raises(InvalidInputError, match=words):
        PDF.parse("x.pdf", data)


def test_password_protected_pdf() -> None:
    with pytest.raises(InvalidInputError, match="password"):
        PDF.parse("x.pdf", locked("secret"))
    assert PDF.parse("x.pdf", locked("")).profile.name == "Tobias Venn"


def test_scanned_pdf(tmp_path) -> None:
    data = pdf_from(tmp_path, "#rect(width: 100%, height: 100%, fill: gray)")
    with pytest.raises(InvalidInputError, match="scan"):
        PDF.parse("x.pdf", data)


def test_reference_layout_details() -> None:
    draft = PDF.parse("x.pdf", (FILES / "pdf-vmock-maren.pdf").read_bytes())
    raw = pypdf.PdfReader(FILES / "pdf-vmock-maren.pdf").pages[0].extract_text()
    assert "\uf0b7" in raw
    assert [s.kind.value for s in draft.sections] == [
        "entries", "text", "entries", "entries", "text", "skills"]  # fmt: skip
    assert not draft.unassigned
    assert draft.sections[2].entries[0].bullets[0].endswith("merged by hand")


def test_link_annotations_supply_addresses(tmp_path) -> None:
    source = (
        '= Jo Marsh\n\njo\\@example.com | #link("https://example.com/in/jo")[LinkedIn]\n\n'
        "== Experience\n\n*Clerk* #h(1fr) 2020\n\nMoss University\n"
    )
    draft = PDF.parse("x.pdf", pdf_from(tmp_path, source))
    assert [(x.label, x.url) for x in draft.profile.links] == [
        ("LinkedIn", "https://example.com/in/jo")
    ]


# Word


def test_old_and_damaged_word_files() -> None:
    with pytest.raises(InvalidInputError, match="older"):
        WORD.parse("x.docx", b"\xd0\xcf\x11\xe0" + b"0" * 100)
    with pytest.raises(InvalidInputError, match="damaged"):
        WORD.parse("x.docx", b"PK nonsense")


def rebuilt(change: dict[str, bytes]) -> bytes:
    out = io.BytesIO()
    with (
        zipfile.ZipFile(FILES / "docx-styles-maren.docx") as old,
        zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as new,
    ):
        for item in old.infolist():
            if item.filename not in change:
                new.writestr(item.filename, old.read(item))
        for name, data in change.items():
            new.writestr(name, data)
    return out.getvalue()


def test_zip_bomb_is_refused_before_unpacking() -> None:
    with pytest.raises(InvalidInputError, match="unusual"):
        WORD.parse("x.docx", rebuilt({"word/media/a.bin": b"\0" * (81 * 1024 * 1024)}))


@pytest.mark.parametrize("encoding", ["utf-8", "utf-16"])
def test_entities_are_refused(encoding) -> None:
    xml = '<!DOCTYPE a [<!ENTITY x SYSTEM "file:///c:/secret.txt">]><a>&x;</a>'
    with pytest.raises(InvalidInputError, match="unusual"):
        WORD.parse("x.docx", rebuilt({"word/document.xml": xml.encode(encoding)}))


def test_empty_word_file() -> None:
    out = io.BytesIO()
    docx.Document().save(out)
    with pytest.raises(InvalidInputError, match="no text"):
        WORD.parse("x.docx", out.getvalue())


def test_alignment_tabs_split_a_line_like_tabs() -> None:
    def parse(tag: str) -> list[str]:
        document = docx.Document()
        document.add_paragraph("Experience")
        run = document.add_paragraph().add_run("Fernhill Trust")
        run._r.append(run._r.makeelement(qn(tag), {}))
        run._r.append(run._r.makeelement(qn("w:t"), {}))
        run._r[-1].text = "June 2020 - May 2021"
        out = io.BytesIO()
        document.save(out)
        return [line.text for line in WORD.parse("x.docx", out.getvalue()).source]

    assert parse("w:ptab") == parse("w:tab")


def test_text_boxes_and_footers_are_listed_with_a_warning() -> None:
    document = docx.Document(str(FILES / "docx-page-header-ines.docx"))
    document.sections[0].footer.paragraphs[0].add_run("References on request")
    out = io.BytesIO()
    document.save(out)
    draft = WORD.parse("x.docx", out.getvalue())
    listed = [draft.source[n - 1].text for n in draft.unassigned]
    assert listed == ["Open to relocation", "References on request"]
    assert any("text boxes" in w for w in draft.warnings)
    assert any("footer" in w for w in draft.warnings)


# JSON Resume


def parse_json(value: object) -> object:
    return JSON.parse("x.json", json.dumps(value).encode())


@pytest.mark.parametrize(
    ("value", "words"),
    [
        ({"work": "none"}, "work should be a list but is text"),
        ({"work": [{"position": 7}]}, r"work\[0\].position should be text but is a number"),
        ({"work": [{"highlights": [1]}]}, r"work\[0\].highlights\[0\] should be text"),
        ({"basics": []}, "basics should be a group of fields but is a list"),
        ({"hello": 1}, "does not follow the JSON Resume layout"),
        ([1], "does not follow"),
        ({"format": "modular-resume-document"}, "Modular Resume export"),
    ],
)
def test_json_errors_name_the_place(value, words) -> None:
    with pytest.raises(InvalidInputError, match=words):
        parse_json(value)


@pytest.mark.parametrize("data", [b"{", b"\xff\xfe\x00", b"[" * 200_000])
def test_invalid_json(data) -> None:
    with pytest.raises(InvalidInputError):
        JSON.parse("x.json", data)


def test_json_lists_what_it_cannot_map() -> None:
    draft = parse_json(
        {
            "basics": {"name": "Jo", "image": "me.png"},
            "work": [{"name": "Moss", "startDate": "2020-06-15", "endDate": "soon", "salary": 5}],
            "custom": {"a": ["b"]},
        }
    )
    listed = [draft.source[n - 1].text for n in draft.unassigned]
    assert listed == [
        "basics.image: me.png",
        "work[0].endDate: soon",
        "work[0].salary: 5",
        "custom.a[0]: b",
    ]
    entry = draft.sections[0].entries[0]
    assert entry.content.dates.start.month == 6 and not entry.content.dates.present
    assert entry.uncertain_fields == ["dates"]
    assert any("soon" in w for w in draft.warnings)


def test_json_open_ended_work_is_current() -> None:
    for end in ({}, {"endDate": ""}, {"endDate": "Present"}):
        draft = parse_json({"work": [{"name": "Moss", "startDate": "2020", **end}]})
        assert draft.sections[0].entries[0].content.dates.present
        assert not draft.warnings[1:]


@pytest.mark.parametrize("section", ["education", "projects", "volunteer"])
def test_json_open_ended_dates_elsewhere_are_for_the_user_to_check(section) -> None:
    draft = parse_json({section: [{"name": "Moss", "institution": "Moss", "startDate": "2020"}]})
    entry = draft.sections[0].entries[0]
    assert not entry.content.dates.present
    assert entry.uncertain_fields == ["dates"]
