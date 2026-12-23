import datetime

import pytest
from check_helpers import EDU, WORK, dates, entry, found, resume, section

from modular_resume.checks.engine import run_checks
from modular_resume.checks.rules import dates as date_rules
from modular_resume.checks.rules.spelling import misspellings
from modular_resume.checks.rules.wording import first_person, weak_phrases
from modular_resume.schema import DateRange, EntryCategory, FormatPreset, LayoutSettings


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(date_rules, "today", lambda: datetime.date(2026, 6, 15))


def test_action_verb_ignores_education_and_awards() -> None:
    for category in (EDU, EntryCategory.award, EntryCategory.certification):
        assert found(resume(section(entry("Dean's List", category=category))), "action_verb") == []
    assert len(found(resume(section(entry("Dean's assistant"))), "action_verb")) == 1


@pytest.mark.parametrize(
    "text",
    ["Reporting: built 3 dashboards", "Quickly rebuilt it", "Document intake", "Co-led a team"],
)
def test_action_verb_accepts(text: str) -> None:
    assert found(resume(section(entry(text))), "action_verb") == []


def test_scale_question_never_demands_a_number() -> None:
    finding = found(resume(section(entry("Maintained dashboards"))), "scale_or_result")[0]
    assert "?" in finding.message and "does not need to be a number" in finding.message


def test_repeated_verb_counts_forms_together() -> None:
    texts = ["Managed intake", "Managing a crew", "Manage two sites", "Built a shed"]
    findings = found(resume(section(entry(*texts))), "repeated_verb")
    assert [f.item_id for f in findings] == ["Manage two sites"]
    others = "Led Ran Sold Won Cut Drew Fed Hid Taught Wrote Spoke Read Flew".split()
    spread = [f"Built item {n}" for n in range(3)] + [f"{verb} it" for verb in others]
    assert found(resume(section(entry(*spread))), "repeated_verb") == []


def test_condensed_sections_do_not_print_bullets() -> None:
    hidden = section(entry("Responsible for intake"))
    hidden.condensed = True
    assert found(resume(hidden), "weak_phrase") == []


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Trained the staff responsible for intake", []),
        ('Ran the "Various Voices" choir', []),
        ("Was responsible for intake", ["Was responsible for"]),
        ("Bought paint, brushes, etc. for the set", ["etc"]),
    ],
)
def test_weak_phrases(text: str, expected: list[str]) -> None:
    assert [phrase for phrase, _ in weak_phrases(text)] == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Enrolled 40 patients in a phase I trial", None),
        ("Taught Calculus I and II", None),
        ("Expanded US sales", None),
        ("Volunteered at Our House Shelter", None),
        ("Surveyed an abandoned mine", None),
        ("Led the work, which I later sold", "I"),
        ("Raised our budget", "our"),
        ("I'm a nurse", "I'm"),
    ],
)
def test_first_person(text: str, expected: str | None) -> None:
    assert first_person(text) == expected


def test_spelling_skips_names_terms_and_codes() -> None:
    text = "Moved Qwerton files from recieve_01 at recieve.example.com to NASDQ"
    assert misspellings(text) == []
    assert misspellings("Recieved a grant, seperate from tuition") == [
        ("Recieved", "Received"),
        ("seperate", "separate"),
    ]
    assert misspellings("Organised the centre's colour labelling, analysing intubation") == []
    assert misspellings("Used recieve daily", {"recieve"}) == []


def test_organization_names_are_not_misspellings() -> None:
    placed = entry("Rebuilt the recieve web shop", organization="Recieve")
    assert found(resume(section(placed)), "spelling") == []


def test_end_punctuation_reports_the_smaller_group() -> None:
    texts = ["Built a shed", "Sold a shed.", "Painted a shed", "Moved it for Shed Inc."]
    findings = found(resume(section(entry(*texts))), "end_punctuation")
    assert [f.item_id for f in findings] == ["Sold a shed."]


def test_preset_sections() -> None:
    preset = FormatPreset(
        name="Campus",
        section_order=["Education", "Experience", "Skills"],
        required_sections=["Education", "Skills"],
    )
    document = resume(
        section(entry()), section(entry(category=EDU), title="EDUCATION"), section(title="Hobbies")
    )
    assert [f.excerpt for f in found(document, "required_sections", preset)] == ["Skills"]
    assert [f.section_id for f in found(document, "section_order", preset)] == [
        "EDUCATION",
        "Hobbies",
    ]
    assert found(document, "section_order") == found(document, "required_sections") == []


def test_links_in_entries_are_located() -> None:
    placed = entry(url="javascript:alert(1)")
    finding = found(resume(section(placed)), "links")[0]
    assert (finding.item_id, finding.field) == (placed.item_id, "url")


def test_date_precision() -> None:
    month, year = entry(when=dates((2020, 1), (2021, 2))), entry(when=dates(2018, 2019))
    assert len(found(resume(section(month, year)), "date_precision")) == 1
    award = entry(category=EntryCategory.award, when=dates(None, 2019))
    assert found(resume(section(month, award)), "date_precision") == []
    years = LayoutSettings(date_format="yyyy")
    assert found(resume(section(month, year), layout=years), "date_precision") == []


@pytest.mark.parametrize(
    ("one", "two", "conflict"),
    [
        (dates((2020, 1), (2022, 3)), dates((2020, 1), (2022, 8)), True),
        (dates((2020, 1), (2022, 3)), dates((2020, 1), present=True), True),
        (dates((2020, 1), (2022, 3)), dates(2020, 2022), False),
        (dates((2015, 1), (2016, 3)), dates((2020, 1), (2022, 3)), False),
        (dates(), dates((2020, 1), (2022, 3)), False),
    ],
)
def test_date_conflict(one: DateRange, two: DateRange, conflict: bool) -> None:
    document = resume(section(entry(when=one)), section(entry(when=two), title="Leadership"))
    assert bool(found(document, "date_conflict")) == conflict


def test_promotions_are_not_conflicts() -> None:
    document = resume(
        section(
            entry(title="Analyst", when=dates((2020, 1), (2021, 6))),
            entry(title="Manager", when=dates((2021, 6), present=True)),
        )
    )
    assert found(document, "date_conflict") == []


EARLY = (dates((2018, 1), (2019, 5)), WORK)
LATE = (dates((2020, 1), present=True), WORK)


def gap_messages(*spans: tuple[DateRange, EntryCategory]) -> list[str]:
    placed = [entry(when=when, category=category) for when, category in spans]
    return [f.message for f in found(resume(section(*placed)), "date_gap")]


def test_gaps_are_neutral_notes() -> None:
    [message] = gap_messages(LATE, EARLY)
    assert "7 months" in message and "nothing needs to change" in message
    banned = ("hide", "stretch", "remove", "explain", "year-only")
    assert not any(word in message.lower() for word in banned)


def test_gaps_that_are_covered_or_uncertain_pass() -> None:
    career_break = (dates((2019, 6), (2019, 12)), EntryCategory.career_break)
    assert gap_messages(EARLY, career_break, LATE) == []
    assert gap_messages(EARLY, (dates(None, (2021, 5)), EDU)) == []
    assert gap_messages(EARLY, (dates((2019, 12), present=True), WORK)) == []
    assert gap_messages((dates(2018, 2019), WORK), (dates(2020, 2021), WORK)) == []


def test_career_breaks_trigger_nothing() -> None:
    placed = entry(
        "Full-time care for a parent",
        organization="",
        title="Career break",
        category=EntryCategory.career_break,
        when=dates((2020, 1), (2022, 1)),
    )
    report = run_checks(resume(section(placed)), renderer=None, preset=None, dismissals=[])
    assert report.findings == []


def test_time_between_schools_is_no_gap_until_a_job_is_entered() -> None:
    schools = [(dates((2008, 8), (2012, 5)), EDU), (dates((2022, 6), (2022, 12)), EDU)]
    assert gap_messages(*schools) == []
    first = gap_messages(*schools, (dates((2023, 1), present=True), WORK))[0]
    assert first.startswith("10 years passed between")
