"""Terms from a direction, terms the user added and terms the user hid."""

from matching_helpers import document, match, places


def test_order_and_sources() -> None:
    report = match(
        "SQL and kiln firing",
        direction=["Stata", "Kiln Firing", "sql"],
        added=["Structured Query Language", "glazing", "stata", "Glazing", " ", "!!"],
    )
    assert [(t.term, t.source, t.mentions) for t in report.terms] == [
        ("SQL", "posting", 1),
        ("kiln firing", "posting", 1),
        ("Stata", "direction", 0),
        ("glazing", "added", 0),
    ]


def test_user_terms_in_skipped_parts_are_not_from_the_posting() -> None:
    report = match("Benefits:\nKiln firing", direction=["kiln firing"])
    assert [(t.source, t.sentence) for t in report.terms] == [("direction", "")]


def test_ignoring_hides_every_alias_and_lists_only_what_was_there() -> None:
    report = match("PostgreSQL and Python", ignored=["postgres", "Kafka", "Postgres"])
    assert [t.term for t in report.terms] == ["Python"]
    assert report.ignored == ["postgres"]


def test_names_that_differ_only_in_capitals_stay_apart() -> None:
    report = match("Trained in CBT and DBT; models built with dbt", ignored=["DBT"])
    assert [t.term for t in report.terms] == ["CBT", "dbt"]


def test_ignoring_wins_over_adding() -> None:
    report = match("", added=["Glazing"], ignored=["glazing"])
    assert (report.terms, report.ignored) == ([], ["glazing"])


def test_unlisted_acronyms_keep_their_capitals() -> None:
    assert places("CART", document("Pushed a cart daily")) == []
    assert places("CART", document("Modeled churn with CART")) == [("b0", "CART", "exact")]
    assert places("ZQP", document("Filed ZQPs weekly")) == [("b0", "ZQPs", "inflected")]
