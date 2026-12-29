"""Temporal series, and where they change.

The Council speaks many times more in the 2020s than in the 1940s, so a raw
count is a measure of its growing verbosity before it is a measure of anything
else. Every
series here therefore ships with two denominators:

    speech_rate  speeches containing the term / speeches held
    token_rate   occurrences / words, per 100,000

Exploratory change points are found by **binary segmentation**: split the series where the
split most reduces the residual sum of squares, keep the split only if a
permutation diagnostic says a reordering of the same values rarely does as well,
then recurse into the two halves. That exchangeability null does not represent
trend or serial dependence — a smoothly rising series will hand back a break at
its midpoint — and repeated recursive tests are not a family-wise-error guarantee.
Those caveats travel with the output. Denominator-aware modelling is provided
separately by denominator-aware binomial and Poisson likelihood scans; the
exploratory detector must not be presented as confirmatory evidence.

No `ruptures` dependency: on 79 annual points the whole search is a few
milliseconds of numpy, and a method this consequential is better read than
imported.

Three things the rates carry since the review of 1 September 2026. Every
`speech_rate` travels with its Wilson 95% interval (:func:`wilson_interval`),
so a share of 60 speeches and a share of 6,000 are no longer the same number
on a chart. The rate change-point test no longer treats speeches as
independent trials: its null is built by permuting *meetings* across periods
(:func:`meeting_blocks`, :func:`rate_change_point`), so a single debate that
holds two hundred occurrences counts as one draw rather than two hundred. And
`token_rate` divides by the `words` column 02 counts with
`lib.lexical.TOKEN_RE`, not by the codebook's `tokens` — §3.3 of the review.
The codebook counts punctuation and numbers as tokens, so it stood 12.7% above
the word count and every "per 100,000 words" figure ran 11.3% below the label
it carried. The name `token_rate` stays: it is the key of a published payload,
of a URL the reader can share and of the committed contract, and a rename would
cost all three to say what the word "words" on the axis already says. Its unit
is the word this study counts, and :func:`denominators` publishes both columns
so a reader can see which was divided by.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .paths import EVENTS, rel

#: Token rates are quoted per this many words.
RATE_PER = 100_000

#: The closed vocabulary of `config/events.csv`. A typo becomes a new category
#: and silently splits the overlay, so the set is checked on load.
EVENT_KINDS = frozenset(
    {"atrocity", "conflict", "council", "institutional", "legal", "contested"}
)


#: The kinds of measure a series can be cut for. One, since R7: a term, or a
#: derived measure published beside the terms. `registers` and `sets` were the
#: other two, and they were roll-ups over several terms at once — a line whose
#: movement no reader could attribute to a word. The function below is kept as
#: the single place a measure's columns are named, rather than folded away into
#: an f-string at each call site.
MEASURE_KINDS = frozenset({"terms"})


def columns_for(kind: str, name: str) -> tuple[str, str | None]:
    """``(has_column, count_column)`` for a measure of the given kind."""
    if kind not in MEASURE_KINDS:
        raise ValueError(f"unknown measure kind {kind!r}; use one of {sorted(MEASURE_KINDS)}")
    return f"has_{name}", f"n_{name}"


# --- Periods and denominators ---------------------------------------------


#: The frequencies :func:`period` understands, coarsest first.
FREQUENCIES = ("year", "quarter", "month")


def period(frame: pd.DataFrame, freq: str) -> pd.Series:
    """Label each speech with the period it falls in.

    ``year`` gives integers, ``quarter`` gives strings like ``2014Q3`` and
    ``month`` gives ``2014-07``; all three serialise straight to JSON, which a
    pandas Period does not, and all three sort chronologically as they are.
    """
    if freq == "year":
        return frame["year"].astype("int64")
    if freq == "quarter":
        return frame["date"].dt.to_period("Q").astype(str)
    if freq == "month":
        return frame["date"].dt.strftime("%Y-%m")
    raise ValueError(f"unknown frequency {freq!r}; use one of {', '.join(FREQUENCIES)}")


def month_grid(first_year: int, last_year: int) -> list[str]:
    """Every month between two years, whether or not the Council met in it.

    A grid rather than the observed months, because the figure this feeds is a
    grid: a cell with no key is drawn by whatever the consumer does with a
    missing value, and on a heatmap that is white — the colour a *zero* has. An
    unobserved month is written with a denominator of nothing and withheld by
    :func:`withhold_below` like any other short month, so "the Council did not
    meet" and "too few speeches to divide by" arrive as the same refusal rather
    than as a measurement.
    """
    if last_year < first_year:
        raise ValueError(f"{last_year} is before {first_year}")
    return [f"{year}-{month:02d}" for year in range(first_year, last_year + 1) for month in range(1, 13)]


def quarter_grid(first: str, last: str) -> list[str]:
    """Every quarter from `first` to `last`, as :func:`period` labels them.

    The same argument as :func:`month_grid`, on the quarterly axis. Between
    1946 and 2026 the Council went eight whole quarters without a recorded
    speech — two of them in 1953, two in 1959 — and a series built from the
    observed quarters alone has no place for them: a chart on those labels
    joins 1952Q4 to 1953Q3 as if they were neighbours. Bounded by the first and
    last observed quarters rather than by whole years, so the grid never
    reaches past the end of the record.
    """
    def parse(label: str) -> tuple[int, int]:
        year, _, quarter = str(label).partition("Q")
        if not (year.isdigit() and quarter in {"1", "2", "3", "4"}):
            raise ValueError(f"{label!r} is not a quarter such as 2014Q3")
        return int(year), int(quarter)

    (year, quarter), stop = parse(first), parse(last)
    if stop < (year, quarter):
        raise ValueError(f"{last} is before {first}")
    out = []
    while (year, quarter) <= stop:
        out.append(f"{year}Q{quarter}")
        year, quarter = (year, quarter + 1) if quarter < 4 else (year + 1, 1)
    return out


def month_of_year(frame: pd.DataFrame) -> pd.Series:
    """The calendar month a speech falls in, 1-12, pooled across the corpus.

    Deliberately not a value :func:`period` returns. Pooling thirty-two Junes
    is a different question from any single month with a different denominator,
    and the two must not be drawn on one scale: a column read is a second
    figure beside the grid, not a margin of it. Keeping it out of the frequency
    vocabulary is what stops a caller reaching it by asking for a period.
    """
    return frame["date"].dt.month.astype("int64")


def denominators(frame: pd.DataFrame, periods: pd.Series, index=None) -> pd.DataFrame:
    """Speeches, words, codebook tokens and meetings held in each period.

    This is what every rate divides by, so it is computed once from the whole
    corpus and passed down rather than re-derived per term.

    `words` is the denominator; `tokens` is the codebook's own count over the
    full texts and is carried beside it because a reader comparing a rate here
    with the dataset's documentation is entitled to see both numbers rather
    than to discover that they differ. Which of the two a rate divides by is
    decided once, in :func:`measure`.

    `index` reindexes onto a declared set of periods — see :func:`month_grid` —
    so that a period nobody spoke in is a row of zeros rather than an absence.
    """
    out = frame.groupby(periods, sort=True).agg(
        speeches=("row_id", "size"),
        words=("words", "sum"),
        tokens=("tokens", "sum"),
        meetings=("meeting_symbol", "nunique"),
    )
    if index is not None:
        out = out.reindex(list(index), fill_value=0)
    out.index.name = "period"
    return out


#: The 97.5th percentile of the standard normal: a two-sided 95% interval.
Z95 = 1.959963984540054


def wilson_interval(
    successes, trials, z: float = Z95
) -> tuple[np.ndarray, np.ndarray]:
    """Wilson score interval for a binomial share, elementwise.

    Every `speech_rate` on the site is a proportion with a known denominator,
    and until this existed none of them said how wide it was. Wilson rather
    than the Wald ±1.96·sqrt(p(1-p)/n): at the shares this corpus runs at (about 3%)
    and the denominators an actor or a month can have (tens of speeches), Wald
    dips below zero and covers the truth far less often than it claims. Wilson
    is the interval Brown, Cai and DasGupta (2001) recommend for exactly that
    regime, and it is what :func:`_rate_interval` already used for a segment
    rate; it is now one function so the two cannot drift apart.

    Returns ``(low, high)`` as float arrays. A zero denominator gives NaN on
    both sides — no interval is the honest answer for a share of nothing — and
    a withheld rate is blanked downstream by :func:`withhold_below` on the same
    rule as the rate itself.
    """
    k = np.asarray(successes, dtype=float)
    n = np.asarray(trials, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        p = np.where(n > 0, k / np.where(n > 0, n, 1.0), np.nan)
        denominator = 1.0 + z**2 / n
        centre = (p + z**2 / (2.0 * n)) / denominator
        margin = z * np.sqrt(p * (1.0 - p) / n + z**2 / (4.0 * n**2)) / denominator
    low = np.where(n > 0, np.clip(centre - margin, 0.0, 1.0), np.nan)
    high = np.where(n > 0, np.clip(centre + margin, 0.0, 1.0), np.nan)
    # Exact at the ends: a share of none is bounded below by 0 and a share of
    # all by 1, and the arithmetic lands a rounding error short of both.
    low = np.where((n > 0) & (k <= 0), 0.0, low)
    high = np.where((n > 0) & (k >= n), 1.0, high)
    return low, high


def design_effect(
    counts: np.ndarray, exposure: np.ndarray, *, family: str = "binomial"
) -> float:
    """How many times wider clustering in meetings makes a rate's variance.

    One entry per meeting. Speeches in one debate are not independent draws:
    the ratio estimator's variance over whole meetings is divided by the
    variance the same total would have if every speech stood alone. Never below
    one, so clustering can widen an interval and not narrow it. A rate resting
    on a single meeting has no second meeting to compare it with, and counts as
    one draw even when all or none of its speeches matched; a multi-meeting cell
    with all or none matched has no observable within-meeting spread and falls
    back to treating each meeting as one effective draw (`total / n_meetings`).
    """
    c = np.asarray(counts, dtype=float)
    n = np.asarray(exposure, dtype=float)
    held = n > 0
    c, n = c[held], n[held]
    total = float(n.sum())
    if total <= 0:
        return 1.0
    if c.size < 2:
        return max(1.0, total if family == "binomial" else max(float(c.sum()), 1.0))
    rate = float(c.sum()) / total
    alone = rate * (1 - rate) / total if family == "binomial" else rate / total
    if alone <= 0:
        return max(1.0, total / float(c.size)) if family == "binomial" else 1.0
    clustered = c.size / (c.size - 1) * float(((c - rate * n) ** 2).sum()) / total**2
    return max(1.0, clustered / alone)


def clustered_wilson(
    frame: pd.DataFrame,
    labels: pd.Series,
    clusters: pd.Series,
    has_column: str,
) -> pd.DataFrame:
    """Wilson bounds per label, with each denominator cut to its effective size.

    The speeches of a label are grouped by meeting, the :func:`design_effect` of
    that grouping measured, and Wilson applied to the successes and trials
    divided by it, so a delegation heard in two debates is not given the
    precision of one heard in forty.
    """
    per_meeting = (
        pd.DataFrame(
            {
                "label": labels.to_numpy(),
                "cluster": clusters.to_numpy(),
                "has": frame[has_column].astype(bool).to_numpy(),
            }
        )
        .groupby(["label", "cluster"], sort=True, observed=True)["has"]
        .agg(["sum", "size"])
    )
    rows = {}
    for label, block in per_meeting.groupby(level=0, sort=True):
        k, n = block["sum"].to_numpy(dtype=float), block["size"].to_numpy(dtype=float)
        effect = design_effect(k, n)
        low, high = wilson_interval(k.sum() / effect, n.sum() / effect)
        rows[label] = (float(low), float(high))
    return pd.DataFrame.from_dict(rows, orient="index", columns=["low", "high"])


def measure(
    frame: pd.DataFrame,
    periods: pd.Series,
    totals: pd.DataFrame,
    has_column: str,
    count_column: str | None,
    *,
    clusters: pd.Series | None = None,
) -> pd.DataFrame:
    """One term's series: speeches, occurrences, both rates, and the interval.

    Reindexed onto `totals`, so a term absent from a period reads as a zero
    rather than dropping the period from the chart.

    `speech_rate_low` and `speech_rate_high` are the Wilson 95% bounds of the
    speech rate, computed here beside the rate so that every consumer — the
    annual chart, a speaker's row — gets the same interval by the same
    arithmetic rather than its own. Given `clusters`, the meeting of each
    speech, they are :func:`clustered_wilson`'s and allow for speeches sharing
    a debate.

    ``count_column=None`` is for a *corpus predicate* — a named population such
    as R8's genocide-free atrocity speeches, which a speech either belongs to or
    does not. It has no occurrence count, because counting the member phrases
    would count a speech saying both "war crimes" and "ethnic cleansing" twice.
    Such a series reports speeches and the speech rate; occurrences and the
    token rate come back empty rather than plausible-looking. It is the only
    thing on this site that reads over several terms at once, and it is
    deliberately a population and not a measure — see
    :func:`lib.scopes.comparison_corpora`.
    """
    aggregated = {"speeches": (has_column, "sum")}
    if count_column is not None:
        aggregated["occurrences"] = (count_column, "sum")

    grouped = frame.groupby(periods, sort=True).agg(**aggregated)
    grouped = grouped.reindex(totals.index, fill_value=0)

    out = pd.DataFrame(index=totals.index)
    out["speeches"] = grouped["speeches"].astype("int64")
    out["speech_rate"] = out["speeches"] / totals["speeches"]
    low, high = wilson_interval(out["speeches"].to_numpy(), totals["speeches"].to_numpy())
    if clusters is not None:
        bounds = clustered_wilson(frame, periods, clusters, has_column).reindex(totals.index)
        low, high = bounds["low"].to_numpy(), bounds["high"].to_numpy()
    out["speech_rate_low"] = low
    out["speech_rate_high"] = high
    if count_column is None:
        out["occurrences"] = pd.NA
        out["token_rate"] = pd.NA
    else:
        out["occurrences"] = grouped["occurrences"].astype("int64")
        out["token_rate"] = out["occurrences"] / totals["words"] * RATE_PER
    return out


# --- Meeting-clustered intervals ------------------------------------------

#: Resamples behind a meeting-clustered interval, and the seed they are drawn with.
CLUSTER_RESAMPLES = 999
CLUSTER_SEED = 20260924


def meeting_bootstrap(
    frame: pd.DataFrame,
    periods: pd.Series,
    index: pd.Index,
    flags: dict[str, str],
    *,
    resamples: int = CLUSTER_RESAMPLES,
    seed: int = CLUSTER_SEED,
) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """95% percentile intervals on each flag's speech rate, resampling meetings.

    The Wilson bounds treat every speech as an independent trial. The Council
    does not speak that way: one debate on Srebrenica puts forty speeches
    saying *genocide* into a year at once, and a year with two such debates is
    not twice as certain as a year with one. Here each period's meetings are
    drawn with replacement, every speech of a drawn meeting coming with it, and
    the rate is recomputed on each draw (docs/ROADMAP.md, RV19). Under this
    scheme the band is wide where a year's word depends on a few sessions.

    **It is not a replacement for the Wilson interval, and can be narrower.** A
    percentile bootstrap returns only rates its own resamples produce. Where no
    meeting of a period used the term every resample is zero and the interval
    is 0 to 0, which says "certainly never" about a period Wilson bounds at
    about 3/n; with one term-bearing meeting the upper bound is whatever two or
    three copies of it give. On the 1946-2026 corpus that is 73 of 314 quarters
    and 7 of 81 years for `genocide` alone. A consumer therefore draws the
    envelope of the two intervals (`bandBounds` in the dashboard), and anything
    else that reads these bounds must do the same or say why not.

    `flags` maps a measure name to its boolean `has_` column. All measures of a
    period share one draw of meetings, so their intervals are comparable; the
    draw is a multinomial count per meeting, which makes each resample a
    weighted sum rather than a copy of the corpus. A period with no meetings
    gets NaN on both sides, as a Wilson bound on nothing does.

    These intervals treat the meetings of a period as exchangeable draws, which
    they are not: they describe how much a year's rate rests on a few sessions,
    not uncertainty about a count that is exhaustive.
    """
    rng = np.random.default_rng(seed)
    names = list(flags)
    keyed = frame.assign(_period=periods.to_numpy())
    grouped = keyed.groupby(["_period", "meeting_symbol"], sort=True)
    per_meeting = grouped.agg(
        speeches=("row_id", "size"), **{name: (flags[name], "sum") for name in names}
    )
    out = {name: (np.full(len(index), np.nan), np.full(len(index), np.nan)) for name in names}
    positions = {period: at for at, period in enumerate(index)}
    for period, block in per_meeting.groupby(level=0, sort=True):
        at = positions.get(period)
        if at is None:
            continue
        meetings = len(block)
        weights = rng.multinomial(meetings, np.full(meetings, 1 / meetings), size=resamples)
        denominators = weights @ block["speeches"].to_numpy(dtype=float)
        numerators = weights @ block[names].to_numpy(dtype=float)
        with np.errstate(divide="ignore", invalid="ignore"):
            rates = numerators / denominators[:, None]
        low, high = np.nanpercentile(rates, [2.5, 97.5], axis=0)
        for column, name in enumerate(names):
            out[name][0][at] = low[column]
            out[name][1][at] = high[column]
    return out


def _kitagawa(
    n1: np.ndarray, h1: np.ndarray, n2: np.ndarray, h2: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """Composition and within, per group, over the last axis; see `rate_decomposition`."""
    w1 = n1 / n1.sum(axis=-1, keepdims=True)
    w2 = n2 / n2.sum(axis=-1, keepdims=True)
    r1 = np.divide(h1, n1, out=np.zeros_like(h1), where=n1 > 0)
    r2 = np.divide(h2, n2, out=np.zeros_like(h2), where=n2 > 0)
    r1, r2 = np.where(n1 > 0, r1, r2), np.where(n2 > 0, r2, r1)
    return (w2 - w1) * (r1 + r2) / 2, (r2 - r1) * (w1 + w2) / 2


def rate_decomposition(
    frame: pd.DataFrame,
    periods: pd.Series,
    has_column: str,
    group_column: str,
    *,
    resamples: int = CLUSTER_RESAMPLES,
    seed: int = CLUSTER_SEED,
) -> list[dict[str, object]]:
    """How much of each change in a speech rate is composition, and how much use.

    Between consecutive periods, the change in the share of speeches carrying
    the term is split (Kitagawa, 1955) into a **composition** part — the
    Council spending more of its speeches on the groups where the word was
    already common — and a **within** part, the word becoming more or less
    common inside the same groups:

        change = sum_g (w2 - w1)(r1 + r2)/2  +  sum_g (r2 - r1)(w1 + w2)/2

    with `w` a group's share of the period's speeches and `r` the rate inside
    it. The two parts add to the change exactly. A group present in one period
    only has no rate in the other; its rate is carried across, so its whole
    contribution is composition — a new agenda item arriving is a change in
    what the Council talks about, not in how (docs/ROADMAP.md, RV18).

    **That rule decides the answer where groups rarely last.** `common` is the
    share of each period's speeches in groups both periods hold; under a fine
    grouping it can be small, and the rest is composition by definition. The
    95% intervals resample each period's meetings whole.
    """
    keyed = pd.DataFrame(
        {
            "period": periods.to_numpy(),
            "group": frame[group_column].astype("string").fillna("Unknown").to_numpy(),
            "meeting": frame["meeting_symbol"].to_numpy(),
            "has": frame[has_column].astype(bool).to_numpy(),
        }
    )
    tables = {}
    for name, block in keyed.groupby("period", sort=True):
        cells = block.groupby(["meeting", "group"], sort=True)["has"].agg(["size", "sum"])
        tables[name] = tuple(
            cells[column].unstack(fill_value=0).astype(float) for column in ("size", "sum")
        )
    rng = np.random.default_rng(seed)
    out: list[dict[str, object]] = []
    for first, second in itertools.pairwise(tables):
        groups = tables[first][0].columns.union(tables[second][0].columns)
        size1, sum1, size2, sum2 = (
            table.reindex(columns=groups, fill_value=0).to_numpy()
            for table in (*tables[first], *tables[second])
        )
        n1, h1, n2, h2 = (table.sum(axis=0) for table in (size1, sum1, size2, sum2))
        by_group, inside = _kitagawa(n1, h1, n2, h2)
        contributions = by_group + inside
        top = np.argsort(-np.abs(contributions))[:5]
        shared = (n1 > 0) & (n2 > 0)

        drawn = []
        for sizes, sums in ((size1, sum1), (size2, sum2)):
            meetings = len(sizes)
            weights = rng.multinomial(meetings, np.full(meetings, 1 / meetings), size=resamples)
            drawn += [weights @ sizes, weights @ sums]
        parts = _kitagawa(*drawn)
        intervals = [
            [round(float(bound), 6) for bound in np.percentile(part.sum(axis=1), [2.5, 97.5])]
            for part in parts
        ]

        before, after = float(h1.sum() / n1.sum()), float(h2.sum() / n2.sum())
        out.append(
            {
                "from": first.item() if hasattr(first, "item") else first,
                "to": second.item() if hasattr(second, "item") else second,
                "rate_from": round(before, 6),
                "rate_to": round(after, 6),
                "change": round(after - before, 6),
                "composition": round(float(by_group.sum()), 6),
                "within": round(float(inside.sum()), 6),
                "composition_ci95": intervals[0],
                "within_ci95": intervals[1],
                "common": [
                    round(float(n1[shared].sum() / n1.sum()), 6),
                    round(float(n2[shared].sum() / n2.sum()), 6),
                ],
                "largest": [
                    {"group": str(groups[i]), "contribution": round(float(contributions[i]), 6)}
                    for i in top
                    if contributions[i] != 0
                ],
            }
        )
    return out


# --- Withholding a rate the denominator cannot carry -----------------------
#
# An annual series never needed this: the thinnest year in the corpus holds a
# thousand speeches. A month need not, and the shortest here holds four. The
# arithmetic below is what decides when a rate may be published at all, and it
# lives here rather than in `lib.actors` — which is where it was first written —
# because it is a fact about denominators rather than about countries. Both
# consumers declare their own threshold and derive it from the same function.


#: Speeches a month must hold before its rates are published.
#:
#: Derived, not declared: at the corpus prevalence of about 2.5%, observing no
#: term-bearing speech in n tries only puts a 95% ceiling below that prevalence
#: once n reaches about 119 (:func:`informative_zero_minimum`). Below it, an
#: empty month means "the Council barely sat" rather than "the Council was
#: quiet" — and on a heatmap the two are the same white square. `build_monthly`
#: recomputes the requirement against the corpus it loads and says so if 125
#: stops meeting it. It is the same number `lib.actors` declares for a
#: speaker's slice, by the same argument applied to a different denominator,
#: and not by inheritance.
MIN_SPEECHES_PER_MONTH = 125

#: The same minimum, for a year, a quarter and a cell of a breakdown.
#:
#: Until November 2026 only the monthly grid withheld anything, on the grounds
#: that "a year and a quarter always hold thousands of speeches". That was true
#: of the 1992-2023 corpus this step was written for and stopped being true
#: when the record was extended to 1946: 1959 holds 86 speeches in four
#: meetings, 39 quarters hold fewer than 125 and three fewer than 30, and a
#: split by speaker group has cells of one speech. Their rates were published
#: and drawn like any other — `icj` peaked at 25.7% on 9 of 35 speeches, and
#: one non-state speech in 1993 set a chart's axis to 100%. One rule now, at
#: every grain: the counts are always written, and a rate needs the
#: denominator at which a zero would mean something.
MIN_SPEECHES_PER_PERIOD = MIN_SPEECHES_PER_MONTH


def zero_ceiling(n: int, alpha: float = 0.05) -> float:
    """Upper 95% bound on a rate when none of `n` speeches carried the term.

    Exact rather than the 3/n rule of thumb it is within a few per cent of at
    these sizes. This is the claim a blank cell on a heatmap or a blank country
    on a map is making, and the minimums built on it keep that claim honest.
    """
    if n <= 0:
        return 1.0
    return 1.0 - alpha ** (1.0 / n)


def informative_zero_minimum(rate: float, alpha: float = 0.05) -> int:
    """Smallest denominator at which a zero is evidence of running below `rate`.

    The inverse of :func:`zero_ceiling`. Feeding it the corpus's own prevalence
    turns "how many speeches is enough" from a preference into a number the data
    supplies, and lets a step check that a declared threshold still earns its
    justification after the lexicon moves.
    """
    if not 0 < rate < 1:
        raise ValueError(f"rate must lie strictly between 0 and 1, got {rate!r}")
    return max(1, math.ceil(math.log(alpha) / math.log1p(-rate)))


def withhold_below(frame: pd.DataFrame, held: pd.Series, minimum: int) -> pd.DataFrame:
    """Blank the rates a denominator this small cannot support.

    The counts stay. A month with forty speeches that carried the word once did
    exactly that, and the reader is entitled to the forty and the one; what they
    are not entitled to is 2.5%, which would sit on a heatmap beside a figure
    computed over a thousand speeches and be read off the same colour bar.

    `sufficient` is written for every row rather than only the failing ones, so
    a consumer has a flag to test instead of inferring the gate from a null —
    which is the difference between "withheld" and "the pipeline lost it".
    """
    out = frame.copy()
    out["sufficient"] = held.reindex(out.index) >= minimum
    for column in ("speech_rate", "speech_rate_low", "speech_rate_high", "token_rate"):
        if column in out.columns:
            out.loc[~out["sufficient"], column] = np.nan
    return out


def rates(values, digits: int) -> list[float | None]:
    """A rate column as JSON.

    A withheld rate is `null`, never `NaN`: `json.dumps` writes the latter
    happily and no browser will parse it back. This is also the one place the
    distinction between "withheld" and "zero" is preserved on the way out, which
    is the whole argument for withholding in the first place.
    """
    return [None if pd.isna(v) else round(float(v), digits) for v in values]


def breakdown(
    frame: pd.DataFrame,
    periods: pd.Series,
    by: str,
    has_column: str,
    count_column: str | None,
    top: int | None = None,
    other: str = "Other",
) -> pd.DataFrame:
    """A term's series split by a categorical column.

    Long form — one row per (period, category) — because that is what both a
    stacked area chart and a crosstab want, and it keeps zero-filled cells out
    of the payload. `top` folds everything below the n most-spoken categories
    into a single row so a 99-way agenda split stays legible; the fold is by
    total speeches, not by term hits, so a rare category cannot be promoted by
    a single mention.
    """
    labels = frame[by].astype("string").fillna("Unknown")
    if top is not None and labels.nunique() > top:
        keep = set(labels.value_counts().head(top).index)
        labels = labels.where(labels.isin(keep), other)

    aggregated = {
        "held": ("row_id", "size"),
        "words": ("words", "sum"),
        "tokens": ("tokens", "sum"),
        "speeches": (has_column, "sum"),
    }
    if count_column is not None:
        aggregated["occurrences"] = (count_column, "sum")

    # Named before grouping so reset_index lands on `period` and `by` directly,
    # rather than on whatever column the labels happened to be derived from.
    grouped = (
        frame.groupby([periods.rename("period"), labels.rename(by)], sort=True)
        .agg(**aggregated)
        .reset_index()
    )
    grouped["speech_rate"] = grouped["speeches"] / grouped["held"]
    # One label per (period, category) cell, so a cell's interval allows for its
    # speeches sharing meetings; `ngroup` numbers them in the order above.
    cells = frame.groupby([periods.rename("period"), labels.rename(by)], sort=True).ngroup()
    bounds = clustered_wilson(frame, cells, frame["meeting_symbol"], has_column)
    grouped["speech_rate_low"] = bounds["low"].reindex(range(len(grouped))).to_numpy()
    grouped["speech_rate_high"] = bounds["high"].reindex(range(len(grouped))).to_numpy()
    if count_column is None:
        grouped["occurrences"] = pd.NA
        grouped["token_rate"] = pd.NA
    else:
        grouped["token_rate"] = grouped["occurrences"] / grouped["words"] * RATE_PER
    return grouped


# --- Change points ---------------------------------------------------------


@dataclass(frozen=True)
class Break:
    """A detected regime shift, reported with the evidence for it."""

    index: int  #: position in the series; the break falls *before* it
    label: str  #: the period the new regime starts in
    gain: float  #: residual sum of squares removed by the split
    p_value: float  #: permutation test against a reordering of the same values
    before: float  #: mean of the segment left of the break
    after: float  #: mean of the segment right of it
    interval_start: int  #: start of the sub-interval whose gain was tested
    interval_stop: int  #: exclusive stop of that sub-interval

    @property
    def ratio(self) -> float:
        """How many times higher the series runs after the break."""
        return self.after / self.before if self.before else float("nan")

    def as_dict(self) -> dict[str, object]:
        return {
            "index": self.index,
            "label": self.label,
            "gain": round(self.gain, 8),
            "p_value": round(self.p_value, 5),
            "before": self.before,
            "after": self.after,
            "ratio": self.ratio,
            "interval_start": self.interval_start,
            "interval_stop": self.interval_stop,
        }


@dataclass(frozen=True)
class SplitPlan:
    """Every (interval, split) pair a scan of an n-point series considers.

    Built once per series length and reused across permutations: the indices do
    not depend on the values, so a 2,000-trial test is 2,000 vectorised passes
    over the same arrays rather than 2,000 nested loops.
    """

    n: int
    min_size: int
    starts: np.ndarray
    splits: np.ndarray
    stops: np.ndarray
    left: np.ndarray  #: points left of each split
    right: np.ndarray  #: points right of it

    def __len__(self) -> int:
        return int(self.starts.size)


def plan_splits(n: int, min_size: int, max_intervals: int = 500) -> SplitPlan:
    """Enumerate the sub-intervals to search, and the splits inside each.

    Classic binary segmentation only ever splits a segment as a whole, which
    makes it blind to a *bump*: a series that rises and falls back has no single
    informative split, so the search stops before it ever looks inside. This
    corpus is bump-shaped — 1993-96 and 2013-15 both rise and subside — so the
    scan runs over sub-intervals too, which is Wild Binary Segmentation
    (Fryzlewicz 2014, Annals of Statistics 42(6)).

    Gains from intervals of different lengths compare directly: the reduction in
    residual sum of squares equals the squared CUSUM statistic, which already
    carries the length normalisation. Nothing further is needed to stop a long
    interval winning on size alone.

    Exhaustive while that stays under `max_intervals` — true at the 79 annual
    points this pipeline runs on — and a doubling ladder of interval lengths
    beyond it. Both are deterministic, so a series always yields the same plan
    and the permutation null is calibrated on exactly the search that produced
    the observed statistic.
    """
    if min_size < 1:
        raise ValueError("min_size must be at least 1")

    narrowest = 2 * min_size
    if n < narrowest:
        empty = np.empty(0, dtype=np.int64)
        return SplitPlan(n, min_size, empty, empty, empty, empty, empty)

    lengths: list[int] = list(range(narrowest, n + 1))
    if sum(n - length + 1 for length in lengths) > max_intervals:
        ladder, length = [], narrowest
        while length < n:
            ladder.append(length)
            length *= 2
        lengths = [*ladder, n]

    starts, splits, stops = [], [], []
    for length in lengths:
        for a in range(n - length + 1):
            b = a + length
            for t in range(a + min_size, b - min_size + 1):
                starts.append(a)
                splits.append(t)
                stops.append(b)

    start_index = np.asarray(starts, dtype=np.int64)
    split_index = np.asarray(splits, dtype=np.int64)
    stop_index = np.asarray(stops, dtype=np.int64)
    return SplitPlan(
        n=n,
        min_size=min_size,
        starts=start_index,
        splits=split_index,
        stops=stop_index,
        left=split_index - start_index,
        right=stop_index - split_index,
    )


def gains(values: np.ndarray, plan: SplitPlan) -> np.ndarray:
    """Residual sum of squares removed by each planned split.

    ``n1 * n2 / (n1 + n2) * (mean_left - mean_right) ** 2`` — algebraically the
    same quantity as ``rss(whole) - rss(left) - rss(right)``, but written from
    prefix sums so every candidate is evaluated in one vectorised pass, and
    without the cancellation that differencing two large sums of squares invites.
    """
    if values.size != plan.n:
        raise ValueError(f"{values.size} values against a plan for {plan.n}")
    if len(plan) == 0:
        return np.empty(0, dtype=float)

    cumulative = np.concatenate(([0.0], np.cumsum(values)))
    left_sum = cumulative[plan.splits] - cumulative[plan.starts]
    right_sum = cumulative[plan.stops] - cumulative[plan.splits]
    difference = left_sum / plan.left - right_sum / plan.right
    return plan.left * plan.right / (plan.left + plan.right) * difference**2


def best_candidate(values: np.ndarray, plan: SplitPlan) -> tuple[int, int, int, float]:
    """The strongest ``(start, split, stop, gain)`` in a plan."""
    found = gains(values, plan)
    if found.size == 0:
        return -1, -1, -1, 0.0
    best = int(np.argmax(found))
    gain = float(found[best])
    if gain <= 0:
        return -1, -1, -1, 0.0
    return (
        int(plan.starts[best]),
        int(plan.splits[best]),
        int(plan.stops[best]),
        gain,
    )


def best_split(values: np.ndarray, plan: SplitPlan) -> tuple[int, float]:
    """The strongest split anywhere in the plan, or ``(-1, 0.0)`` if none."""
    _, split, _, gain = best_candidate(values, plan)
    return split, gain


def permutation_p(
    values: np.ndarray, gain: float, plan: SplitPlan, trials: int, rng: np.random.Generator
) -> float:
    """How often a reordering of these values splits at least as well.

    The null is "these values in no particular order" and the statistic is the
    maximum over the whole plan, so searching more sub-intervals lifts the null
    as much as it lifts the observed value. The extra search power does not buy
    false positives.

    The observed statistic counts itself in both numerator and denominator
    (Phipson & Smyth 2010), so the smallest reportable p-value is
    ``1 / (trials + 1)`` rather than an unbelievable zero.
    """
    if gain <= 0 or len(plan) == 0:
        return 1.0
    shuffled = values.copy()
    at_least = 1
    for _ in range(trials):
        rng.shuffle(shuffled)
        if gains(shuffled, plan).max() >= gain:
            at_least += 1
    return at_least / (trials + 1)


def change_points(
    values,
    labels,
    *,
    min_size: int = 4,
    max_breaks: int = 4,
    alpha: float = 0.05,
    trials: int = 2_000,
    max_intervals: int = 500,
    seed: int = 20_260_807,
) -> list[Break]:
    """Segment a series, testing every split before accepting it.

    Greedy: take the strongest split available anywhere, test it, and only
    recurse into a segment that yielded a diagnostic split. A segment whose best
    split fails is closed, which bounds the number of follow-up tests but does not
    turn the exploratory recursion into family-wise-error-controlled inference.
    """
    raw = np.asarray(values, dtype=float)
    labels = list(labels)
    if raw.size != len(labels):
        raise ValueError(f"{raw.size} values against {len(labels)} labels")

    # Centring changes no gain but removes the cancellation that small rates
    # (~0.02) would otherwise suffer in the prefix sums.
    centred = raw - raw.mean() if raw.size else raw

    rng = np.random.default_rng(seed)
    plans: dict[int, SplitPlan] = {}
    found: list[Break] = []
    segments: list[tuple[int, int]] = [(0, raw.size)]

    def plan_for(length: int) -> SplitPlan:
        if length not in plans:
            plans[length] = plan_splits(length, min_size, max_intervals)
        return plans[length]

    while segments and len(found) < max_breaks:
        candidates = []
        for start, stop in segments:
            left, at, right, gain = best_candidate(
                centred[start:stop], plan_for(stop - start)
            )
            if at >= 0:
                candidates.append(
                    (gain, start, stop, start + left, start + at, start + right)
                )
        if not candidates:
            break

        gain, start, stop, interval_start, at, interval_stop = max(candidates)
        segments.remove((start, stop))

        # Tested once: a second call would advance the generator and report a
        # p-value other than the one the decision was made on.
        p_value = permutation_p(centred[start:stop], gain, plan_for(stop - start), trials, rng)
        if p_value > alpha:
            continue

        found.append(
            Break(
                index=at,
                label=str(labels[at]),
                gain=gain,
                p_value=p_value,
                before=float(raw[interval_start:at].mean()),
                after=float(raw[at:interval_stop].mean()),
                interval_start=interval_start,
                interval_stop=interval_stop,
            )
        )
        segments += [(start, at), (at, stop)]

    return sorted(found, key=lambda b: b.index)


# --- Denominator-aware change inference -----------------------------------


def _binomial_log_likelihood(successes: np.ndarray, trials: np.ndarray) -> np.ndarray:
    """The fitted log-likelihood of each segment, from its totals alone."""
    eps = np.finfo(float).eps
    held = trials > 0
    rate = np.divide(successes, trials, out=np.full(trials.shape, 0.5), where=held)
    rate = np.clip(rate, eps, 1 - eps)
    fitted = successes * np.log(rate) + (trials - successes) * np.log1p(-rate)
    return np.where(held, fitted, 0.0)


def _poisson_log_likelihood(counts: np.ndarray, exposure: np.ndarray) -> np.ndarray:
    held = exposure > 0
    rate = np.divide(counts, exposure, out=np.ones(exposure.shape), where=held)
    rate = np.maximum(rate, np.finfo(float).eps)
    # Terms independent of the fitted rate cancel in every split comparison.
    return np.where(held, counts * np.log(rate) - rate * exposure, 0.0)


def likelihood_gains(
    counts: np.ndarray,
    exposure: np.ndarray,
    candidates: np.ndarray,
    family: str,
) -> np.ndarray:
    """Likelihood-ratio gain for each candidate breakpoint.

    Both likelihoods depend on a segment through its two totals, so every
    split is read off one pair of running sums.
    """
    likelihood = {
        "binomial": _binomial_log_likelihood,
        "poisson": _poisson_log_likelihood,
    }.get(family)
    if likelihood is None:
        raise ValueError("family must be 'binomial' or 'poisson'")
    split = np.asarray(candidates, dtype=int)
    running_counts = np.concatenate([[0.0], np.cumsum(counts, dtype=float)])
    running_exposure = np.concatenate([[0.0], np.cumsum(exposure, dtype=float)])
    before_c, before_n = running_counts[split], running_exposure[split]
    total_c, total_n = running_counts[-1], running_exposure[-1]
    return 2 * (
        likelihood(before_c, before_n)
        + likelihood(total_c - before_c, total_n - before_n)
        - likelihood(np.atleast_1d(total_c), np.atleast_1d(total_n))
    )


def _rate_interval(
    count: float, exposure: float, family: str, effect: float = 1.0
) -> tuple[float, float]:
    """Approximate 95% interval for one aggregated segment rate.

    `effect` is the segment's :func:`design_effect`: the count and the exposure
    are divided by it, which leaves the rate alone and widens the interval.
    """
    count, exposure = count / effect, exposure / effect
    if exposure <= 0:
        return float("nan"), float("nan")
    if family == "binomial":
        low, high = wilson_interval(count, exposure)
        return float(low), float(high)
    rate = count / exposure
    if count == 0:
        # The upper end of a two-sided 95% interval, as every other bound here is.
        return 0.0, -np.log(0.025) / exposure
    factor = np.exp(Z95 / np.sqrt(count))
    return rate / factor, rate * factor


def meeting_blocks(
    frame: pd.DataFrame,
    periods: pd.Series,
    count_column: str,
    exposure_column: str | None,
) -> pd.DataFrame:
    """One row per meeting: the period it fell in, its count and its exposure.

    This is the unit the rate change-point test resamples. A speech is not an
    independent trial — whether *genocide* is sayable at all is fixed by the
    agenda of the meeting it was given in, and S/PV.7155 alone holds 198
    occurrences — so the null has to move meetings, not speeches.

    `exposure_column=None` counts speeches, which is the binomial exposure;
    a column name (``words``) sums it, which is the Poisson one. `count_column`
    is summed either way: a `has_` flag sums to term-bearing speeches, an
    `n_` column to occurrences.

    A meeting that spans two periods — none does at annual grain, since a
    meeting is one sitting on one date, but the function does not rely on it —
    is split into one block per period, because a block is defined by where it
    can be moved *from* as much as by what it carries.
    """
    keys = [periods.rename("period"), frame["meeting_symbol"].rename("meeting_symbol")]
    aggregated = {"count": (count_column, "sum")}
    if exposure_column is None:
        aggregated["exposure"] = ("meeting_symbol", "size")
    else:
        aggregated["exposure"] = (exposure_column, "sum")
    out = frame.groupby(keys, sort=True).agg(**aggregated).reset_index()
    out["count"] = out["count"].astype("int64")
    out["exposure"] = out["exposure"].astype("int64")
    return out


#: The two nulls :func:`rate_change_point` can calibrate against.
NULL_INDEPENDENT = "independent_parametric"
NULL_MEETING_BLOCK = "meeting_block_permutation"


def _independent_null_p(
    observed: np.ndarray,
    held: np.ndarray,
    candidates: np.ndarray,
    family: str,
    gain: float,
    trials: int,
    rng: np.random.Generator,
) -> float:
    """The parametric null: every speech an independent draw at the pooled rate.

    Kept, and published beside the block p-value, because the gap between the
    two is itself a finding: it is the size of the clustering the caveat used
    to describe in words.
    """
    null_rate = float(observed.sum()) / float(held.sum())
    exceed = 1
    for _ in range(trials):
        if family == "binomial":
            simulated = rng.binomial(held, null_rate)
        else:
            simulated = rng.poisson(held * null_rate)
        if likelihood_gains(simulated, held, candidates, family).max() >= gain:
            exceed += 1
    return exceed / (trials + 1)


def _block_null_p(
    blocks: pd.DataFrame,
    n_periods: int,
    candidates: np.ndarray,
    family: str,
    gain: float,
    trials: int,
    rng: np.random.Generator,
) -> float:
    """The block null: meetings are exchangeable across periods.

    Under "the rate never changed", which meeting fell in which year carries no
    information about its count, so the null is every assignment of the
    observed meetings to the observed years that keeps each year's number of
    meetings. Each trial shuffles that assignment, re-aggregates counts and
    exposure per period — a meeting travels with all of its speeches and all
    of its hits — and repeats the whole search. Exposure therefore varies
    between trials, as it would if the calendar had been different, and the
    within-meeting dependence the independent null ignores is preserved
    exactly, because a block is never broken.
    """
    where = blocks["period"].to_numpy(dtype=np.int64)
    count = blocks["count"].to_numpy(dtype=np.int64)
    exposure = blocks["exposure"].to_numpy(dtype=np.int64)
    exceed = 1
    for _ in range(trials):
        shuffled = rng.permutation(where)
        simulated_counts = np.bincount(shuffled, weights=count, minlength=n_periods)
        simulated_exposure = np.bincount(shuffled, weights=exposure, minlength=n_periods)
        if (
            likelihood_gains(simulated_counts, simulated_exposure, candidates, family).max()
            >= gain
        ):
            exceed += 1
    return exceed / (trials + 1)


def rate_change_point(
    counts,
    exposure,
    labels,
    *,
    family: str,
    min_size: int = 4,
    trials: int = 2_000,
    alpha: float = 0.05,
    seed: int = 20_260_807,
    blocks: pd.DataFrame | None = None,
) -> dict[str, object] | None:
    """Test the strongest single rate change while preserving denominators.

    The statistic is the likelihood-ratio gain of the best two-rate partition,
    searched over every split that leaves `min_size` periods on each side.
    What it is calibrated against is the choice that matters:

    - with `blocks` (from :func:`meeting_blocks`), the null permutes meetings
      across periods, so the reported `p_value` allows for speeches clustering
      into debates. This is the published number.
    - without, every speech is an independent draw at the pooled rate and the
      p-value is the parametric one the site used until September 2026.

    When blocks are given, both are computed and the parametric one is kept as
    `p_value_independent`; `accepted` follows `p_value`. `blocks` must
    reproduce `counts` and `exposure` period by period, and the function
    refuses when they do not, because a null built from different data than the
    statistic is not a null.

    ``alpha`` is supplied by the caller after across-series correction.
    """
    observed = np.asarray(counts, dtype=np.int64)
    held = np.asarray(exposure, dtype=np.int64)
    labels = list(labels)
    if observed.size != held.size or observed.size != len(labels):
        raise ValueError("counts, exposure and labels must have the same length")
    if (held <= 0).any() or (observed < 0).any():
        raise ValueError("counts must be non-negative and exposure positive")
    if family == "binomial" and (observed > held).any():
        raise ValueError("binomial successes cannot exceed trials")
    if blocks is not None:
        where = blocks["period"].to_numpy(dtype=np.int64)
        if where.size and (where.min() < 0 or where.max() >= observed.size):
            raise ValueError("every block must fall in a period of the series")
        block_counts = np.bincount(where, weights=blocks["count"], minlength=observed.size)
        block_exposure = np.bincount(where, weights=blocks["exposure"], minlength=observed.size)
        if not (
            np.array_equal(block_counts, observed) and np.array_equal(block_exposure, held)
        ):
            raise ValueError("the blocks do not add up to the counts and exposure they test")
    candidates = np.arange(min_size, observed.size - min_size + 1, dtype=np.int64)
    if candidates.size == 0:
        return None

    gains_found = likelihood_gains(observed, held, candidates, family)
    best_position = int(np.argmax(gains_found))
    split = int(candidates[best_position])
    gain = float(gains_found[best_position])
    if gain <= 0:
        return None

    rng = np.random.default_rng(seed)
    p_independent = _independent_null_p(observed, held, candidates, family, gain, trials, rng)
    if blocks is None:
        p_value = p_independent
        null = NULL_INDEPENDENT
    else:
        p_value = _block_null_p(blocks, observed.size, candidates, family, gain, trials, rng)
        null = NULL_MEETING_BLOCK

    left_count, right_count = int(observed[:split].sum()), int(observed[split:].sum())
    left_exposure, right_exposure = int(held[:split].sum()), int(held[split:].sum())
    before, after = left_count / left_exposure, right_count / right_exposure
    left_effect = right_effect = 1.0
    if blocks is not None:
        left = blocks["period"].to_numpy() < split
        left_effect, right_effect = (
            design_effect(part["count"].to_numpy(), part["exposure"].to_numpy(), family=family)
            for part in (blocks.loc[left], blocks.loc[~left])
        )
    return {
        "index": split,
        "label": str(labels[split]),
        "family": family,
        "gain": round(gain, 8),
        "null": null,
        "blocks": None if blocks is None else len(blocks),
        "p_value": round(p_value, 5),
        "p_value_independent": round(p_independent, 5),
        "alpha": alpha,
        "accepted": p_value <= alpha,
        "before": before,
        "before_ci95": list(_rate_interval(left_count, left_exposure, family, left_effect)),
        "after": after,
        "after_ci95": list(_rate_interval(right_count, right_exposure, family, right_effect)),
        "design_effect": [round(left_effect, 4), round(right_effect, 4)],
        "ratio": after / before if before else None,
        "counts": [left_count, right_count],
        "exposure": [left_exposure, right_exposure],
    }


# --- Event overlay ---------------------------------------------------------


def load_events() -> pd.DataFrame:
    """Read the primary-sourced chart annotations in `config/events.csv`.

    Fails on an unknown `kind` rather than letting a typo quietly become a
    seventh category that no legend accounts for.
    """
    if not EVENTS.exists():
        raise FileNotFoundError(f"{rel(EVENTS)} is missing")
    frame = pd.read_csv(EVENTS, dtype="string", keep_default_na=False)

    required = {"date", "label", "kind", "source", "source_url"}
    if missing := required - set(frame.columns):
        raise ValueError(f"{rel(EVENTS)}: missing column(s) {', '.join(sorted(missing))}")

    frame["date"] = pd.to_datetime(frame["date"], format="%Y-%m-%d", errors="coerce")
    if bad := frame.loc[frame["date"].isna(), "label"].tolist():
        raise ValueError(f"{rel(EVENTS)}: unparseable date(s) for {bad}")

    if unknown := set(frame["kind"]) - EVENT_KINDS:
        raise ValueError(f"{rel(EVENTS)}: unknown kind(s) {sorted(unknown)}")

    invalid_sources = ~frame["source_url"].str.startswith("https://")
    if invalid_sources.any():
        labels = frame.loc[invalid_sources, "label"].tolist()
        raise ValueError(f"{rel(EVENTS)}: missing primary-source URL(s) for {labels}")

    frame["year"] = frame["date"].dt.year.astype("int64")
    return frame.sort_values("date").reset_index(drop=True)
