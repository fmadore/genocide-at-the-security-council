"""How far the published model runs agree, with none of them as the reference.

**A second reading is not a second measurement.** The runs are different models
answering one questionnaire about the same occurrences. Everything here is
counted over an *overlap* — the occurrences both runs of a pair reached, or all
of them — on raw labels with no eligibility filter, because the verdict that
filter is cut from is itself one of the things being compared. Where models
agree, what has been measured is the stability of a label across instruments;
the human gold sample, in `lib.gold_estimates`, stays the only calibration.

Every figure is symmetric: swapping the two runs of a pair changes nothing but
the order their counts are written in.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from itertools import combinations
from typing import Final

import pandas as pd

from .agreement import (
    CLASS_SUPPORT_FLOOR,
    FIELD_CATEGORIES,
    SINGLE_LABEL_FIELDS,
    _multi,
    _round,
    _text,
    chance_corrected,
    fleiss_kappa,
    jaccard,
    krippendorff_alpha_masi,
    per_label_kappa,
)

#: Every field the runs are compared on, in the order `lib.llm` writes them
#: into a row and :func:`contested_rows` lists them. The single-label fields
#: plus `function`, which is here because a reader looking at a disagreement
#: wants all six labels and not the ones a statistic happens to be defined on.
COMPARED_FIELDS: Final[tuple[str, ...]] = (
    "verdict",
    "quotation",
    "concrete_case",
    "speaker_position",
    "function",
    "referent",
)

#: The one member of :data:`COMPARED_FIELDS` carrying several labels at once, and
#: therefore the one compared as a set rather than as a string.
MULTI_LABEL_FIELD: Final = "function"

#: Occurrences a model must have been asked about twice before its agreement with
#: itself is published. At 200 the 95% interval of an agreement of 80% is about
#: 5.5 points either way, narrower than the gaps between two models it would be
#: laid beside; at 63, all that has been asked twice, it is ten.
RETEST_MINIMUM: Final = 200


# --- One run's labels --------------------------------------------------------


class Labels(dict[str, dict[str, str]]):
    """One run's compared labels, normalised once, keyed by occurrence identity."""


type Rows = pd.DataFrame | Sequence[Mapping[str, object]] | Labels


def labels(rows: Rows) -> Labels:
    """A run in the form every function here compares, whichever shape it arrives in.

    Keyed on `occurrence_id` — the identity `lib.occurrences` builds over the
    span and the digest of the speech body — so two runs can only be compared
    where they read the same text. A row carrying no identity is dropped rather
    than compared against whatever else the blank key collides with. A run
    already normalised is returned as it is, so a caller comparing it several
    times normalises it once.
    """
    if isinstance(rows, Labels):
        return rows
    records = (
        ([] if rows.empty else rows.to_dict(orient="records"))
        if isinstance(rows, pd.DataFrame)
        else rows
    )
    return Labels(
        {
            identifier: {field: _text(row.get(field)) for field in COMPARED_FIELDS}
            for row in records
            if (identifier := _text(row.get("occurrence_id")))
        }
    )


def _same(field: str, left: str, right: str) -> bool:
    """Whether two runs said the same thing about one field of one occurrence.

    String equality for the four single-label fields, set equality for
    `function`: the labels arrive pipe-joined in whatever order a model emitted
    them, so `accusation_or_qualification|accountability` and
    `accountability|accusation_or_qualification` are one judgement written two
    ways and not a disagreement. Order and repetition carry no meaning in that
    field and must not be allowed to manufacture a contested occurrence.
    """
    if field == MULTI_LABEL_FIELD:
        return _multi(left) == _multi(right)
    return left == right


def _differing(left: Mapping[str, str], right: Mapping[str, str]) -> list[str]:
    """The fields two readings of one occurrence differ on, in :data:`COMPARED_FIELDS` order."""
    return [field for field in COMPARED_FIELDS if not _same(field, left[field], right[field])]


# --- Two runs ----------------------------------------------------------------


def overlap(left: Rows, right: Rows) -> list[str]:
    """The occurrences both runs annotated, sorted by identity.

    Everything a pair reports is counted over this set and over nothing else.
    Two runs that reached different parts of the corpus have nothing to disagree
    about there, and counting an absence as a disagreement would make the run
    that stopped early look like the more contested one.
    """
    first, second = labels(left), labels(right)
    return sorted(first.keys() & second.keys())


def field_agreement(left: Rows, right: Rows) -> list[dict[str, object]]:
    """Per single-label field: how far the two runs agree over the overlap.

    `observed`, `kappa`, `pabak` and `minority_share` are the statistics
    `gold_estimates.human_agreement` reports between the two human coders, by
    the same :func:`chance_corrected` and withheld on the same rule, so that the
    two tables can be read against each other. `contested` is the count of
    occurrences the two runs label differently, which a reader can go and look
    at. `function` is absent: kappa is not defined on a multi-label field.
    """
    first, second = labels(left), labels(right)
    shared = overlap(first, second)
    if not shared:
        return []
    out: list[dict[str, object]] = []
    for field in SINGLE_LABEL_FIELDS:
        a = [first[key][field] for key in shared]
        b = [second[key][field] for key in shared]
        out.append(
            {
                "field": field,
                "n": len(shared),
                **chance_corrected(a, b, categories=FIELD_CATEGORIES[field]),
                "contested": sum(x != y for x, y in zip(a, b, strict=True)),
            }
        )
    return out


def referent_agreement(left: Rows, right: Rows) -> list[dict[str, object]]:
    """Per referent: how far the two runs place the same occurrences there.

    `f1` is twice the occurrences both place on the referent over the number
    each places there, added up: one minus the share of the two runs' placings
    the other does not confirm. It measures how well a referent survives being
    read by another model and says nothing about whether either was right. A
    diffusion curve for a referent two models agree on 60% of the time is a
    chronology of one model's habits, and the view withholds it on this number.

    Withheld where either run placed fewer than :data:`CLASS_SUPPORT_FLOOR`
    occurrences on the referent; the counts are written at every support.
    """
    first, second = labels(left), labels(right)
    shared = overlap(first, second)
    a = Counter(first[key]["referent"] for key in shared)
    b = Counter(second[key]["referent"] for key in shared)
    both = Counter(
        first[key]["referent"]
        for key in shared
        if first[key]["referent"] == second[key]["referent"]
    )
    return [
        {
            "referent": name,
            "left": a[name],
            "right": b[name],
            "both": both[name],
            "f1": (
                _round(2 * both[name] / (a[name] + b[name]))
                if min(a[name], b[name]) >= CLASS_SUPPORT_FLOOR
                else None
            ),
        }
        for name in sorted(a.keys() | b.keys())
    ]


def pair_block(
    left: Rows, right: Rows, *, left_run_id: str = "", right_run_id: str = ""
) -> dict[str, object]:
    """Everything published about one pair of runs, over their overlap."""
    first, second = labels(left), labels(right)
    shared = overlap(first, second)
    a = [first[key][MULTI_LABEL_FIELD] for key in shared]
    b = [second[key][MULTI_LABEL_FIELD] for key in shared]
    differing = [_differing(first[key], second[key]) for key in shared]
    return {
        "left_run_id": left_run_id,
        "right_run_id": right_run_id,
        "overlap": len(shared),
        "contested_any": sum(bool(fields) for fields in differing),
        "fields": field_agreement(first, second),
        "function_jaccard": jaccard(a, b),
        "function_alpha_masi": krippendorff_alpha_masi(a, b),
        "function_contested": sum(MULTI_LABEL_FIELD in fields for fields in differing),
        "function_labels": per_label_kappa(a, b),
        "referents": referent_agreement(first, second),
    }


# --- One run among the others ------------------------------------------------


def contested_rows(
    shown: Rows, others: Sequence[tuple[str, Rows]]
) -> dict[str, tuple[list[str], dict[str, dict[str, str]]]]:
    """Per occurrence of one run that any other reached: what they read differently.

    The first element lists the fields at least one other run labels otherwise,
    in :data:`COMPARED_FIELDS` order. The second maps each run that differs to
    its own six labels in full, so whoever has been told an occurrence is
    contested can see the other readings without loading another run; a run that
    agreed on every field is left out.

    An occurrence no other run reached is **absent** rather than present with an
    empty list. `15_usage.py` writes `contested: []` for it, which is what
    "compared and agreed" also looks like from the outside; `contested.compared`
    in `usage.json` tells the two apart.
    """
    first = labels(shown)
    rest = [(run_id, labels(rows)) for run_id, rows in others]
    out: dict[str, tuple[list[str], dict[str, dict[str, str]]]] = {}
    for key in sorted(first):
        reached = [(run_id, run[key]) for run_id, run in rest if key in run]
        if not reached:
            continue
        alternatives = {
            run_id: (reading, fields)
            for run_id, reading in reached
            if (fields := _differing(first[key], reading))
        }
        differing = {field for _, fields in alternatives.values() for field in fields}
        out[key] = (
            [field for field in COMPARED_FIELDS if field in differing],
            {run_id: dict(reading) for run_id, (reading, _) in alternatives.items()},
        )
    return out


def contested_block(
    contested: Mapping[str, tuple[list[str], dict[str, dict[str, str]]]],
) -> dict[str, object]:
    """How much of one run at least one other reads differently, in all and per field."""
    by_field = Counter(field for fields, _ in contested.values() for field in fields)
    return {
        "compared": len(contested),
        "any": sum(bool(fields) for fields, _ in contested.values()),
        "fields": {field: by_field[field] for field in COMPARED_FIELDS},
    }


# --- All the runs ------------------------------------------------------------


def consensus_block(runs: Sequence[tuple[str, Rows]]) -> dict[str, object]:
    """How often all the runs say the same thing, over what every one of them reached.

    Computed for three runs or more; for two the pair says it all. It never
    merges labels into a synthetic authority: per field it counts how often
    every run agrees, how often a strict majority does, and how often there is
    no majority at all.
    """
    empty: dict[str, object] = {
        "state": "none",
        "run_ids": [],
        "overlap": 0,
        "unanimous_all": 0,
        "contested_any": 0,
        "fields": [],
        "function_unanimous": 0,
        "function_unanimous_share": None,
    }
    if len(runs) < 3:
        return empty
    read = [labels(rows) for _, rows in runs]
    identifiers = [run_id for run_id, _ in runs]
    shared = sorted(set.intersection(*(set(run) for run in read)))
    if not shared:
        return {**empty, "run_ids": identifiers}
    n = len(shared)

    def unanimous(field: str, key: str) -> bool:
        return all(_same(field, read[0][key][field], run[key][field]) for run in read[1:])

    agreed = {
        field: [unanimous(field, key) for key in shared] for field in COMPARED_FIELDS
    }
    unanimous_all = sum(all(row) for row in zip(*agreed.values(), strict=True))
    fields: list[dict[str, object]] = []
    for field in SINGLE_LABEL_FIELDS:
        largest = [max(Counter(run[key][field] for run in read).values()) for key in shared]
        whole = sum(agreed[field])
        majority = sum(len(read) / 2 < count < len(read) for count in largest)
        fk = fleiss_kappa([[run[key][field] for key in shared] for run in read])
        fields.append(
            {
                "field": field,
                "n": n,
                "unanimous": whole,
                "unanimous_share": _round(whole / n),
                "majority": majority,
                "majority_share": _round(majority / n),
                "no_majority": n - whole - majority,
                "no_majority_share": _round((n - whole - majority) / n),
                "fleiss_kappa": fk,
            }
        )
    function = sum(agreed[MULTI_LABEL_FIELD])
    return {
        "state": "computed",
        "run_ids": identifiers,
        "overlap": n,
        "unanimous_all": unanimous_all,
        "contested_any": n - unanimous_all,
        "fields": fields,
        "function_unanimous": function,
        "function_unanimous_share": _round(function / n),
    }


# --- One model against itself ------------------------------------------------


def asked_again(
    rows: Sequence[Mapping[str, object]],
    earlier: Sequence[Mapping[str, object]],
    *,
    same_day_retest: bool = False,
) -> tuple[list[Mapping[str, object]], int]:
    """The rows whose passage was really put to the model a second time, and the copies.

    A run made after the corpus or the lexicon moved carries its predecessor's
    rows over where nothing about the passage changed. Such a row is the earlier
    answer and not a second one, down to the rationale and the date, and
    counting it as agreement reports a model that never contradicts itself.
    When `same_day_retest` is True (two independent runs made on the same UTC
    date with no carry-over), identical answers are genuine retest agreement
    rather than carried copies.
    """
    before = {_text(row.get("occurrence_id")): row for row in earlier}
    fields = ("annotated_at", "rationale", "evidence_quote", *COMPARED_FIELDS)
    fresh: list[Mapping[str, object]] = []
    copies = 0
    for row in rows:
        previous = before.get(_text(row.get("occurrence_id")))
        if previous is None:
            continue
        if not same_day_retest and all(
            _text(row.get(field)) == _text(previous.get(field)) for field in fields
        ):
            copies += 1
        else:
            fresh.append(row)
    return fresh, copies


def retest_row(
    rows: Sequence[Mapping[str, object]],
    earlier: Sequence[Mapping[str, object]],
    *,
    run_id: str,
    retest_run_id: str,
    minimum: int = RETEST_MINIMUM,
    same_day_retest: bool = False,
) -> dict[str, object]:
    """One model, one prompt, asked twice: how far it agrees with itself.

    Two models disagreeing on a fifth of the position labels means little until
    a reader knows how far *one* disagrees with itself (the review of
    1 September 2026, §4.6). The statistics are :func:`field_agreement`'s, so
    one table can be laid over the other, and they are withheld below `minimum`
    passages asked again. Not an accuracy: a model that always agrees with
    itself may always be wrong.
    """
    fresh, copies = asked_again(rows, earlier, same_day_retest=same_day_retest)
    enough = len(fresh) >= minimum
    pair = pair_block(fresh, earlier)
    return {
        "run_id": run_id,
        "retest_run_id": retest_run_id,
        "asked_again": len(fresh),
        "carried": copies,
        "identical": pair["overlap"] - pair["contested_any"],  # type: ignore[operator]
        "minimum": minimum,
        "sufficient": enough,
        "fields": pair["fields"] if enough else [],
        "function_jaccard": pair["function_jaccard"] if enough else None,
    }


def agreement_block(
    runs: Sequence[tuple[str, Rows]], retest: Sequence[Mapping[str, object]] = ()
) -> dict[str, object]:
    """The `agreement` block, the same in every run's artefact.

    `state` is `none` with fewer than two runs, and every list is then empty:
    the keys do not depend on how many models are published.

    None of this is a validation. Models agreeing is one questionnaire answered
    several times by machines with overlapping training. The gold sample is the
    only calibration in this artefact.
    """
    read = [(run_id, labels(rows)) for run_id, rows in runs]
    return {
        "state": "computed" if len(read) > 1 else "none",
        "pairs": [
            pair_block(left, right, left_run_id=left_id, right_run_id=right_id)
            for (left_id, left), (right_id, right) in combinations(read, 2)
        ],
        "consensus": consensus_block(read),
        "retest": [dict(row) for row in retest],
    }
