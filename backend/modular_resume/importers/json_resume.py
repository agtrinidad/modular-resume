"""Maps JSON Resume (jsonresume.org) files. Each value in the file is one source line."""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterator
from typing import Any

from ..interfaces import InvalidInputError
from ..json_study import KEY, Extra, read_degree, read_extra, standard
from ..schema import (
    DateRange,
    EntryCategory,
    EntryContent,
    EntryStatus,
    ImportDraft,
    ImportEntry,
    ImportSection,
    Link,
    PartialDate,
    ProfileContent,
    SectionKind,
    SkillContent,
    SourceLine,
    StudyKind,
    StudyPart,
)
from ._structure import check_draft

MAX_VALUES = 20_000
_KNOWN = (
    "basics work volunteer education awards certificates publications skills languages interests"
    " references projects"
).split()
_DATE = re.compile(r"(\d{4})(?:-(\d{2})(?:-\d{2})?)?(?:T.*)?")


class JsonResumeImporter:
    format = "json_resume"
    extensions = (".json",)

    def parse(self, filename: str, data: bytes) -> ImportDraft:
        try:
            root = json.loads(data.decode("utf-8-sig"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            where = f" near line {error.lineno}" if isinstance(error, json.JSONDecodeError) else ""
            raise InvalidInputError(
                f"This file is not valid JSON{where}. Export it again and retry"
            ) from error
        except RecursionError as error:
            raise InvalidInputError("This JSON file is nested too deeply to be a resume") from error
        if isinstance(root, dict) and str(root.get("format", "")).startswith("modular-resume"):
            raise InvalidInputError(
                "This is a Modular Resume export, not a JSON Resume file. "
                "Restore a backup instead, or import the PDF or Word version"
            )
        if not isinstance(root, dict) or not set(root) & set(_KNOWN):
            raise InvalidInputError(
                "This file does not follow the JSON Resume layout. "
                "It needs sections such as basics, work or education"
            )
        return _Mapper(filename, root).draft()


class _Mapper:
    def __init__(self, filename: str, root: dict[str, Any]) -> None:
        self.filename = filename
        self.root = root
        self.source: list[SourceLine] = []
        self.numbers: dict[str, int] = {}
        self.taken: list[int] = []
        self.warnings: list[str] = []
        self.uncertain: list[str] = []
        self.extra: Extra | None = None  # what this app added to the entry being read
        for path, value in _leaves(root, ""):
            if len(self.source) >= MAX_VALUES:
                raise InvalidInputError("This JSON file holds too many values to be a resume")
            number = len(self.source) + 1
            self.numbers[path] = number
            self.source.append(SourceLine(number=number, text=f"{path}: {value}"))

    def draft(self) -> ImportDraft:
        profile, summary = self._basics()
        profile_lines = self._flush()
        sections: list[ImportSection] = []
        if summary:
            text = self._text(self.root["basics"], "summary", "basics")
            sections.append(
                ImportSection(
                    title="Summary", kind=SectionKind.text, texts=[text], source_lines=self._flush()
                )
            )
        readers: dict[str, Callable[[], ImportSection]] = {
            "work": lambda: self._entries("work", "Experience", self._work),
            "volunteer": lambda: self._entries("volunteer", "Volunteering", self._volunteer),
            "education": lambda: self._entries("education", "Education", self._education),
            "projects": lambda: self._entries("projects", "Projects", self._project),
            "awards": lambda: self._entries("awards", "Awards", self._award),
            "certificates": lambda: self._entries(
                "certificates", "Certifications", self._certificate
            ),
            "publications": lambda: self._entries(
                "publications", "Publications", self._publication
            ),
            "skills": lambda: self._skills("skills", "Skills"),
            "interests": lambda: self._skills("interests", "Interests"),
            "languages": self._languages,
            "references": self._references,
        }
        for key in self.root:
            if key in readers:
                section = readers[key]()
                if section.entries or section.texts or section.skills:
                    sections.append(section)
        used = {*profile_lines, *(n for s in sections for n in s.source_lines)}
        used |= {n for s in sections for e in s.entries for n in e.source_lines}
        draft = ImportDraft(
            filename=self.filename,
            format="json_resume",
            source=self.source,
            profile=profile,
            profile_source_lines=profile_lines,
            uncertain_profile_fields=[] if profile.name else ["name"],
            sections=sections,
            unassigned=[x.number for x in self.source if x.number not in used],
            warnings=self.warnings,
        )
        check_draft(draft)
        return draft

    # Reading values. Each read marks its source line as used.

    def _flush(self) -> list[int]:
        taken, self.taken = sorted(set(self.taken)), []
        return taken

    def _take(self, path: str) -> None:
        if path in self.numbers:
            self.taken.append(self.numbers[path])

    def _text(self, item: dict[str, Any], key: str, path: str) -> str:
        value = item.get(key)
        where = f"{path}.{key}"
        if value is None:
            return ""
        if not isinstance(value, str):
            raise _wrong(where, "text", value)
        if value.strip():
            self._take(where)
        return value.strip()

    def _texts(self, item: dict[str, Any], key: str, path: str) -> list[str]:
        value = item.get(key)
        where = f"{path}.{key}"
        if value is None:
            return []
        if not isinstance(value, list):
            raise _wrong(where, "a list", value)
        found = []
        for i, text in enumerate(value):
            if not isinstance(text, str):
                raise _wrong(f"{where}[{i}]", "text", text)
            if text.strip():
                self._take(f"{where}[{i}]")
                found.append(text.strip())
        return found

    def _rows(
        self, item: dict[str, Any], key: str, path: str
    ) -> Iterator[tuple[str, dict[str, Any]]]:
        value = item.get(key)
        where = f"{path}.{key}" if path else key
        if value is None:
            return
        if not isinstance(value, list):
            raise _wrong(where, "a list", value)
        for i, row in enumerate(value):
            if not isinstance(row, dict):
                raise _wrong(f"{where}[{i}]", "a group of fields", row)
            yield f"{where}[{i}]", row

    def _date(self, item: dict[str, Any], key: str, path: str) -> PartialDate | None:
        value = item.get(key)
        where = f"{path}.{key}"
        if isinstance(value, int) and not isinstance(value, bool):
            value = str(value)
        if value is None or value == "":
            return None
        if not isinstance(value, str):
            raise _wrong(where, "a date such as 2024-06", value)
        found = _DATE.fullmatch(value.strip())
        month = int(found[2]) if found and found[2] else None
        if not found or not 1900 <= int(found[1]) <= 2100 or (month and month > 12) or month == 0:
            self.uncertain.append("dates")
            self.warnings.append(
                f"The date '{value}' at {where} was not understood. Add it yourself"
            )
            return None
        self._take(where)
        return PartialDate(year=int(found[1]), month=month)

    def _dates(self, row: dict[str, Any], path: str, *, open_means_now: bool = False) -> DateRange:
        extra = self.extra
        open_means_now = open_means_now or bool(extra and extra.current)
        start, end = self._date(row, "startDate", path), self._date(row, "endDate", path)
        given = row.get("endDate")
        now = isinstance(given, str) and given.strip().lower() in ("present", "current", "now")
        if now:
            self.uncertain = [x for x in self.uncertain if x != "dates"]
            self.warnings = [w for w in self.warnings if f"{path}.endDate" not in w]
            self._take(f"{path}.endDate")
        # The format has no word for a current job: it leaves the end date out. A degree or
        # project with one date is more often finished, so there the user decides.
        open_ended = start is not None and not given
        if open_ended and not open_means_now and extra is None:
            self.uncertain.append("dates")
        return DateRange(start=start, end=end, present=now or (open_ended and open_means_now))

    # Sections

    def _basics(self) -> tuple[ProfileContent, bool]:
        basics = _group(self.root.get("basics"), "basics")
        place = _group(basics.get("location"), "basics.location")
        city = self._text(place, "city", "basics.location")
        region = self._text(place, "region", "basics.location")
        country = "" if city and region else self._text(place, "countryCode", "basics.location")
        links = []
        url = self._text(basics, "url", "basics")
        if url:
            links.append(Link(url=url))
        for path, row in self._rows(basics, "profiles", "basics"):
            address = self._text(row, "url", path)
            if address:
                links.append(Link(label=self._text(row, "network", path), url=address))
                username = row.get("username")
                if isinstance(username, str) and username and username in address:
                    self._take(f"{path}.username")
        profile = ProfileContent(
            name=self._text(basics, "name", "basics"),
            headline=self._text(basics, "label", "basics"),
            email=self._text(basics, "email", "basics"),
            phone=self._text(basics, "phone", "basics"),
            location=", ".join(x for x in (city, region, country) if x),
            links=links,
        )
        if not profile.name:
            self.warnings.append("The file has no name under basics")
        summary = basics.get("summary")
        if summary is not None and not isinstance(summary, str):
            raise _wrong("basics.summary", "text", summary)
        return profile, bool(summary and summary.strip())

    def _entries(
        self,
        key: str,
        title: str,
        read: Callable[[str, dict[str, Any]], tuple[EntryContent, list[str]]],
    ) -> ImportSection:
        section = ImportSection(title=title, kind=SectionKind.entries)
        for path, row in self._rows(self.root, key, ""):
            self.uncertain = []
            self.extra = self._extra(row, path)
            content, bullets = read(path, row)
            if self.extra is not None:
                content, bullets = self._with_extra(self.extra, path, row, content, bullets)
            lines = self._flush()
            if lines:
                section.entries.append(
                    ImportEntry(
                        content=content,
                        bullets=bullets,
                        source_lines=lines,
                        uncertain_fields=sorted(set(self.uncertain)),
                    )
                )
        return section

    def _labelled(self, row: dict[str, Any], key: str, path: str, label: str) -> list[str]:
        text = self._text(row, key, path)
        return [f"{label}: {text}" if label else text] if text else []

    def _work(self, path: str, row: dict[str, Any]) -> tuple[EntryContent, list[str]]:
        # Files written before version 1.0 of the format say 'company'.
        organization = self._text(row, "name", path) or self._text(row, "company", path)
        return EntryContent(
            category=EntryCategory.work,
            organization=organization,
            title=self._text(row, "position", path),
            location=self._text(row, "location", path),
            dates=self._dates(row, path, open_means_now=True),
            url=self._text(row, "url", path),
            details=self._labelled(row, "description", path, "")
            + self._labelled(row, "summary", path, ""),
        ), self._texts(row, "highlights", path)

    def _volunteer(self, path: str, row: dict[str, Any]) -> tuple[EntryContent, list[str]]:
        return EntryContent(
            category=EntryCategory.volunteering,
            organization=self._text(row, "organization", path),
            title=self._text(row, "position", path),
            dates=self._dates(row, path),
            url=self._text(row, "url", path),
            details=self._labelled(row, "summary", path, ""),
        ), self._texts(row, "highlights", path)

    def _education(self, path: str, row: dict[str, Any]) -> tuple[EntryContent, list[str]]:
        study, area = self._text(row, "studyType", path), self._text(row, "area", path)
        expected = False
        if self.extra is None:
            study, expected = read_degree(study)
        if expected:
            self.uncertain.append("status")
        score = self._text(row, "score", path) or self._text(row, "gpa", path)
        parts = [self._grade(score)] if score else []
        for course in self._texts(row, "courses", path):
            parts.append(StudyPart(kind=StudyKind.coursework, text=course))
        return EntryContent(
            category=EntryCategory.education,
            organization=self._text(row, "institution", path),
            title=", ".join(x for x in (study, area) if x),
            dates=self._dates(row, path),
            url=self._text(row, "url", path),
            study=parts,
            status=EntryStatus.expected if expected else EntryStatus.not_stated,
        ), []

    def _grade(self, score: str) -> StudyPart:
        if re.match(r"\d|(?:\w+ )?GPA\b", score, re.IGNORECASE):
            return StudyPart(kind=StudyKind.gpa, text=score)
        self.uncertain.append("study")  # 'First Class' is no average
        return StudyPart(kind=StudyKind.other, label="Grade", text=score)

    def _extra(self, row: dict[str, Any], path: str) -> Extra | None:
        if KEY not in row:
            return None
        extra = read_extra(row[KEY])
        if extra is None:
            self.warnings.append(
                f"Some details at {path}.{KEY} were not understood. Add them yourself from the "
                "lines listed as unassigned"
            )
        return extra

    def _with_extra(
        self,
        extra: Extra,
        path: str,
        row: dict[str, Any],
        content: EntryContent,
        bullets: list[str],
    ) -> tuple[EntryContent, list[str]]:
        """Adds what the usual fields cannot hold. Where they were edited since, they win."""
        full = content.model_copy(
            update={
                "study": extra.parts(),
                "status": extra.status,
                "unfinished_wording": extra.unfinished_wording,
            }
        )
        edited: set[StudyKind] = set()
        retitled = False
        if content.category is EntryCategory.education:
            study_type = str(row.get("studyType") or "").strip()
            for name in ("descriptor", "location", "scope_line", "details"):
                setattr(full, name, getattr(extra, name))
            full.title = study_type if extra.title is None else extra.title
            wrote, bullets = standard(full), extra.highlights
            degree, expected = read_degree(study_type)
            retitled = wrote["studyType"].strip() != study_type or (
                expected and extra.title is None
            )
            if retitled:
                full.title, full.descriptor = degree, ""
                if expected:
                    full.status = EntryStatus.expected
                elif extra.status is not EntryStatus.completed:
                    full.status = EntryStatus.not_stated  # the edited text no longer says it
                if full.status is not extra.status:
                    self.uncertain.append("status")
                if full.status is not EntryStatus.not_completed:
                    full.unfinished_wording = ""
            edited = {
                kind
                for name, kind in _KIND_OF.items()
                if _plain(row.get(name)) != _plain(wrote[name])
            }
            if edited:
                self._use_edited(full, content, row, edited)
        for where, _ in _leaves(row[KEY], f"{path}.{KEY}"):
            part = re.match(r"study\[(\d+)\]", where.removeprefix(f"{path}.{KEY}."))
            dropped = part and extra.study[int(part[1])].kind in edited
            replaced = retitled and part is None and where.endswith((".title", ".descriptor"))
            if full.status is not extra.status:
                replaced = replaced or where.endswith((".status", ".unfinished_wording"))
            if not dropped and not replaced:
                self._take(where)
        return full, bullets

    def _use_edited(
        self,
        full: EntryContent,
        content: EntryContent,
        row: dict[str, Any],
        edited: set[StudyKind],
    ) -> None:
        self.uncertain.append("study")
        full.study = [p for p in full.study if p.kind not in edited]
        area = str(row.get("area") or "").strip()
        if StudyKind.major in edited and area:
            full.study.insert(0, StudyPart(kind=StudyKind.major, text=area))
        full.study += [
            p
            for p in content.study
            if p.kind in edited or (p.label == "Grade" and StudyKind.gpa in edited)
        ]

    def _project(self, path: str, row: dict[str, Any]) -> tuple[EntryContent, list[str]]:
        details = self._labelled(row, "description", path, "")
        for key, label in (("roles", "Roles"), ("keywords", "Keywords")):
            values = self._texts(row, key, path)
            if values:
                details.append(f"{label}: " + ", ".join(values))
        return EntryContent(
            category=EntryCategory.project,
            organization=self._text(row, "entity", path),
            title=self._text(row, "name", path),
            dates=self._dates(row, path),
            url=self._text(row, "url", path),
            details=details,
        ), self._texts(row, "highlights", path)

    def _award(self, path: str, row: dict[str, Any]) -> tuple[EntryContent, list[str]]:
        return self._single(path, row, EntryCategory.award, "title", "awarder", "date")

    def _certificate(self, path: str, row: dict[str, Any]) -> tuple[EntryContent, list[str]]:
        return self._single(path, row, EntryCategory.certification, "name", "issuer", "date")

    def _publication(self, path: str, row: dict[str, Any]) -> tuple[EntryContent, list[str]]:
        return self._single(
            path, row, EntryCategory.publication, "name", "publisher", "releaseDate"
        )

    def _single(
        self, path: str, row: dict[str, Any], category: EntryCategory, name: str, by: str, when: str
    ) -> tuple[EntryContent, list[str]]:
        return EntryContent(
            category=category,
            organization=self._text(row, by, path),
            title=self._text(row, name, path),
            dates=DateRange(end=self._date(row, when, path)),
            url=self._text(row, "url", path),
            details=self._labelled(row, "summary", path, ""),
        ), []

    def _skills(self, key: str, title: str) -> ImportSection:
        section = ImportSection(title=title, kind=SectionKind.skills)
        for path, row in self._rows(self.root, key, ""):
            label, items = self._text(row, "name", path), self._texts(row, "keywords", path)
            level = "" if items else self._text(row, "level", path)
            if not items and label:
                # A skill without keywords is the item itself.
                label, items = "", [f"{label} ({level})" if level else label]
            if label or items:
                section.skills.append(SkillContent(label=label, items=items))
        section.source_lines = self._flush()
        return section

    def _languages(self) -> ImportSection:
        items = []
        for path, row in self._rows(self.root, "languages", ""):
            name, level = self._text(row, "language", path), self._text(row, "fluency", path)
            if name or level:
                items.append(f"{name} ({level})" if name and level else name or level)
        return ImportSection(
            title="Languages",
            kind=SectionKind.skills,
            skills=[SkillContent(items=items)] if items else [],
            source_lines=self._flush(),
        )

    def _references(self) -> ImportSection:
        texts = []
        for path, row in self._rows(self.root, "references", ""):
            name, said = self._text(row, "name", path), self._text(row, "reference", path)
            if name or said:
                texts.append(": ".join(x for x in (name, said) if x))
        return ImportSection(
            title="References", kind=SectionKind.text, texts=texts, source_lines=self._flush()
        )


_KIND_OF = {
    "area": StudyKind.major,
    "score": StudyKind.gpa,
    "courses": StudyKind.coursework,
}


def _plain(value: object) -> object:
    """A field that is left out says the same as an empty one."""
    if isinstance(value, list):
        return [x.strip() for x in value if isinstance(x, str) and x.strip()] or ""
    return value.strip() if isinstance(value, str) else value or ""


def _group(value: Any, path: str) -> dict[str, Any]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise _wrong(path, "a group of fields", value)
    return value


def _wrong(path: str, wanted: str, value: object) -> InvalidInputError:
    names = {bool: "true or false", int: "a number", float: "a number", str: "text",
             list: "a list", dict: "a group of fields"}  # fmt: skip
    return InvalidInputError(
        f"In this file, {path} should be {wanted} but is {names.get(type(value), 'something else')}. "
        "Correct it and import again"
    )


def _leaves(value: Any, path: str) -> Iterator[tuple[str, str]]:
    if isinstance(value, dict):
        for key, child in value.items():
            yield from _leaves(child, f"{path}.{key}" if path else str(key))
    elif isinstance(value, list):
        for i, child in enumerate(value):
            yield from _leaves(child, f"{path}[{i}]")
    elif value is not None and value != "":
        yield path, value if isinstance(value, str) else json.dumps(value)


PLUGIN = JsonResumeImporter()
