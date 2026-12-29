"""The usage aggregation, checked on constructed rows.

`15_usage.py` reads a run that needs a serving GPU and a corpus that CI does
not have, so everything it decides lives in `lib.usage`, `lib.agreement`,
`lib.gold_estimates`, `lib.usage_comparison` and `lib.usage_refusals` and is
asserted here against rows written by hand. Two kinds of assertion:

- **Recounts.** The aggregation is compared against a brute-force count of the
  same fabricated rows, written in plain loops. A groupby that agrees with a
  loop is a groupby that means what its column names say.
- **Golden numbers.** Every agreement statistic is checked against a value
  computed by hand in the comment above it. The formulas are in the module's
  docstrings; these are the arithmetic, so that a rewrite of either has something
  to fail against.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd
import pytest
from lib import (
    agreement,
    audit,
    console,
    gold_estimates,
    lexicon,
    model_runs,
    prompts,
    sampling,
    schema,
    usage,
    usage_comparison,
    usage_note,
    usage_refusals,
)

ROOT = Path(__file__).resolve().parents[1]


# --- Fixtures ---------------------------------------------------------------

ROW = {
    "occurrence_id": "",
    "filename": "speech.txt",
    "country_org": "Rwanda",
    "iso3": "RWA",
    "entity_type": "state",
    "speaker_group": "Non-member state",
    "verdict": "true_positive",
    "quotation": "not_quoted",
    "concrete_case": "yes",
    "speaker_position": "asserts",
    "function": "accusation_or_qualification",
    "referent": "rwanda_1994",
    "proposed_referent": "",
    "referent_source": "passage",
    "accused_actor": "",
    "victim_group": "",
    "own_state_accused": "no",
    "salience": "substantive",
    "rationale": "The speaker applies the word to the case in their own voice.",
    "confidence": "high",
    "evidence_valid": True,
}

REFERENTS = [
    {"id": "rwanda_1994", "label": "Rwanda 1994", "kind": "case", "iso3": "RWA", "years": "1994"},
    {"id": "holocaust", "label": "The Holocaust", "kind": "historical", "iso3": "", "years": ""},
    {"id": "gaza", "label": "Gaza since 2023", "kind": "case", "iso3": "PSE", "years": "2023-"},
    {"id": "other", "label": "Other", "kind": "reserved", "iso3": "", "years": ""},
    {"id": "unclear", "label": "Unclear", "kind": "reserved", "iso3": "", "years": ""},
    {
        "id": "not_applicable",
        "label": "Not applicable",
        "kind": "reserved",
        "iso3": "",
        "years": "",
    },
]


def rows(*changes: dict[str, object]) -> pd.DataFrame:
    """A joined model frame, one row per argument, with an id per position."""
    return pd.DataFrame(
        [
            {**ROW, **change, "occurrence_id": change.get("occurrence_id", f"occ-{number:03d}")}
            for number, change in enumerate(changes)
        ]
    )


def repeat(count: int, **change: object) -> list[dict[str, object]]:
    return [dict(change) for _ in range(count)]


def false_positive(**change: object) -> dict[str, object]:
    """A false positive with the codebook's cascade, as `lib.llm` enforces it."""
    return {
        "verdict": "false_positive",
        "quotation": "not_applicable",
        "concrete_case": "not_applicable",
        "speaker_position": "not_applicable",
        "function": "not_applicable",
        "referent": "not_applicable",
        "referent_source": "not_applicable",
        "accused_actor": "",
        "victim_group": "",
        "own_state_accused": "not_applicable",
        "salience": "not_applicable",
        **change,
    }


# --- Eligible and assigned --------------------------------------------------


def test_eligible_needs_both_a_true_positive_and_located_evidence() -> None:
    frame = rows(
        {},
        {"verdict": "uncertain", "referent": "unclear", "speaker_position": "unclear"},
        false_positive(),
        {"evidence_valid": False},
    )
    assert usage.eligible_mask(frame).tolist() == [True, False, False, False]


def test_other_counts_as_assigned_and_the_two_reserved_ids_do_not() -> None:
    frame = rows(
        {"referent": "rwanda_1994"},
        {"referent": "other", "proposed_referent": "a case not yet controlled"},
        {"referent": "unclear"},
        false_positive(),
    )
    assert usage.assigned_mask(frame).tolist() == [True, True, False, False]


def test_an_eligible_row_with_no_referent_still_carries_its_speaker_position() -> None:
    # The denial figure is cut from eligible rows, not from assigned ones: a
    # speaker can reject the characterisation in a passage that names no case.
    frame = rows({"referent": "unclear", "speaker_position": "rejects"})
    assert usage.eligible_mask(frame).tolist() == [True]
    assert usage.assigned_mask(frame).tolist() == [False]
    assert usage.position_rows(frame, ["Rwanda"], minimum=1)[0]["positions"][
        "rejects"
    ] == 1


def test_the_funnel_counts_what_each_gate_removes() -> None:
    frame = rows(
        *repeat(5, speaker_position="asserts"),
        *repeat(2, verdict="uncertain", quotation="unclear", speaker_position="unclear",
                function="unclear", referent="unclear"),
        false_positive(),
        {"evidence_valid": False},
        {"referent": "unclear"},
        {"referent": "other", "proposed_referent": "somewhere"},
    )
    counts = usage.funnel(frame)
    assert counts["annotated"] == 11
    assert (counts["false_positive"], counts["uncertain"]) == (1, 2)
    assert counts["evidence_invalid"] == 1
    # 11 rows, minus one false positive, two uncertain and one unlocated: 7.
    assert counts["eligible"] == 7
    # Counted over every annotated row rather than over the eligible ones: the
    # two `uncertain` verdicts abstain on the referent too, and the abstention
    # figure is about the run and not about what survived the gates.
    assert counts["referent_unclear"] == 3
    # Seven eligible, one of which abstains on the referent. `other` is assigned.
    assert counts["assigned"] == 6
    assert counts["referent_other"] == 1


# --- Stance blocks ----------------------------------------------------------


def test_every_speaker_position_key_is_written_even_when_nothing_used_it() -> None:
    counts = usage.position_counts(rows({"speaker_position": "asserts"}))
    assert list(counts) == list(usage.POSITIONS)
    assert set(counts) == set(schema.POSITIONS)
    assert counts["asserts"] == 1
    assert all(counts[key] == 0 for key in usage.POSITIONS if key != "asserts")


def test_an_actor_with_no_eligible_rows_still_gets_seven_zeroes() -> None:
    frame = rows(false_positive(country_org="Chad"), {"country_org": "Rwanda"})
    written = {row["actor"]: row for row in usage.position_rows(frame, ["Rwanda", "Chad"])}
    assert written["Chad"]["eligible"] == 0
    assert written["Chad"]["positions"] == dict.fromkeys(usage.POSITIONS, 0)
    assert written["Chad"]["share_rejects"] is None


# --- Withholding ------------------------------------------------------------


@pytest.mark.parametrize(
    ("eligible", "sufficient"),
    [(19, False), (20, True), (21, True)],
)
def test_a_share_is_withheld_below_the_minimum_and_written_at_it(
    eligible: int, sufficient: bool
) -> None:
    frame = rows(*repeat(eligible, speaker_position="rejects"))
    written = usage.position_rows(frame, ["Rwanda"])[0]
    assert usage.MINIMUM_OCCURRENCES == 20
    assert written["eligible"] == eligible
    assert written["sufficient"] is sufficient
    # The count is a fact and is always written; the share is an estimate.
    assert written["positions"]["rejects"] == eligible
    if sufficient:
        assert written["share_rejects"] == 1.0
    else:
        assert written["share_rejects"] is None


def test_the_two_sufficiency_flags_guard_different_denominators() -> None:
    # Twenty-one eligible occurrences, of which only two name a case: the speaker_position
    # composition may be shown, the matrix row may not.
    frame = rows(*repeat(19, referent="unclear"), *repeat(2, referent="gaza"))
    actor = usage.actor_rows(frame)[0]
    speaker_position = usage.position_rows(frame, ["Rwanda"])[0]
    assert (actor["eligible"], actor["assigned"], actor["sufficient"]) == (21, 2, False)
    assert (speaker_position["eligible"], speaker_position["sufficient"]) == (21, True)


# --- Who rejects more than the room -----------------------------------------


def test_the_binomial_tail_is_exact() -> None:
    # P(X >= 2) for Binomial(3, 0.5) = (3 + 1) / 8.
    assert usage.binomial_upper_tail(2, 3, 0.5) == pytest.approx(0.5)
    assert usage.binomial_upper_tail(0, 10, 0.1) == 1.0
    assert usage.binomial_upper_tail(3, 3, 0.0) == 0.0
    assert usage.binomial_upper_tail(11, 10, 0.4) == 0.0


def test_benjamini_hochberg_keeps_the_input_order() -> None:
    assert usage.benjamini_hochberg([0.04, 0.01, 0.03]) == pytest.approx([0.04, 0.03, 0.04])
    assert usage.benjamini_hochberg([]) == []
    assert max(usage.benjamini_hochberg([0.9, 0.95])) <= 1.0


def test_a_speaker_is_tested_against_everyone_else() -> None:
    """The reference is the rest of the room, not a constant: a speaker whose
    rejections make up most of the corpus's is not compared with itself."""
    frame = rows(
        *repeat(20, country_org="A", speaker_position="rejects"),
        *repeat(20, country_org="A"),
        *repeat(200, country_org="B"),
        *repeat(2, country_org="B", speaker_position="rejects"),
    )
    written = {row["actor"]: row for row in usage.position_rows(frame, ["A", "B"])}
    assert written["A"]["base_rejects"] == pytest.approx(2 / 202, abs=1e-6)
    assert written["A"]["separated"] is True
    assert written["B"]["separated"] is False
    assert written["B"]["q_value"] >= written["B"]["p_value"]


def test_a_small_excess_is_not_separated() -> None:
    """One rejection in 24 against a room rejecting 3% of the time is a draw
    the room produces often; the flag must not rank it."""
    frame = rows(
        *repeat(1, country_org="A", speaker_position="rejects"),
        *repeat(23, country_org="A"),
        *repeat(30, country_org="B", speaker_position="rejects"),
        *repeat(970, country_org="B"),
    )
    written = {row["actor"]: row for row in usage.position_rows(frame, ["A", "B"])}
    assert written["A"]["share_rejects"] > written["A"]["base_rejects"]
    assert written["A"]["separated"] is False


def test_an_insufficient_speaker_is_not_tested() -> None:
    frame = rows(*repeat(5, country_org="A", speaker_position="rejects"), *repeat(40, country_org="B"))
    written = {row["actor"]: row for row in usage.position_rows(frame, ["A", "B"])}
    assert written["A"]["p_value"] is None and written["A"]["q_value"] is None
    assert written["A"]["separated"] is False


# --- The aggregation against a brute-force recount --------------------------


def recount(frame: pd.DataFrame) -> dict[tuple[str, str], int]:
    """The matrix, counted in a loop rather than by a groupby."""
    cells: dict[tuple[str, str], int] = {}
    for row in frame.to_dict(orient="records"):
        if row["verdict"] != "true_positive" or not row["evidence_valid"]:
            continue
        if row["referent"] in ("unclear", "not_applicable"):
            continue
        key = (row["country_org"], row["referent"])
        cells[key] = cells.get(key, 0) + 1
    return cells


def mixed() -> pd.DataFrame:
    return rows(
        *repeat(4, country_org="Rwanda", referent="rwanda_1994"),
        *repeat(2, country_org="Rwanda", referent="rwanda_1994",
                speaker_position="rejects"),
        *repeat(3, country_org="Rwanda", referent="holocaust"),
        {"country_org": "Rwanda", "referent": "unclear"},
        false_positive(country_org="Rwanda"),
        *repeat(5, country_org="Israel", iso3="ISR", referent="gaza"),
        *repeat(2, country_org="European Union", iso3=None, entity_type="igo",
                speaker_group="Non-state", referent="gaza"),
        {"country_org": "European Union", "iso3": None, "entity_type": "igo",
         "speaker_group": "Non-state", "referent": "other",
         "proposed_referent": "a case not yet controlled"},
    )


def test_the_matrix_reconciles_against_a_recount_of_the_same_rows() -> None:
    frame = mixed()
    built = {(cell["actor"], cell["referent"]): cell["count"] for cell in
             usage.aggregate(frame, REFERENTS)["matrix"]}
    assert built == recount(frame)
    assert sum(built.values()) == int(usage.assigned_mask(frame).sum())


def test_every_cell_carries_a_speaker_position_breakdown_that_sums_to_its_count() -> None:
    for cell in usage.aggregate(mixed(), REFERENTS)["matrix"]:
        assert sum(cell["positions"].values()) == cell["count"]
        assert list(cell["positions"]) == list(usage.POSITIONS)


def test_each_referent_total_equals_its_column_of_the_matrix() -> None:
    blocks = usage.aggregate(mixed(), REFERENTS)
    for referent in blocks["referents"]:
        column = sum(
            cell["count"] for cell in blocks["matrix"] if cell["referent"] == referent["id"]
        )
        assert referent["occurrences"] == column


def test_an_actor_row_counts_every_annotated_occurrence_not_only_the_countable() -> None:
    actors = {row["country_org"]: row for row in usage.aggregate(mixed(), REFERENTS)["actors"]}
    # Rwanda: 10 usable rows plus one false positive is 11 annotated; the false
    # positive leaves 10 eligible; the one `unclear` referent leaves 9 assigned.
    assert actors["Rwanda"]["occurrences"] == 11
    assert actors["Rwanda"]["eligible"] == 10
    assert actors["Rwanda"]["assigned"] == 9


def test_a_speaker_with_no_code_keeps_a_null_rather_than_an_empty_string() -> None:
    actors = {row["country_org"]: row for row in usage.aggregate(mixed(), REFERENTS)["actors"]}
    assert actors["European Union"]["iso3"] is None
    assert actors["Israel"]["iso3"] == "ISR"


def test_the_group_is_the_modal_one_with_ties_broken_lexically() -> None:
    frame = rows(
        *repeat(3, speaker_group="E10"),
        *repeat(2, speaker_group="P5"),
    )
    assert usage.actor_rows(frame)[0]["group"] == "E10"
    tied = rows(*repeat(2, speaker_group="P5"), *repeat(2, speaker_group="E10"))
    assert usage.actor_rows(tied)[0]["group"] == "E10"


# --- Sort orders ------------------------------------------------------------


def test_actors_are_ranked_by_assigned_then_by_name() -> None:
    frame = rows(
        *repeat(3, country_org="Zimbabwe"),
        *repeat(2, country_org="Belgium"),
        *repeat(2, country_org="Angola"),
    )
    assert [row["country_org"] for row in usage.actor_rows(frame)] == [
        "Zimbabwe",
        "Angola",
        "Belgium",
    ]


def test_referents_are_ranked_by_occurrences_then_by_identifier() -> None:
    frame = rows(
        *repeat(3, referent="gaza"),
        *repeat(1, referent="holocaust"),
        *repeat(1, referent="rwanda_1994"),
    )
    ranked = usage.referent_rows(frame, REFERENTS)
    assert [row["id"] for row in ranked] == [
        "gaza",
        "holocaust",
        "rwanda_1994",
        "not_applicable",
        "other",
        "unclear",
    ]
    # The reserved identifiers are written and are always zero.
    assert [row["occurrences"] for row in ranked] == [3, 1, 1, 0, 0, 0]


def test_the_matrix_follows_the_actor_order_then_the_referent_order() -> None:
    blocks = usage.aggregate(mixed(), REFERENTS)
    actor_rank = {row["country_org"]: n for n, row in enumerate(blocks["actors"])}
    referent_rank = {row["id"]: n for n, row in enumerate(blocks["referents"])}
    keys = [
        (actor_rank[cell["actor"]], referent_rank[cell["referent"]])
        for cell in blocks["matrix"]
    ]
    assert keys == sorted(keys)


def test_the_speaker_position_block_is_written_in_the_actor_order() -> None:
    blocks = usage.aggregate(mixed(), REFERENTS)
    assert [row["actor"] for row in blocks["position_by_actor"]] == [
        row["country_org"] for row in blocks["actors"]
    ]


# --- Diffusion --------------------------------------------------------------

ORDER = ["rwanda_1994", "gaza", "holocaust", "other"]


def dated(date: object, line_id: str, **change: object) -> dict[str, object]:
    """One row of a diffusion frame: a date and a KWIC line id beside the labels."""
    return {"date": date, "line_id": line_id, **change}


def curves(frame: pd.DataFrame, order: list[str] | None = None) -> dict[str, list[dict]]:
    """The diffusion block keyed by referent, for assertions that read."""
    return {
        entry["id"]: entry["events"]
        for entry in usage.diffusion_rows(frame, ORDER if order is None else order)
    }


def test_each_milestone_is_the_first_row_that_reaches_it() -> None:
    frame = rows(
        dated("1994-04-21", "a#1", speaker_position="reports_without_position"),
        dated("1994-05-16", "b#1", speaker_position="asserts"),
        dated("1994-06-08", "c#1", speaker_position="asserts"),
        dated("1995-01-10", "d#1", speaker_position="rejects"),
        dated("1996-02-02", "e#1", speaker_position="rejects"),
    )
    events = curves(frame)["rwanda_1994"]
    assert [(event["milestone"], event["id"]) for event in events] == [
        ("mention", "a#1"),
        ("asserts", "b#1"),
        ("rejects", "d#1"),
    ]
    # The mention keeps the speaker_position of the row it was drawn from, which is not the
    # milestone: this delegation reported the characterisation before making it.
    assert events[0]["speaker_position"] == "reports_without_position"
    assert events[0]["date"] == "1994-04-21"
    assert events[0]["actor"] == "Rwanda"
    assert set(events[0]) == {"date", "actor", "milestone", "speaker_position", "id"}


def test_one_occurrence_can_be_both_the_first_mention_and_the_first_assertion() -> None:
    frame = rows(dated("1994-04-21", "a#1", speaker_position="asserts"))
    events = curves(frame)["rwanda_1994"]
    assert [event["milestone"] for event in events] == ["mention", "asserts"]
    # Two events, one occurrence: both carry the same date and the same line id,
    # because the curves they feed are counted separately.
    assert {event["id"] for event in events} == {"a#1"}
    assert {event["speaker_position"] for event in events} == {"asserts"}


def test_a_first_rejection_is_recorded_even_when_the_delegation_asserted_first() -> None:
    frame = rows(
        dated("1994-04-21", "a#1", speaker_position="asserts"),
        dated("1994-05-16", "b#1", speaker_position="rejects"),
    )
    events = {event["milestone"]: event for event in curves(frame)["rwanda_1994"]}
    assert events["mention"]["id"] == "a#1"
    assert events["asserts"]["id"] == "a#1"
    assert events["rejects"]["id"] == "b#1"
    assert events["rejects"]["date"] == "1994-05-16"


def test_a_same_day_tie_is_broken_by_the_line_id() -> None:
    # Written in the reverse of the answer, so a first-row-wins implementation
    # that never sorted would fail here.
    frame = rows(
        dated("1994-04-21", "b#2", speaker_position="asserts"),
        dated("1994-04-21", "a#1", speaker_position="asserts"),
    )
    assert curves(frame)["rwanda_1994"][0]["id"] == "a#1"


def test_a_pair_is_per_referent_and_per_actor() -> None:
    frame = rows(
        dated("1994-04-21", "a#1", country_org="Rwanda", referent="rwanda_1994"),
        dated("1994-05-16", "b#1", country_org="Chad", referent="rwanda_1994"),
        dated("1993-01-01", "c#1", country_org="Rwanda", referent="holocaust"),
    )
    built = curves(frame)
    assert {event["actor"] for event in built["rwanda_1994"]} == {"Rwanda", "Chad"}
    # Rwanda's first mention of the Holocaust is earlier than its first mention
    # of 1994, and neither displaces the other: the pair is the unit.
    assert [event["date"] for event in built["holocaust"]] == ["1993-01-01"] * 2


def test_referents_follow_the_order_they_are_given() -> None:
    frame = rows(
        dated("1994-04-21", "a#1", referent="holocaust"),
        dated("1994-05-16", "b#1", referent="rwanda_1994"),
        dated("1994-06-08", "c#1", referent="gaza"),
    )
    given = ["rwanda_1994", "gaza", "holocaust"]
    assert [entry["id"] for entry in usage.diffusion_rows(frame, given)] == given
    reversed_order = list(reversed(given))
    assert [
        entry["id"] for entry in usage.diffusion_rows(frame, reversed_order)
    ] == reversed_order
    # A referent the order does not name is sorted last rather than dropped.
    assert [entry["id"] for entry in usage.diffusion_rows(frame, ["gaza"])] == [
        "gaza",
        "holocaust",
        "rwanda_1994",
    ]


def test_events_are_sorted_by_date_then_line_id_then_milestone() -> None:
    frame = rows(
        dated("1994-06-08", "c#1", country_org="Chad", speaker_position="rejects"),
        dated("1994-04-21", "a#1", country_org="Rwanda", speaker_position="asserts"),
        dated("1994-04-21", "a#2", country_org="Angola", speaker_position="asserts"),
    )
    events = curves(frame)["rwanda_1994"]
    assert [(event["date"], event["id"], event["milestone"]) for event in events] == [
        ("1994-04-21", "a#1", "mention"),
        ("1994-04-21", "a#1", "asserts"),
        ("1994-04-21", "a#2", "mention"),
        ("1994-04-21", "a#2", "asserts"),
        ("1994-06-08", "c#1", "mention"),
        ("1994-06-08", "c#1", "rejects"),
    ]


def test_only_assigned_rows_can_carry_a_first_event() -> None:
    frame = rows(
        dated("1993-01-01", "a#1", **false_positive()),
        dated("1993-02-02", "b#1", referent="unclear", speaker_position="rejects"),
        dated("1993-03-03", "c#1", evidence_valid=False),
        dated("1994-04-21", "d#1", speaker_position="asserts"),
        dated("1994-05-16", "e#1", referent="other",
              proposed_referent="a case not yet controlled"),
    )
    built = curves(frame)
    # The three ineligible or unassigned rows are earlier than every kept one, so
    # a leak would show up as a first mention rather than as an extra event.
    assert [event["id"] for event in built["rwanda_1994"]] == ["d#1", "d#1"]
    # `other` is assigned everywhere else in this module, and here too.
    assert [event["id"] for event in built["other"]] == ["e#1", "e#1"]
    assert set(built) == {"rwanda_1994", "other"}


def test_a_frame_with_nothing_assigned_yields_no_referents() -> None:
    # No rows at all, and rows none of which are assigned: an empty list either
    # way, never a referent carrying an empty `events` array.
    assert usage.diffusion_rows(rows(dated("1994-04-21", "a#1")).iloc[:0], ORDER) == []
    frame = rows(dated("1994-04-21", "a#1", referent="unclear"))
    assert usage.diffusion_rows(frame, ORDER) == []


def test_the_diffusion_block_refuses_a_frame_that_is_missing_a_column() -> None:
    frame = rows(dated("1994-04-21", "a#1"))
    with pytest.raises(KeyError, match="date"):
        usage.diffusion_rows(frame.drop(columns=["date"]), ORDER)
    with pytest.raises(KeyError, match="line_id"):
        usage.diffusion_rows(frame.drop(columns=["line_id"]), ORDER)


def test_an_assigned_row_with_no_date_is_refused_rather_than_repaired() -> None:
    frame = rows(
        dated("1994-04-21", "a#1"),
        dated("", "b#1"),
        dated("   ", "c#1"),
    )
    with pytest.raises(ValueError, match="b#1, c#1"):
        usage.diffusion_rows(frame, ORDER)
    # An undated row that would not have been counted anyway is not a refusal.
    tolerated = rows(dated("1994-04-21", "a#1"), dated("", "b#1", referent="unclear"))
    assert curves(tolerated)["rwanda_1994"][0]["id"] == "a#1"


def test_a_timestamp_is_published_as_the_calendar_date_it_names() -> None:
    # The normalised corpus holds `date` as a datetime64, so a joined row carries
    # a Timestamp; the artefact publishes the ISO date and never a midnight.
    frame = rows(dated(pd.Timestamp("1994-04-21"), "a#1"))
    assert curves(frame)["rwanda_1994"][0]["date"] == "1994-04-21"
    undated = rows(dated(pd.NaT, "a#1"))
    with pytest.raises(ValueError, match="a#1"):
        usage.diffusion_rows(undated, ORDER)


# --- Agreement --------------------------------------------------------------

# Ten paired judgements, six `yes` on the left and five on the right:
#
#   left   yes yes yes yes yes yes  no  no  no  no
#   right  yes yes yes yes  no  no yes  no  no  no
#
#   p_o    = 7/10                                  = 0.70
#   p_e    = (6/10)(5/10) + (4/10)(5/10) = 0.30 + 0.20 = 0.50
#   kappa  = (0.70 - 0.50) / (1 - 0.50)            = 0.40
LEFT = ["yes"] * 6 + ["no"] * 4
RIGHT = ["yes", "yes", "yes", "yes", "no", "no", "yes", "no", "no", "no"]


def test_observed_agreement_and_kappa_match_the_hand_computation() -> None:
    assert agreement.observed_agreement(LEFT, RIGHT) == 0.7
    assert agreement.cohens_kappa(LEFT, RIGHT) == 0.4


def test_kappa_is_none_where_it_is_not_defined() -> None:
    # One category throughout: the two agreed completely, chance predicts
    # complete agreement, and 1 - p_e is zero. 0.0 would say the opposite.
    assert agreement.observed_agreement(["yes"] * 5, ["yes"] * 5) == 1.0
    assert agreement.cohens_kappa(["yes"] * 5, ["yes"] * 5) is None
    assert agreement.cohens_kappa([], []) is None
    assert agreement.observed_agreement([], []) is None


def test_paired_labels_of_different_lengths_are_refused() -> None:
    with pytest.raises(ValueError, match="paired labels"):
        agreement.observed_agreement(["a", "b"], ["a"])


# Five judgements over three classes:
#
#   reference  a a b b c
#   predicted  a b b b c
#
#   a: tp 1, predicted 1, support 2 -> P 1.000, R 0.500, F1 0.6667
#   b: tp 2, predicted 3, support 2 -> P 0.6667, R 1.000, F1 0.800
#   c: tp 1, predicted 1, support 1 -> P 1.000, R 1.000, F1 1.000
#   accuracy = 4/5 = 0.800
#   macro-F1 = (0.6667 + 0.800 + 1.000) / 3 = 0.822222
REFERENCE = ["a", "a", "b", "b", "c"]
PREDICTED = ["a", "b", "b", "b", "c"]


def test_the_per_class_table_matches_the_hand_computation() -> None:
    # `floor=1`: the hand computation is over five judgements, and the support
    # floor the artefact publishes at would withhold all three rates. What the
    # floor does is asserted separately, below.
    table = {row["label"]: row for row in agreement.per_class(REFERENCE, PREDICTED, floor=1)}
    assert [
        row["label"] for row in agreement.per_class(REFERENCE, PREDICTED, floor=1)
    ] == ["a", "b", "c"]
    assert (table["a"]["precision"], table["a"]["recall"], table["a"]["f1"]) == (
        1.0,
        0.5,
        0.666667,
    )
    assert (table["b"]["precision"], table["b"]["recall"], table["b"]["f1"]) == (
        0.666667,
        1.0,
        0.8,
    )
    assert table["c"]["f1"] == 1.0
    assert [table[label]["support"] for label in "abc"] == [2, 2, 1]


def test_accuracy_and_macro_f1_match_the_hand_computation() -> None:
    # weighted-F1 = (2 * 0.666667 + 2 * 0.800 + 1 * 1.000) / 5 = 0.786667
    scored = agreement.classification(REFERENCE, PREDICTED, floor=1)
    assert scored is not None
    assert scored["n"] == 5
    assert scored["accuracy"] == 0.8
    assert scored["macro_f1"] == 0.822222
    assert scored["weighted_f1"] == 0.786667


def test_macro_f1_is_none_on_a_degenerate_comparison() -> None:
    # One category on both sides: the F1 of the only class says nothing about
    # telling classes apart.
    scored = agreement.classification(["a", "a"], ["a", "a"])
    assert scored is not None
    assert scored["accuracy"] == 1.0
    assert scored["macro_f1"] is None
    assert agreement.classification([], []) is None


def test_the_abstention_rate_counts_the_field_s_own_declining_label() -> None:
    scored = agreement.classification(
        ["true_positive"] * 4, ["true_positive", "uncertain", "uncertain", "false_positive"],
        abstention="uncertain",
    )
    assert scored is not None
    assert scored["abstention_rate"] == 0.5


def test_the_multi_label_field_is_scored_by_overlap() -> None:
    # {a} vs {a}          -> 1
    # {a,b} vs {a}        -> 1/2
    # {a} vs {c}          -> 0
    # mean = (1 + 0.5 + 0) / 3 = 0.5
    assert agreement.jaccard(["a", "a|b", "a"], ["a", "a", "c"]) == 0.5
    assert agreement.jaccard([], []) is None


# --- The gold sample --------------------------------------------------------


def annotation(occurrence: str, coder: str, **changes: str) -> dict[str, str]:
    base = {
        "occurrence_id": occurrence,
        "schema_version": schema.SCHEMA_VERSION,
        "lexicon_version": "2",
        "coder": coder,
        "coded_at": "2026-09-01",
        "verdict": "true_positive",
        "source_checked": "no",
        "quotation": "not_quoted",
        "concrete_case": "yes",
        "speaker_position": "asserts",
        "function": "accusation_or_qualification",
        "referent": "rwanda_1994",
        "referent_source": "passage",
        "accused_actor": "",
        "victim_group": "",
        "own_state_accused": "no",
        "salience": "substantive",
        "evidence_start": "0",
        "evidence_end": "40",
        "rationale": "The speaker applies the word to the case in their own voice.",
        "confidence": "high",
        "comment": "",
    }
    return {**base, **changes}


def annotations(*records: dict[str, str]) -> pd.DataFrame:
    if not records:
        return pd.DataFrame(columns=list(schema.ANNOTATION_FIELDS))
    return pd.DataFrame(records).loc[:, list(schema.ANNOTATION_FIELDS)]


def test_the_gold_state_moves_from_not_started_to_complete() -> None:
    empty = gold_estimates.gold_block(
        annotations(), rows(), sample_size=200, unique_occurrences=2
    )
    assert empty["state"] == "not_started"
    assert (empty["coders"], empty["double_coded"], empty["adjudicated"]) == ([], 0, 0)
    assert (empty["human_agreement"], empty["model_scores"]) == ([], [])

    started = gold_estimates.gold_block(
        annotations(annotation("occ-000", "FM")), rows(), sample_size=200,
        unique_occurrences=2,
    )
    assert started["state"] == "in_progress"
    assert started["coders"] == [{"coder": "FM", "rows": 1}]
    assert started["double_coded"] == 0

    done = gold_estimates.gold_block(
        annotations(
            annotation("occ-000", "FM"),
            annotation("occ-000", "JG"),
            annotation("occ-001", "FM"),
            annotation("occ-001", "JG"),
        ),
        rows(),
        sample_size=200,
        unique_occurrences=2,
    )
    assert done["state"] == "complete"
    assert done["double_coded"] == 2
    assert done["coders"] == [{"coder": "FM", "rows": 2}, {"coder": "JG", "rows": 2}]


def test_the_compared_pair_is_whoever_coded_and_a_third_coder_is_refused() -> None:
    assert gold_estimates.coder_pair(annotations()) == ("FM", "JG")
    assert gold_estimates.coder_pair(annotations(annotation("occ-000", "RA1"))) == ("FM", "RA1")

    assistant = annotations(
        annotation("occ-000", "FM"),
        annotation("occ-000", "RA1"),
        annotation("occ-001", "FM", speaker_position="rejects"),
        annotation("occ-001", "RA1", speaker_position="asserts"),
        annotation("occ-001", "adjudicated", speaker_position="rejects"),
    )
    assert gold_estimates.coder_pair(assistant) == ("FM", "RA1")
    block = gold_estimates.gold_block(assistant, rows(), sample_size=200, unique_occurrences=2)
    assert (block["state"], block["double_coded"], block["adjudicated"]) == ("complete", 2, 1)
    position = next(r for r in block["human_agreement"] if r["field"] == "speaker_position")
    assert (position["n"], position["observed"]) == (2, 0.5)
    assert gold_estimates.reference_labels(assistant)["occ-001"]["speaker_position"] == "rejects"

    three = annotations(*(annotation("occ-000", name) for name in ("FM", "JG", "RA1")))
    with pytest.raises(ValueError, match="FM, JG, RA1"):
        gold_estimates.gold_block(three, rows(), sample_size=200, unique_occurrences=2)


def test_a_file_of_blank_rows_is_still_not_started() -> None:
    blank = annotations(dict.fromkeys(schema.ANNOTATION_FIELDS, ""))
    assert gold_estimates.gold_block(
        blank, rows(), sample_size=200, unique_occurrences=2
    )["state"] == "not_started"


def test_human_agreement_is_computed_over_the_double_coded_occurrences_only() -> None:
    coded = annotations(
        annotation("occ-000", "FM"),
        annotation("occ-000", "JG"),
        annotation("occ-001", "FM", speaker_position="rejects"),
        annotation("occ-001", "JG", speaker_position="asserts"),
        annotation("occ-002", "FM"),  # coded once; contributes to no pair
    )
    table = {row["field"]: row for row in gold_estimates.human_agreement(coded)}
    assert set(table) == set(agreement.SINGLE_LABEL_FIELDS)
    assert table["speaker_position"]["n"] == 2
    assert table["speaker_position"]["observed"] == 0.5
    # One category on the verdict field, so kappa is not defined there.
    assert table["verdict"]["observed"] == 1.0
    assert table["verdict"]["kappa"] is None


ADJUDICATED = annotations(
    # Both coders agree, the adjudicator overrides them: the adjudicated label
    # is the reference.
    annotation("occ-000", "FM", verdict="true_positive"),
    annotation("occ-000", "JG", verdict="true_positive"),
    annotation("occ-000", "adjudicated", verdict="uncertain", speaker_position="unclear",
               quotation="unclear", referent="unclear"),
    # Both coders agree and nobody adjudicated: their label is the reference.
    annotation("occ-001", "FM", verdict="true_positive"),
    annotation("occ-001", "JG", verdict="true_positive"),
    # The coders disagree on every field and nobody adjudicated: skipped.
    annotation("occ-002", "FM", verdict="true_positive", concrete_case="yes",
               speaker_position="asserts", quotation="not_quoted", referent="rwanda_1994"),
    annotation("occ-002", "JG", verdict="uncertain", concrete_case="unclear",
               speaker_position="unclear", quotation="unclear", referent="unclear"),
)


def test_an_adjudicated_label_beats_the_two_coders_agreeing() -> None:
    reference = gold_estimates.reference_labels(ADJUDICATED)
    assert reference["occ-000"]["verdict"] == "uncertain"
    assert reference["occ-001"]["verdict"] == "true_positive"


def test_a_disagreement_nobody_adjudicated_is_left_out_rather_than_resolved() -> None:
    reference = gold_estimates.reference_labels(ADJUDICATED)
    assert "occ-002" not in reference
    scored = {row["field"]: row for row in gold_estimates.model_vs_human(ADJUDICATED, rows({}, {}, {}))}
    # occ-000 and occ-001 have a reference; occ-002 does not.
    assert scored["verdict"]["n"] == 2
    # The model said true_positive for both; the reference says uncertain, then
    # true_positive. One of two right.
    assert scored["verdict"]["accuracy"] == 0.5


def test_the_model_is_scored_only_where_it_annotated_the_occurrence() -> None:
    # The run covers occ-001 alone, so the join leaves one comparable pair.
    scored = {
        row["field"]: row
        for row in gold_estimates.model_vs_human(ADJUDICATED, rows({"occurrence_id": "occ-001"}))
    }
    assert scored["verdict"]["n"] == 1
    assert scored["verdict"]["accuracy"] == 1.0
    assert gold_estimates.model_vs_human(ADJUDICATED, rows()) == []


def test_the_function_overlap_uses_the_same_reference_rule() -> None:
    # occ-000's adjudicated function is the reference; occ-001's agreed one is;
    # occ-002 is skipped. The model matches both, so the overlap is 1.
    coded = annotations(
        annotation("occ-000", "FM", function="commemoration"),
        annotation("occ-000", "JG", function="commemoration"),
        annotation("occ-000", "adjudicated", function="accountability"),
        annotation("occ-001", "FM", function="accountability"),
        annotation("occ-001", "JG", function="accountability"),
    )
    model = rows({"function": "accountability"}, {"function": "accountability"})
    assert gold_estimates.function_jaccard(coded, model) == 1.0
    assert gold_estimates.function_jaccard(annotations(), model) is None



# --- Chance correction where the marginals are the problem -------------------


def test_the_minority_share_is_the_flatter_of_the_two_margins() -> None:
    # Left: 99 of 100 "a", so 1% fell outside its commonest label.
    # Right: every one "a", so nothing did. The smaller of the two governs,
    # because one flat margin is enough to make kappa's correction meaningless.
    assert agreement.minority_share(["a"] * 99 + ["b"], ["a"] * 100) == 0.0
    assert agreement.minority_share(["a"] * 99 + ["b"], ["a"] * 98 + ["b"] * 2) == 0.01
    assert agreement.minority_share([], []) is None


# PABAK over k categories:  ( k * p_o - 1 ) / ( k - 1 )
#
#   p_o = 0.99 over the ten pairs below repeated, k = 3
#   PABAK = (3 * 0.99 - 1) / 2 = 1.97 / 2 = 0.985
#   k = 2 gives the classic form: 2 * 0.99 - 1 = 0.98
def test_pabak_matches_the_hand_computation() -> None:
    left = ["a"] * 99 + ["b"]
    right = ["a"] * 100
    assert agreement.observed_agreement(left, right) == 0.99
    assert agreement.pabak(left, right, categories=3) == 0.985
    assert agreement.pabak(left, right) == 0.98
    assert agreement.pabak(left, right, categories=1) is None
    assert agreement.pabak([], [], categories=3) is None


def test_kappa_is_withheld_where_one_margin_is_flat_and_pabak_is_not() -> None:
    # The verdict field of both committed runs, in miniature: 99.9% agreement
    # over a field one label carries. Kappa divides by what chance leaves, which
    # is almost nothing, and returns a number that reads as failure.
    withheld = agreement.chance_corrected(["a"] * 999 + ["b"], ["a"] * 1000, categories=3)
    assert withheld["kappa"] is None
    assert withheld["kappa_withheld"] is True
    assert withheld["minority_share"] == 0.0
    assert withheld["pabak"] == 0.9985

    # A field with information in both margins keeps its kappa, and the flag
    # says nothing was suppressed.
    kept = agreement.chance_corrected(LEFT, RIGHT, categories=2)
    assert kept["kappa"] == 0.4
    assert kept["kappa_withheld"] is False
    assert kept["pabak"] == 0.4  # k = 2: 2 * 0.7 - 1


def test_a_kappa_that_was_never_defined_is_not_reported_as_withheld() -> None:
    # One category across both raters: kappa is undefined, not suppressed, and
    # the two readings are different findings.
    undefined = agreement.chance_corrected(["a"] * 5, ["a"] * 5, categories=3)
    assert undefined["kappa"] is None
    assert undefined["kappa_withheld"] is False
    empty = agreement.chance_corrected([], [], categories=3)
    assert (empty["kappa"], empty["kappa_withheld"], empty["pabak"]) == (None, False, None)


def test_the_declared_category_counts_are_the_codebook_s_own() -> None:
    # Written out in the module so a chance correction cannot move when the
    # vocabulary does; held to the codebook here so it cannot drift in silence.
    referents = audit.read_referents(ROOT / "annotations" / "lexicon" / "referents.csv")
    codebook = {
        "verdict": len(schema.VERDICTS),
        "quotation": len(schema.QUOTATIONS),
        "concrete_case": len(schema.CONCRETE_CASE),
        "speaker_position": len(schema.POSITIONS),
        "referent": len(referents),
    }
    assert codebook == agreement.FIELD_CATEGORIES
    assert set(agreement.FIELD_CATEGORIES) == set(agreement.SINGLE_LABEL_FIELDS)


# --- The multi-label field ---------------------------------------------------


def test_the_masi_distance_is_jaccard_weighted_by_containment() -> None:
    a, b, c = frozenset({"a"}), frozenset({"b"}), frozenset({"c"})
    # Identical: J = 1, M = 1, distance 0.
    assert agreement.masi_distance(a, a) == 0.0
    # Proper subset: J = 1/2, M = 2/3, similarity 1/3, distance 2/3.
    assert agreement.masi_distance(a, a | b) == pytest.approx(2 / 3)
    # Intersecting, neither contained: J = 1/3, M = 1/3, similarity 1/9.
    assert agreement.masi_distance(a | b, a | c) == pytest.approx(1 - 1 / 9)
    # Disjoint: distance 1.
    assert agreement.masi_distance(a, b) == 1.0
    # Two empty sets are one judgement, not a division by zero.
    assert agreement.masi_distance(frozenset(), frozenset()) == 0.0


# Krippendorff's alpha under MASI over three units, two coders:
#
#   u1  {a}    {a}     delta 0
#   u2  {a,b}  {a}     delta 1 - (1/2)(2/3) = 2/3
#   u3  {a}    {c}     delta 1
#
#   D_o = (0 + 2/3 + 1) / 3 = 5/9
#
#   pooled values: {a} x 4, {a,b} x 1, {c} x 1, so 2n = 6
#   ordered pairs: 8 x delta({a},{a,b}) = 8 * 2/3 = 16/3
#                  8 x delta({a},{c})   = 8
#                  2 x delta({a,b},{c}) = 2
#   D_e = (16/3 + 10) / (6 * 5) = (46/3) / 30 = 23/45
#
#   alpha = 1 - (5/9) / (23/45) = 1 - 25/23 = -2/23 = -0.086957
def test_krippendorff_alpha_under_masi_matches_the_hand_computation() -> None:
    assert agreement.krippendorff_alpha_masi(["a", "a|b", "a"], ["a", "a", "c"]) == -0.086957
    assert agreement.krippendorff_alpha_masi([], []) is None
    # Nothing but one set throughout: expected disagreement is zero, and the
    # ratio is undefined rather than a perfect score.
    assert agreement.krippendorff_alpha_masi(["a", "a"], ["a", "a"]) is None


def test_alpha_ignores_the_order_the_labels_were_written_in() -> None:
    # The same two judgements written in two orders. Observed disagreement is
    # zero and the two units differ from each other, so the statistic has
    # something to divide by and returns perfect agreement rather than nothing.
    assert agreement.krippendorff_alpha_masi(["a|b", "b|c"], ["b|a", "c|b"]) == 1.0


def test_per_label_kappa_names_the_label_the_two_readings_differ_on() -> None:
    # Four units. `commemoration` is agreed throughout; `accountability` is on
    # every left-hand set and no right-hand one.
    left = ["commemoration|accountability"] * 2 + ["commemoration"] * 2
    right = ["commemoration"] * 4
    table = {row["label"]: row for row in agreement.per_label_kappa(left, right)}
    assert table["commemoration"]["left"] == 4
    assert table["commemoration"]["right"] == 4
    # Both sides put it on every unit: one category, no chance to correct.
    assert table["commemoration"]["kappa"] is None
    assert (table["accountability"]["left"], table["accountability"]["right"]) == (2, 0)
    assert table["accountability"]["observed"] == 0.5
    assert agreement.per_label_kappa([], []) == []


# --- The support floor under the per-class table -----------------------------


def test_a_class_below_the_support_floor_keeps_its_counts_and_loses_its_rates() -> None:
    reference = ["a"] * 25 + ["b"] * 3
    predicted = ["a"] * 24 + ["b"] + ["b"] * 2 + ["a"]
    table = {row["label"]: row for row in agreement.per_class(reference, predicted)}
    assert table["a"]["measurable"] is True
    assert table["a"]["support"] == 25
    assert table["a"]["f1"] is not None
    # Three occurrences: recall moves in thirds and F1 is not a measurement.
    assert table["b"]["measurable"] is False
    assert (table["b"]["support"], table["b"]["predicted"], table["b"]["correct"]) == (3, 3, 2)
    assert (table["b"]["precision"], table["b"]["recall"], table["b"]["f1"]) == (
        None,
        None,
        None,
    )


def test_the_macro_average_is_over_measurable_classes_and_the_weighted_one_is_not() -> None:
    # a: support 25, predicted 25, correct 24 -> F1 = 2*24/50 = 0.96
    # b: support  3, predicted  3, correct  2 -> F1 = 2*2/6   = 0.666667
    # macro over the measurable classes = 0.96 (b is below the floor)
    # weighted = (25 * 0.96 + 3 * 0.666667) / 28 = 26/28 = 0.928571
    reference = ["a"] * 25 + ["b"] * 3
    predicted = ["a"] * 24 + ["b"] + ["b"] * 2 + ["a"]
    scored = agreement.classification(reference, predicted)
    assert scored is not None
    assert scored["macro_f1"] == 0.96
    assert scored["weighted_f1"] == 0.928571
    assert (scored["classes_measured"], scored["classes_withheld"]) == (1, 1)
    assert scored["support_floor"] == 20


def test_a_field_whose_every_class_is_rare_reports_no_macro_average() -> None:
    # Nine referent classes of two occurrences each: nothing clears the floor,
    # and a macro-F1 over them would be an average of numbers computed in halves.
    labels = [f"case_{index}" for index in range(9)]
    reference = [label for label in labels for _ in range(2)]
    scored = agreement.classification(reference, list(reference))
    assert scored is not None
    assert scored["macro_f1"] is None
    assert scored["weighted_f1"] == 1.0
    assert scored["classes_measured"] == 0
    assert scored["classes_withheld"] == 9


# --- What the reference leaves out -------------------------------------------


def test_the_excluded_share_travels_with_the_score() -> None:
    coverage = gold_estimates.reference_coverage(ADJUDICATED)
    # Three double-coded occurrences; occ-002's coders differ on every field.
    assert coverage["speaker_position"]["available"] == 3
    assert coverage["speaker_position"]["resolved"] == 2
    assert coverage["speaker_position"]["excluded"] == 1
    assert coverage["speaker_position"]["excluded_share"] == 0.333333
    scored = {row["field"]: row for row in gold_estimates.model_vs_human(ADJUDICATED, rows({}, {}, {}))}
    assert scored["speaker_position"]["double_coded"] == 3
    assert scored["speaker_position"]["excluded"] == 1
    assert scored["speaker_position"]["excluded_share"] == 0.333333
    assert gold_estimates.reference_coverage(annotations()) == {}


def test_the_two_coders_function_sets_are_compared_as_sets_not_as_strings() -> None:
    # The same judgement written in two orders. Compared as strings it left the
    # reference silently, while the model comparison had always used sets.
    coded = annotations(
        annotation("occ-000", "FM", function="accountability|commemoration"),
        annotation("occ-000", "JG", function="commemoration|accountability"),
    )
    model = rows({"function": "accountability|commemoration"})
    assert gold_estimates.function_jaccard(coded, model) == 1.0


def test_the_coders_multi_label_agreement_reports_alpha_and_the_label_table() -> None:
    coded = annotations(
        annotation("occ-000", "FM", function="commemoration"),
        annotation("occ-000", "JG", function="commemoration"),
        annotation("occ-001", "FM", function="accountability|commemoration"),
        annotation("occ-001", "JG", function="commemoration"),
    )
    block = gold_estimates.human_function_agreement(coded)
    assert block["n"] == 2
    assert block["jaccard"] == 0.75  # (1 + 1/2) / 2
    assert block["alpha_masi"] is not None
    assert {row["label"] for row in block["labels"]} == {
        "accountability",
        "commemoration",
    }
    empty = gold_estimates.human_function_agreement(annotations())
    assert (empty["n"], empty["alpha_masi"], empty["labels"]) == (0, None, [])

# --- How far the runs agree --------------------------------------------------


def second_run(*changes: dict[str, object]) -> list[dict[str, object]]:
    """Another run's rows, in the shape `lib.model_runs.read_rows` gives them.

    A list of dicts and not a frame, because that is what `15_usage.py` compares.
    Ids are assigned by position, as in :func:`rows`, so the two runs line up
    unless a test says otherwise.
    """
    return rows(*changes).to_dict(orient="records")


#: The ten paired judgements of LEFT and RIGHT, spelled in the codebook's speaker_position
#: vocabulary so that two runs can be written from them.
STANCE_OF = {"yes": "asserts", "no": "rejects"}


def against(shown: object, other: object) -> dict:
    return usage_comparison.contested_rows(shown, [("other", other)])


def test_a_field_is_contested_only_where_the_two_runs_label_it_differently() -> None:
    first = rows(*repeat(3, speaker_position="asserts"))
    second = second_run(
        {"speaker_position": "asserts"},
        {"speaker_position": "rejects"},
        {"speaker_position": "unclear"},
    )
    table = {row["field"]: row for row in usage_comparison.field_agreement(first, second)}
    assert table["speaker_position"]["n"] == 3
    assert table["speaker_position"]["contested"] == 2
    # The other three fields are identical in both runs and contest nothing.
    assert [table[field]["contested"] for field in ("verdict", "quotation", "referent")] == [
        0,
        0,
        0,
    ]


def test_the_multi_label_field_is_compared_as_a_set() -> None:
    # Order carries no meaning in `function`, so two spellings of one judgement
    # are not a disagreement; a strictly larger set is.
    first = rows({"function": "a|b"}, {"function": "a"})
    second = second_run({"function": "b|a"}, {"function": "a|b"})
    contested = against(first, second)
    assert contested["occ-000"] == ([], {})
    assert contested["occ-001"][0] == ["function"]
    # `function` carries no kappa, so it is absent from the per-field table and
    # reported as an overlap instead.
    assert [row["field"] for row in usage_comparison.field_agreement(first, second)] == list(
        agreement.SINGLE_LABEL_FIELDS
    )


def test_the_other_reading_is_carried_in_full_or_not_at_all() -> None:
    contested = against(rows({}, {}), second_run({"speaker_position": "rejects"}, {}))
    fields, alternatives = contested["occ-000"]
    assert fields == ["speaker_position"]
    # Every compared label, not only the contested one: a reader told an occurrence is
    # contested is being invited to read the other run's whole reading of it.
    assert alternatives == {
        "other": {
            "verdict": "true_positive",
            "quotation": "not_quoted",
            "concrete_case": "yes",
            "speaker_position": "rejects",
            "function": "accusation_or_qualification",
            "referent": "rwanda_1994",
        }
    }
    assert list(alternatives["other"]) == list(usage_comparison.COMPARED_FIELDS)
    # Agreement carries no alternative: an identical reading is not one.
    assert contested["occ-001"] == ([], {})


def test_the_overlap_is_what_both_runs_reached_and_nothing_else() -> None:
    first = rows({"occurrence_id": "a"}, {"occurrence_id": "b"})
    second = second_run({"occurrence_id": "b"}, {"occurrence_id": "c"})
    assert usage_comparison.overlap(first, second) == ["b"]
    contested = against(first, second)
    assert list(contested) == ["b"]
    assert usage_comparison.field_agreement(first, second)[0]["n"] == 1
    # An occurrence only one run reached is absent from the mapping rather than
    # present and agreeing, and the block says how many were compared.
    assert usage_comparison.contested_block(contested)["compared"] == 1


def test_a_refused_match_is_compared_rather_than_filtered_out() -> None:
    # One run called the match a false positive and the other a true positive.
    # The eligibility gate every other block is cut on would drop this row, and
    # it is the disagreement most worth reading.
    fields, alternatives = against(rows(false_positive()), second_run({}))["occ-000"]
    assert fields == list(usage_comparison.COMPARED_FIELDS)
    assert alternatives["other"]["verdict"] == "true_positive"
    # Nor is an evidence quotation nobody could locate a reason to drop a row.
    assert against(rows({"evidence_valid": False}), second_run({})) == {"occ-000": ([], {})}


def test_observed_and_kappa_are_the_statistics_the_two_coders_are_scored_by() -> None:
    first = rows(*[{"speaker_position": STANCE_OF[value]} for value in LEFT])
    second = second_run(*[{"speaker_position": STANCE_OF[value]} for value in RIGHT])
    table = {row["field"]: row for row in usage_comparison.field_agreement(first, second)}
    # p_o = 0.70 and kappa = 0.40, hand-computed above LEFT and RIGHT.
    assert (table["speaker_position"]["observed"], table["speaker_position"]["kappa"]) == (0.7, 0.4)
    assert table["speaker_position"]["contested"] == 3
    # One category on the verdict field: kappa is not defined there, and the
    # answer is the same one `human_agreement` gives from the same function.
    assert table["verdict"]["observed"] == 1.0
    assert table["verdict"]["kappa"] is None


def test_the_multi_label_overlap_is_reported_where_kappa_cannot_be() -> None:
    # {a} vs {a} -> 1, {a,b} vs {a} -> 1/2, {a} vs {c} -> 0; mean 0.5.
    first = rows({"function": "a"}, {"function": "a|b"}, {"function": "a"})
    second = second_run({"function": "a"}, {"function": "a"}, {"function": "c"})
    block = usage_comparison.pair_block(first, second)
    assert block["function_jaccard"] == 0.5
    assert block["function_contested"] == 2
    assert block["contested_any"] == 2


def test_a_pair_reads_the_same_from_either_side() -> None:
    """No run is the reference, so no figure may depend on which is named first."""
    first = rows(
        *repeat(20, referent="darfur"), *repeat(10, referent="gaza"), {"function": "a|b"}
    )
    second = second_run(
        *repeat(25, referent="darfur"), *repeat(5, referent="gaza"), {"function": "a"}
    )
    one, other = usage_comparison.pair_block(first, second), usage_comparison.pair_block(second, first)
    for key in ("overlap", "contested_any", "fields", "function_jaccard", "function_alpha_masi"):
        assert one[key] == other[key], key
    for left, right in zip(one["referents"], other["referents"], strict=True):
        assert (left["f1"], left["both"]) == (right["f1"], right["both"])
        assert (left["left"], left["right"]) == (right["right"], right["left"])


def test_a_self_hosted_model_block_publishes_and_requires_the_weights_revision() -> None:
    runtime = {
        "route": "openai-compatible-responses",
        "served_model": "Qwen/Qwen3.8-27B",
        "model_revision": "1" * 40,
        "vllm_version": "0.28.0",
        "environments": {"annotator": "locked+llm-client-overlay", "server": "vllm"},
    }
    manifest = {
        "model": "Qwen/Qwen3.8-27B",
        "runtime": runtime,
        "truncation_count": 2,
    }
    block = usage.model_block(manifest, "qwen-run", "f" * 64, rows({}), 7_747)
    assert block["runtime"] == runtime
    assert block["truncation_count"] == 2

    with pytest.raises(ValueError, match="model_revision"):
        usage.model_block(
            {**manifest, "runtime": {**runtime, "model_revision": ""}},
            "qwen-run",
            "f" * 64,
            rows({}),
            7_747,
        )


def test_an_ollama_self_hosted_run_is_accepted_with_model_digest() -> None:
    runtime = {
        "route": "ollama-responses",
        "served_model": "qwen4:35b",
        "model_digest": "a" * 64,
        "ollama_version": "0.14.0",
        "runner": "llama.cpp",
        "quantization": "Q4_K_M",
    }
    manifest = {"model": "qwen4:35b", "runtime": runtime}
    block = usage.model_block(manifest, "mac-run", "f" * 64, rows({}), 1)
    assert block["hosted"] is False
    assert block["runtime"] == runtime

    with pytest.raises(ValueError, match="model_revision"):
        usage.model_block(
            {**manifest, "runtime": {**runtime, "model_digest": ""}},
            "mac-run",
            "f" * 64,
            rows({}),
            1,
        )


def test_a_hosted_model_is_published_as_one_nobody_can_pin() -> None:
    """The provider keeps the weights, so there is no revision to require."""
    runtime = {"route": "mistral-chat-completions", "served_model": "mistral-5-0-flash"}
    manifest = {"model": "mistral-5-0-flash", "runtime": runtime}
    block = usage.model_block(manifest, "run", "f" * 64, rows({}), 1)
    assert (block["hosted"], block["label"]) == (True, "Mistral 5 Flash")
    assert usage.hosted({"model": "one of the first paid runs"})
    assert not usage.hosted({"runtime": {"route": "openai-compatible-responses"}})


def test_an_unlisted_model_is_named_by_the_last_part_of_its_id() -> None:
    assert model_runs.model_label("someone/New-Model-9B") == "New-Model-9B"


def test_one_published_run_leaves_the_agreement_block_in_its_empty_state() -> None:
    alone = usage_comparison.agreement_block([("only", rows({}, {}))])
    several = usage_comparison.agreement_block([("a", rows({})), ("b", rows({}))])
    # One builder, so the two states cannot drift apart: a consumer reads the
    # same keys however many models are published.
    assert list(alone) == list(several)
    assert (alone["state"], several["state"]) == ("none", "computed")
    assert alone["pairs"] == alone["retest"] == alone["consensus"]["fields"] == []
    # Two runs are a pair and not a consensus.
    assert (len(several["pairs"]), several["consensus"]["state"]) == (1, "none")


def test_a_carried_row_is_not_a_second_answer() -> None:
    """The site once reported Qwen agreeing with itself on 99% of 5,218 passages,
    of which 5,155 were the first run's own rows, copied."""
    earlier = second_run(*repeat(6, annotated_at="2026-09-08", rationale="r"))
    later = [dict(row) for row in earlier]
    for row in later[:2]:
        row["annotated_at"] = "2026-11-02"
    later[1]["speaker_position"] = "rejects"
    fresh, copies = usage_comparison.asked_again(later, earlier)
    assert ([row["occurrence_id"] for row in fresh], copies) == (["occ-000", "occ-001"], 4)

    withheld = usage_comparison.retest_row(later, earlier, run_id="new", retest_run_id="old")
    assert (withheld["asked_again"], withheld["carried"], withheld["identical"]) == (2, 4, 1)
    assert (withheld["sufficient"], withheld["fields"]) == (False, [])
    shown = usage_comparison.retest_row(
        later, earlier, run_id="new", retest_run_id="old", minimum=2
    )
    position = next(row for row in shown["fields"] if row["field"] == "speaker_position")
    assert (position["n"], position["observed"]) == (2, 0.5)


def test_every_run_is_scored_against_the_same_human_reference() -> None:
    # occ-000's reference is `uncertain` and occ-001's is `true_positive`; the
    # second run says `uncertain` to both, so one of two is right.
    first = rows({}, {})
    second = rows(
        *repeat(2, verdict="uncertain", quotation="unclear", speaker_position="unclear",
                function="unclear", referent="unclear")
    )
    block = gold_estimates.gold_block(
        ADJUDICATED,
        first,
        sample_size=200,
        unique_occurrences=2,
        runs=[("first", first), ("second", second)],
    )
    assert [score["run_id"] for score in block["model_scores"]] == ["first", "second"]
    for score in block["model_scores"]:
        verdict = next(row for row in score["fields"] if row["field"] == "verdict")
        assert (verdict["n"], verdict["accuracy"]) == (2, 0.5)


# --- Refusals ---------------------------------------------------------------

ENUMERATED = {"occ-000": "digest-a", "occ-001": "digest-b"}


def test_a_row_naming_an_occurrence_the_corpus_does_not_have_is_refused() -> None:
    problems = usage_refusals.row_problems(
        [{"occurrence_id": "occ-999", "source_sha256": "digest-a"}], ENUMERATED
    )
    assert len(problems) == 1
    assert "does not have" in problems[0]


def test_a_row_whose_body_digest_has_moved_is_refused() -> None:
    problems = usage_refusals.row_problems(
        [{"occurrence_id": "occ-000", "source_sha256": "digest-moved"}], ENUMERATED
    )
    assert len(problems) == 1
    assert "was annotated against body" in problems[0]


def test_the_same_occurrence_annotated_twice_is_refused() -> None:
    row = {"occurrence_id": "occ-000", "source_sha256": "digest-a"}
    problems = usage_refusals.row_problems([row, dict(row)], ENUMERATED)
    assert len(problems) == 1
    assert "more than once" in problems[0]


def test_rows_that_agree_with_the_enumeration_raise_nothing() -> None:
    assert usage_refusals.row_problems(
        [
            {"occurrence_id": "occ-000", "source_sha256": "digest-a"},
            {"occurrence_id": "occ-001", "source_sha256": "digest-b"},
        ],
        ENUMERATED,
    ) == []


def test_the_aggregation_refuses_a_frame_that_is_missing_a_column() -> None:
    frame = rows({}).drop(columns=["evidence_valid"])
    with pytest.raises(KeyError, match="evidence_valid"):
        usage.actor_rows(frame)


# --- The lexicon a run was made against -------------------------------------


def lexicon_at(version: int, pattern_since: int) -> lexicon.Lexicon:
    """A lexicon holding the one term `15_usage.py` aggregates."""
    pattern = r"\bgenocid\w*"
    return lexicon.Lexicon(
        version=version,
        updated="2026-09-01",
        terms={
            usage_refusals.TERM: lexicon.Term(
                name=usage_refusals.TERM,
                pattern=pattern,
                tier="core",
                register="core",
                pattern_since=pattern_since,
                examples=("genocide",),
                prefilters=("genocid",),
                regex=re.compile(pattern, re.IGNORECASE),
            )
        },
    )


def run_at(version: str) -> tuple[dict[str, object], list[dict]]:
    return {"lexicon_version": version}, [{"lexicon_version": version}]


def test_a_run_survives_a_bump_that_did_not_touch_its_term() -> None:
    """The whole point of `pattern_since`: v3 moved other terms, `genocide`
    enumerates what it did at v2, and the committed run is still about this
    corpus. Refusing it would force a paid re-run for nothing."""
    manifest, rows_ = run_at("2")
    usage_refusals.refuse_stale_lexicon(manifest, rows_, lexicon_at(3, pattern_since=2))


def test_a_run_older_than_the_terms_pattern_is_refused() -> None:
    manifest, rows_ = run_at("1")
    with pytest.raises(SystemExit):
        usage_refusals.refuse_stale_lexicon(manifest, rows_, lexicon_at(3, pattern_since=2))


def test_a_run_newer_than_the_lexicon_is_refused() -> None:
    """A run cannot have been coded against a lexicon this repository does not
    have; the checkout is behind the run, not the other way round."""
    manifest, rows_ = run_at("4")
    with pytest.raises(SystemExit):
        usage_refusals.refuse_stale_lexicon(manifest, rows_, lexicon_at(3, pattern_since=2))


def test_a_run_with_no_recorded_lexicon_version_is_refused() -> None:
    with pytest.raises(SystemExit):
        usage_refusals.refuse_stale_lexicon({}, [], lexicon_at(3, pattern_since=2))


def test_rows_are_checked_even_when_the_manifest_is_compatible() -> None:
    """The manifest is written once at the end of a run; the rows arrive as the
    run goes."""
    with pytest.raises(SystemExit):
        usage_refusals.refuse_stale_lexicon(
            {"lexicon_version": "2"},
            [{"lexicon_version": "2"}, {"lexicon_version": "1"}],
            lexicon_at(3, pattern_since=2),
        )


def test_a_matrix_cell_says_how_much_of_itself_a_second_instrument_disputes() -> None:
    frame = rows({}, {}, {})
    identifiers = frame["occurrence_id"].tolist()
    cells = usage.matrix_rows(
        frame, ["Rwanda"], ["rwanda_1994"], frozenset(identifiers[:2])
    )
    assert [(cell["count"], cell["contested"]) for cell in cells] == [(3, 2)]
    # No comparison run writes a zero on every cell, which is not agreement and
    # is why the block's own state says which it is.
    assert usage.matrix_rows(frame, ["Rwanda"], ["rwanda_1994"])[0]["contested"] == 0


def test_a_referent_is_rated_only_where_both_runs_used_it_enough() -> None:
    first = second_run(*({"referent": "rwanda_1994"},) * 25, *({"referent": "gaza"},) * 19)
    second = second_run(*({"referent": "rwanda_1994"},) * 24, *({"referent": "gaza"},) * 20)
    table = {row["referent"]: row for row in usage_comparison.referent_agreement(first, second)}
    # 24 both, 25 and 24 placed: 48 / 49.
    assert table["rwanda_1994"]["f1"] == pytest.approx(48 / 49, abs=1e-6)
    # One run placed nineteen on `gaza`: counted, never rated.
    assert (table["gaza"]["left"], table["gaza"]["right"], table["gaza"]["both"]) == (19, 20, 19)
    assert table["gaza"]["f1"] is None
    assert usage_comparison.referent_agreement([], []) == []


def test_rejections_are_counted_by_speech_as_well_as_by_occurrence() -> None:
    """One speech that rejects the word nine times is one act and not nine."""
    frame = rows(
        *repeat(9, speaker_position="rejects", filename="one.txt"),
        {"speaker_position": "rejects", "filename": "two.txt"},
        {"filename": "two.txt"},
        {"filename": "three.txt"},
    )
    row = usage.position_rows(frame, ["Rwanda"])[0]
    assert row["positions"]["rejects"] == 10
    assert (row["speeches"], row["rejecting_speeches"]) == (3, 2)


def test_the_gold_frames_are_reported_apart_and_only_one_is_weighted() -> None:
    candidates = pd.DataFrame(
        {
            "occurrence_id": ["occ-000", "occ-000", "occ-001", "occ-002"],
            "sampling_frame": ["probability", "disagreement", "coverage", "disagreement"],
        }
    )
    coded = annotations(annotation("occ-000", "FM"), annotation("occ-002", "FM"))
    table = {row["frame"]: row for row in gold_estimates.frame_rows(candidates, coded)}
    assert table["probability"]["weighted"] is True
    assert table["coverage"]["weighted"] is False
    assert table["disagreement"]["weighted"] is False
    assert (table["disagreement"]["rows"], table["disagreement"]["coded"]) == (2, 2)
    assert (table["probability"]["rows"], table["probability"]["coded"]) == (1, 1)
    assert gold_estimates.frame_rows(pd.DataFrame(), coded) == []


def test_the_gold_block_carries_the_frames_and_the_function_agreement() -> None:
    candidates = pd.DataFrame(
        {"occurrence_id": ["occ-000"], "sampling_frame": ["probability"]}
    )
    block = gold_estimates.gold_block(
        annotations(
            annotation("occ-000", "FM", function="accountability|commemoration"),
            annotation("occ-000", "JG", function="commemoration|accountability"),
        ),
        rows({"occurrence_id": "occ-000"}),
        sample_size=1,
        unique_occurrences=1,
        candidates=candidates,
    )
    assert [row["frame"] for row in block["frames"]] == ["probability"]
    # The same judgement in two orders is agreement, and alpha has no
    # disagreement left to explain.
    assert block["human_function"]["n"] == 1
    assert block["human_function"]["jaccard"] == 1.0
    # Absent candidates leaves the list empty rather than guessing at frames.
    assert gold_estimates.gold_block(
        annotations(), rows(), sample_size=1, unique_occurrences=1
    )["frames"] == []


# --- The prompt is versioned the same way ------------------------------------

RUNS = ROOT / "model_annotations" / "genocide" / "runs"


def prompt_library_at(tmp_path: Path, monkeypatch) -> Path:
    """This repository's real v1 prompt, archived under a synthetic v2.

    The v1 bytes are the committed file's own, copied rather than invented,
    because what is being asserted is that the four *paid* runs resolve — and a
    fixture prompt would assert nothing about them. The v2 file is synthetic
    for the opposite reason: no v2 run has been bought, and inventing its
    numbers is what this whole layer refuses to do. Its wording is irrelevant;
    only its digest is under test.
    """
    directory = tmp_path / "genocide"
    (directory / prompts.ARCHIVE).mkdir(parents=True)
    real = prompts.load_prompt_library(ROOT / "model_annotations" / "genocide" / "PROMPT.md")
    v1 = next(pack for pack in real.packs if pack.version == 1)
    later = max(pack.version for pack in real.packs) + 1
    (directory / prompts.ARCHIVE / "v1.md").write_text(v1.text, encoding="utf-8", newline="")
    (directory / "PROMPT.md").write_text(
        v1.text.replace("version: 1", f"version: {later}", 1),
        encoding="utf-8",
        newline="",
    )
    monkeypatch.setattr(usage_refusals, "PROMPT", directory / "PROMPT.md")
    return directory / "PROMPT.md"


def test_the_paid_runs_and_a_v2_run_are_read_through_one_library(
    tmp_path: Path, monkeypatch
) -> None:
    """The constraint the archive exists for, stated as an assertion.

    The four August runs record the same prompt digest and `prompt_version: 1`.
    Before the archive, editing `PROMPT.md` made all four un-aggregatable at
    once and took `/usage` down with them. Here the file has been edited — it
    is v2 — and the four still resolve, to the v1 text they were made with,
    while a run made with the new bytes resolves to the new text. Both readings
    come out of one library in one process, which is what "side by side" means:
    not that two prompts may be compared, which `refuse_other_prompt` still
    forbids, but that revising the instrument no longer orphans what was bought
    under the old one.
    """
    current = prompt_library_at(tmp_path, monkeypatch)
    library = prompts.load_prompt_library(current)
    v1_text = next(pack for pack in library.packs if pack.version == 1).text
    later_text = library.current.text
    assert v1_text != later_text

    manifests = [
        json.loads(path.read_text(encoding="utf-8"))
        for path in sorted(RUNS.glob("2026-08-*/manifest.json"))
    ]
    assert len(manifests) == 4, "the four committed runs of 30 and 31 August 2026"
    for manifest in manifests:
        resolved = usage_refusals.resolve_prompt(manifest)
        assert resolved.version == 1
        assert resolved.text == v1_text
        assert resolved.name == "prompts/v1.md"

    synthetic = {
        "prompt_version": library.current.version,
        "prompt_sha256": library.current.sha256,
    }
    resolved = usage_refusals.resolve_prompt(synthetic)
    assert resolved.version == library.current.version >= 2
    assert resolved.text == later_text
    assert resolved.name == "PROMPT.md"


def test_a_prompt_this_checkout_does_not_hold_is_refused_loudly(
    tmp_path: Path, monkeypatch
) -> None:
    """The one failure left. It has to name every digest the checkout does hold,
    because the reader's next move is to find the file that is missing."""
    prompt_library_at(tmp_path, monkeypatch)
    with pytest.raises(console.Refusal) as refused:
        usage_refusals.resolve_prompt({"prompt_version": 3, "prompt_sha256": "b" * 64})
    assert "does not hold" in refused.value.message
    assert any("prompts/v1.md" in problem for problem in refused.value.problems)


def test_a_version_line_the_bytes_contradict_is_a_provenance_failure(
    tmp_path: Path, monkeypatch
) -> None:
    """The digest is what was measured; the version line is a claim about it."""
    current = prompt_library_at(tmp_path, monkeypatch)
    with pytest.raises(SystemExit):
        usage_refusals.resolve_prompt(
            {"prompt_version": 1, "prompt_sha256": prompts.prompt_sha256(current)}
        )


# --- The referent list is versioned the same way -----------------------------


def referents_at(tmp_path: Path) -> audit.ReferentList:
    """A two-version list with one rename and one retirement without a successor."""
    path = tmp_path / "referents.csv"
    path.write_text(
        "id,label,description,kind,iso3,years,since,retired_in,superseded_by\n"
        "other,Other,Known,reserved,,,1,,\n"
        "unclear,Unclear,Unknown,reserved,,,1,,\n"
        "not_applicable,N/A,False positive,reserved,,,1,,\n"
        "rwanda_1994,Rwanda 1994,Was,case,RWA,1994,1,2,rwanda\n"
        "rwanda,Rwanda,Is,case,RWA,1994,2,,\n"
        "syria,Syria,New at v2,case,SYR,2011-,2,,\n"
        "hypothetical_future,Prospective,Retired with no successor,meta,,,1,2,\n",
        encoding="utf-8",
    )
    return audit.read_referent_list(path)


def test_a_v1_run_using_a_renamed_referent_is_read_rather_than_refused(tmp_path) -> None:
    """The constraint the version scheme exists for.

    Both paid runs recorded `rwanda_1994` and neither recorded a list version.
    Refusing them would make renaming a case impossible, which is the break the
    review asked for and the author declined elsewhere in the same session.
    """
    referents = referents_at(tmp_path)
    rows = [{"referent": "rwanda_1994"}, {"referent": "hypothetical_future"}]
    assert usage_refusals.refuse_stale_referents({}, rows, referents) == 1
    assert [row["referent"] for row in usage_refusals.resolve_referents(rows, referents)] == [
        "rwanda",
        "hypothetical_future",
    ]


def test_a_run_that_used_a_referent_its_list_did_not_hold_yet_is_refused(tmp_path) -> None:
    referents = referents_at(tmp_path)
    with pytest.raises(SystemExit):
        usage_refusals.refuse_stale_referents(
            {"referents_version": "1"}, [{"referent": "syria"}], referents
        )


def test_a_run_that_used_a_referent_already_retired_is_refused(tmp_path) -> None:
    """It was never rendered into that run's prompt, so the run and the manifest
    disagree about which list the model was shown."""
    referents = referents_at(tmp_path)
    with pytest.raises(SystemExit):
        usage_refusals.refuse_stale_referents(
            {"referents_version": "2"}, [{"referent": "rwanda_1994"}], referents
        )


def test_a_run_newer_than_the_referent_list_is_refused(tmp_path) -> None:
    referents = referents_at(tmp_path)
    with pytest.raises(SystemExit):
        usage_refusals.refuse_stale_referents(
            {"referents_version": "3"}, [{"referent": "rwanda"}], referents
        )


def test_referent_rows_are_checked_at_their_own_recorded_version(tmp_path) -> None:
    """A row's version wins over the manifest's, for the reason the lexicon's
    row-level check exists: the manifest is written once at the end."""
    referents = referents_at(tmp_path)
    with pytest.raises(SystemExit):
        usage_refusals.refuse_stale_referents(
            {"referents_version": "2"},
            [
                {"referent": "syria", "referents_version": "2"},
                {"referent": "syria", "referents_version": "1"},
            ],
            referents,
        )


def test_two_runs_on_either_side_of_a_rename_are_counted_in_one_column(tmp_path) -> None:
    """What L8's second opinion needs: `rwanda_1994` against `rwanda` is a
    rename, not a disagreement between two instruments."""
    referents = referents_at(tmp_path)
    published = usage_refusals.resolve_referents([{"referent": "rwanda_1994"}], referents)
    comparison = usage_refusals.resolve_referents([{"referent": "rwanda"}], referents)
    assert published[0]["referent"] == comparison[0]["referent"] == "rwanda"


# --- Weighted to the corpus, and corrected by the gold sample ------------------


def coded(occurrence: str, **labels: str) -> list[dict[str, object]]:
    """Two coders agreeing on every single-label field of one occurrence."""
    base = dict.fromkeys(schema.ANNOTATION_FIELDS, "")
    row = {**base, "occurrence_id": occurrence, "verdict": "true_positive",
           "concrete_case": "yes", "speaker_position": "asserts", **labels}
    return [{**row, "coder": coder} for coder in gold_estimates.CODERS]


def test_the_hajek_mean_weights_by_inverse_probability() -> None:
    import numpy as np

    mean, error = gold_estimates._hajek(np.array([1.0, 0.0]), np.array([0.5, 0.25]))
    # weights 2 and 4: (2 * 1 + 4 * 0) / 6
    assert mean == pytest.approx(1 / 3)
    assert error > 0


def test_a_corrected_share_removes_a_bias_the_gold_sample_measures() -> None:
    """The model calls 30 of 100 occurrences `rejects`; the coders, reading an
    equal-probability sample of 40, find half of those are `asserts`. The
    corrected share moves to where the coders put it."""
    model = pd.DataFrame(
        {
            "occurrence_id": [f"o{i}" for i in range(100)],
            "speaker_position": ["rejects"] * 30 + ["asserts"] * 70,
            "concrete_case": ["yes"] * 100,
        }
    )
    sample = [f"o{i}" for i in range(0, 100, 5)] + [f"o{i}" for i in range(1, 100, 5)]
    annotations = pd.DataFrame(
        [
            row
            for occurrence in sample
            for row in coded(
                occurrence,
                speaker_position=(
                    "rejects" if int(occurrence[1:]) < 30 and int(occurrence[1:]) % 2 == 0
                    else "asserts"
                ),
            )
        ]
    )
    design = pd.DataFrame({"occurrence_id": model["occurrence_id"], "pi_union": 0.4})
    shares = {block["field"]: block for block in gold_estimates.corrected_shares(annotations, model, design)}
    position = {row["category"]: row for row in shares["speaker_position"]["categories"]}
    assert shares["speaker_position"]["state"] == "computed"
    assert position["rejects"]["model_share"] == pytest.approx(0.30)
    assert position["rejects"]["corrected_share"] == pytest.approx(0.15, abs=0.03)
    assert position["rejects"]["low"] < position["rejects"]["corrected_share"] < position["rejects"]["high"]


def test_weights_follow_the_frames_coded_so_far() -> None:
    """Only the probability frame is coded: every unit weighs the same.

    `o0`-`o9` were drawn by the probability frame at 0.1; `o5`-`o9` also by a
    purposive frame at 0.9, whose other two draws nobody has coded yet. Under
    `pi_union` those five would weigh about nine times less than the others
    although the coded set holds them at exactly the probability frame's rate.
    That they are also the purposive frame's draws does not make that frame
    partly coded in any random sense, so it is left out until it is done.
    """
    identifiers = [f"o{i}" for i in range(10)]
    design = pd.DataFrame(
        {
            "occurrence_id": identifiers,
            "pi_probability": 0.1,
            "pi_model_strata": [0.0] * 5 + [0.9] * 5,
            "pi_union": [0.1] * 5 + [1 - 0.9 * 0.1] * 5,
        }
    )
    candidates = pd.DataFrame(
        {
            "occurrence_id": identifiers + identifiers[5:] + ["x1", "x2"],
            "sampling_frame": ["probability"] * 10 + ["model_strata"] * 7,
        }
    )
    only_probability = gold_estimates.effective_inclusion(design, candidates, identifiers)
    assert only_probability["pi"].tolist() == pytest.approx([0.1] * 10)
    assert only_probability["in_scope"].all()
    # A unit coded only from the unfinished frame waits for it.
    early = gold_estimates.effective_inclusion(design, candidates, [*identifiers, "x1"])
    assert early["pi"].tolist() == pytest.approx([0.1] * 10)
    # Every frame coded: the union probability again.
    everything = gold_estimates.effective_inclusion(design, candidates, [*identifiers, "x1", "x2"])
    assert everything["pi"].tolist() == pytest.approx(design["pi_union"].tolist())
    # Without the candidates the frames cannot be told apart.
    unknown = gold_estimates.effective_inclusion(design, None, identifiers)
    assert unknown["pi"].tolist() == pytest.approx(design["pi_union"].tolist())


def test_a_design_missing_a_frame_the_candidates_name_is_refused() -> None:
    design = pd.DataFrame({"occurrence_id": ["o1"], "pi_probability": [0.1], "pi_union": [0.1]})
    candidates = pd.DataFrame({"occurrence_id": ["o1"], "sampling_frame": ["coverage"]})
    with pytest.raises(ValueError, match="pi_coverage"):
        gold_estimates.effective_inclusion(design, candidates, ["o1"])


def test_a_corrected_share_counts_only_eligible_occurrences() -> None:
    """False positives and unlocated evidence are not in the figures' population,
    so they are not in the model share the correction starts from."""
    model = pd.DataFrame(
        {
            "occurrence_id": [f"o{i}" for i in range(100)],
            "speaker_position": ["rejects"] * 30 + ["asserts"] * 70,
            "concrete_case": ["yes"] * 100,
            "verdict": ["false_positive"] * 20 + ["true_positive"] * 80,
            "evidence_valid": [True] * 90 + [False] * 10,
        }
    )
    sample = [f"o{i}" for i in range(20, 90)]
    annotations = pd.DataFrame(
        [
            row
            for occurrence in sample
            for row in coded(
                occurrence,
                speaker_position="rejects" if int(occurrence[1:]) < 30 else "asserts",
            )
        ]
    )
    design = pd.DataFrame({"occurrence_id": model["occurrence_id"], "pi_union": 0.7})
    shares = {
        block["field"]: block for block in gold_estimates.corrected_shares(annotations, model, design)
    }
    block = shares["speaker_position"]
    assert block["occurrences"] == 70
    rejects = next(row for row in block["categories"] if row["category"] == "rejects")
    # 10 of the 70 eligible are `rejects`; the coders agree, so nothing moves.
    assert rejects["model_share"] == pytest.approx(10 / 70)
    assert rejects["corrected_share"] == pytest.approx(10 / 70)
    # A partial sample (pi = 0.7 < 1) with zero observed discrepancy carries a
    # finite-population-corrected Wilson uncertainty bound rather than a
    # degenerate zero-width Wald interval.
    assert 0.0 <= rejects["low"] < rejects["corrected_share"] < rejects["high"] <= 1.0
    # Under a full census (pi = 1.0), finite-population sampling error is truly 0.
    census = pd.DataFrame({"occurrence_id": model["occurrence_id"], "pi_union": 1.0})
    census_shares = {
        b["field"]: b for b in gold_estimates.corrected_shares(annotations, model, census)
    }
    census_rejects = next(
        row for row in census_shares["speaker_position"]["categories"] if row["category"] == "rejects"
    )
    assert census_rejects["low"] == census_rejects["high"] == pytest.approx(10 / 70)


def test_an_unadjudicated_disagreement_holds_the_weighted_figures() -> None:
    model = pd.DataFrame(
        {
            "occurrence_id": [f"o{i:02d}" for i in range(40)],
            "speaker_position": ["asserts"] * 40,
            "concrete_case": ["yes"] * 40,
        }
    )
    records = [row for i in range(40) for row in coded(f"o{i:02d}")]
    records[1] = {**records[1], "speaker_position": "rejects"}  # JG on o00
    design = pd.DataFrame({"occurrence_id": model["occurrence_id"], "pi_union": 0.5})
    annotations = pd.DataFrame(records)
    assert gold_estimates.pending_adjudication(annotations, "speaker_position") == 1
    held = {row["field"]: row for row in gold_estimates.weighted_accuracy(annotations, model, design)}
    assert held["speaker_position"]["state"] == "waiting"
    assert held["concrete_case"]["state"] == "computed"
    adjudicated = pd.DataFrame(
        [*records, {**records[0], "coder": gold_estimates.ADJUDICATOR}]
    )
    assert gold_estimates.pending_adjudication(adjudicated, "speaker_position") == 0
    resolved = {
        row["field"]: row for row in gold_estimates.weighted_accuracy(adjudicated, model, design)
    }
    assert resolved["speaker_position"]["state"] == "computed"


def test_too_few_coded_units_leave_the_blocks_waiting() -> None:
    model = pd.DataFrame(
        {"occurrence_id": ["o1"], "speaker_position": ["asserts"], "concrete_case": ["yes"]}
    )
    annotations = pd.DataFrame(coded("o1"))
    design = pd.DataFrame({"occurrence_id": ["o1"], "pi_union": [0.1]})
    assert all(block["state"] == "waiting" for block in gold_estimates.corrected_shares(annotations, model, design))
    assert all(row["state"] == "waiting" for row in gold_estimates.weighted_accuracy(annotations, model, design))


# --- Without the passages read before coding ---------------------------------


def prior_review_fixture() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, set[str]]:
    """Forty occurrences coded by both coders at one inclusion probability.

    The model calls every one of them `asserts`. The coders agree on `asserts`
    for the thirty-two that were not reviewed before coding; on the eight that
    were, they code `rejects`, and on two of those eight JG writes `asserts`.
    So the model is right on 32 of 40 coded occurrences and on 32 of 32 once
    the reviewed ones are set aside, and the coders disagree only inside them.
    """
    identifiers = [f"o{number:02d}" for number in range(40)]
    reviewed = set(identifiers[:8])
    records = []
    for number, occurrence in enumerate(identifiers):
        position = "rejects" if occurrence in reviewed else "asserts"
        for row in coded(occurrence, speaker_position=position):
            if number < 2 and row["coder"] == "JG":
                row = {**row, "speaker_position": "asserts"}
            records.append(row)
    model = pd.DataFrame(
        {
            "occurrence_id": identifiers,
            "speaker_position": ["asserts"] * 40,
            "concrete_case": ["yes"] * 40,
        }
    )
    design = pd.DataFrame({"occurrence_id": identifiers, "pi_union": 0.5})
    return pd.DataFrame(records), model, design, reviewed


def test_every_gold_figure_is_reported_again_without_the_reviewed_passages() -> None:
    annotations, model, design, reviewed = prior_review_fixture()
    split = gold_estimates.without_prior_review(
        annotations, model, reviewed=reviewed, runs=[("run", model)], design=design
    )
    every = gold_estimates.gold_block(
        annotations,
        model,
        sample_size=40,
        unique_occurrences=40,
        runs=[("run", model)],
        design=design,
    )
    (all_scores,), (scores,) = every["model_scores"], split["model_scores"]
    assert (split["reviewed"], split["coded"], split["flagged_coded"]) == (8, 40, 8)

    def position(block: list[dict[str, object]]) -> dict[str, object]:
        return next(row for row in block if row["field"] == "speaker_position")

    # The coders: 38 of 40 agree over every coded occurrence, all 32 without.
    assert position(every["human_agreement"])["observed"] == pytest.approx(38 / 40)
    assert position(split["human_agreement"])["n"] == 32
    assert position(split["human_agreement"])["observed"] == 1.0
    # The model against the reference: the two disputed occurrences have none,
    # so it is scored on 38 with 32 right, and on 32 with all right.
    assert position(all_scores["fields"])["accuracy"] == pytest.approx(32 / 38)
    assert position(scores["fields"])["accuracy"] == 1.0
    # Over every coded occurrence two disagreements wait for adjudication, so
    # the weighted figure waits too rather than scoring the easy 38.
    assert position(all_scores["weighted_accuracy"])["state"] == "waiting"
    assert position(all_scores["weighted_accuracy"])["pending_adjudication"] == 2
    # Weighted to the corpus at one probability, the Hajek mean is the plain one.
    assert position(scores["weighted_accuracy"])["estimate"] == 1.0
    assert position(scores["weighted_accuracy"])["units"] == 32
    shares = {block["field"]: block for block in split["corrected_shares"]}
    assert shares["speaker_position"]["state"] == "computed"


def test_the_split_is_the_gold_block_over_the_rows_left() -> None:
    """Not a second computation: the same functions over fewer rows."""
    annotations, model, design, reviewed = prior_review_fixture()
    split = gold_estimates.without_prior_review(
        annotations, model, reviewed=reviewed, runs=[("run", model)], design=design
    )
    kept = gold_estimates.without(annotations, reviewed)
    block = gold_estimates.gold_block(
        kept, model, sample_size=32, unique_occurrences=32, runs=[("run", model)], design=design
    )
    for name in gold_estimates.PRIOR_REVIEW_FIGURES:
        assert split[name] == block[name], name


def test_without_prior_review_keeps_frames_weighted_when_candidates_are_passed() -> None:
    annotations_df, model, design, reviewed = prior_review_fixture()
    design = design.assign(pi_probability=0.5)
    candidates = pd.DataFrame(
        {"occurrence_id": design["occurrence_id"], "sampling_frame": "probability"}
    )
    split = gold_estimates.without_prior_review(
        annotations_df,
        model,
        reviewed=reviewed,
        runs=[("run", model)],
        design=design,
        candidates=candidates,
    )
    position = next(
        row for row in split["model_scores"][0]["weighted_accuracy"] if row["field"] == "speaker_position"
    )
    assert position["state"] == "computed"
    assert position["units"] == 32
    assert position["estimate"] == 1.0
    shares = {block["field"]: block for block in split["corrected_shares"]}
    assert shares["speaker_position"]["state"] == "computed"
    assert shares["speaker_position"]["units"] == 32


def test_pending_adjudication_in_incomplete_frame_does_not_block_completed_frame() -> None:
    ids = [f"o{i:02d}" for i in range(40)]
    model = pd.DataFrame(
        {
            "occurrence_id": [*ids, "cov0", "cov1"],
            "verdict": "true_positive",
            "evidence_valid": True,
            "speaker_position": "asserts",
            "concrete_case": "yes",
        }
    )
    records = [row for oid in ids for row in coded(oid)]
    # One double-coded disagreement inside an incomplete coverage frame (cov1 uncoded).
    cov_rows = coded("cov0")
    cov_rows[1] = {**cov_rows[1], "speaker_position": "rejects"}
    annotations_df = pd.DataFrame([*records, *cov_rows])
    candidates = pd.DataFrame(
        {
            "occurrence_id": [*ids, "cov0", "cov1"],
            "sampling_frame": [*["probability"] * 40, "coverage", "coverage"],
        }
    )
    design = pd.DataFrame(
        {
            "occurrence_id": [*ids, "cov0", "cov1"],
            # Probability frame spans the entire population (every unit has pi > 0),
            # while cov0/cov1 were drawn only into the incomplete coverage frame.
            "pi_probability": [0.5] * 42,
            "pi_coverage": [*[0.0] * 40, 1.0, 1.0],
            "pi_union": [*[0.5] * 40, 1.0, 1.0],
        }
    )
    wa = {
        row["field"]: row
        for row in gold_estimates.weighted_accuracy(annotations_df, model, design, candidates)
    }
    assert wa["speaker_position"]["state"] == "computed"
    assert wa["speaker_position"]["pending_adjudication"] == 0
    assert wa["speaker_position"]["units"] == 40
    cs = {
        row["field"]: row
        for row in gold_estimates.corrected_shares(annotations_df, model, design, candidates)
    }
    assert cs["speaker_position"]["state"] == "computed"
    assert cs["speaker_position"]["pending_adjudication"] == 0


def test_purposive_frame_alone_waits_for_population_positivity() -> None:
    """Completing only a purposive frame whose support leaves part of the corpus
    at pi == 0 must not publish corpus-wide weighted accuracy or corrected shares."""
    ids = [f"o{i:02d}" for i in range(40)]
    extra = [f"u{i:02d}" for i in range(40)]
    model = pd.DataFrame(
        {
            "occurrence_id": [*ids, *extra],
            "verdict": "true_positive",
            "evidence_valid": True,
            "speaker_position": "asserts",
            "concrete_case": "yes",
        }
    )
    annotations_df = pd.DataFrame([row for oid in ids for row in coded(oid)])
    candidates = pd.DataFrame(
        {
            "occurrence_id": [*ids, "u00"],
            "sampling_frame": [*["model_strata"] * 40, "probability"],
        }
    )
    design = pd.DataFrame(
        {
            "occurrence_id": [*ids, *extra],
            "pi_probability": [0.1] * 80,
            "pi_model_strata": [*[0.8] * 40, *[0.0] * 40],
            "pi_union": [*[0.82] * 40, *[0.1] * 40],
        }
    )
    wa = {
        row["field"]: row
        for row in gold_estimates.weighted_accuracy(annotations_df, model, design, candidates)
    }
    cs = {
        row["field"]: row
        for row in gold_estimates.corrected_shares(annotations_df, model, design, candidates)
    }
    assert wa["speaker_position"]["state"] == "waiting"
    assert cs["speaker_position"]["state"] == "waiting"


def test_nothing_coded_leaves_the_split_empty() -> None:
    split = gold_estimates.without_prior_review(
        annotations(), rows(), reviewed={"occ-000"}
    )
    assert (split["coded"], split["flagged_coded"]) == (0, 0)
    assert split["human_agreement"] == split["model_scores"] == split["corrected_shares"] == []


def test_coverage_inclusion_matches_what_the_sampler_records() -> None:
    frame = pd.DataFrame(
        {
            "occurrence_id": [f"o{i}" for i in range(30)],
            "term": "genocide",
            "period": ["1990s"] * 20 + ["2000s"] * 10,
            "filename": [f"f{i}" for i in range(30)],
            "start": range(30),
        }
    )
    drawn = sampling.coverage_sample(frame, 8, 5)
    everyone = sampling.coverage_inclusion(frame, 8).set_axis(frame["occurrence_id"])
    for row in drawn.itertuples():
        assert everyone[row.occurrence_id] == pytest.approx(row.inclusion_probability)


def test_the_union_of_independent_frames() -> None:
    first, second = pd.Series([0.5, 0.0]), pd.Series([0.5, 0.2])
    assert sampling.union_inclusion(first, second).tolist() == pytest.approx([0.75, 0.2])


def test_a_delegation_is_exposed_from_the_first_debate_that_named_the_case() -> None:
    """The risk set counts who sat in a debate naming the case, whatever they said."""
    frame = rows(
        {"filename": "a.txt", "date": "1994-05-01", "country_org": "Rwanda", "referent": "rwanda_1994"},
        {"filename": "c.txt", "date": "1995-01-01", "country_org": "Rwanda", "referent": "gaza"},
    )
    speeches = pd.DataFrame(
        {
            "filename": ["a.txt", "b.txt", "c.txt", "d.txt"],
            "meeting_symbol": ["S/PV.1", "S/PV.1", "S/PV.2", "S/PV.3"],
            "country_org": ["Rwanda", "Chad", "Rwanda", "Chad"],
            "date": ["1994-05-01", "1994-05-01", "1995-01-01", "1996-01-01"],
        }
    )
    exposed = usage.exposure_rows(frame, speeches)
    assert exposed["rwanda_1994"] == [
        {"actor": "Chad", "date": "1994-05-01"},
        {"actor": "Rwanda", "date": "1994-05-01"},
    ]
    assert exposed["gaza"] == [{"actor": "Rwanda", "date": "1995-01-01"}]


# --- A coverage gap -----------------------------------------------------------


def test_the_resume_advice_names_only_flags_step_14_accepts() -> None:
    """The advice once named `--poll`, a flag step 14 had dropped."""
    import subprocess
    import sys

    with pytest.raises(console.Refusal) as refused:
        usage_refusals.refuse_partial(9, 10, "", run_id="2026-09-08-qwen-131k")
    advice = "\n".join(refused.value.problems)
    assert "14_llm_annotate.py --run-id 2026-09-08-qwen-131k" in advice
    usage_text = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "14_llm_annotate.py"), "--help"],
        capture_output=True, text=True, check=True,
    ).stdout
    resume = advice.split("14_llm_annotate.py", 1)[1].split("\n", 1)[0]
    for flag in re.findall(r"--[a-z][a-z-]+", resume):
        assert flag in usage_text, flag


# --- The timeline -----------------------------------------------------------


def test_the_timeline_counts_each_year_and_fills_the_gaps_with_zeros() -> None:
    frame = rows(
        {"date": "1994-04-30"},
        {"date": "1994-05-17", "concrete_case": "no", "referent": "other"},
        {"date": "1996-01-10", "referent": "gaza"},
        {"date": "1996-02-01", "concrete_case": "unclear"},
        false_positive(date="1995-01-01"),
    )
    block = usage.timeline_block(frame, ["rwanda_1994", "gaza", "other"])

    # 1994: two eligible, one applied to a case and one to none; 1995 holds only
    # a false positive, which is not eligible, so the year is written as zeros.
    assert block["answers"] == ["yes", "no", "unclear"]
    assert [(y["year"], y["eligible"], y["concrete_case"]) for y in block["years"]] == [
        (1994, 2, {"yes": 1, "no": 1, "unclear": 0}),
        (1995, 0, {"yes": 0, "no": 0, "unclear": 0}),
        (1996, 2, {"yes": 1, "no": 0, "unclear": 1}),
    ]


def test_the_timeline_cells_follow_the_referent_order_within_a_year() -> None:
    frame = rows(
        {"date": "1996-01-10", "referent": "gaza"},
        {"date": "1996-03-10"},
        {"date": "1996-04-10"},
        {"date": "1996-05-10", "referent": "unclear"},
        {"date": "1996-06-10", "evidence_valid": False},
    )
    block = usage.timeline_block(frame, ["rwanda_1994", "gaza"])

    # The unclear referent and the unlocated evidence are not assigned, so they
    # count among the year's eligible rows (one of them) and in no cell.
    assert block["cells"] == [
        {"year": 1996, "referent": "rwanda_1994", "count": 2, "contested": 0},
        {"year": 1996, "referent": "gaza", "count": 1, "contested": 0},
    ]
    assert block["years"][0]["eligible"] == 4


def test_a_timeline_cell_says_how_much_of_it_a_second_model_disputed() -> None:
    frame = rows({"date": "1994-04-30"}, {"date": "1994-05-30"})
    block = usage.timeline_block(frame, ["rwanda_1994"], contested=frozenset({"occ-001"}))
    assert block["cells"] == [{"year": 1994, "referent": "rwanda_1994", "count": 2, "contested": 1}]


def test_an_undated_eligible_row_stops_the_timeline() -> None:
    with pytest.raises(ValueError, match="occ-000"):
        usage.timeline_block(rows({"date": ""}), ["rwanda_1994"])


def test_an_empty_run_writes_an_empty_timeline() -> None:
    frame = rows({"date": "1994-04-30"}).iloc[0:0]
    assert usage.timeline_block(frame, []) == {
        "answers": ["yes", "no", "unclear"],
        "years": [],
        "cells": [],
    }


def test_three_runs_each_read_against_the_others() -> None:
    first = second_run(*repeat(3, referent="rwanda_1994"))
    a = [dict(first[0]), {**first[1], "referent": "bosnia"}, {**first[2], "referent": "bosnia"}]
    b = [dict(first[0]), dict(first[1]), {**first[2], "referent": "darfur"}]
    contested = usage_comparison.contested_rows(first, [("run-a", a), ("run-b", b)])
    assert contested["occ-000"] == ([], {})
    assert contested["occ-001"][0] == ["referent"]
    assert list(contested["occ-001"][1]) == ["run-a"]
    assert list(contested["occ-002"][1]) == ["run-a", "run-b"]
    summary = usage_comparison.contested_block(contested)
    assert (summary["compared"], summary["any"], summary["fields"]["referent"]) == (3, 2, 2)

    block = usage_comparison.agreement_block([("run-1", first), ("run-a", a), ("run-b", b)])
    assert [(pair["left_run_id"], pair["right_run_id"]) for pair in block["pairs"]] == [
        ("run-1", "run-a"),
        ("run-1", "run-b"),
        ("run-a", "run-b"),
    ]
    consensus = block["consensus"]
    assert consensus["run_ids"] == ["run-1", "run-a", "run-b"]
    assert (consensus["overlap"], consensus["unanimous_all"], consensus["contested_any"]) == (3, 1, 2)
    referent = next(row for row in consensus["fields"] if row["field"] == "referent")
    assert (referent["unanimous"], referent["majority"], referent["no_majority"]) == (1, 1, 1)


def test_the_note_gives_every_model_a_column_and_none_the_last_word() -> None:
    names = ("Mistral 5 Flash", "Gemma 4 31B")
    entries = [{"run_id": f"run-{n}", "label": name} for n, name in enumerate(names)]
    frame = rows(*repeat(3, speaker_position="rejects"), {})
    payloads = [
        {
            "runs": entries,
            "model": {
                **usage.model_block({"model": "m"}, entry["run_id"], "f" * 64, frame, 4),
                "label": entry["label"],
            },
            "referents": [{"id": "rwanda_1994", "occurrences": 4}],
            "minimum_occurrences": 20,
            "position_by_actor": usage.position_rows(frame, ["France"]),
            "agreement": usage_comparison.agreement_block(
                [("run-0", frame), ("run-1", frame)]
            ),
            "gold": gold_estimates.gold_block(
                annotations(), frame, sample_size=4, unique_occurrences=4
            ),
        }
        for entry in entries
    ]
    text = usage_note.build(payloads, [usage.funnel(frame)] * 2)
    assert "| Step | Mistral 5 Flash | Gemma 4 31B |" in text
    assert "| Referent | Mistral 5 Flash | Gemma 4 31B |" in text
    assert "No model is the reference for the others." in text
    for word in ("second opinion", "published run", "comparison run"):
        assert word not in text


def test_earlier_run_prefers_genuinely_reasked_retest_and_applies_carry_over(
    tmp_path: Path, monkeypatch
) -> None:
    import importlib

    step15 = importlib.import_module("15_usage")
    runs_dir = tmp_path / "runs"
    runs_dir.mkdir()
    prompt = "p" * 64
    base_manifest = {"model": "Qwen/Qwen3.8-27B", "prompt_sha256": prompt}

    # Main run: 10 occurrences; first 8 carried verbatim from an old predecessor,
    # last 2 freshly asked; plus a dedicated 4-passage retest run asked later.
    def make_row(oid: str, *, annotated_at: str, rationale: str = "same") -> dict[str, object]:
        return {
            "occurrence_id": oid,
            "verdict": "true_positive",
            "quotation": "direct",
            "concrete_case": "yes",
            "speaker_position": "asserts",
            "function": "accusation",
            "referent": "rwanda",
            "evidence_quote": "genocide",
            "rationale": rationale,
            "annotated_at": annotated_at,
        }

    current_rows = [
        make_row(f"o{i}", annotated_at="2026-09-08T00:00:00Z" if i < 8 else "2026-11-03T00:00:00Z")
        for i in range(10)
    ]
    current = step15.Run(
        directory=runs_dir / "2026-11-03-qwen",
        run_id="2026-11-03-qwen",
        manifest={**base_manifest, "run_id": "2026-11-03-qwen"},
        raw=current_rows,
    )

    # Predecessor: 8 carried copies (one remapped via carry_over.json) + 1 fresh.
    old_dir = runs_dir / "2026-09-08-qwen"
    old_dir.mkdir()
    (old_dir / "manifest.json").write_text(
        json.dumps({**base_manifest, "run_id": "2026-09-08-qwen"}), encoding="utf-8"
    )
    old_rows = [
        make_row("v5-o0", annotated_at="2026-09-08T00:00:00Z"),
        *[make_row(f"o{i}", annotated_at="2026-09-08T00:00:00Z") for i in range(1, 8)],
        make_row("o8", annotated_at="2026-09-08T00:00:00Z"),
    ]
    (old_dir / "annotations.jsonl").write_text(
        "\n".join(json.dumps(r) for r in old_rows) + "\n", encoding="utf-8"
    )
    carry_table = tmp_path / "carry_over.json"
    carry_table.write_text(
        json.dumps(
            {
                "schema": 1,
                "runs": ["2026-09-08-qwen"],
                "drop": [],
                "remap": {"v5-o0": {"to": {"occurrence_id": "o0"}, "evidence_shift": 0}},
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(step15, "RUNS", runs_dir)
    monkeypatch.setattr(model_runs, "RUN_CARRY_OVER", carry_table)

    # With only the carried predecessor, carry-over remaps v5-o0 -> o0 (all 9 shared).
    found_old = step15.earlier_run(current)
    assert found_old is not None
    assert found_old[0] == "2026-09-08-qwen"
    assert len(usage_comparison.overlap(current.raw, found_old[1])) == 9

    # Add a smaller dedicated 4-row retest: fewer total overlaps (4 < 9),
    # more genuinely re-asked passages (4 > 1) -> must win!
    retest_dir = runs_dir / "2026-12-26-qwen-retest"
    retest_dir.mkdir()
    (retest_dir / "manifest.json").write_text(
        json.dumps({**base_manifest, "run_id": "2026-12-26-qwen-retest"}), encoding="utf-8"
    )
    retest_rows = [make_row(f"o{i}", annotated_at="2026-12-26T00:00:00Z") for i in range(4)]
    (retest_dir / "annotations.jsonl").write_text(
        "\n".join(json.dumps(r) for r in retest_rows) + "\n", encoding="utf-8"
    )
    found = step15.earlier_run(current)
    assert found is not None
    assert found[0] == "2026-12-26-qwen-retest"


def test_model_runs_pointers_reads_multiple_lines_and_comments(tmp_path: Path) -> None:
    from lib import model_runs

    pointer_file = tmp_path / "published_runs.txt"
    pointer_file.write_text(
        "# the runs shown\n2026-11-03-gemma4\n\n2026-12-18-mistral5-flash # batch\n2026-11-03-gemma4\n",
        encoding="utf-8",
    )
    assert model_runs.pointers(pointer_file) == [
        "2026-11-03-gemma4",
        "2026-12-18-mistral5-flash",
    ]
    assert model_runs.pointer(pointer_file) == "2026-11-03-gemma4"
