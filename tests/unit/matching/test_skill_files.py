"""The data files must stay readable by people and unambiguous for the matcher."""

from collections import Counter

from modular_resume.matching._skills import skills
from modular_resume.matching._words import stem


def test_every_name_belongs_to_one_concept() -> None:
    names = Counter(
        n.text if n.mark == "^" else tuple(w.lower for w in n.words)
        for c in skills().concepts
        for n in c.names
    )
    assert [name for name, count in names.items() if count > 1] == []
    assert len(skills().concepts) > 500


def test_related_forms_share_a_stem() -> None:
    groups = [
        "manage manages managed managing management",
        "analyze analysis analyses analyzed analysing",
        "policy policies",
        "plan plans planned planning",
        "assessment assessments assess",
        "write wrote written writing",
    ]
    for group in groups:
        assert len({stem(word) for word in group.split()}) == 1, group


def test_different_words_keep_their_own_stem() -> None:
    for pair in ["rating rat", "manager management", "statistics statistic", "string str"]:
        one, other = pair.split()
        assert stem(one) != stem(other)
