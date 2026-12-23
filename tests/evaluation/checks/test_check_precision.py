"""Precision gates on held-out fictional data.

The rules and the labels share an author, so these numbers show that the rules do what their
descriptions say. They do not show how the rules do on real resumes.
"""

import datetime
import math
from collections import Counter
from pathlib import Path

import pytest
from fact_cases import CONTACTS, DATES, DUPLICATES, HELD_OUT, LINKS
from study_rule_cases import CASES as EDUCATION

from modular_resume.checks.engine import rule_infos, run_checks
from modular_resume.checks.rules import dates as date_rules
from modular_resume.presets import BUILT_IN
from modular_resume.schema import (
    BulletContent,
    DateRange,
    DocumentType,
    EntryCategory,
    EntryContent,
    FormatPreset,
    LayoutSettings,
    Link,
    PartialDate,
    ProfileContent,
    ResolvedBullet,
    ResolvedDocument,
    ResolvedEntry,
    ResolvedSection,
    SectionKind,
    print_study,
)

MIN_POSITIVES = 20
GATES = {"error": 0.95, "suggestion": 0.85, "note": 0.85}
LETTERS = {
    "V": "action_verb",
    "R": "scale_or_result",
    "W": "weak_phrase",
    "P": "first_person",
    "L": "bullet_length",
    "S": "spelling",
}
Outcome = tuple[str, bool, bool, str]  # group, expected, reported, case


def document(
    *bullets: str,
    category: EntryCategory = EntryCategory.work,
    dates: DateRange | None = None,
    profile: ProfileContent | None = None,
) -> ResolvedDocument:
    placed = [
        ResolvedBullet(item_id=f"b{n}", library_id="l", content=BulletContent(text=t), text=t)
        for n, t in enumerate(bullets)
    ]
    content = EntryContent(category=category, title="Role", dates=dates or DateRange())
    entry = ResolvedEntry(item_id="e", library_id="l", content=content, bullets=placed)
    section = ResolvedSection(id="s", kind=SectionKind.entries, title="Main", entries=[entry])
    return ResolvedDocument(
        type=DocumentType.resume,
        title="t",
        template_id="classic",
        layout=LayoutSettings(),
        profile=profile or ProfileContent(name="Rowan Lind", email="rowan@example.com"),
        sections=[section],
    )


def reported(doc: ResolvedDocument, preset: FormatPreset | None = None) -> set[str]:
    report = run_checks(doc, renderer=None, preset=preset, dismissals=[])
    return {f.rule_id for f in report.findings}


def bullet_cases() -> list[tuple[str, str, str]]:
    cases, group = [], ""
    for line in Path(__file__).with_name("bullets.txt").read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            name, _, held = line[3:].partition(" (")
            assert bool(held) == (name in HELD_OUT)
            group = name
        elif line and not line.startswith("#"):
            labels, text = line.split(" | ", 1)
            cases.append((group, labels, text))
    return cases


def partial(value: tuple[int, int | None] | None) -> PartialDate | None:
    return PartialDate(year=value[0], month=value[1]) if value else None


@pytest.fixture(scope="module")
def outcomes() -> dict[str, list[Outcome]]:
    results: dict[str, list[Outcome]] = {rule: [] for rule in LETTERS.values()}
    for group, labels, text in bullet_cases():
        found = reported(document(text))
        for letter, rule in LETTERS.items():
            results[rule].append((group, letter in labels, rule in found, text))

    def record(rule: str, group: str, expected: bool, doc: ResolvedDocument, case: object) -> None:
        results.setdefault(rule, []).append((group, expected, rule in reported(doc), str(case)))

    for group, url, bad in LINKS:
        profile = ProfileContent(name="R", email="r@example.com", links=[Link(url=url)])
        record("links", group, bad, document(profile=profile), url)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(date_rules, "today", lambda: datetime.date(2026, 6, 15))
        for group, category, start, end, bad in DATES:
            dates = DateRange(start=partial(start), end=partial(end))
            doc = document(category=category, dates=dates)
            record("date_order", group, bad, doc, (category.value, start, end))
        for rule, group, contents, bad in EDUCATION:
            doc = document()
            doc.sections[0].entries = [
                ResolvedEntry(item_id=f"e{n}", library_id="l", content=c, printed=print_study(c))
                for n, c in enumerate(contents)
            ]
            said = rule in reported(doc, BUILT_IN[0])
            results.setdefault(rule, []).append((group, bad, said, str(contents)))
    for group, one, two, bad in DUPLICATES:
        record("duplicate_bullets", group, bad, document(one, two), (one, two))
    for group, name, email, phone, bad in CONTACTS:
        profile = ProfileContent(name=name, email=email, phone=phone)
        record("contact_basics", group, bad, document(profile=profile), (name, email, phone))
    return results


def tally(rows: list[Outcome]) -> Counter[str]:
    names = {(True, True): "tp", (False, True): "fp", (True, False): "fn", (False, False): "tn"}
    return Counter(names[expected, found] for _, expected, found, _ in rows)


def lower_bound(good: int, total: int) -> float:
    """Wilson 95% lower bound: how little a small sample proves."""
    if not total:
        return 0.0
    z, p = 1.96, good / total
    spread = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total))
    return (p + z * z / (2 * total) - spread) / (1 + z * z / total)


def test_precision_gates(
    outcomes: dict[str, list[Outcome]], capsys: pytest.CaptureFixture[str]
) -> None:
    infos = {info.id: info for info in rule_infos()}
    lines, failures = [], []
    for rule, rows in outcomes.items():
        info = infos[rule]
        for name, held in (("tuning", False), ("held-out", True)):
            subset = [row for row in rows if (row[0] in HELD_OUT) == held]
            c = tally(subset)
            shown, positives = c["tp"] + c["fp"], c["tp"] + c["fn"]
            precision = c["tp"] / shown if shown else 0.0
            recall = c["tp"] / positives if positives else 0.0
            lines.append(
                f"{rule:21}{name:9} cases {len(subset):3}  tp {c['tp']:2} fp {c['fp']:2} "
                f"fn {c['fn']:2}  precision {precision:.2f} "
                f"(95% lower bound {lower_bound(c['tp'], shown):.2f})  recall {recall:.2f}"
            )
            if not held:
                lines += [f"    {'FP' if r[2] else 'FN'} {r[3]}" for r in subset if r[1] != r[2]]
            elif precision < GATES[info.severity.value]:
                failures.append(f"{rule}: {precision:.2f}")
    with capsys.disabled():
        print("\n" + "\n".join(lines))
    assert failures == []


def test_experimental_marks_match_the_evidence(outcomes: dict[str, list[Outcome]]) -> None:
    for info in rule_infos():
        if info.id == "jargon":
            continue  # Finds only words the user listed, so there is no judgment to measure.
        positives = sum(expected for _, expected, _, _ in outcomes.get(info.id, []))
        assert info.experimental == (positives < MIN_POSITIVES), (info.id, positives)
