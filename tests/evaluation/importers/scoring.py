"""Scores imports against labelled fixtures, field by field."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from modular_resume.importers._lines import clean
from modular_resume.registry import discover
from modular_resume.schema import ImportDraft

FILES = Path(__file__).resolve().parents[3] / "fixtures" / "imports" / "files"


@dataclass
class Tally:
    right: int = 0
    found: int = 0
    wanted: int = 0

    def add(self, found: list[Any], wanted: list[Any]) -> None:
        a, b = (Counter(map(_key, x)) for x in (found, wanted))
        self.right += (a & b).total()
        self.found += a.total()
        self.wanted += b.total()

    @property
    def precision(self) -> float:
        return self.right / self.found if self.found else 1.0

    @property
    def recall(self) -> float:
        return self.right / self.wanted if self.wanted else 1.0

    @property
    def f1(self) -> float:
        return 2 * self.right / (self.found + self.wanted) if self.found + self.wanted else 1.0


Scores = dict[str, Tally]


def _key(value: Any) -> str:
    return clean(value) if isinstance(value, str) else json.dumps(value)


def labels(split: str | None = None) -> list[dict[str, Any]]:
    found = [json.loads(p.read_text("utf-8")) for p in sorted(FILES.glob("*.expected.json"))]
    return [x for x in found if split is None or x["split"] == split]


def parse(name: str) -> ImportDraft:
    for importer in discover("modular_resume.importers"):
        if name.endswith(importer.extensions):
            draft = importer.parse(name, (FILES / name).read_bytes())
            assert isinstance(draft, ImportDraft)
            return draft
    raise AssertionError(f"No importer for {name}")


def _filled(*values: Any) -> list[Any]:
    return [v for v in values if v not in ("", None)]


def _entry(content: dict[str, Any], bullets: list[str]) -> dict[str, list[Any]]:
    dates = content["dates"]
    for side in ("start", "end"):
        if isinstance(dates[side], dict):
            dates[side] = [dates[side]["year"], dates[side]["month"]]
    has_dates = dates["start"] or dates["end"] or dates["present"]
    return {
        "organization": _filled(content["organization"]),
        "title": _filled(content["title"]),
        "location": _filled(content["location"]),
        "dates": [dates] if has_dates else [],
        "details": content["details"],
        "study": [[p["kind"], p["label"], p["text"]] for p in content["study"]],
        "status": [content["status"]] if content["status"] != "not_stated" else [],
        "bullets": bullets,
    }


def _agreement(a: dict[str, list[Any]], b: dict[str, list[Any]]) -> int:
    return sum((Counter(map(_key, a[f])) & Counter(map(_key, b[f]))).total() for f in a)


def score(draft: ImportDraft, truth: dict[str, Any]) -> Scores:
    out: Scores = defaultdict(Tally)
    profile = draft.profile
    for name in ("name", "headline", "email", "phone", "location"):
        out[f"profile.{name}"].add(_filled(getattr(profile, name)), _filled(truth["profile"][name]))
    out["profile.links"].add(
        [x.url.removeprefix("https://") for x in profile.links], truth["profile"]["links"]
    )
    out["section title"].add(
        [s.title for s in draft.sections], [s["title"] for s in truth["sections"]]
    )
    out["section kind"].add(
        [(s.title, s.kind) for s in draft.sections],
        [(s["title"], s["kind"]) for s in truth["sections"]],
    )
    out["texts"].add(
        [(s.title, t) for s in draft.sections for t in s.texts],
        [(s["title"], t) for s in truth["sections"] for t in s["texts"]],
    )
    out["skills"].add(
        [(k.label, i) for s in draft.sections for k in s.skills for i in k.items],
        [(k["label"], i) for s in truth["sections"] for k in s["skills"] for i in k["items"]],
    )
    # A value counts only when it sits in the right entry, so pair entries up first.
    found = [_entry(e.content.model_dump(), e.bullets) for s in draft.sections for e in s.entries]
    wanted = [_entry(e, e["bullets"]) for s in truth["sections"] for e in s["entries"]]
    pairs = sorted(
        ((_agreement(f, w), i, j) for i, f in enumerate(found) for j, w in enumerate(wanted)),
        key=lambda x: -x[0],
    )
    match: dict[int, int] = {}
    for agreement, i, j in pairs:
        if agreement and i not in match and j not in match.values():
            match[i] = j
    empty = _entry(
        {"organization": "", "title": "", "location": "", "details": [], "study": [],
         "status": "not_stated", "dates": {"start": None, "end": None, "present": False}}, [])  # fmt: skip
    for i, f in enumerate(found):
        w = wanted[match[i]] if i in match else empty
        for name in f:
            out[name].add(f[name], w[name])
    for j, w in enumerate(wanted):
        if j not in match.values():
            for name in w:
                out[name].add([], w[name])
    return out


def merge(many: list[Scores]) -> Scores:
    out: Scores = defaultdict(Tally)
    for one in many:
        for name, tally in one.items():
            out[name].right += tally.right
            out[name].found += tally.found
            out[name].wanted += tally.wanted
    return out


def overall(scores: Scores) -> Tally:
    total = Tally()
    for tally in scores.values():
        total.right += tally.right
        total.found += tally.found
        total.wanted += tally.wanted
    return total


def report(split: str) -> str:
    """Precision, recall and F1 per field for each format."""
    lines = []
    for kind in ("pdf", "docx", "json"):
        for columns in (1, 2):
            chosen = [
                x for x in labels(split) if x["file"].endswith(kind) and x["columns"] == columns
            ]
            if not chosen:
                continue
            merged = merge([score(parse(x["file"]), x) for x in chosen])
            lines.append(f"\n{split} {kind}, {columns} column(s), {len(chosen)} files")
            for name, t in [*merged.items(), ("ALL", overall(merged))]:
                lines.append(
                    f"  {name:18} P {t.precision:.2f}  R {t.recall:.2f}  F1 {t.f1:.2f}  n {t.wanted}"
                )
    return "\n".join(lines)
