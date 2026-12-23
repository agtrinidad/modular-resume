"""Exports a document and records everything needed to reproduce it."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from datetime import UTC, datetime

from ..interfaces import Exporter, InvalidInputError, Renderer, Store
from ..schema import (
    Document,
    DocumentType,
    ExportFormat,
    RenderInput,
    ResolvedDocument,
    SnapshotInfo,
    new_id,
)

KIND_NAMES = {
    DocumentType.resume: "Resume",
    DocumentType.cv: "CV",
    DocumentType.cover_letter: "Cover-Letter",
    DocumentType.linkedin: "LinkedIn",
}


def filename_stem(document: ResolvedDocument, company: str = "") -> str:
    """First-Last-Resume-Company. Never uses the internal document title."""
    name = document.profile.name if document.profile else ""
    parts = []
    for part in (name, KIND_NAMES[document.type], company):
        cleaned = re.sub(r"[^\w]+", "-", unicodedata.normalize("NFC", part)).strip("-_")
        if cleaned:
            parts.append(cleaned)
    return "-".join(parts)[:120]


def make_snapshot(
    *,
    store: Store,
    renderer: Renderer,
    exporters: dict[ExportFormat, Exporter],
    document: Document,
    resolved: ResolvedDocument,
    format: ExportFormat,
    label: str,
    company: str,
    timestamp: int,
) -> SnapshotInfo:
    from ..checks.engine import RULESET_VERSION

    stem = filename_stem(resolved, company)
    if format is ExportFormat.pdf:
        data, filename = renderer.pdf(resolved, timestamp=timestamp), f"{stem}.pdf"
    elif format in exporters:
        exported = exporters[format].export(resolved, stem)
        data, filename = exported.data, exported.filename
    else:
        raise InvalidInputError(f"Export to {format} is not available yet")
    template = next((t for t in renderer.templates() if t.id == resolved.template_id), None)
    if template is None:
        raise InvalidInputError("The template for this document is missing")
    info = SnapshotInfo(
        id=new_id(),
        document_id=document.id,
        label=label,
        format=format,
        filename=filename,
        sha256=hashlib.sha256(data).hexdigest(),
        renderer=renderer.name_version,
        template_id=template.id,
        template_version=template.version,
        ruleset_version=RULESET_VERSION,
        created_at=datetime.fromtimestamp(timestamp, UTC),
    )
    source = RenderInput(document=resolved, timestamp=timestamp).model_dump_json()
    return store.add_snapshot(info, data, source, renderer.template_archive(template.id))
