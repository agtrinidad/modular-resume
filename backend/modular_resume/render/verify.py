"""Checks a saved export: is the file untouched, and can it be produced again?"""

from __future__ import annotations

import hashlib

from pydantic import ValidationError

from ..interfaces import InvalidInputError, Renderer, Store
from ..schema import ExportFormat, RenderInput, VerifyResult


def verify(store: Store, renderer: Renderer, snapshot_id: str) -> VerifyResult:
    info, data = store.snapshot_file(snapshot_id)
    intact = hashlib.sha256(data).hexdigest() == info.sha256
    original = (
        "The saved file is exactly as exported."
        if intact
        else "The saved file has changed since it was exported."
    )
    if info.format is not ExportFormat.pdf:
        return VerifyResult(original_intact=intact, rerender_matches=None, message=original)

    source, archive = store.snapshot_source(snapshot_id)
    failure = ""
    matches = False
    try:
        saved = RenderInput.model_validate_json(source)
        again = renderer.pdf_from_archive(saved.document, archive, timestamp=saved.timestamp)
        # The recorded hash stands for the original even when the stored copy is damaged.
        matches = hashlib.sha256(again).hexdigest() == info.sha256
    except ValidationError:
        failure = " Its saved content could not be read, so it was not rendered again."
    except InvalidInputError as error:
        failure = f" It could not be rendered again: {str(error).rstrip('.')}."

    if matches:
        detail = " Rendering it again from the saved content gives an identical PDF."
    else:
        detail = failure or " Rendering it again from the saved content gives a different PDF."
        if info.renderer != renderer.name_version:
            detail += (
                f" It was made with {info.renderer} and this app now uses "
                f"{renderer.name_version}, which can change the result."
            )
        if intact:
            detail += " The original file is still available to download."
    return VerifyResult(original_intact=intact, rerender_matches=matches, message=original + detail)
