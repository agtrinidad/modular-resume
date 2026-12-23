from __future__ import annotations

import json
from pathlib import Path

import pytest

from modular_resume.exporters.json_export import PLUGIN as JSON
from modular_resume.exporters.json_export import from_json, to_json_resume
from modular_resume.exporters.text import PLUGIN as TEXT
from modular_resume.exporters.text import to_text
from modular_resume.importers.json_resume import PLUGIN as JSON_RESUME
from modular_resume.registry import discover
from modular_resume.schema import (
    BulletContent,
    DocumentType,
    ImportDraft,
    LayoutSettings,
    LetterBody,
    Phrasing,
    ResolvedBullet,
    ResolvedDocument,
    ResolvedEntry,
    ResolvedSection,
    ResolvedSkill,
    SectionKind,
    print_study,
)

SAMPLE = Path(__file__).resolve().parents[3] / "fixtures" / "sample" / "import-draft.json"


def bullet(text: str, origin: str = "") -> ResolvedBullet:
    content = BulletContent(text=text, phrasings=[Phrasing(id="p1", text="Another wording")])
    return ResolvedBullet(item_id="i", library_id="l", content=content, text=text, origin=origin)


@pytest.fixture
def document() -> ResolvedDocument:
    draft = ImportDraft.model_validate_json(SAMPLE.read_text("utf-8"))
    sections = [
        ResolvedSection(
            id=s.title,
            kind=s.kind,
            title=s.title,
            entries=[
                ResolvedEntry(
                    item_id="i",
                    library_id="l",
                    content=e.content,
                    bullets=[bullet(b) for b in e.bullets],
                )
                for e in s.entries
            ],
            skills=[ResolvedSkill(item_id="i", library_id="l", content=k) for k in s.skills],
        )
        for s in draft.sections
    ]
    return ResolvedDocument(
        type=DocumentType.resume,
        title="Private title",
        template_id="classic",
        layout=LayoutSettings(),
        profile=draft.profile,
        sections=sections,
    )


def test_exporters_are_discovered() -> None:
    assert {p.format.value for p in discover("modular_resume.exporters")} >= {
        "json",
        "markdown",
        "text",
    }


def test_text(document) -> None:
    text = to_text(document)
    assert text.startswith(
        "Rowan Okafor-Lind\nPittsburgh, PA | rowan@example.com | (555) 555-0142 | https://example.com/rowan\n\n"
        "EDUCATION\nThree Rivers University\nMaster of Public Policy, Data Analytics\nMay 2027\nGPA: 3.8/4.0\n\n"
    )
    assert "Program Analyst\nJune 2024 - Present\n- Built a weekly dashboard" in text
    assert text.endswith(
        "Tools: Python, SQL, Tableau, Excel\nLanguages: Spanish (working proficiency)\n"
    )
    assert "Private title" not in text and "\n\n\n" not in text
    assert TEXT.export(document, "Rowan").filename == "Rowan.txt"


def test_text_condensed_origin_and_letter(document) -> None:
    document.sections[1].condensed = True
    first = document.sections[1].entries[0]
    first.content.descriptor = "Contract"
    first.printed = print_study(first.content)
    document.sections[2] = ResolvedSection(
        id="x", kind=SectionKind.bullets, title="Highlights", bullets=[bullet("Did it", "at Moss")]
    )
    document.letter = LetterBody(salutation="Dear Sam,", paragraphs=["One.", "Two."])
    text = to_text(document)
    assert (
        "Fernhill Housing Trust, Program Analyst (Contract), June 2024 - Present\nMarlowe" in text
    )
    assert "HIGHLIGHTS\n- Did it (at Moss)" in text
    assert text.endswith("Dear Sam,\n\nOne.\n\nTwo.\n\nSincerely,\nRowan Okafor-Lind\n")


def test_json_is_lossless(document) -> None:
    document.letter = LetterBody(paragraphs=["One."])
    file = JSON.export(document, "Rowan")
    assert from_json(file.data.decode()) == document.model_copy(update={"title": ""})
    assert b"Private title" not in file.data
    whole = json.loads(file.data)
    assert (whole["format"], whole["version"]) == ("modular-resume-document", 1)
    whole["version"] = 2
    with pytest.raises(ValueError, match="another version"):
        from_json(json.dumps(whole))


def test_json_resume_mapping_reads_back(document) -> None:
    mapped = to_json_resume(document)
    assert mapped["basics"]["location"] == {"city": "Pittsburgh", "region": "PA"}
    assert mapped["education"][0]["score"] == "3.8/4.0"
    assert "endDate" not in mapped["work"][0] and mapped["work"][1]["endDate"] == "2024-05"
    draft = JSON_RESUME.parse("x.json", json.dumps(mapped).encode())
    assert [s.title for s in draft.sections] == [s.title for s in document.sections]
    for section, original in zip(draft.sections, document.sections, strict=True):
        assert [e.content for e in section.entries] == [e.content for e in original.entries]
        assert [e.bullets for e in section.entries] == [
            [b.text for b in e.bullets] for e in original.entries
        ]
        assert section.skills == [k.content for k in original.skills]
