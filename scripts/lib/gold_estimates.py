"""The human gold sample: the reference label, and what is measured against it.

`13_gold_sample.py` draws the sample and two coders fill
`annotations/genocide/annotations.csv`; this module reads that file beside a
model run and builds the `gold` block `15_usage.py` publishes. It is the one
place in the usage layer where a model is scored against people rather than
against another model, so every rule that decides what a score is computed over
— which rows count as coded, what the reference label is when the coders
disagree, how a coded unit is weighted back to the corpus — is written here and
tested on constructed rows, by a machine with no corpus and no run.
"""

from __future__ import annotations

import math
from collections.abc import Collection, Sequence
from typing import Any, Final

import numpy as np
import pandas as pd

from . import series
from .agreement import (
    FIELD_CATEGORIES,
    SINGLE_LABEL_FIELDS,
    _round,
    _text,
    chance_corrected,
    classification,
    jaccard,
    krippendorff_alpha_masi,
    per_label_kappa,
)
from .usage_comparison import MULTI_LABEL_FIELD, _same

#: The value of each single-label field that means "I decline to decide". The
#: abstention rate is a measurement of the run, not a defect in it: the prompt
#: tells the model that an honest abstention beats a guess.
ABSTENTIONS: Final[dict[str, str]] = {
    "verdict": "uncertain",
    "quotation": "unclear",
    "concrete_case": "unclear",
    "speaker_position": "unclear",
    "referent": "unclear",
}

#: The two coders the protocol was written for, and the coder name an adjudicated
#: row carries. Initials rather than names, as the file uses. `CODERS` is the
#: pair assumed while fewer than two coders have written a row; the pair that is
#: actually compared is read off the file by :func:`coder_pair`.
CODERS: Final[tuple[str, str]] = ("FM", "JG")
ADJUDICATOR: Final = "adjudicated"


def coder_pair(annotations: pd.DataFrame) -> tuple[str, str]:
    """The two coders whose rows are compared, read off the annotation file.

    The design is two independent readers of every occurrence, and nothing in
    it depends on who they are: a research assistant coding under `RA1` beside
    either of the protocol's coders is the same design. So the pair is whoever
    the file holds, in alphabetical order, and falls back on :data:`CODERS`
    until two coders have written a row.

    Three coders are refused rather than reduced to a pair by a rule. Which two
    are compared decides every agreement figure and the reference the model is
    scored against, and that is a decision for the people running the
    evaluation, not for the order of a sort.
    """
    names: set[str] = set()
    if not annotations.empty and "coder" in annotations:
        names = {_text(name) for name in nonempty(annotations)["coder"]} - {"", ADJUDICATOR}
    if len(names) > 2:
        raise ValueError(
            "The gold sample is compared between two coders, and the annotation file holds "
            f"{len(names)}: {', '.join(sorted(names))}. Decide which two are compared."
        )
    if len(names) == 2:
        first, second = sorted(names)
        return first, second
    if len(names) == 1:
        (only,) = names
        other = next(name for name in CODERS if name != only)
        first, second = sorted((only, other))
        return first, second
    return CODERS


# --- The gold sample ---------------------------------------------------------


def nonempty(annotations: pd.DataFrame) -> pd.DataFrame:
    """Rows a coder has actually written in.

    `annotations/genocide/annotations.csv` is committed with a header and no
    rows, and a spreadsheet that has been opened and saved may leave blank ones
    behind. `lib.audit.merge` drops them the same way, and this has to agree with
    it or the two would disagree about how much coding has been done.
    """
    if annotations.empty:
        return annotations
    filled = annotations.astype("string").fillna("").apply(
        lambda row: row.str.len().gt(0).any(), axis=1
    )
    return annotations.loc[filled]


def reference_labels(annotations: pd.DataFrame) -> dict[str, dict[str, str]]:
    """The human label the model is scored against, per occurrence and field.

    An adjudicated row wins outright: it exists precisely because the two coders
    disagreed and a decision was taken. Otherwise the reference is the label the
    two coders independently agreed on, field by field. A field they disagree on
    with no adjudication is left out rather than resolved by a rule — picking one
    coder would make the model's score depend on which of them it happens to
    resemble, and averaging two categorical labels is not a thing.
    """
    coded = nonempty(annotations)
    if coded.empty:
        return {}
    by_occurrence: dict[str, dict[str, dict[str, str]]] = {}
    for row in coded.to_dict(orient="records"):
        occurrence = _text(row.get("occurrence_id"))
        coder = _text(row.get("coder"))
        if occurrence and coder:
            by_occurrence.setdefault(occurrence, {})[coder] = {
                field: _text(row.get(field)) for field in SINGLE_LABEL_FIELDS
            }

    reference: dict[str, dict[str, str]] = {}
    pair = coder_pair(annotations)
    for occurrence, coders in by_occurrence.items():
        if ADJUDICATOR in coders:
            reference[occurrence] = dict(coders[ADJUDICATOR])
            continue
        first, second = (coders.get(name) for name in pair)
        if not first or not second:
            continue
        agreed = {
            field: first[field] for field in SINGLE_LABEL_FIELDS if first[field] == second[field]
        }
        if agreed:
            reference[occurrence] = agreed
    return reference


def reference_coverage(annotations: pd.DataFrame) -> dict[str, dict[str, Any]]:
    """Per field: how much of the double-coded sample produced a reference label.

    :func:`reference_labels` scores the model only where the two coders agreed
    or an adjudicator decided, which is right — averaging two categorical labels
    is not a thing, and picking one coder would make the model's score depend on
    which of them it happens to resemble — but it is also the *easy subset*, and
    it is a different subset for every field. The review of 1 September 2026
    (§4.5, item 6) is blunt about what that means: an accuracy of 0.9 on position
    over the 81% of occurrences the coders agreed on is not an accuracy of 0.9,
    and the artefact carried no way to tell.

    So the excluded share travels with the score. `available` is the
    double-coded occurrences — both coders present, or an adjudicated row —
    `resolved` is those that yielded a reference label for this field, and
    `excluded_share` is the rest as a fraction. A field the coders never
    disagreed on excludes nothing and says so with a zero, which is a different
    reading from a null and is written as one.
    """
    coded = nonempty(annotations)
    if coded.empty:
        return {}
    by_occurrence: dict[str, dict[str, dict[str, str]]] = {}
    for row in coded.to_dict(orient="records"):
        occurrence = _text(row.get("occurrence_id"))
        coder = _text(row.get("coder"))
        if occurrence and coder:
            by_occurrence.setdefault(occurrence, {})[coder] = {
                field: _text(row.get(field)) for field in SINGLE_LABEL_FIELDS
            }
    reference = reference_labels(annotations)
    pair = coder_pair(annotations)
    available = [
        occurrence
        for occurrence, coders in by_occurrence.items()
        if ADJUDICATOR in coders or all(name in coders for name in pair)
    ]
    out: dict[str, dict[str, object]] = {}
    for field in SINGLE_LABEL_FIELDS:
        resolved = sum(field in reference.get(occurrence, {}) for occurrence in available)
        out[field] = {
            "available": len(available),
            "resolved": int(resolved),
            "excluded": len(available) - int(resolved),
            "excluded_share": (
                _round((len(available) - resolved) / len(available)) if available else None
            ),
        }
    return out


def human_agreement(annotations: pd.DataFrame) -> list[dict[str, object]]:
    """Observed agreement and kappa between the two coders, per single-label field.

    Over the occurrences both coders have independently coded, adjudication
    ignored: this measures how far apart the codebook leaves two readers, and
    folding the adjudicated decision back in would measure how well they agree
    after being made to agree.
    """
    coded = nonempty(annotations)
    if coded.empty:
        return []
    first_coder, second_coder = coder_pair(annotations)
    first = {
        _text(row["occurrence_id"]): row
        for row in coded.to_dict(orient="records")
        if _text(row.get("coder")) == first_coder
    }
    second = {
        _text(row["occurrence_id"]): row
        for row in coded.to_dict(orient="records")
        if _text(row.get("coder")) == second_coder
    }
    shared = sorted(set(first) & set(second))
    if not shared:
        return []
    out: list[dict[str, object]] = []
    for field in SINGLE_LABEL_FIELDS:
        left = [_text(first[key].get(field)) for key in shared]
        right = [_text(second[key].get(field)) for key in shared]
        out.append(
            {
                "field": field,
                "n": len(shared),
                **chance_corrected(left, right, categories=FIELD_CATEGORIES[field]),
            }
        )
    return out


def human_function_agreement(annotations: pd.DataFrame) -> dict[str, object]:
    """The two coders on `function`, which is a set and not a label.

    Three statistics, because no one of them is enough. The mean MASI-weighted
    overlap says how close the two sets usually are; Krippendorff's alpha says
    how much of that survives chance, which a mean overlap over eight labels of
    which two are near-universal does not ask; and the per-label table says
    *which* label the disagreement is in, which is the only one of the three a
    prompt or a codebook can be revised against.

    Empty — a null alpha, an empty table — until two coders have coded the same
    occurrence, in the idiom :func:`human_agreement` uses.
    """
    coded = nonempty(annotations)
    if coded.empty:
        return {"n": 0, "jaccard": None, "alpha_masi": None, "labels": []}
    first_coder, second_coder = coder_pair(annotations)
    sides: list[dict[str, str]] = []
    for name in (first_coder, second_coder):
        sides.append(
            {
                _text(row["occurrence_id"]): _text(row.get(MULTI_LABEL_FIELD))
                for row in coded.to_dict(orient="records")
                if _text(row.get("coder")) == name
            }
        )
    shared = sorted(set(sides[0]) & set(sides[1]))
    if not shared:
        return {"n": 0, "jaccard": None, "alpha_masi": None, "labels": []}
    left = [sides[0][key] for key in shared]
    right = [sides[1][key] for key in shared]
    return {
        "n": len(shared),
        "jaccard": jaccard(left, right),
        "alpha_masi": krippendorff_alpha_masi(left, right),
        "labels": per_label_kappa(left, right),
    }


def model_vs_human(
    annotations: pd.DataFrame, model: pd.DataFrame
) -> list[dict[str, object]]:
    """The model scored against the human reference, per single-label field.

    Joined on `occurrence_id`, which is the identity `lib.occurrences` builds
    over the span and the digest of the speech body, so a row can only match when
    both sides read the same text.

    Every row carries what :func:`reference_coverage` measured for its field, so
    that the score is never read without the share of double-coded occurrences
    it was *not* computed over. The two coders disagree at different rates on
    different fields — position most, referent least — so the denominators differ
    row by row and the easy subset is a different subset in each. `excluded` is
    the count of occurrences that left no reference label for the field, and
    `excluded_share` the fraction of the double-coded sample that is.
    """
    reference = reference_labels(annotations)
    if not reference or model.empty:
        return []
    coverage = reference_coverage(annotations)
    predicted = {
        _text(row["occurrence_id"]): row for row in model.to_dict(orient="records")
    }
    out: list[dict[str, object]] = []
    for field in SINGLE_LABEL_FIELDS:
        keys = sorted(
            key for key, labels in reference.items() if field in labels and key in predicted
        )
        scored = classification(
            [reference[key][field] for key in keys],
            [_text(predicted[key].get(field)) for key in keys],
            abstention=ABSTENTIONS[field],
        )
        if scored is not None:
            counted = coverage.get(field, {})
            out.append(
                {
                    "field": field,
                    **scored,
                    "double_coded": int(counted.get("available", 0) or 0),
                    "excluded": int(counted.get("excluded", 0) or 0),
                    "excluded_share": counted.get("excluded_share"),
                }
            )
    return out


def function_jaccard(annotations: pd.DataFrame, model: pd.DataFrame) -> float | None:
    """The multi-label overlap the note reports and the artefact does not.

    The reference is the adjudicated `function` where one exists and the two
    coders' agreed set otherwise, which is the same rule
    :func:`reference_labels` applies to the single-label fields.

    *Agreed set*, through :func:`_same`, and not an identical string. The labels
    are pipe-joined in whatever order a coder wrote them, so
    `accusation_or_qualification|accountability` and
    `accountability|accusation_or_qualification` are one judgement written two
    ways; comparing the strings dropped the second row from the reference
    silently, while the model comparison a hundred lines below had always used
    set equality. Two rules for one field is the fault the review names (§4.5,
    item 7), and the rule that survives is the one that matches what the
    codebook says the field means.
    """
    coded = nonempty(annotations)
    if coded.empty or model.empty:
        return None
    by_occurrence: dict[str, dict[str, str]] = {}
    for row in coded.to_dict(orient="records"):
        occurrence, coder = _text(row.get("occurrence_id")), _text(row.get("coder"))
        if occurrence and coder:
            by_occurrence.setdefault(occurrence, {})[coder] = _text(row.get("function"))
    predicted = {_text(row["occurrence_id"]): _text(row.get("function")) for row in
                 model.to_dict(orient="records")}

    left, right = [], []
    pair = coder_pair(annotations)
    for occurrence, coders in sorted(by_occurrence.items()):
        if occurrence not in predicted:
            continue
        if ADJUDICATOR in coders:
            agreed = coders[ADJUDICATOR]
        else:
            first, second = (coders.get(name) for name in pair)
            if first is None or second is None or not _same(MULTI_LABEL_FIELD, first, second):
                continue
            agreed = first
        left.append(agreed)
        right.append(predicted[occurrence])
    return jaccard(left, right) if left else None


def frame_rows(
    candidates: pd.DataFrame, annotations: pd.DataFrame
) -> list[dict[str, object]]:
    """Per sampling frame: how large it is and how much of it has been coded.

    The three frames of `13_gold_sample.py` answer different questions and are
    reported separately or not at all. The probability frame is the unbiased
    estimate of accuracy over the corpus, weighted by the probabilities it
    records; the coverage frame guarantees every period and cue is seen; the
    disagreement frame is a deliberate over-sample of the rare and the contested
    whose inclusion probabilities differ by a factor of seven, and the per-class
    recall it buys is read unweighted. Pooling them would produce a figure that
    estimates nothing, so the artefact never publishes a pooled one and this
    block is what a consumer needs to keep them apart.

    `weighted` says which of the two readings a frame takes. An equal-probability
    frame is weighted back to the corpus; a purposive one is not, because there
    is no population its rate is a rate of.
    """
    if candidates.empty or "sampling_frame" not in candidates:
        return []
    coded = nonempty(annotations)
    done = set(coded["occurrence_id"].map(_text)) if not coded.empty else set()
    resolved = resolved_units(annotations)
    out: list[dict[str, object]] = []
    for name in sorted(set(candidates["sampling_frame"].map(_text))):
        part = candidates.loc[candidates["sampling_frame"].map(_text) == name]
        identifiers = set(part["occurrence_id"].map(_text))
        out.append(
            {
                "frame": name,
                "rows": len(part),
                "occurrences": len(identifiers),
                "coded": len(identifiers & done),
                "double_coded": len(identifiers & resolved),
                "weighted": name == "probability",
            }
        )
    return out


#: Coded units with a reference label a weighted or corrected figure needs
#: before it is published; below it the block says `waiting` and why.
MINIMUM_GOLD: Final = 30

#: The fields whose shares the dashboard draws, and which are corrected.
CORRECTED_FIELDS: Final[tuple[str, ...]] = ("concrete_case", "speaker_position")


def _hajek(values: np.ndarray, probabilities: np.ndarray) -> tuple[float, float]:
    """A Hajek mean and its standard error under Poisson sampling.

    `sum(y / pi) / sum(1 / pi)`, with the linearised variance
    `sum((1 - pi) / pi**2 * (y - mean)**2) / (sum(1 / pi))**2`. The frames are
    fixed-size draws, not Poisson ones, so the error is slightly conservative.
    """
    weights = 1 / probabilities
    total = float(weights.sum())
    mean = float((weights * values).sum() / total)
    variance = float(((1 - probabilities) / probabilities**2 * (values - mean) ** 2).sum()) / total**2
    return mean, math.sqrt(max(variance, 0.0))


def _effective_n(probabilities: np.ndarray) -> float:
    """Kish effective sample size for inverse-probability weights."""
    weights = 1.0 / probabilities
    denom = float((weights**2).sum())
    return float((weights.sum() ** 2) / denom) if denom > 0 else 0.0


def _covers_population(
    inclusion: pd.DataFrame, population: Collection[str] | None = None
) -> bool:
    """Horvitz-Thompson positivity: every population unit must have `pi > 0`.

    If only a purposive frame (`model_strata`, where 87.5% of the corpus has
    `pi == 0`) has finished coding while `probability` and `coverage` are still
    in progress, weighted estimates would run over a 12.5% subpopulation while
    claiming to estimate the whole corpus.
    """
    if inclusion.empty:
        return False
    check = (
        inclusion.loc[inclusion["occurrence_id"].isin(set(population))]
        if population is not None
        else inclusion
    )
    return not check.empty and bool((check["pi"] > 0).all())


def pending_adjudication(
    annotations: pd.DataFrame, field: str, *, scope: Collection[str] | None = None
) -> int:
    """Occurrences both coders read, disagreeing on `field`, with no adjudication yet.

    :func:`reference_labels` leaves such a field out, which is right for the
    label but not for an estimate: the units the coders disagree on are the hard
    ones, so an estimate over the rest is an estimate over the easy subset. The
    weighted figures wait while any are pending (review of 19 November 2026).

    When `scope` is given, only occurrences inside that set count, so an
    unadjudicated disagreement in an incomplete purposive frame does not block
    weighted estimates for an already-completed probability frame.
    """
    coded = nonempty(annotations)
    if coded.empty or field not in coded:
        return 0
    allowed = None if scope is None else {str(identifier) for identifier in scope}
    pair = coder_pair(annotations)
    by_occurrence: dict[str, dict[str, str]] = {}
    for row in coded.to_dict(orient="records"):
        occurrence, coder = _text(row.get("occurrence_id")), _text(row.get("coder"))
        if occurrence and coder and (allowed is None or occurrence in allowed):
            by_occurrence.setdefault(occurrence, {})[coder] = _text(row.get(field))
    return sum(
        1
        for coders in by_occurrence.values()
        if ADJUDICATOR not in coders
        and all(name in coders for name in pair)
        and coders[pair[0]] != coders[pair[1]]
    )


def effective_inclusion(
    design: pd.DataFrame, candidates: pd.DataFrame | None, done: Collection[str]
) -> pd.DataFrame:
    """Each unit's inclusion probability over the frames coded so far.

    `pi_union` is the probability of being drawn by any of the three frames, and
    it is the right weight only once every drawn unit is coded. Coding runs frame
    by frame (the probability frame first, docs/ROADMAP.md item 1), and while it
    does, the coded set is not a sample from the union: weighting it by
    `pi_union` under-weights the rare classes the purposive frame over-sampled,
    by the factor that frame raised their probability, and gives a census
    stratum no variance though only part of it is coded (review of 19 November
    2026).

    So the weight counts only the frames whose whole draw is coded (`done`
    holds every unit drawn by them), combined as the draws are,
    `1 - prod(1 - p_f)`, and `in_scope` marks the units those frames drew: the
    only coded units the weight describes. A unit coded from a frame still in
    progress waits for its frame. Scaling each frame by the share of it coded
    so far would be wrong, not just rough: a unit drawn by two frames counts as
    coded in both the moment one of them reaches it, so a partly coded frame is
    not a random part of its draw. With every frame coded this is `pi_union`
    over every unit; without `candidates` the frames cannot be told apart and
    `pi_union` stands over every unit, as before.
    """
    weights = design.copy()
    weights["occurrence_id"] = weights["occurrence_id"].map(_text)
    union = pd.to_numeric(weights["pi_union"], errors="coerce")
    if candidates is None or candidates.empty or "sampling_frame" not in candidates:
        return pd.DataFrame(
            {"occurrence_id": weights["occurrence_id"], "pi": union, "in_scope": True}
        )
    coded = {str(identifier) for identifier in done}
    frames = candidates.assign(
        occurrence_id=candidates["occurrence_id"].map(_text),
        sampling_frame=candidates["sampling_frame"].map(_text),
    )
    missed = pd.Series(1.0, index=weights.index)
    scope: set[str] = set()
    for name, part in frames.groupby("sampling_frame", sort=True):
        column = f"pi_{name}"
        if column not in weights:
            raise ValueError(
                f"The design file has no {column} column for the {name!r} frame the candidates "
                "name; rerun 13_gold_sample.py so the two files describe one draw."
            )
        drawn = set(part["occurrence_id"])
        if not drawn or not drawn <= coded:
            continue
        scope |= drawn
        missed *= 1 - pd.to_numeric(weights[column], errors="coerce").fillna(0.0)
    return pd.DataFrame(
        {
            "occurrence_id": weights["occurrence_id"],
            "pi": 1 - missed,
            "in_scope": weights["occurrence_id"].isin(scope),
        }
    )


def resolved_units(annotations: pd.DataFrame) -> set[str]:
    """Occurrences read by both coders of the pair, or adjudicated: the coded set."""
    coded = nonempty(annotations)
    if coded.empty:
        return set()
    pair = set(coder_pair(annotations))
    readers: dict[str, set[str]] = {}
    for occurrence, coder in zip(
        coded["occurrence_id"].map(_text), coded["coder"].map(_text), strict=True
    ):
        readers.setdefault(occurrence, set()).add(coder)
    return {
        occurrence
        for occurrence, names in readers.items()
        if ADJUDICATOR in names or pair <= names
    }


def _eligible_ids(model: pd.DataFrame) -> set[str] | None:
    """The run's occurrences the published figures count, or None if it cannot tell.

    The usage layer's rule (`lib.usage.eligible_mask`, not imported: it imports
    this module): a `true_positive` verdict whose evidence was located.
    """
    if model.empty or "verdict" not in model:
        return None
    keep = model["verdict"].map(_text) == "true_positive"
    if "evidence_valid" in model:
        keep &= model["evidence_valid"].map(bool)
    return set(model.loc[keep, "occurrence_id"].map(_text))


def _gold_units(
    annotations: pd.DataFrame,
    model: pd.DataFrame,
    design: pd.DataFrame,
    field: str,
    candidates: pd.DataFrame | None = None,
    population: Collection[str] | None = None,
) -> pd.DataFrame:
    """Coded units with a reference label, a model label and a design weight.

    `pi` is :func:`effective_inclusion`'s over the occurrences both coders have
    read, so all fields share one coded set, and a unit outside the frames
    coded so far is left out until its frame is done. `population`, when given,
    keeps only units inside it: the corrected shares are shares of the eligible
    occurrences, and their correction has to be measured over the same ones.
    """
    reference = reference_labels(annotations)
    rows = [
        {"occurrence_id": occurrence, "human": labels[field]}
        for occurrence, labels in reference.items()
        if field in labels
    ]
    if not rows or model.empty or design.empty or field not in model:
        return pd.DataFrame(columns=["occurrence_id", "human", "model", "pi"])
    units = pd.DataFrame(rows)
    labels = model[["occurrence_id", field]].rename(columns={field: "model"})
    labels["occurrence_id"] = labels["occurrence_id"].map(_text)
    labels["model"] = labels["model"].map(_text)
    units = units.merge(labels, on="occurrence_id", how="inner")
    units = units.merge(
        effective_inclusion(design, candidates, resolved_units(annotations)),
        on="occurrence_id",
        how="inner",
    )
    units = units.loc[units["in_scope"].astype(bool)].drop(columns="in_scope")
    if population is not None:
        units = units.loc[units["occurrence_id"].isin(set(population))]
    return units.loc[units["pi"] > 0].reset_index(drop=True)


def weighted_accuracy(
    annotations: pd.DataFrame,
    model: pd.DataFrame,
    design: pd.DataFrame,
    candidates: pd.DataFrame | None = None,
) -> list[dict[str, object]]:
    """Model accuracy per field, over every coded unit, weighted to the corpus.

    The per-frame tables say how the model does on each design's units; this
    says what share of the corpus it labels as the coders would, using every
    coded unit at the weight :func:`effective_inclusion` gives it. Withheld
    below :data:`MINIMUM_GOLD` units, and while any disagreement on the field
    waits for adjudication (:func:`pending_adjudication`).
    """
    inclusion = (
        effective_inclusion(design, candidates, resolved_units(annotations))
        if not design.empty
        else pd.DataFrame(columns=["occurrence_id", "pi", "in_scope"])
    )
    in_scope = set(inclusion.loc[inclusion["in_scope"].astype(bool), "occurrence_id"])
    positive = _covers_population(inclusion)
    out = []
    for field in (*SINGLE_LABEL_FIELDS,):
        units = _gold_units(annotations, model, design, field, candidates)
        n = len(units)
        pending = pending_adjudication(annotations, field, scope=in_scope)
        entry: dict[str, object] = {"field": field, "units": n, "pending_adjudication": pending}
        if n < MINIMUM_GOLD or pending or not positive:
            out.append({**entry, "state": "waiting", "estimate": None, "low": None, "high": None})
            continue
        probs = units["pi"].to_numpy(dtype=float)
        correct = (units["human"] == units["model"]).to_numpy(dtype=float)
        mean, error = _hajek(correct, probs)
        if error <= 0.0:
            if np.all(probs >= 1.0):
                low_b, high_b = mean, mean
            else:
                # Zero sample disagreement produces a degenerate zero-width Wald
                # interval; fall back to the Wilson interval on Kish n_eff.
                n_eff = max(_effective_n(probs), 1.0)
                lo_val, hi_val = series.wilson_interval(mean * n_eff, n_eff)
                low_b, high_b = float(lo_val), float(hi_val)
        else:
            low_b = min(1.0, max(0.0, mean - 1.96 * error))
            high_b = min(1.0, max(0.0, mean + 1.96 * error))
        out.append(
            {
                **entry,
                "state": "computed",
                "estimate": _round(mean),
                "low": _round(low_b),
                "high": _round(high_b),
            }
        )
    return out


def per_frame_scores(
    annotations: pd.DataFrame,
    model: pd.DataFrame,
    candidates: pd.DataFrame | None,
) -> list[dict[str, object]]:
    """Model-vs-human scores reported separately per sampling frame.

    Avoids pooling unequal-probability frames unweighted (where `model_strata`
    inflates rare-class recall by ~15-30x while estimating stratum precision).
    """
    if candidates is None or candidates.empty or "sampling_frame" not in candidates:
        return []
    out: list[dict[str, object]] = []
    for frame_name in sorted(set(candidates["sampling_frame"].map(_text))):
        ids = set(
            candidates.loc[candidates["sampling_frame"].map(_text) == frame_name, "occurrence_id"].map(_text)
        )
        sub = annotations.loc[annotations["occurrence_id"].map(_text).isin(ids)] if not annotations.empty else annotations
        out.append(
            {
                "frame": frame_name,
                "fields": model_vs_human(sub, model),
                "function_jaccard": function_jaccard(sub, model),
            }
        )
    return out


def weighted_per_class(
    annotations: pd.DataFrame,
    model: pd.DataFrame,
    design: pd.DataFrame,
    candidates: pd.DataFrame | None = None,
) -> list[dict[str, object]]:
    """Design-weighted per-class precision, recall and F1 over complete frames."""
    inclusion = (
        effective_inclusion(design, candidates, resolved_units(annotations))
        if not design.empty
        else pd.DataFrame(columns=["occurrence_id", "pi", "in_scope"])
    )
    if not _covers_population(inclusion):
        return []
    in_scope = set(inclusion.loc[inclusion["in_scope"].astype(bool), "occurrence_id"])
    out: list[dict[str, object]] = []
    for field in SINGLE_LABEL_FIELDS:
        units = _gold_units(annotations, model, design, field, candidates)
        pending = pending_adjudication(annotations, field, scope=in_scope)
        if len(units) < MINIMUM_GOLD or pending:
            continue
        w = 1.0 / units["pi"].to_numpy(dtype=float)
        human = units["human"].to_numpy()
        pred = units["model"].to_numpy()
        classes = []
        for label in sorted(set(human) | set(pred)):
            tp = float(w[(human == label) & (pred == label)].sum())
            sup = float(w[human == label].sum())
            prd = float(w[pred == label].sum())
            prec = tp / prd if prd > 0 else None
            rec = tp / sup if sup > 0 else None
            f1 = (
                2 * prec * rec / (prec + rec)
                if prec is not None and rec is not None and (prec + rec) > 0
                else (0.0 if prec is not None and rec is not None else None)
            )
            classes.append(
                {
                    "label": str(label),
                    "precision": _round(prec) if prec is not None else None,
                    "recall": _round(rec) if rec is not None else None,
                    "f1": _round(f1) if f1 is not None else None,
                    "sample_support": int((human == label).sum()),
                    "sample_predicted": int((pred == label).sum()),
                }
            )
        out.append({"field": field, "units": len(units), "classes": classes})
    return out


def model_scores(
    annotations: pd.DataFrame,
    runs: Sequence[tuple[str, pd.DataFrame]],
    design: pd.DataFrame | None = None,
    candidates: pd.DataFrame | None = None,
) -> list[dict[str, object]]:
    """Every published run against the human reference, one entry a run.

    The same computation for each, so that no model's score is the one the
    others are read beside. The tables are empty until something is coded.
    """
    return [
        {
            "run_id": run_id,
            "fields": model_vs_human(annotations, rows),
            "function_jaccard": function_jaccard(annotations, rows),
            "per_frame": per_frame_scores(annotations, rows, candidates),
            "weighted_accuracy": (
                [] if design is None else weighted_accuracy(annotations, rows, design, candidates)
            ),
            "weighted_per_class": (
                [] if design is None else weighted_per_class(annotations, rows, design, candidates)
            ),
        }
        for run_id, rows in runs
    ]


def corrected_shares(
    annotations: pd.DataFrame,
    model: pd.DataFrame,
    design: pd.DataFrame,
    candidates: pd.DataFrame | None = None,
) -> list[dict[str, object]]:
    """Corpus shares of each label, the model's corrected by the gold sample.

    Prediction-powered inference (Angelopoulos et al., 2023): the model's share
    over the population, plus the design-weighted mean of `human - model` over
    the coded units in it, which removes the model's bias as far as the sample
    can measure it. Where the model is right the correction is near zero and the
    interval narrow; where it is wrong the correction says by how much. The
    published matrix and profiles stay the model's own; this block is what may
    be *cited* about the corpus once enough units are coded.

    The population is the one the figures count: eligible occurrences (a
    `true_positive` verdict with located evidence) inside the sampling design,
    which leaves out false positives, invalid evidence and the prompt's worked
    examples. Both terms are taken over it. The model's share is that
    population's exact mean, not an estimate, so it adds no variance: the
    interval is the rectifier's alone. Withheld below :data:`MINIMUM_GOLD`
    units and while any disagreement on the field waits for adjudication.
    """
    eligible = _eligible_ids(model)
    in_design = set(design["occurrence_id"].map(_text)) if not design.empty else set()
    population = in_design if eligible is None else in_design & eligible
    counted = model.loc[model["occurrence_id"].map(_text).isin(population)] if not model.empty else model
    inclusion = (
        effective_inclusion(design, candidates, resolved_units(annotations))
        if not design.empty
        else pd.DataFrame(columns=["occurrence_id", "pi", "in_scope"])
    )
    in_scope = set(inclusion.loc[inclusion["in_scope"].astype(bool), "occurrence_id"]) & population
    positive = _covers_population(inclusion, population)
    out = []
    for field in CORRECTED_FIELDS:
        units = _gold_units(annotations, model, design, field, candidates, population)
        labels = counted[field].map(_text) if field in counted else pd.Series(dtype=object)
        total = len(labels)
        pending = pending_adjudication(annotations, field, scope=in_scope)
        categories = sorted(set(labels) | set(units["human"]))
        block: dict[str, object] = {
            "field": field,
            "units": len(units),
            "occurrences": total,
            "pending_adjudication": pending,
        }
        if len(units) < MINIMUM_GOLD or not total or pending or not positive:
            out.append({**block, "state": "waiting", "categories": []})
            continue
        probabilities = units["pi"].to_numpy(dtype=float)
        n_eff = max(_effective_n(probabilities), 1.0)
        # Finite-population-corrected Wilson bound when sample residuals are
        # identically zero (0 disagreements in n_eff effective draws): exact 0
        # for a census (all pi >= 1), non-degenerate for a partial sample.
        fpc = math.sqrt(max(0.0, 1.0 - float(probabilities.mean())))
        zero_spread = 0.0 if np.all(probabilities >= 1.0) else float(series.wilson_interval(0.0, n_eff)[1]) * fpc
        rows = []
        for category in categories:
            share = float((labels == category).mean())
            difference = (units["human"] == category).to_numpy(dtype=float) - (
                units["model"] == category
            ).to_numpy(dtype=float)
            rectifier, error = _hajek(difference, probabilities)
            corrected = share + rectifier
            spread = 1.96 * error if error > 0.0 else zero_spread
            low_b = min(1.0, max(0.0, corrected - spread))
            high_b = min(1.0, max(0.0, corrected + spread))
            rows.append(
                {
                    "category": category,
                    "model_share": _round(share),
                    "corrected_share": _round(min(1.0, max(0.0, corrected))),
                    "low": _round(low_b),
                    "high": _round(high_b),
                }
            )
        out.append({**block, "state": "computed", "categories": rows})
    return out


def gold_block(
    annotations: pd.DataFrame,
    model: pd.DataFrame,
    *,
    sample_size: int,
    unique_occurrences: int,
    runs: Sequence[tuple[str, pd.DataFrame]] = (),
    candidates: pd.DataFrame | None = None,
    design: pd.DataFrame | None = None,
) -> dict[str, object]:
    """The whole `gold` block, including its state.

    `state` is read off the file rather than declared anywhere: nothing coded is
    `not_started`, every sampled occurrence coded by both coders is `complete`,
    and everything between is `in_progress`. The agreement tables are empty lists
    until they can be computed, so a consumer renders "not yet" from an empty
    array rather than from a null it has to special-case.

    `model` is the run this artefact shows, whose shares are corrected; `runs`
    is every published run by id, each scored against the same human reference
    by :func:`model_scores`. That is the only place in the artefact where the
    word "accuracy" is defensible about any of them: the `agreement` block is
    the models against each other, which measures none.
    """
    coded = nonempty(annotations)
    identifiers = (
        coded["occurrence_id"].map(_text) if not coded.empty else pd.Series(dtype=object)
    )
    names = coded["coder"].map(_text) if not coded.empty else pd.Series(dtype=object)
    by_coder = {
        name: set(identifiers[names == name]) for name in sorted(set(names)) if name
    }
    pair = coder_pair(annotations)
    double = len(by_coder.get(pair[0], set()) & by_coder.get(pair[1], set()))

    if coded.empty:
        state = "not_started"
    elif unique_occurrences and double >= unique_occurrences:
        state = "complete"
    else:
        state = "in_progress"

    return {
        "sample_size": int(sample_size),
        "unique_occurrences": int(unique_occurrences),
        "coders": [
            {"coder": name, "rows": int((names == name).sum())} for name in sorted(by_coder)
        ],
        "double_coded": int(double),
        "adjudicated": int((names == ADJUDICATOR).sum()) if not coded.empty else 0,
        "frames": [] if candidates is None else frame_rows(candidates, annotations),
        "human_agreement": human_agreement(annotations),
        "human_function": human_function_agreement(annotations),
        "model_scores": model_scores(annotations, runs, design, candidates),
        "corrected_shares": (
            [] if design is None else corrected_shares(annotations, model, design, candidates)
        ),
        "minimum_gold": MINIMUM_GOLD,
        "state": state,
    }


# --- Without the passages read before coding ---------------------------------

#: The figures :func:`without_prior_review` repeats, by their keys in
#: :func:`gold_block`: every agreement and accuracy table the gold sample feeds.
PRIOR_REVIEW_FIGURES: Final[tuple[str, ...]] = (
    "human_agreement",
    "human_function",
    "model_scores",
    "corrected_shares",
)


def without(annotations: pd.DataFrame, excluded: Collection[str]) -> pd.DataFrame:
    """The annotation rows of every occurrence outside `excluded`."""
    if annotations.empty:
        return annotations
    left_out = {str(identifier) for identifier in excluded}
    return annotations.loc[~annotations["occurrence_id"].map(_text).isin(left_out)]


def without_prior_review(
    annotations: pd.DataFrame,
    model: pd.DataFrame,
    *,
    reviewed: Collection[str],
    runs: Sequence[tuple[str, pd.DataFrame]] = (),
    design: pd.DataFrame | None = None,
    candidates: pd.DataFrame | None = None,
) -> dict[str, object]:
    """Every gold figure again, without the passages read against a model's labels.

    Fifty-nine occurrences were read against the Qwen run's labels on 10
    September 2026, before any gold coding, so whoever read that review has seen
    the model's answer for them and a discussion of it. They stay in the sample
    as drawn and are flagged rather than dropped (decided by FM on 9 October
    2026, docs/EVALUATION_PLAN.md §4), which means each figure is reported
    twice: over every coded occurrence, as :func:`gold_block` computes it, and
    here without the flagged ones. A difference wider than the interval on
    either says the review reached the coding.

    The same functions over the same rows less the flagged occurrences', so the
    two readings differ by the rows and never by the arithmetic. The figures
    are :data:`PRIOR_REVIEW_FIGURES`; each comes back empty, in :func:`gold_block`'s idiom, until there
    is something to compute. `reviewed` counts the flagged occurrences handed
    in, and `coded` and `flagged_coded` the coded occurrences and how many of
    them were reviewed, which is how far apart the two readings can be.
    """
    coded = nonempty(annotations)
    identifiers = set(coded["occurrence_id"].map(_text)) if not coded.empty else set()
    flagged = {str(identifier) for identifier in reviewed}
    kept = without(annotations, flagged)
    kept_candidates = None if candidates is None else without(candidates, flagged)
    return {
        "reviewed": len(flagged),
        "coded": len(identifiers),
        "flagged_coded": len(identifiers & flagged),
        "human_agreement": human_agreement(kept),
        "human_function": human_function_agreement(kept),
        "model_scores": model_scores(kept, runs, design, kept_candidates),
        "corrected_shares": (
            [] if design is None else corrected_shares(kept, model, design, kept_candidates)
        ),
    }
