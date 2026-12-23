"""Finds the smallest layout change that brings a document within its page limit."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

from ..schema import (
    FitResult,
    FitSuggestion,
    LayoutSettings,
    ResolvedBullet,
    ResolvedDocument,
    ResolvedSection,
    SectionKind,
)

MAX_SUGGESTIONS = 5
# Trimming more than this is a rewrite, not a small cut.
MAX_CUT_WORDS = 4
MAX_CUTS = 3
# Long bullets have the most lines, so probing the longest ones is enough.
MAX_PROBES = 40


@dataclass(frozen=True)
class Step:
    """Fields that shrink together, by `size` at a time."""

    size: float
    fields: dict[str, str]


# In the order they are tried: the reader notices smaller text most, so it comes last.
STEPS = (
    Step(
        0.5,
        {
            "section_spacing_pt": "Space between sections {:g} to {:g} pt",
            "entry_spacing_pt": "Space between entries {:g} to {:g} pt",
        },
    ),
    Step(0.01, {"line_spacing": "Line spacing {:.2f} to {:.2f}"}),
    Step(
        0.01,
        {
            "margin_x_in": "Side margins {:.2f} to {:.2f} in",
            "margin_y_in": "Top and bottom margins {:.2f} to {:.2f} in",
        },
    ),
    Step(0.1, {"font_size_pt": "Text size {:g} to {:g} pt"}),
)

Fits = Callable[[LayoutSettings], bool]


def _floor(field: str, start: LayoutSettings, minimums: LayoutSettings) -> float:
    """A value the user already set below the minimum stays as it is."""
    return float(min(getattr(start, field), getattr(minimums, field)))


def _most(step: Step, start: LayoutSettings, minimums: LayoutSettings) -> int:
    room = max(getattr(start, f) - _floor(f, start, minimums) for f in step.fields)
    return math.ceil(round(float(room) / step.size, 6))


def _layout(start: LayoutSettings, minimums: LayoutSettings, levels: list[int]) -> LayoutSettings:
    values = {
        field: max(
            _floor(field, start, minimums), round(getattr(start, field) - level * step.size, 2)
        )
        for step, level in zip(STEPS, levels, strict=True)
        for field in step.fields
        if level
    }
    return start.model_copy(update=values)


def search(start: LayoutSettings, minimums: LayoutSettings, fits: Fits) -> LayoutSettings | None:
    """`fits(start)` is already known to be false. None when even the minimums overflow."""
    levels = [0] * len(STEPS)

    def least(index: int) -> None:
        """Bisects one step. The current level is known to fit."""
        low, high = 0, levels[index]
        while low < high:
            middle = (low + high) // 2
            levels[index] = middle
            if fits(_layout(start, minimums, levels)):
                high = middle
            else:
                low = middle + 1
        levels[index] = high

    for index, step in enumerate(STEPS):
        levels[index] = _most(step, start, minimums)
        if levels[index] and fits(_layout(start, minimums, levels)):
            least(index)
            # The last step may leave slack: give back what the earlier ones took.
            for earlier in reversed(range(index)):
                least(earlier)
            return _layout(start, minimums, levels)
    return None


def describe(before: LayoutSettings, after: LayoutSettings) -> list[str]:
    return [
        text.format(getattr(before, field), getattr(after, field))
        for step in STEPS
        for field, text in step.fields.items()
        if getattr(before, field) != getattr(after, field)
    ]


def suggestions(
    document: ResolvedDocument, height: Callable[[ResolvedDocument], float], line_height: float
) -> list[FitSuggestion]:
    """Small cuts first, then bullets to hide. Measures each alone, so any template works.

    A resume lists what matters most first, and a figure is often the strongest part of it, so
    bullets without one, from the last entries, are offered before the others.
    """
    groups = [
        group
        for section in document.sections
        if not section.condensed
        for group in (section.bullets, *(e.bullets for e in section.entries))
    ]
    place = {bullet.item_id: index for index, group in enumerate(groups) for bullet in group}
    bullets = [bullet for group in groups for bullet in group]

    def alone(bullet: ResolvedBullet) -> float:
        section = ResolvedSection(id="probe", kind=SectionKind.bullets, title="", bullets=[bullet])
        return height(
            document.model_copy(update={"profile": None, "letter": None, "sections": [section]})
        )

    longest = sorted(bullets, key=lambda b: len(b.text) + len(b.origin), reverse=True)[:MAX_PROBES]
    if not longest:
        return []
    one_line = alone(longest[0].model_copy(update={"text": "x", "origin": ""}))

    def lines(bullet: ResolvedBullet) -> int:
        return 1 + round((alone(bullet) - one_line) / line_height)

    def least_cut(bullet: ResolvedBullet, whole: int) -> int:
        """The fewest words off the end that save a line, or 0."""
        words = bullet.text.split()

        def saves(count: int) -> bool:
            return lines(bullet.model_copy(update={"text": " ".join(words[:-count])})) < whole

        if whole < 2 or len(words) <= MAX_CUT_WORDS or not saves(MAX_CUT_WORDS):
            return 0
        return next(count for count in range(1, MAX_CUT_WORDS + 1) if saves(count))

    sizes = {bullet.item_id: lines(bullet) for bullet in longest}
    hides = [
        FitSuggestion(item_id=b.item_id, text=b.text, lines_saved=sizes[b.item_id]) for b in longest
    ]
    hides.sort(key=lambda s: (_has_figure(s.text), -place[s.item_id], -s.lines_saved))
    cuts: list[FitSuggestion] = []
    for bullet in longest:
        count = least_cut(bullet, sizes[bullet.item_id])
        if count:
            cuts.append(
                FitSuggestion(
                    item_id=bullet.item_id, text=bullet.text, lines_saved=1, cut_words=count
                )
            )
    cuts.sort(key=lambda s: s.cut_words)
    return [*cuts[:MAX_CUTS], *hides[:MAX_SUGGESTIONS]]


def _has_figure(text: str) -> bool:
    return any(character.isdigit() for character in text)


def fit(
    document: ResolvedDocument,
    minimums: LayoutSettings,
    fits: Fits,
    height: Callable[[ResolvedDocument], float],
    line_height: float,
) -> FitResult:
    start = document.layout
    if start.page_limit is None or fits(start):
        return FitResult(fits=True, layout=start, changes=[])
    found = search(start, minimums, fits)
    if found is not None:
        return FitResult(fits=True, layout=found, changes=describe(start, found))
    return FitResult(
        fits=False,
        layout=start,
        changes=[],
        suggestions=suggestions(document, height, line_height),
    )
