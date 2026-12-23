"""Compares a returned Markdown text with a document. Nothing is changed here."""

from __future__ import annotations

from .. import markdown_grammar as g
from ..schema import MarkdownRecord, MarkdownReview, MarkdownUnplaced, ResolvedDocument
from ._markdown_aside import letter_warnings, profile_warnings, split_letter
from ._markdown_changes import compare, quoted, to_change
from ._markdown_items import Item, index
from ._markdown_match import Loose, match
from ._markdown_readings import readings, squeeze
from ._markdown_reply import read_reply

_LONGEST_REMARK = 300  # longer text outside the resume may be part of it
_REMARK = "It came with the resume but outside of it"


def export_id_of(text: str) -> str | None:
    """The id that finds the record of the export this text came from."""
    return read_reply(text).export_id


def review_markdown(
    text: str,
    *,
    record: MarkdownRecord | None,
    current: ResolvedDocument,
    with_hidden: ResolvedDocument | None = None,
) -> MarkdownReview:
    """`with_hidden` is `current` with its hidden study parts, which no edit may drop."""
    reply = read_reply(text)
    now = index(current, with_hidden)
    then = index(record.original) if record else {}
    documents = [current, *([record.original] if record else [])]
    profiles = [d.profile for d in documents if d.profile]
    letters = [d.letter for d in documents if d.letter]

    aliases = record.aliases if record else {}
    passages = [p for p in g.read_passages(reply.lines, aliases) if not _is_notice(p)]
    passages, remarks = _split_remarks(passages, [*now.values(), *then.values()])
    passages, letter = split_letter(passages, bool(letters))
    found = match(passages, aliases, now, then, {squeeze(p.name) for p in profiles})

    review = MarkdownReview(
        changes=[],
        unplaced=[],
        not_returned=[],
        unchanged=0,
        matched_by_marker=found.by_marker,
        warnings=[],
    )
    for remark in [*remarks, *reply.around]:
        if len(remark) <= _LONGEST_REMARK:
            review.warnings.append(f"Text outside the resume was left out: '{squeeze(remark)}'")
        else:
            review.unplaced.append(MarkdownUnplaced(kind="text", text=remark, reason=_REMARK))
    if not found.returned and not found.ambiguous:
        review.warnings.append(
            "Nothing in this text matches the document. Check that you pasted the whole reply"
        )
    elif record is None:
        review.warnings.append(
            "This text does not say which export it came from, so only identical text was matched"
        )
    if found.by_text_despite_marker:
        review.warnings.append(
            "Some markers were changed. Their lines were found by identical text"
        )

    changed_profile, others = profile_warnings(found.aside, profiles)
    review.warnings += changed_profile
    review.warnings += letter_warnings(letter, letters)
    loose = [Loose("text", [g.plain(p.whole)], "It has no marker or heading") for p in others]
    for x in [*loose, *found.loose]:
        review.unplaced.append(
            MarkdownUnplaced(
                kind=x.kind,
                text="\n".join(x.parts),
                reason=x.reason,
                section_id=x.section_id,
                entry_id=x.entry_id,
            )
        )

    for key, item in now.items():
        returned = found.returned.get(key)
        original = then.get(key)
        if returned is None:
            # Items added after the export could not have come back.
            if key not in found.ambiguous and (record is None or original):
                review.not_returned.append(item.described)
            continue
        result = compare(returned, item, original)
        for name, value in result.edits:
            review.changes.append(to_change(name, value, item, original, returned.suspicious))
        for unread in result.unread:
            _add_unread(review, item, unread.text, unread.reason)
        found.moved = found.moved or result.moved
        review.not_returned += result.missing
        review.unchanged += not result.edits and not result.unread
    if found.moved:
        review.warnings.append(
            "Some items came back in another order. The order was not changed. "
            "Move them in the document if you want the new order"
        )
    return review


def _add_unread(review: MarkdownReview, item: Item, text: str, reason: str) -> None:
    review.warnings.append(f"{quoted(text)} in '{item.label}' was not applied. {reason}")
    review.unplaced.append(
        MarkdownUnplaced(
            kind="text",
            text=text,
            reason=reason,
            section_id=item.section_id,
            entry_id=item.id,
        )
    )


def _is_notice(p: g.Passage) -> bool:
    return p.kind == "quote" and p.value.startswith("Keep the marker in braces")


def _split_remarks(
    passages: list[g.Passage], items: list[Item]
) -> tuple[list[g.Passage], list[str]]:
    """Plain text before the first line of the document, such as 'Here is your resume:'."""
    first = next(
        (i for i, p in enumerate(passages) if p.markers or p.kind not in ("text", "quote", "rule")),
        0,
    )
    known = {squeeze(x.text) for x in items}
    remarks, kept = [], []
    for p in passages[:first]:
        if p.kind == "rule":
            continue
        if known & {squeeze(x) for x in readings(p.whole)}:
            kept.append(p)
        else:
            remarks.append(g.plain(p.whole))
    return [*kept, *passages[first:]], remarks
