"""Contact basics in the header, and links that would not open."""

from __future__ import annotations

import re
from collections.abc import Iterator
from urllib.parse import urlsplit

from ...interfaces import CheckContext
from ...schema import CheckCategory, Finding, ResolvedSection, Severity
from ._shared import ALL_TYPES, PRINTED, CheckRule, entries, quoted, rule_info

_EMAIL = re.compile(r"[^\s@,;<>()]+@(?:[^\s@.,;<>()]+\.)+[^\W\d_]{2,}")
_HOST = re.compile(r"(?:[^\W_](?:[\w-]*[^\W_])?\.)+(?:[^\W\d_]{2,}|xn--[a-z0-9-]+)", re.IGNORECASE)


def contact_problems(name: str, email: str, phone: str) -> list[tuple[str, str]]:
    """(field, message) for each basic a reader needs in order to reply."""
    problems = []
    if not name.strip():
        problems.append(("name", "Your name is missing from the header. Add it to your profile."))
    if email.strip() and not _EMAIL.fullmatch(email.strip()):
        problems.append(("email", f"{quoted(email)} is not a complete email address."))
    if not email.strip() and not phone.strip():
        problems.append(
            ("email", "There is no email address or phone number, so a reader cannot reply.")
        )
    return problems


def _contact(context: CheckContext) -> list[Finding]:
    profile = context.document.profile
    if profile is None:
        return [CONTACT.finding("The header with your name and contact details is missing.")]
    return [
        CONTACT.finding(message, field=f"profile.{name}", excerpt=getattr(profile, name))
        for name, message in contact_problems(profile.name, profile.email, profile.phone)
    ]


CONTACT = CheckRule(
    rule_info(
        "contact_basics",
        "Contact basics",
        "Checks that the header has your name and a way to reach you, and that the email address "
        "is complete.",
        CheckCategory.facts,
        Severity.error,
        PRINTED,
    ),
    _contact,
)


def link_problem(url: str) -> str | None:
    if url != url.strip() or re.search(r"\s", url):
        return "contains a space, so it will not open"
    if any(ord(c) < 32 or c in '<>"\\' for c in url):
        return "contains a character that links cannot use"
    try:
        parts = urlsplit(url)
        host = parts.hostname or ""
        _ = parts.port
    except ValueError:
        return "is not a complete web address"
    scheme = parts.scheme.lower()
    if scheme == "mailto":
        return None if _EMAIL.fullmatch(parts.path) else "is not a complete email link"
    if scheme in {"http", "https"}:
        if parts.username is not None:
            return "contains a user name, which can send readers somewhere unexpected"
        return None if _HOST.fullmatch(host) else "is not a complete web address"
    if re.match(r"[a-z][a-z0-9+.-]*:(?!\d)", url, re.IGNORECASE):
        return "is not a web address. Use one that starts with https://"
    return "will print as plain text because it does not start with https://"


def _links(context: CheckContext) -> Iterator[tuple[str, str, ResolvedSection | None, str | None]]:
    document = context.document
    if document.profile is not None:
        for number, link in enumerate(document.profile.links):
            yield link.url, f"profile.links.{number}.url", None, None
    for section, entry in entries(document):
        if entry.content.url:
            yield entry.content.url, "url", section, entry.item_id


def _check_links(context: CheckContext) -> list[Finding]:
    findings = []
    for url, name, section, item_id in _links(context):
        problem = link_problem(url) if url.strip() else "is empty"
        if problem:
            message = f"The link {quoted(url)} {problem}."
            findings.append(
                LINKS.finding(message, section=section, item_id=item_id, field=name, excerpt=url)
            )
    return findings


LINKS = CheckRule(
    rule_info(
        "links",
        "Working links",
        "Checks the form of each link in your profile and entries. It never visits the address.",
        CheckCategory.facts,
        Severity.error,
        ALL_TYPES,
    ),
    _check_links,
)

PLUGINS = [CONTACT, LINKS]
