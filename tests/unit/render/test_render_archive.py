"""Archived templates and snapshot checks."""

from __future__ import annotations

import hashlib
import io
import json
import shutil
import zipfile
from datetime import UTC, datetime

import pytest
from render_samples import document, work

from modular_resume.interfaces import InvalidInputError, repo_or_package_dir
from modular_resume.render import _templates
from modular_resume.render.typst_renderer import TypstRenderer
from modular_resume.render.verify import verify
from modular_resume.schema import ExportFormat, RenderInput, SnapshotInfo

DOC = document(work(2))


def zipped(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def test_archive_is_repeatable_and_complete(renderer, tmp_path):
    archive = renderer.template_archive("classic")
    copy = tmp_path / "templates" / "renamed"
    shutil.copytree(repo_or_package_dir("templates", "_templates") / "classic", copy)
    assert TypstRenderer(copy.parent).template_archive("classic") == archive
    names = zipfile.ZipFile(io.BytesIO(archive)).namelist()
    assert names == sorted(names)
    assert {"manifest.json", "template.typ", "fonts/PT_Serif-Web-Regular.ttf"} <= set(names)


def test_archive_renders_the_same_bytes(renderer):
    archive = renderer.template_archive("classic")
    again = renderer.pdf_from_archive(DOC, archive, timestamp=5)
    assert again == renderer.pdf(DOC, timestamp=5)


@pytest.mark.parametrize(
    "name", ["../evil.typ", "/evil.typ", "C:/evil.typ", "a/../../evil.typ", "..\\evil.typ"]
)
def test_archive_cannot_write_outside_its_folder(renderer, tmp_path, name):
    target = tmp_path / "inside"
    target.mkdir()
    with pytest.raises(InvalidInputError, match="damaged"):
        _templates.unpack(zipped({"template.typ": b"x", name: b"x"}), target)
    assert not list(tmp_path.rglob("evil*"))


def test_oversize_and_broken_archives_are_refused(renderer, monkeypatch):
    monkeypatch.setattr(_templates, "MAX_ARCHIVE_BYTES", 1000)
    for data in (
        zipped({"template.typ": b"", "big": b"0" * 5000}),
        zipped({f"{n}": b"" for n in range(300)}),
        zipped({"other.txt": b""}),
        b"not a zip",
    ):
        with pytest.raises(InvalidInputError, match="damaged"):
            renderer.pdf_from_archive(DOC, data, timestamp=5)


def test_archived_template_cannot_read_other_files(renderer, tmp_path):
    (tmp_path / "secret.txt").write_text("secret")
    source = b'#read("/../../secret.txt")'
    with pytest.raises(InvalidInputError, match="could not be laid out"):
        renderer.pdf_from_archive(DOC, zipped({"template.typ": source}), timestamp=5)


def test_a_broken_template_folder_does_not_hide_the_others(tmp_path):
    shutil.copytree(repo_or_package_dir("templates", "_templates") / "classic", tmp_path / "ok")
    (tmp_path / "bad").mkdir()
    (tmp_path / "bad" / "manifest.json").write_text("{")
    assert [t.id for t in TypstRenderer(tmp_path).templates()] == ["classic"]


def test_templates_say_which_features_they_print(renderer, tmp_path):
    assert renderer.templates()[0].supports == ["study", "location_right", "title_first"]
    folder = tmp_path / "older"
    shutil.copytree(repo_or_package_dir("templates", "_templates") / "classic", folder)
    manifest = folder / "manifest.json"
    values = json.loads(manifest.read_text("utf-8"))
    del values["supports"]
    manifest.write_text(json.dumps(values), "utf-8")
    older = TypstRenderer(tmp_path)
    assert older.templates()[0].supports == []
    assert older.pdf(DOC, timestamp=5) == renderer.pdf(DOC, timestamp=5)


class FakeStore:
    def __init__(self, renderer, *, data=None, format=ExportFormat.pdf, made_with=None):
        pdf = renderer.pdf(DOC, timestamp=5)
        self.data = pdf if data is None else data
        self.source = RenderInput(document=DOC, timestamp=5).model_dump_json()
        self.archive = renderer.template_archive("classic")
        self.info = SnapshotInfo(
            id="1",
            document_id="d",
            format=format,
            filename="a.pdf",
            sha256=hashlib.sha256(pdf).hexdigest(),
            renderer=made_with or renderer.name_version,
            template_id="classic",
            template_version="1.0.0",
            ruleset_version="1",
            created_at=datetime.now(UTC),
        )

    def snapshot_file(self, _):
        return self.info, self.data

    def snapshot_source(self, _):
        return self.source, self.archive


def test_verify_an_untouched_pdf(renderer):
    result = verify(FakeStore(renderer), renderer, "1")
    assert result.original_intact and result.rerender_matches
    assert "identical" in result.message


def test_verify_a_changed_file(renderer):
    result = verify(FakeStore(renderer, data=b"other"), renderer, "1")
    assert not result.original_intact
    assert result.rerender_matches
    assert "has changed" in result.message


def test_verify_explains_a_different_renderer(renderer):
    store = FakeStore(renderer, made_with="typst 0.1.0")
    store.source = RenderInput(document=document(work(1)), timestamp=5).model_dump_json()
    result = verify(store, renderer, "1")
    assert result.original_intact and result.rerender_matches is False
    assert "typst 0.1.0" in result.message and renderer.name_version in result.message
    assert "original file is still available" in result.message


@pytest.mark.parametrize(("field", "value"), [("source", "{}"), ("archive", b"bad")])
def test_verify_survives_damaged_sources(renderer, field, value):
    store = FakeStore(renderer)
    setattr(store, field, value)
    result = verify(store, renderer, "1")
    assert result.original_intact and result.rerender_matches is False
    assert "original file is still available" in result.message


def test_verify_does_not_render_other_formats(renderer):
    result = verify(FakeStore(renderer, format=ExportFormat.docx), renderer, "1")
    assert result.original_intact and result.rerender_matches is None
