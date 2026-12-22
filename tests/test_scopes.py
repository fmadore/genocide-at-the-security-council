"""R9's nested reading sets and meeting-level vocabulary inventory."""

from __future__ import annotations

import pandas as pd
from conftest import make_speeches
from lib import scopes, series


def corpus() -> pd.DataFrame:
    return make_speeches(
        {
            "meeting_symbol": ["A", "A", "B", "C"],
            "year": [1994, 1994, 1995, 1995],
            "country_org": ["Rwanda", "France", "France", "Chad"],
            "has_genocide": [True, False, False, False],
            "has_ethnic_cleansing": [False, True, True, False],
            "has_crimes_against_humanity": [False, False, True, False],
            "has_war_crimes": [False, False, False, False],
        }
    )


def test_scopes_are_nested_reading_sets_with_one_fixed_source() -> None:
    rows = scopes.summary(corpus())

    assert [(row["id"], row["speeches"]) for row in rows] == [
        ("word", 1),
        ("vocabulary", 3),
        ("debate", 2),
    ]
    assert [(row["id"], row["meetings"]) for row in rows] == [
        ("word", 1),
        ("vocabulary", 2),
        ("debate", 1),
    ]


def test_scope_predicate_refuses_a_missing_flag() -> None:
    try:
        scopes.speech_masks(corpus().drop(columns="has_war_crimes"))
    except ValueError as error:
        assert "has_war_crimes" in str(error)
    else:
        raise AssertionError("a partial scope predicate was accepted")


def test_meeting_inventory_counts_each_speech_once_and_names_delegations() -> None:
    speeches = [
        {
            "country": "France",
            "iso3": "FRA",
            "group": "P5",
            "type": "member",
            "hits": {"genocide": [[2, 10]], "war_crimes": [[20, 30]]},
        },
        {
            "country": "France",
            "iso3": "FRA",
            "group": "P5",
            "type": "member",
            "hits": {"ethnic_cleansing": [[4, 21]]},
        },
        {
            "country": "Rwanda",
            "iso3": "RWA",
            "group": "Elected",
            "type": "member",
            "hits": {},
        },
    ]

    assert scopes.meeting_scope_counts(speeches) == {
        "word": 1,
        "vocabulary": 2,
        "debate": 3,
    }
    assert scopes.delegations(speeches) == [
        {
            "country": "France",
            "iso3": "FRA",
            "group": "P5",
            "type": "member",
            "speeches": 2,
            "terms": ["ethnic_cleansing", "genocide", "war_crimes"],
        },
        {
            "country": "Rwanda",
            "iso3": "RWA",
            "group": "Elected",
            "type": "member",
            "speeches": 1,
            "terms": [],
        },
    ]


def test_small_scope_payload_keeps_the_denominator_outside_the_reading_sets() -> None:
    payload = scopes.scope_payload(corpus(), {"script": "09_export_speeches.py"})

    assert payload["corpus"] == {"speeches": 4, "meetings": 3}
    assert [row["id"] for row in payload["scopes"]] == ["word", "vocabulary", "debate"]
    assert "meetings" not in payload


def test_each_cut_carries_the_population_it_came_out_of() -> None:
    years = scopes.by_year(corpus())

    assert years == [
        {"year": 1994, "held": 2, "sufficient": False,
         "scopes": {"word": 1, "vocabulary": 2, "debate": 2}},
        {"year": 1995, "held": 2, "sufficient": False,
         "scopes": {"word": 0, "vocabulary": 1, "debate": 0}},
    ]
    # The denominator is the corpus, not the reading set: the two years hold
    # every speech in the frame whatever the scope selects out of them.
    assert sum(row["held"] for row in years) == len(corpus())


def test_a_year_under_the_minimum_is_marked_as_the_annual_series_marks_it() -> None:
    """1959 held 86 speeches: withheld in one figure and drawn in the next until December 2026."""
    enough = series.MIN_SPEECHES_PER_PERIOD
    frame = pd.concat([corpus()] * enough, ignore_index=True).iloc[: 2 * enough + 1]
    frame["year"] = [1994] * enough + [1995] * (enough - 1) + [1996] * 2
    assert [row["sufficient"] for row in scopes.by_year(frame)] == [True, False, False]


def test_a_speaker_cut_ranks_only_speakers_a_reading_set_holds() -> None:
    rows = scopes.by_delegation(corpus())

    assert rows == [
        {"country_org": "France", "held": 2, "scopes": {"word": 0, "vocabulary": 2, "debate": 1}},
        {"country_org": "Rwanda", "held": 1, "scopes": {"word": 1, "vocabulary": 1, "debate": 1}},
    ]
    # Chad said nothing and sat in no meeting where the word was said, so it is
    # absent rather than written as three zeroes on every page fetch.
    assert [row["country_org"] for row in rows] == ["France", "Rwanda"]


def test_a_cut_refuses_a_frame_that_cannot_name_its_population() -> None:
    try:
        scopes.by_delegation(corpus().drop(columns="country_org"))
    except ValueError as error:
        assert "country_org" in str(error)
    else:
        raise AssertionError("a speaker cut without speakers was accepted")
