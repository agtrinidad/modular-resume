"""Writes the fictional import fixtures and their labelled expected results.

Run from the repo root:  PYTHONPATH=backend python fixtures/imports/generate.py
The held-out split measures files the importers were not tuned on. Eight files from the
first two held-out sets moved to development after their mistakes had been examined, and new
people and layouts replaced them. When you fix a mistake seen in a held-out file, do the same.
"""

from __future__ import annotations

import copy
import io
import json
import re
import zipfile
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

import docx
import typst
from docx.enum.text import WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt
from people import PEOPLE, Data
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, NameObject

from modular_resume.schema import ResolvedDocument

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = HERE / "files"
FONTS = ROOT / "templates" / "classic" / "fonts"
MONTHS = (
    "January February March April May June July August September October November December".split()
)
SEASONS = {12: "Winter", 1: "Winter", 2: "Winter", 3: "Spring", 4: "Spring", 5: "Spring",
           6: "Summer", 7: "Summer", 8: "Summer", 9: "Fall", 10: "Fall", 11: "Fall"}  # fmt: skip
# (id, split, person, layout, date style, columns, options)
PDFS: list[tuple[str, str, str, str, str, int, Data]] = [
    ("pdf-comma-dates-bastian", "held-out", "bastian", "comma-dates", "MMM YYYY", 1, {}),
    ("pdf-compact-noor", "held-out", "noor", "compact", "MMMM YYYY", 1, {}),
    ("pdf-title-first-bastian", "held-out", "bastian", "title-first", "YYYY", 1, {"font": "PT Serif"}),
    ("pdf-one-line-noor", "held-out", "noor", "one-line", "MM/YYYY", 1, {"sep": " \u2014 "}),
    ("pdf-vmock-maren", "dev", "maren", "vmock", "MMMM YYYY", 1, {}),
    ("pdf-classic-tobias", "dev", "tobias", "classic", "MMM YYYY", 1, {}),
    ("pdf-title-first-desmond", "dev", "desmond", "title-first", "MMM YYYY", 1, {}),
    ("pdf-title-first-yuki", "dev", "yuki", "title-first", "MMMM YYYY", 1,
     {"justify": True, "hyphenate": True, "paged": True, "running": True, "size": 12, "margin": 1}),
    ("pdf-left-dates-ines", "dev", "ines", "left-dates", "YYYY", 1, {}),
    ("pdf-left-dates-callum", "dev", "callum", "left-dates", "MM/YYYY", 1, {}),
    ("pdf-one-line-callum", "dev", "callum", "one-line", "MMM. YYYY", 1, {}),
    ("pdf-one-line-tobias", "dev", "tobias", "one-line", "season", 1, {"font": "PT Serif"}),
    ("pdf-sidebar-left-ines", "dev", "ines", "sidebar-left", "YYYY", 2, {"side": ["Skills", "Education"]}),
    ("pdf-newspaper-desmond", "dev", "desmond", "newspaper", "MMM YYYY", 2, {"split": 2}),
    ("pdf-vmock-saoirse", "held-out", "saoirse", "vmock", "MMMM YYYY", 1, {}),
    ("pdf-two-right-saoirse", "held-out", "saoirse", "two-right", "MMM YYYY", 1, {}),
    ("pdf-two-right-obafemi", "dev", "obafemi", "two-right", "MM/YYYY", 1, {"font": "PT Serif", "size": 11}),
    ("pdf-phrase-wilhelmina", "dev", "wilhelmina", "phrase", "MMMM YYYY", 1, {}),
    ("pdf-sidebar-right-obafemi", "dev", "obafemi", "sidebar-right", "MMM YYYY", 2, {"side": ["Technical Skills"]}),
    ("pdf-vmock-jonah", "held-out", "jonah", "vmock", "MMM YYYY", 1, {}),
    ("pdf-margin-heads-marguerite", "dev", "marguerite", "margin-heads", "MMM YYYY", 1, {}),
    ("pdf-dates-open-marguerite", "dev", "marguerite", "dates-open", "MM/YYYY", 1, {}),
    ("pdf-dates-open-jonah", "dev", "jonah", "dates-open", "MMMM YYYY", 1, {"font": "PT Serif"}),
]  # fmt: skip
DOCXS: list[tuple[str, str, str, str, str, int]] = [
    ("docx-caps-noor", "held-out", "noor", "caps", "MMMM YYYY", 1),
    ("docx-entry-table-bastian", "held-out", "bastian", "entry-table", "MM/YYYY", 1),
    ("docx-styles-maren", "dev", "maren", "styles", "MMMM YYYY", 1),
    ("docx-styles-yuki", "dev", "yuki", "styles", "MM/YYYY", 1),
    ("docx-caps-tobias", "dev", "tobias", "caps", "MMM YYYY", 1),
    ("docx-caps-callum", "dev", "callum", "caps", "YYYY-MM", 1),
    ("docx-entry-table-desmond", "dev", "desmond", "entry-table", "MMM YYYY", 1),
    ("docx-page-header-ines", "dev", "ines", "page-header", "YYYY", 1),
    ("docx-typed-bullets-callum", "dev", "callum", "typed-bullets", "MMM YYYY", 1),
    ("docx-sidebar-table-ines", "dev", "ines", "sidebar-table", "YYYY", 2),
    ("docx-controls-saoirse", "held-out", "saoirse", "controls", "MMM YYYY", 1),
    ("docx-date-table-obafemi", "dev", "obafemi", "date-table", "MM/YYYY", 1),
    ("docx-soft-breaks-wilhelmina", "held-out", "wilhelmina", "soft-breaks", "MMMM YYYY", 1),
    ("docx-styles-wilhelmina", "held-out", "wilhelmina", "styles", "season", 1),
    ("docx-three-tabs-jonah", "held-out", "jonah", "three-tabs", "MMM YYYY", 1),
    ("docx-three-tabs-marguerite", "dev", "marguerite", "three-tabs", "YYYY", 1),
    ("docx-clauses-linnea", "dev", "linnea", "clauses", "MMMM YYYY", 1),
]
# How the detail lines that name a part of a degree should be read.
STUDY = {
    "GPA": ("gpa", ""),
    "Concentration": ("concentration", ""),
    "Minor": ("minor", ""),
    "Relevant Coursework": ("coursework", "Relevant Coursework"),
    "Dissertation": ("thesis", "Dissertation"),
    "Honors": ("honors", "Honors"),
}
JSONS = [("json-noor", "held-out", "noor"), ("json-tobias", "dev", "tobias"), ("json-yuki", "dev", "yuki"),
         ("json-callum", "dev", "callum"), ("json-ines", "dev", "ines"),
         ("json-saoirse", "held-out", "saoirse"), ("json-obafemi", "held-out", "obafemi"),
         ("json-marguerite", "held-out", "marguerite"), ("json-linnea", "dev", "linnea")]  # fmt: skip


def show_date(iso: str, style: str) -> str:
    if iso in ("", "now"):
        return {"": "", "now": "Present"}[iso]
    year, _, month = iso.partition("-")
    if not month or style == "YYYY":
        return year
    name = MONTHS[int(month) - 1]
    return {
        "MMMM YYYY": f"{name} {year}",
        "MMM YYYY": f"{name[:3]} {year}",
        "MMM. YYYY": (name if len(name) < 5 else name[:3] + ".") + f" {year}",
        "MM/YYYY": f"{month}/{year}",
        "YYYY-MM": iso,
        "season": f"{SEASONS[int(month)]} {year}",
    }[style]


def show_range(dates: str, style: str) -> str:
    start, _, end = dates.partition("/")
    dash = " - " if style in ("MMMM YYYY", "MM/YYYY", "YYYY-MM") else " \u2013 "
    return dash.join(x for x in (show_date(start, style), show_date(end, style)) if x)


def expected_dates(dates: str, style: str) -> Data:
    def one(iso: str) -> list[int | None] | None:
        if iso in ("", "now"):
            return None
        year, _, month = iso.partition("-")
        return [int(year), int(month) if month and style not in ("YYYY", "season") else None]

    start, _, end = dates.partition("/")
    return {"start": one(start), "end": one(end), "present": end == "now"}


def split_study(details: list[str]) -> tuple[list[str], list[Data]]:
    """(lines that stay details, parts of a degree)"""
    rest, study = [], []
    for line in details:
        found = re.fullmatch(rf"({'|'.join(STUDY)})(?:: | in )(.+)", line)
        if found:
            kind, label = STUDY[found[1]]
            study.append({"kind": kind, "label": label, "text": found[2]})
        elif line.lower().endswith("cum laude"):
            study.append({"kind": "honors", "label": "", "text": line})
        else:
            rest.append(line)
    return rest, study


def expected_entry(s: Data, e: Data, style: str) -> Data:
    details, study = split_study(e["details"]) if s["title"] == "Education" else (e["details"], [])
    return {
        "organization": e["org"], "title": e["title"], "location": e["loc"],
        "dates": expected_dates(e["dates"], style), "details": details, "study": study,
        "status": "expected" if e.get("goal") else "not_stated", "bullets": e["bullets"],
    }  # fmt: skip


def expected(person: Data, style: str, *, caps: bool = False, headline: bool = False) -> Data:
    sections = []
    for s in person["sections"]:
        sections.append({
            "title": s["title"].upper() if caps else s["title"],
            "kind": s["kind"],
            "entries": [expected_entry(s, e, style) for e in s["entries"]],
            "texts": s["texts"] + s["bullets"],
            "skills": s["skills"],
        })  # fmt: skip
    profile = {k: person[k] for k in ("name", "email", "phone", "location", "links")}
    profile["headline"] = person["headline"] if headline else ""
    return {"profile": profile, "sections": sections}


# PDF


def private_use_bullets(data: bytes) -> bytes:
    """Word processors often map bullets to U+F0B7, so rewrite the text map to match."""
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(data)))
    for item in writer._objects:
        cmap = getattr(item, "get", lambda _: None)("/ToUnicode")
        if cmap is None:
            continue
        stream = DecodedStreamObject()
        old = cmap.get_object().get_data()
        stream.set_data(re.sub(rb"<2022>", b"<F0B7>", old))
        item[NameObject("/ToUnicode")] = writer._add_object(stream)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def classic_pdf(person: Data, style: str) -> bytes:
    def range_of(dates: str) -> Data:
        found = expected_dates(dates, style)
        for key in ("start", "end"):
            if found[key]:
                found[key] = {"year": found[key][0], "month": found[key][1]}
        return found

    ids = {"item_id": "i", "library_id": "l"}

    def bullet(text: str) -> Data:
        return {**ids, "content": {"text": text}, "text": text}

    sections = [
        {
            "id": "s", "kind": "entries", "title": s["title"],
            "entries": [
                {**ids, "content": {"organization": e["org"], "title": e["title"], "descriptor": "",
                             "location": e["loc"], "dates": range_of(e["dates"]), "url": "",
                             "scope_line": "", "details": e["details"]},
                 "bullets": [bullet(b) for b in e["bullets"]]}
                for e in s["entries"]
            ],
            "bullets": [bullet(b) for b in s["bullets"]],
            "texts": [{**ids, "content": {"text": t}, "text": t} for t in s["texts"]],
            "skills": [{**ids, "content": k} for k in s["skills"]],
        }
        for s in person["sections"]
    ]  # fmt: skip
    document = {
        "type": "resume", "title": "", "template_id": "classic",
        "layout": {
            "paper": "us-letter", "font": "PT Serif", "font_size_pt": 9, "line_spacing": 1,
            "section_spacing_pt": 8, "entry_spacing_pt": 8, "margin_x_in": 0.5, "margin_y_in": 0.5,
            "date_format": {"MMMM YYYY": "month_yyyy", "MMM YYYY": "mon_yyyy"}[style],
        },
        "profile": {**{k: person[k] for k in ("name", "email", "phone", "location")}, "headline": "",
                    "links": [{"label": "", "url": "https://" + x} for x in person["links"]]},
        "sections": sections,
        "letter": None,
    }  # fmt: skip
    # The schema fills in whatever the template has learned to expect since this was written.
    whole = ResolvedDocument.model_validate(document).model_dump(mode="json")
    data = json.dumps({"document": whole, "timestamp": 0})
    template = ROOT / "templates" / "classic" / "template.typ"
    return compile_typst(template, data)


def compile_typst(source: Path, data: str) -> bytes:
    pdf = typst.compile(
        str(source), root=str(source.parent), font_paths=[str(FONTS)],
        ignore_system_fonts=True, sys_inputs={"data": data}, timestamp=0,
    )  # fmt: skip
    return bytes(pdf)


def make_pdf(person: Data, layout: str, style: str, options: Data) -> tuple[bytes, Data]:
    if layout in ("vmock", "classic"):
        pdf = classic_pdf(person, style)
        return private_use_bullets(pdf) if layout == "vmock" else pdf, expected(
            person, style, caps=True
        )
    shown = copy.deepcopy(person)
    for s in shown["sections"]:
        for e in s["entries"]:
            e["dates"] = show_range(e["dates"], style)
    shown["contact"] = [person["location"], person["email"], person["phone"], *person["links"]]
    data = json.dumps({**shown, "layout": layout, **options})
    caps = layout not in ("left-dates", "two-right", "phrase", "dates-open", "comma-dates")
    truth = expected(person, style, caps=caps, headline=layout == "left-dates")
    if layout == "comma-dates":
        truth["profile"]["name"] = person["name"].upper()
    if layout == "phrase":  # this layout prints no places
        for s in truth["sections"]:
            for e in s["entries"]:
                e["location"] = ""
    if "side" in options:  # reading order is the left column, then the right one
        side = [s.upper() for s in options["side"]]
        left = layout == "sidebar-left"
        truth["sections"].sort(key=lambda s: (s["title"] in side) != left)
    if layout in ("sidebar-left", "sidebar-right", "newspaper"):
        for s in truth["sections"]:
            s["skills"] = [k for k in s["skills"] if k["items"]]
    return compile_typst(HERE / "layouts.typ", data), truth


# DOCX


def new_docx() -> Any:
    doc = docx.Document()
    doc.styles["Normal"].font.size = Pt(10.5)
    doc.styles["Normal"].paragraph_format.space_after = Pt(0)
    for s in doc.sections:
        s.left_margin = s.right_margin = Inches(0.8)
    return doc


def para(host: Any, *parts: tuple[str, str], style: str | None = None, tab: bool = False) -> Any:
    """Parts are (text, flags) with flags b, i and u."""
    p = host.add_paragraph(style=style)
    for text, flags in parts:
        run = p.add_run(text)
        run.bold = True if "b" in flags else None
        run.italic = True if "i" in flags else None
        run.underline = True if "u" in flags else None
    if tab:
        p.paragraph_format.tab_stops.add_tab_stop(Inches(6.9), WD_TAB_ALIGNMENT.RIGHT)
    return p


def contact_of(person: Data) -> list[str]:
    return [person["location"], person["phone"], person["email"], *person["links"]]


def plain_sections(doc: Any, s: Data, bullet: Callable[[Any, str], None]) -> None:
    for t in s["texts"]:
        para(doc, (t, "")).paragraph_format.space_after = Pt(6)
    for b in s["bullets"]:
        bullet(doc, b)
    for k in s["skills"]:
        para(doc, *([(k["label"] + ": ", "b")] if k["label"] else []), (", ".join(k["items"]), ""))


def style_bullet(host: Any, text: str) -> None:
    host.add_paragraph(text, style="List Bullet")


def join(*parts: str, sep: str = ", ") -> str:
    return sep.join(p for p in parts if p)


def make_docx(person: Data, layout: str, style: str) -> tuple[bytes, Data]:
    doc = new_docx()
    truth = expected(person, style, caps=layout == "caps")
    bullet: Callable[[Any, str], None] = {
        "typed-bullets": lambda h, t: para(h, (f"•\t{t}", "")),
        "soft-breaks": lambda h, t: para(h, (f"- {t}", "")),
    }.get(layout, style_bullet)  # type: ignore[assignment]

    if layout == "page-header":
        head = doc.sections[0].header
        head.paragraphs[0].add_run(person["name"]).font.size = Pt(18)
        head.add_paragraph(" | ".join(contact_of(person)))
        box = "Open to relocation"
        doc.add_paragraph()._p.append(text_box(box))
        truth["unassigned_text"] = [box]
    elif layout != "sidebar-table":
        name = para(doc, (person["name"], "b"))
        name.runs[0].font.size = Pt(18)
        if layout == "controls":
            for c in contact_of(person):
                para(doc, (c, ""))
        else:
            para(doc, (" | ".join(contact_of(person)), ""))

    if layout == "sidebar-table":
        sidebar_table(doc, person, style)
        truth["sections"].sort(key=lambda s: s["title"] != "Skills")
        return save(doc), truth

    for s in person["sections"]:
        if layout in ("styles", "page-header", "entry-table"):
            doc.add_heading(s["title"], level=1)
        elif layout == "caps":
            p = para(doc, (s["title"].upper(), "b"))
            p.paragraph_format.space_before = Pt(12)
        elif layout == "soft-breaks":
            doc.add_paragraph()
            para(doc, (s["title"], "bu"))
        else:
            para(doc, (s["title"], "bu")).paragraph_format.space_before = Pt(10)
        for e in s["entries"]:
            docx_entry(doc, e, layout, show_range(e["dates"], style))
            if layout != "date-table":
                for b in e["bullets"]:
                    bullet(doc, b)
        plain_sections(doc, s, bullet)
    if layout == "controls":
        wrap_in_controls(doc)
    return save(doc), truth


def docx_entry(doc: Any, e: Data, layout: str, dates: str) -> None:
    org, title, loc = e["org"], e["title"], e["loc"]
    if layout in ("styles", "page-header"):
        if org:
            para(doc, (org, "b"), (f", {loc}" if loc else "", ""), (f"\t{dates}", ""), tab=True)
            para(doc, (title, "i"))
        else:
            para(doc, (title, "b"), (f"\t{dates}", ""), tab=True)
    elif layout == "caps":
        para(doc, (title or org, "b"), (f"\t{dates}", "i"), tab=True)
        if title and org:
            para(doc, (join(org, loc), ""))
    elif layout == "entry-table":
        table = doc.add_table(rows=2, cols=2)
        for (r, c), (text, flag) in {
            (0, 0): (org, "b"), (0, 1): (dates, ""), (1, 0): (title, "i"), (1, 1): (loc, "")
        }.items():  # fmt: skip
            table.cell(r, c).paragraphs[0].add_run(text).bold = flag == "b" or None
    elif layout == "typed-bullets":
        para(doc, (join(title, org, loc), "b"), (f" | {dates}", ""))
    elif layout == "controls":
        para(doc, (join(org, title, dates, sep=" | "), ""))
        if loc:
            para(doc, (loc, "i"))
    elif layout == "date-table":
        table = doc.add_table(rows=1, cols=2)
        table.cell(0, 0).paragraphs[0].add_run(dates)
        cell = table.cell(0, 1)
        cell.paragraphs[0].add_run(title or org).bold = True
        if title and org:
            cell.add_paragraph(join(org, loc))
        for d in e["details"]:
            cell.add_paragraph(d)
        for b in e["bullets"]:
            cell.add_paragraph(b, style="List Bullet")
        return
    elif layout == "three-tabs":
        para(
            doc,
            (org or title, "b"),
            (f"\t{title if org else ''}", "i"),
            (f"\t{dates}", ""),
            tab=True,
        )
        if loc:
            para(doc, (loc, ""))
    elif layout == "clauses":  # what belongs to a degree continues its line
        para(doc, (org, "b"), (f"\t{loc}", ""), tab=True)
        minors = [d for d in e["details"] if d.startswith("Minor")]
        rest = [d for d in e["details"] if d not in minors]
        degree = join(join(title, *minors), *rest, sep=" | ")
        para(doc, (degree, "i"), (f"\t{'' if e.get('goal') else dates}", ""), tab=True)
        if e.get("goal"):
            para(doc, (f"{e['goal']} {dates}", ""))
        return
    elif layout == "soft-breaks":
        p = para(doc, (title or org, "b"))
        p.runs[0].add_break()
        p.add_run(join(org, loc) if title else "")
        p.add_run().add_break()
        p.add_run(dates)
    for d in e["details"]:
        para(doc, (d, ""))


def sidebar_table(doc: Any, person: Data, style: str) -> None:
    table = doc.add_table(rows=1, cols=2)
    left, right = table.rows[0].cells
    left.paragraphs[0].add_run("Contact").bold = True
    for c in contact_of(person):
        left.add_paragraph(c)
    right.paragraphs[0].add_run(person["name"]).font.size = Pt(22)
    for s in person["sections"]:
        host = left if s["title"] == "Skills" else right
        host.add_paragraph(s["title"], style="Heading 2")
        for e in s["entries"]:
            docx_entry(host, e, "caps", show_range(e["dates"], style))
            for b in e["bullets"]:
                style_bullet(host, b)
        plain_sections(host, s, style_bullet)


def text_box(text: str) -> Any:
    return parse_xml(
        f'<w:r {nsdecls("w")}><w:pict><v:shape xmlns:v="urn:schemas-microsoft-com:vml" id="b1" '
        f'style="width:120pt;height:20pt"><v:textbox><w:txbxContent><w:p><w:r><w:t>{text}</w:t>'
        "</w:r></w:p></w:txbxContent></v:textbox></v:shape></w:pict></w:r>"
    )


def wrap_in_controls(doc: Any) -> None:
    """Template resumes keep their text inside content controls, which python-docx skips."""
    for p in list(doc.element.body.iterchildren(qn("w:p")))[2:]:
        control, content = OxmlElement("w:sdt"), OxmlElement("w:sdtContent")
        p.addprevious(control)
        control.append(content)
        content.append(p)


def save(doc: Any) -> bytes:
    doc.core_properties.author = "Fictional"
    doc.core_properties.modified = doc.core_properties.created = datetime(2026, 1, 1)
    saved, out = io.BytesIO(), io.BytesIO()
    doc.save(saved)
    # Fixed timestamps, so that running this script again changes nothing.
    with zipfile.ZipFile(saved) as old, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as new:
        for item in old.infolist():
            new.writestr(zipfile.ZipInfo(item.filename), old.read(item), zipfile.ZIP_DEFLATED)
    return out.getvalue()


# JSON Resume


def make_json(person: Data) -> tuple[bytes, Data]:
    city, _, region = person["location"].partition(", ")
    basics: Data = {
        "name": person["name"], "label": person["headline"] or "Applicant", "email": person["email"],
        "phone": person["phone"], "url": "https://" + person["links"][0],
        "location": {"city": city, "region": region},
    }  # fmt: skip
    root: Data = {"basics": basics}
    truth = expected(person, "YYYY-MM", headline=True)
    truth["profile"]["headline"] = basics["label"]
    truth["profile"]["links"] = person["links"][:1]
    truth["sections"], summary = [], None
    keys = {"Education": "education", "Projects": "projects", "Volunteer Experience": "volunteer",
            "Skills": "skills", "Technical Skills": "skills", "Interests": "interests", "Academic Projects": "projects"}  # fmt: skip
    titles = {"work": "Experience", "education": "Education", "projects": "Projects",
              "volunteer": "Volunteering", "skills": "Skills"}  # fmt: skip
    for s in person["sections"]:
        key = keys.get(s["title"], "work" if s["kind"] == "entries" else "")
        if s["title"] in ("Summary", "Profile", "Professional Summary"):
            basics["summary"] = summary = s["texts"][0]
        elif key == "skills":
            root[key] = [{"name": k["label"], "keywords": k["items"]} for k in s["skills"]]
            truth["sections"].append({"title": titles[key], "kind": "skills", "entries": [],
                                      "texts": [], "skills": s["skills"]})  # fmt: skip
        elif s["kind"] == "entries":
            rows, labels = [], []
            for e in s["entries"]:
                start, _, end = e["dates"].partition("/")
                row: Data = {"startDate": start, "endDate": "" if end == "now" else end}
                label = {"organization": e["org"], "title": e["title"], "location": "",
                         "dates": expected_dates(e["dates"], "YYYY-MM"),
                         "details": [], "study": [], "status": "not_stated",
                         "bullets": e["bullets"]}  # fmt: skip
                if key == "education":
                    study, _, area = e["title"].partition(" in ")
                    row |= {"institution": e["org"], "studyType": study, "area": area}
                    label["title"] = join(study, area)
                    label["bullets"] = []
                    gpa = [d for d in e["details"] if d.startswith("GPA: ")]
                    if gpa:
                        row["score"] = gpa[0].removeprefix("GPA: ")
                    label["study"] = split_study(gpa)[1]
                else:
                    if key == "projects":
                        row["name"] = e["title"]
                    else:
                        row["organization" if key == "volunteer" else "name"] = e["org"]
                        row["position"] = e["title"]
                        if key == "work":
                            row["location"] = label["location"] = e["loc"]
                    row["highlights"] = e["bullets"]
                rows.append({k: v for k, v in row.items() if v != ""})
                labels.append(label)
            root[key] = root.get(key, []) + rows
            existing = next((x for x in truth["sections"] if x["title"] == titles[key]), None)
            if existing:
                existing["entries"] += labels
            else:
                truth["sections"].append({"title": titles[key], "kind": "entries", "entries": labels,
                                          "texts": [], "skills": []})  # fmt: skip
    if summary:
        truth["sections"].insert(0, {"title": "Summary", "kind": "text", "entries": [],
                                     "texts": [summary], "skills": []})  # fmt: skip
    root["meta"] = {"version": "v1.0.0"}
    truth["unassigned_text"] = ["v1.0.0"]
    return json.dumps(root, indent=2, ensure_ascii=False).encode(), truth


def main() -> None:
    OUT.mkdir(exist_ok=True)

    def write(name: str, ext: str, split: str, columns: int, data: bytes, truth: Data) -> None:
        (OUT / f"{name}.{ext}").write_bytes(data)
        label = {"file": f"{name}.{ext}", "split": split, "columns": columns, **truth}
        text = json.dumps(label, indent=1, ensure_ascii=False) + "\n"
        (OUT / f"{name}.expected.json").write_text(text, encoding="utf-8", newline="\n")

    for name, split, who, layout, style, columns, options in PDFS:
        write(name, "pdf", split, columns, *make_pdf(PEOPLE[who], layout, style, options))
    for name, split, who, layout, style, columns in DOCXS:
        write(name, "docx", split, columns, *make_docx(PEOPLE[who], layout, style))
    for name, split, who in JSONS:
        write(name, "json", split, 1, *make_json(PEOPLE[who]))


if __name__ == "__main__":
    main()
