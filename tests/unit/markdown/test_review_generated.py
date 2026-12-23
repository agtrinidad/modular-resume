"""Hundreds of altered replies, each checked against a record of what was altered."""

from __future__ import annotations

import random
import re
from dataclasses import dataclass, field

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from markdown_samples import bullet, document, documents, entry, exported, paragraph, since, skill

from modular_resume.documents.markdown_review import review_markdown
from modular_resume.schema import MarkdownReview, ResolvedDocument, ResolvedSection, SectionKind

VERBS = "Planned Wrote Taught Filed Mapped Tested Moved Sorted Priced Hosted".split()
THINGS = "routes guides classes permits budgets surveys archives menus gardens trails".split()
PLACES = "Fernhill Moss Elmwood Dayton Harrow Kettering Lindale Oakmont".split()
MARKER = re.compile(r" \{#([a-z]-[a-z0-9]+)\}$")


def generated(rng: random.Random) -> ResolvedDocument:
    serial = iter(range(100, 999))

    def words() -> str:
        # The serial word keeps every line distinct, so the expected outcome is certain.
        return (
            f"{rng.choice(VERBS)} {rng.randint(2, 99)} {rng.choice(THINGS)} for the"
            f" {rng.choice(PLACES)} office {rng.choice(THINGS)} team x{next(serial)}"
        )

    entries = [
        entry(
            f"e{i}",
            [bullet(f"e{i}b{j}", words()) for j in range(rng.randint(2, 4))],
            title=f"{rng.choice(VERBS)} lead {i}", organization=f"{PLACES[i]} Trust",
            dates=since(2010 + i, rng.randint(1, 12)),
        )
        for i in range(rng.randint(3, 5))
    ]  # fmt: skip
    return document(
        sections=[
            ResolvedSection(id="s0", kind=SectionKind.text, title="Summary",
                            texts=[paragraph("t0", words())]),
            ResolvedSection(id="s1", kind=SectionKind.entries, title="Experience", entries=entries),
            ResolvedSection(id="s2", kind=SectionKind.bullets, title="Highlights",
                            bullets=[bullet(f"h{i}", words()) for i in range(3)]),
            ResolvedSection(id="s3", kind=SectionKind.skills, title="Skills",
                            skills=[skill("k0", "Tools", "Python", "SQL"), skill("k1", "Speech", "Tagalog")]),
        ]
    )  # fmt: skip


@dataclass
class Plan:
    """What the review has to say."""

    dropped: set[str] = field(default_factory=set)
    copied: set[str] = field(default_factory=set)
    swapped: set[str] = field(default_factory=set)
    risky: set[str] = field(default_factory=set)
    reworded: set[str] = field(default_factory=set)
    stale: set[str] = field(default_factory=set)
    unplaced: list[str] = field(default_factory=list)


def alter(rng: random.Random, text: str, ids: dict[str, str]) -> tuple[str, Plan]:
    lines, plan = text.split("\n"), Plan()

    def item(i: int) -> str:
        found = MARKER.search(lines[i])
        return ids.get(found[1], "") if found else ""

    def body(i: int) -> str:
        return MARKER.sub("", lines[i]).lstrip("- ")

    bullets = [i for i, x in enumerate(lines) if x.startswith("- ")]
    rng.shuffle(bullets)
    added: list[tuple[int, str]] = []
    for action in rng.sample(
        ["drop", "copy", "invent", "swap", "number", "reword", "unmark", "remake", "stale"], 5
    ):
        i, name = bullets.pop(), ""
        name = item(i)
        if action == "drop":
            lines[i] = ""
            plan.dropped.add(name)
        elif action == "copy":
            added.append((i, lines[i].replace(" office", " bureau")))
            plan.copied.add(name)
            plan.unplaced += [body(i), body(i).replace(" office", " bureau")]
        elif action == "invent":
            added.append((i, f"- Invented a claim y{i} {{#b-zz{i}}}"))
            plan.unplaced.append(f"Invented a claim y{i}")
        elif action == "swap":
            j = bullets.pop()
            plan.swapped |= {name, item(j)}
            a, b = MARKER.search(lines[i]), MARKER.search(lines[j])
            lines[i], lines[j] = MARKER.sub(b.group(), lines[i]), MARKER.sub(a.group(), lines[j])
        elif action == "number":
            lines[i] = re.sub(r"(?<= )\d+(?= )", "777", lines[i], count=1)
            plan.risky.add(name)
        elif action == "reword":
            lines[i] = lines[i].replace(" for the ", " on behalf of the ")
            plan.reworded.add(name)
        elif action == "unmark":
            lines[i] = MARKER.sub("", lines[i])
        elif action == "remake":
            lines[i] = MARKER.sub("", lines[i]).replace(" office", " bureau")
            plan.dropped.add(name)
            plan.unplaced.append(body(i))
        else:
            plan.stale.add(name)  # returned as exported; the document moves on instead
    headings = [i for i, x in enumerate(lines) if x.startswith("### ")]
    i = rng.choice(headings)
    fact = rng.choice(["title", "organization", "dates", "none"])
    if fact == "title":
        lines[i] = lines[i].replace("### ", "### Senior ")
    elif fact == "organization":
        lines[i] = lines[i].replace("Trust", "Group")
    elif fact == "dates":
        at = next(j for j in range(i, len(lines)) if lines[j].startswith("Dates:"))
        lines[at] = lines[at].replace("Dates: 20", "Dates: 19")
    if fact != "none":
        plan.risky.add(item(i))
    for at, line in sorted(added, reverse=True):
        lines.insert(at + 1, line)
    return "\n".join(lines), plan


WRAPPERS = [
    lambda t: t,
    lambda t: f"Here is your revised resume:\n\n```markdown\n{t}\n```\nBest wishes!",
    lambda t: t.replace("\n- ", "\n\n* ").replace("\n", "\r\n"),
    lambda t: t[t.index("# ") :],
    lambda t: f"```\n{t}",
]


def whole_items(review: MarkdownReview) -> int:
    return sum(x.startswith(("Section", "Entry", "Bullet", "Paragraph", "Skill line")) for x in review.not_returned)  # fmt: skip


@pytest.mark.parametrize("seed", range(300))
def test_every_alteration_is_accounted_for(seed) -> None:
    rng = random.Random(seed)
    doc = generated(rng)
    text, record = exported(doc)
    altered, plan = alter(rng, text, record.aliases)
    current = doc.model_copy(deep=True)
    for x in [b for s in current.sections for e in (*s.entries, s) for b in e.bullets]:
        if x.item_id in plan.stale:
            x.text = x.content.text = "Rewritten by hand"
    review = review_markdown(rng.choice(WRAPPERS)(altered), record=record, current=current)

    changes = {c.item_id: c for c in review.changes}
    assert len(changes) == len(review.changes)
    assert set(changes) == plan.swapped | plan.risky | plan.reworded
    for name, change in changes.items():
        assert change.preselected is (name in plan.reworded)
        assert bool(change.suspicious) is (name in plan.swapped)
        assert change.highlights or name not in plan.risky
    assert sorted(x.text for x in review.unplaced) == sorted(plan.unplaced)
    assert all(x.reason for x in review.unplaced)
    assert whole_items(review) == len(plan.dropped)
    total = len(record.aliases)
    assert total == review.unchanged + len(changes) + len(plan.dropped) + len(plan.copied)
    assert not any("order" in w for w in review.warnings) or plan.swapped


# Awkward text with lines dropped, repeated, moved or cut short

actions = st.lists(
    st.tuples(st.sampled_from(["drop", "copy", "move", "unmark", "cut"]), st.integers(0, 10**6)),
    min_size=1, max_size=5,
)  # fmt: skip


@settings(max_examples=500, deadline=None)
@given(documents(), actions)
def test_awkward_documents_lose_no_item(doc, actions) -> None:
    text, record = exported(doc)
    lines = text.split("\n")
    for action, at in actions:
        i = at % len(lines)
        if action == "drop":
            del lines[i]
        elif action == "copy":
            lines.insert(i, lines[i])
        elif action == "move":
            lines.append(lines.pop(i))
        elif action == "unmark":
            lines[i] = MARKER.sub("", lines[i])
        else:
            lines[i] = lines[i][: len(lines[i]) // 2]
        lines = lines or [""]
    altered = "\n".join(lines)
    review = review_markdown(altered, record=record, current=doc)
    counts = {a: len(re.findall(re.escape(f"{{#{a}}}"), altered)) for a in record.aliases}
    unclear = sum("more than one" in x.reason for x in review.unplaced)
    changed = {(c.field == "section_title", c.item_id) for c in review.changes}
    unread = {x.entry_id for x in review.unplaced if x.entry_id}
    seen = review.unchanged + len(changed) + whole_items(review)
    missing = len(record.aliases) - seen
    assert missing <= sum(n > 1 for n in counts.values()) + 2 * unclear + len(unread)
    for change in review.changes:
        assert change.before != change.after or change.field in ("items", "details", "study")
        assert "".join(p.text for p in change.parts if p.change != "removed") == change.after
        if change.is_fact:
            assert change.highlights and not change.preselected
