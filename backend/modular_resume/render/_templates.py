"""Template folders on disk and their archived form."""

from __future__ import annotations

import io
import json
import logging
import zipfile
from pathlib import Path, PurePosixPath

from pydantic import ValidationError

from ..interfaces import InvalidInputError
from ..schema import TemplateInfo

SOURCE = "template.typ"
MANIFEST = "manifest.json"
MAX_ARCHIVE_FILES = 200
MAX_ARCHIVE_BYTES = 50 * 1024 * 1024
_FIXED_DATE = (1980, 1, 1, 0, 0, 0)
_BAD_ARCHIVE = "The saved template is damaged, so this file cannot be rendered again"
_log = logging.getLogger(__name__)


def scan(root: Path) -> list[tuple[Path, TemplateInfo]]:
    """Reads the folder every time, so an edited template shows up without a restart."""
    found = []
    for manifest in sorted(root.glob(f"*/{MANIFEST}")):
        try:
            info = TemplateInfo.model_validate(json.loads(manifest.read_text(encoding="utf-8")))
        except (OSError, ValueError, ValidationError) as error:
            _log.warning("Skipped template %s: %s", manifest.parent.name, error)
            continue
        if (manifest.parent / SOURCE).is_file():
            found.append((manifest.parent, info))
    return found


def pack(folder: Path) -> bytes:
    """Equal folders give equal bytes: sorted names, one date, one set of attributes."""
    files = {p.relative_to(folder).as_posix(): p for p in folder.rglob("*") if p.is_file()}
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name in sorted(files):
            entry = zipfile.ZipInfo(name, _FIXED_DATE)
            entry.create_system = 3
            entry.external_attr = 0o644 << 16
            entry.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(entry, files[name].read_bytes())
    return buffer.getvalue()


def unpack(data: bytes, target: Path) -> None:
    """Archives can arrive in a restored backup, so names and sizes are not trusted."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entries = [entry for entry in archive.infolist() if not entry.is_dir()]
            if len(entries) > MAX_ARCHIVE_FILES:
                raise InvalidInputError(_BAD_ARCHIVE)
            left = MAX_ARCHIVE_BYTES
            for entry in entries:
                place = _inside(target, entry.filename)
                with archive.open(entry) as source:
                    content = source.read(left + 1)  # the size in the header can lie
                left -= len(content)
                if left < 0:
                    raise InvalidInputError(_BAD_ARCHIVE)
                place.parent.mkdir(parents=True, exist_ok=True)
                place.write_bytes(content)
    except (zipfile.BadZipFile, OSError, EOFError, ValueError, RuntimeError) as error:
        raise InvalidInputError(_BAD_ARCHIVE) from error
    if not (target / SOURCE).is_file():
        raise InvalidInputError(_BAD_ARCHIVE)


def _inside(target: Path, name: str) -> Path:
    parts = PurePosixPath(name).parts
    if not parts or name.startswith("/") or ".." in parts or set(name) & set('\\:\0<>|?*"'):
        raise InvalidInputError(_BAD_ARCHIVE)
    place = (target / name).resolve()
    if not place.is_relative_to(target.resolve()):
        raise InvalidInputError(_BAD_ARCHIVE)
    return place
