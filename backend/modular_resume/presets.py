"""Formats that ship with the app. Conventions for one audience belong here, not in the rules."""

from __future__ import annotations

from .interfaces import InvalidInputError
from .schema import FormatPreset, LayoutSettings

BUILT_IN = [
    FormatPreset(
        id="graduate-student",
        name="Graduate student",
        description=(
            "Suits current students and recent graduates in the United States: one page, 10 pt "
            "text and locations on the right. It fits people with long careers less well. No "
            "university made or endorses it."
        ),
        layout=LayoutSettings(
            font_size_pt=10,
            margin_x_in=0.5,
            margin_y_in=0.5,
            page_limit=1,
            location_place="right",
        ),
        section_order=["Education", "Skills", "Experience", "Projects", "Leadership"],
        checks=["gpa_scale", "newest_first", "degree_date_range"],
        built_in=True,
    )
]


def with_built_in(saved: list[FormatPreset]) -> list[FormatPreset]:
    return [*BUILT_IN, *saved]


def refuse_built_in(preset_id: str) -> None:
    if any(p.id == preset_id for p in BUILT_IN):
        raise InvalidInputError(
            "This format comes with the app and cannot be changed. Save yours under a new name"
        )
