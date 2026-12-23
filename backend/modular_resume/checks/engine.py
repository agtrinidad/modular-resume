"""Runs the rules that fit a document and reports open items. There is no score."""

from __future__ import annotations

import io
import logging
from dataclasses import dataclass, field
from functools import lru_cache
from typing import cast

from pypdf import PdfReader

from ..interfaces import Renderer
from ..registry import discover
from ..schema import (
    CheckReport,
    Dismissal,
    Finding,
    FormatPreset,
    JargonWord,
    ResolvedDocument,
    RuleInfo,
    Severity,
    TemplateInfo,
)
from .rules._shared import CheckRule

RULESET_VERSION = "1.2.0"
_ORDER = {Severity.error: 0, Severity.suggestion: 1, Severity.note: 2}
log = logging.getLogger(__name__)


@dataclass
class Context:
    document: ResolvedDocument
    preset: FormatPreset | None
    page_count: int | None = None
    extracted_text: str | None = None
    jargon: list[JargonWord] = field(default_factory=list)
    template: TemplateInfo | None = None


@lru_cache(maxsize=1)
def _rules() -> tuple[CheckRule, ...]:
    return tuple(cast(list[CheckRule], discover("modular_resume.checks.rules")))


def rule_infos() -> list[RuleInfo]:
    return [rule.info for rule in _rules()]


def _read_pdf(renderer: Renderer, context: Context) -> bool:
    try:
        reader = PdfReader(io.BytesIO(renderer.pdf(context.document, timestamp=0)))
        pages = [page.extract_text() for page in reader.pages]
    except Exception:
        # Any renderer or parser fault: the other rules still have something useful to say.
        log.warning("Checks that need the PDF were skipped because it could not be read")
        return False
    context.page_count = len(pages)
    context.extracted_text = "\n".join(pages)
    return True


def _template(renderer: Renderer | None, template_id: str) -> TemplateInfo | None:
    try:
        found = renderer.templates() if renderer else []
    except Exception:
        log.warning("The template could not be read, so its features were not checked")
        return None
    return next((t for t in found if t.id == template_id), None)


def _wanted(rule: CheckRule, document: ResolvedDocument, preset: FormatPreset | None) -> bool:
    if rule.info.needs_format and (preset is None or rule.info.id not in preset.checks):
        return False
    return document.type.value in rule.info.document_types and rule.applies(document)


def run_checks(
    document: ResolvedDocument,
    *,
    renderer: Renderer | None,
    preset: FormatPreset | None,
    dismissals: list[Dismissal],
    jargon: list[JargonWord] | None = None,
) -> CheckReport:
    template = _template(renderer, document.template_id)
    context = Context(document, preset, jargon=jargon or [], template=template)
    rules = [rule for rule in _rules() if _wanted(rule, document, preset)]
    if any(rule.needs_pdf for rule in rules) and (
        renderer is None or not _read_pdf(renderer, context)
    ):
        rules = [rule for rule in rules if not rule.needs_pdf]
    dismissed = {(d.rule_id, d.item_id) for d in dismissals}
    findings: list[Finding] = []
    rules_run: list[str] = []
    for rule in rules:
        try:
            found = rule.run(context)
        except Exception as error:
            # Leaving the rule out of `rules_run` shows that it did not finish. Only the error type
            # is logged, because its message could quote the document.
            log.error("Check %s failed: %s", rule.info.id, type(error).__name__)
            continue
        rules_run.append(rule.info.id)
        findings += [
            f.model_copy(update={"dismissed": (f.rule_id, f.item_id) in dismissed}) for f in found
        ]
    findings.sort(key=lambda f: _ORDER[f.severity])
    return CheckReport(ruleset_version=RULESET_VERSION, findings=findings, rules_run=rules_run)
