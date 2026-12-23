"""Recognizes contact details, places, employers, job titles and section names in text."""

from __future__ import annotations

import re

EMAIL = re.compile(r"[\w.+'-]+@[\w-]+(?:\.[\w-]+)+")
PHONE = re.compile(
    r"(?<![\w.])(?:\+\d{1,3}[ .-]?)?(?:\(\d{2,4}\)|\d{2,4})[ .-]?\d{3,4}[ .-]?\d{3,4}(?:\s*(?:x|ext\.?)\s*\d+)?(?!\w)"
)
_TLD = "com|org|net|edu|gov|io|dev|me|co|info|app|ai|us|uk|ca|design|site|page|tech|xyz|de|fr|eu"
URL = re.compile(
    rf"(?<![\w@.])(?:https?://[^\s|,;]+|(?:www\.)?(?:[\w-]+\.)+(?:{_TLD})\b(?:/[^\s|,;]*)?)(?!@)",
    re.IGNORECASE,
)
CONTACT_LABEL = re.compile(
    r"\b(?:e-?mail|phone|mobile|cell|tel|telephone|address|location|linkedin|github|website|portfolio|web)\s*:",
    re.IGNORECASE,
)

_STATES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia",
    "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois",
    "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana",
    "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota",
    "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
    "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York",
    "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon",
    "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
    "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia",
    "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
    "PR": "Puerto Rico", "ON": "Ontario", "BC": "British Columbia", "QC": "Quebec", "AB": "Alberta",
}  # fmt: skip
_COUNTRIES = (
    "USA|U.S.A.|United States|UK|U.K.|United Kingdom|England|Scotland|Wales|Ireland|Canada|Mexico"
    "|Philippines|India|China|Japan|South Korea|Korea|Singapore|Indonesia|Malaysia|Thailand|Vietnam"
    "|Australia|New Zealand|Germany|France|Spain|Portugal|Italy|Netherlands|Belgium|Switzerland"
    "|Austria|Sweden|Norway|Denmark|Finland|Poland|Greece|Turkey|Brazil|Argentina|Chile|Colombia"
    "|Peru|Nigeria|Kenya|Ghana|South Africa|Egypt|Israel|United Arab Emirates|UAE|Saudi Arabia"
    "|Pakistan|Bangladesh|Nepal|Sri Lanka|Taiwan|Hong Kong"
)
_REGION = "|".join(
    [*_STATES, *map(re.escape, _STATES.values()), *map(re.escape, _COUNTRIES.split("|"))]
)
_CITY = r"[A-ZÀ-Þ][\w.'\u2019-]*(?: (?:[A-ZÀ-Þ][\w.'\u2019-]*|de|del|la|of))*"
_PLACE = rf"{_CITY}, (?:{_REGION})(?: \d{{5}}(?:-\d{{4}})?)?(?:, (?:USA|United States))?"
_REMOTE = r"(?:Remote|Hybrid|On-?site)(?: \([\w ,.]+\)|, [\w ,.]+)?"
_PLACE_ONLY = re.compile(rf"\(?(?:{_PLACE}|{_REMOTE})\)?")
_PLACE_END = re.compile(
    rf"(?:^|\s*[,|\u2013\u2014(-]\s*)(?P<place>{_CITY}, (?:{_REGION})(?: \d{{5}}(?:-\d{{4}})?)?|{_REMOTE})\)?$"
)


def is_place(text: str) -> bool:
    return bool(_PLACE_ONLY.fullmatch(text.strip()))


def split_place(text: str) -> tuple[str, str]:
    """('Fernhill Trust', 'Dayton, OH') from 'Fernhill Trust, Dayton, OH'."""
    if is_place(text) and not org_score(text):
        return "", text.strip(" ()")
    found = _PLACE_END.search(text)
    if found is None:
        return text, ""
    return text[: found.start()].rstrip(" ,|\u2013\u2014-("), found["place"]


def is_remote(text: str) -> bool:
    return re.fullmatch(_REMOTE, text.strip(" ()")) is not None


def join_places(first: str, second: str, source: str) -> str:
    """'Pittsburgh, PA | Remote' is one location, written as in the source when it stood there."""
    if second in first:
        return first
    between = re.search(rf"{re.escape(first)}\s*\W\s*\(?{re.escape(second)}\)?", source)
    return between.group() if between else f"{first} | {second}"


_ORG_STRONG = re.compile(
    r"\b(?:university|college|institute|school|academy|inc|llc|ltd|corp|corporation|company|gmbh"
    r"|office of|city of|department of|ministry|bureau|council|commission|foundation)\b",
    re.IGNORECASE,
)
_ORG_WEAK = re.compile(
    r"\b(?:trust|agency|department|library|lab|laboratory|laboratories|center|centre|group|bank"
    r"|hospital|clinic|museum|association|society|partners|systems|solutions|studio|studios"
    r"|media|alliance|authority|network|services|club|team|church|press|restaurant|cafe|catering"
    r"|holdings|technologies|co|league|union|fund|coalition|program|initiative)\b",
    re.IGNORECASE,
)
_DEGREE_WORDS = re.compile(
    r"\b(?:bachelor|master|doctor|doctorate|associate of|associate in|diploma|certificate|minor"
    r"|major|ph\.?d|m\.?b\.?a|juris)\b",
    re.IGNORECASE,
)
_DEGREE_LETTERS = re.compile(  # capitals only: 'BA' is a degree, 'ba' is not
    r"\b(?:B\.?S\.?c?|B\.?A|M\.?S\.?c?|M\.?A|M\.?P\.?[AP]|B\.?F\.?A|M\.?D|J\.?D)\.?(?=[\s,]|$)"
)
_TITLE = re.compile(
    r"\b(?:analyst|manager|intern|coordinator|director|engineer|assistant|associate|fellow"
    r"|volunteer|researcher|teacher|lead|leader|president|chair|officer|specialist|consultant"
    r"|developer|designer|administrator|nurse|tutor|instructor|professor|lecturer|supervisor"
    r"|treasurer|secretary|member|representative|advisor|adviser|technician|scientist|editor"
    r"|writer|clerk|cashier|server|driver|architect|accountant|attorney|counsel|paralegal"
    r"|programmer|founder|co-founder|owner|head|vp|ceo|cto|cfo|executive|strategist|planner"
    r"|organizer|ambassador|captain|mentor|trainer|therapist|physician|pharmacist|librarian"
    r"|producer|recruiter|apprentice|postdoc|postdoctoral|contractor|freelance|barista|chef|registrar|curator|buyer|agent|broker|inspector|operator"
    r"|mechanic|electrician|carpenter|machinist|dispatcher|receptionist|baker|cook|coach|pastor"
    r"|translator|interpreter|reporter|journalist|photographer|artist|animator|musician|surveyor"
    r"|estimator|auditor|bookkeeper|economist|statistician|biologist|chemist|psychologist"
    r"|counselor|worker|aide|paramedic|firefighter|dentist|hygienist|veterinarian|dietitian"
    r"|sergeant|lieutenant|commander|marketer|copywriter|tester|trainee|resident|senior|junior"
    r"|principal|chief)\b",
    re.IGNORECASE,
)


def org_score(text: str) -> int:
    return 2 * bool(_ORG_STRONG.search(text)) + bool(_ORG_WEAK.search(text))


def has_degree(text: str) -> bool:
    return bool(_DEGREE_WORDS.search(text) or _DEGREE_LETTERS.search(text))


def title_score(text: str) -> int:
    return 3 * has_degree(text) + 2 * bool(_TITLE.search(text))


DETAIL = re.compile(
    r"^(?:(?:cumulative |overall |major )?gpa|concentrations?|minors?|majors?|(?:relevant |selected )?courses?(?:work)?"
    r"|honou?rs|thesis|dissertation|advisors?|activities|awards?|specializations?|focus|cum laude|magna|summa"
    r"|technologies|tech stack|tools|skills|scope|budget)\b|^[A-Z][\w &/]{2,30}: ",
    re.IGNORECASE,
)

# Section headings: every word must be known, and one must carry the meaning.
_CORE = set(
    "experience employment education projects project skills summary profile objective about coursework"
    " courses awards honors honours certifications certificates licenses licensure publications"
    " presentations interests hobbies references languages volunteering leadership activities"
    " training qualifications competencies achievements accomplishments affiliations memberships"
    " internships internship contact history appointments grants fellowships patents expertise"
    " technologies involvement extracurriculars service scholarships conferences software".split()
)
_AROUND = set(
    "professional work relevant technical core additional selected other academic research teaching"
    " volunteer community key career field and of & personal information me details military"
    " extracurricular computer language statement executive leadership program continuing"
    " development recent independent campus student industry clinical tools certification"
    " public related special areas athletic civic policy data".split()
)


def is_known_heading(text: str) -> bool:
    words = re.findall(r"[\w&]+", text.lower())
    return 0 < len(words) <= 6 and bool(_CORE & set(words)) and set(words) <= _CORE | _AROUND


_KINDS = [
    ("contact", r"^(?:contact|personal)\b.*|^contact$"),
    ("text", r"summary|profile|objective|about|statement|coursework|courses|interests|hobbies"
             r"|references"),
    ("skills", r"skills|competenc|technolog|tools|proficienc|languages|software|expertise"),
    ("flexible", r"award|honou?r|certifi|licens|publication|presentation|membership|affiliation"
                 r"|grant|fellowship|patent|scholarship|achievement|accomplishment|conference"),
    ("entries", r"experience|employment|history|education|project|internship|leadership|volunteer"
                r"|activit|involvement|training|military|appointment|service|extracurricular"),
]  # fmt: skip


def heading_role(title: str) -> str:
    """contact, text, skills, entries, flexible (either) or unknown."""
    lowered = title.lower()
    return next((kind for kind, words in _KINDS if re.search(words, lowered)), "unknown")
