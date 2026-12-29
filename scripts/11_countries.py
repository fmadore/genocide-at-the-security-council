"""Per-country table: the artefact a map would depict, without the map.

Reads speeches_flagged.parquet and writes data/derived/countries/countries.json
plus a findings note.

`docs/PLAN.md` §7 says nothing may precede the table it depicts, and §3 gates the
actor view on a declared minimum sample. This step builds that table and declares
that minimum. It draws nothing: the visualisation is a separate decision, and it
is meant to be made after someone has read these numbers rather than instead of
reading them.

Everything the step is careful about is a way for a per-country table to be
wrong while looking right:

- affiliation types and Council status are read from the source flags, so the
  actor table cannot drift from a separate hand-maintained classification;
- a rate over a handful of speeches outranks every real one, so rates are
  withheld below `actors.MIN_SPEECHES` rather than published small;
- three speakers share a successor's ISO 3166 code with a living state, so the
  collisions are computed and reported rather than left for the filled map to
  resolve by overdrawing — it reads them and refuses those codes;
- every aggregate is reconciled against the corpus totals before anything is
  written, per period and per measure.

Usage:
    python scripts/11_countries.py [--minimum 100]

Requires an x64 Python 3.12 — pyarrow publishes no 32-bit wheel.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import actors, artifacts, console, council, entities, frames, lexicon, notes, series
from lib.paths import (
    COUNTRIES,
    ENTITIES,
    EXPECTED_SPEECHES,
    EXPECTED_TOKENS,
    EXPECTED_WORDS,
    LEXICON,
    ROOT,
    SPEECHES_FLAGGED,
    ensure_dirs,
    rel,
    write_note,
)

#: The tracked measures, the headline and the columns read live in `lib.actors`,
#: beside the builders that aggregate and reconcile them.
TRACKED = actors.TRACKED
HEADLINE = actors.HEADLINE
COLUMNS = actors.COLUMNS


def load_corpus(minimum: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Read the corpus and the crosswalk, refusing to continue on any drift."""
    columns = COLUMNS + [
        column
        for kind, name in TRACKED
        for column in series.columns_for(kind, name)
        if column is not None
    ]
    speeches = frames.read(SPEECHES_FLAGGED, columns=columns)

    # Both totals, and for different reasons. The codebook's token sum says the
    # corpus is the one the dataset documents; the word sum says the
    # denominator this table divides by is the one every other step divides by.
    if (
        len(speeches) != EXPECTED_SPEECHES
        or int(speeches["tokens"].sum()) != EXPECTED_TOKENS
        or int(speeches["words"].sum()) != EXPECTED_WORDS
    ):
        console.fail(
            "the corpus does not match the totals this table reconciles against",
            [
                f"{len(speeches):,} speeches, expected {EXPECTED_SPEECHES:,}",
                f"{int(speeches['tokens'].sum()):,} codebook tokens, expected "
                f"{EXPECTED_TOKENS:,}",
                f"{int(speeches['words'].sum()):,} words, expected {EXPECTED_WORDS:,}",
                "re-run 01_build_parquet.py through 03_lexicon.py",
            ],
        )

    crosswalk = entities.source_affiliation_crosswalk(speeches)
    geography = entities.load_entities()
    if problems := entities.validate(geography):
        console.fail("the optional geography lookup is inconsistent", problems)
    crosswalk = entities.enrich_geography(crosswalk, geography)
    if problems := council.drift(speeches):
        console.fail(
            "source membership flags disagree with speaker_group",
            [*problems, "re-run 02_normalise.py and everything after it"],
        )
    if problems := actors.check_coverage(speeches["year"]):
        console.fail("the declared periods do not partition the corpus", problems)

    console.info(
        f"{speeches['country_org'].nunique():,} source affiliations, "
        f"{int((crosswalk['entity_type'] == 'state').sum()):,} typed as states by the source"
    )
    seated = int(speeches["speaker_group"].isin(actors.SEATED).sum())
    console.info(
        f"{seated:,} of {len(speeches):,} speeches ({seated / len(speeches):.1%}) were "
        "delivered from a seat on the Council"
    )
    console.info(f"minimum sample {minimum:,} speeches per speaker per period")
    return speeches, crosswalk


def build_standing(
    speeches: pd.DataFrame,
    slices: list[actors.Period],
    computed: dict[str, dict[str, pd.DataFrame]],
) -> tuple[dict[str, object], dict[str, pd.DataFrame]]:
    """Who held a seat when they spoke, per speaker and per period.

    This is one block rather than a column on each measure: membership is a
    property of the speaker's speeches, not of the vocabulary in them, and
    repeating it inside every tracked measure would give the same fact as many
    places to disagree with itself.

    The denominator is checked against the measure rows as well as against the
    corpus. Both are cut from the same subset by different code — `series` does
    the measures, `crosstab` does this — so an equal `held` is a real agreement
    between two paths rather than a comparison of a number with itself.
    """
    rows: list[dict[str, object]] = []
    frames_by_period: dict[str, pd.DataFrame] = {}

    for window in slices:
        subset = speeches[window.mask(speeches["year"])]
        frame = actors.standing(subset)
        if problems := actors.reconcile_standing(frame, subset, window.key):
            console.fail("the membership composition does not reconcile", problems)

        measured = computed[HEADLINE][window.key]
        disagreeing = [
            f"{name}: {int(frame.loc[name, 'held']):,} speeches here, "
            f"{int(measured.loc[name, 'held']):,} in the {HEADLINE} measure"
            for name in frame.index
            if name in measured.index and int(frame.loc[name, "held"]) != int(measured.loc[name, "held"])
        ]
        if missing := sorted(set(measured.index) ^ set(frame.index)):
            disagreeing.append(
                f"{len(missing)} speakers appear in one table and not the other: "
                f"{', '.join(str(name) for name in missing[:6])}"
            )
        if disagreeing:
            console.fail(
                f"{window.key}: the composition and the measures disagree about a denominator",
                disagreeing[:8],
            )

        frames_by_period[window.key] = frame
        rows += actors.standing_as_rows(frame, window.key)

    whole = frames_by_period[actors.WHOLE]
    seated = int(whole["seated"].sum())
    console.info(
        f"standing        {len(rows):,} rows over {len(slices)} periods; "
        f"{seated:,} seated speeches, "
        f"{int((whole['seated_share'] == 1).sum()):,} speakers always seated, "
        f"{int((whole['seated'] == 0).sum()):,} never"
    )

    payload = {
        "groups": list(council.SPEAKER_GROUPS),
        "seated_groups": list(actors.SEATED),
        "seated_rule": (
            "The UN Charter provides two kinds of Council membership: five permanent "
            "members (P5) and ten elected ones (E10). A speech counts as 'seated' when "
            "its speaker held one of those places in the year it was delivered. The "
            "other three groups are not a single category: a non-member state was simply "
            "not on the Council that year, the UN Secretariat never can be, and a "
            "non-state speaker was invited to address it. All five counts are published "
            "separately so that distinction survives, and together they add up to every "
            "speech that speaker gave."
        ),
        "membership_rule": (
            "Membership belongs to a speech rather than to a country. The ten elected "
            "seats rotate, so no speaker has a single fixed status: Rwanda spoke as an "
            "elected member in 1994 and again in 2013-2014, and as a non-member in every "
            "other year of the corpus. Each row here is therefore a mixture rather than "
            "a label, and shading a speaker in one colour would erase that change. "
            "Unlike the rates elsewhere on this page, these figures are published however "
            "few speeches lie behind them: a share of a speaker's own known speeches is a "
            "fact about the record rather than an estimate drawn from it."
        ),
        "rows": rows,
    }
    return payload, frames_by_period


def build_silence(
    speeches: pd.DataFrame, slices: list[actors.Period]
) -> tuple[dict[str, object], dict[str, pd.DataFrame]]:
    """Who uses the word when another speaker in the same meeting has used it.

    The measure is `lib.actors.exposure`'s, cut on the same periods as the rates.
    Each period is reconciled meeting by meeting before it is kept, and the
    periods must add back up to the whole corpus: a meeting falls in one year, so
    unlike the speakers' rates these counts do partition.
    """
    has_column, _ = series.columns_for("terms", HEADLINE)
    rows: list[dict[str, object]] = []
    summaries: list[dict[str, object]] = []
    frames_by_period: dict[str, pd.DataFrame] = {}
    minimum = actors.MIN_EXPOSED_MEETINGS

    for window in slices:
        subset = speeches[window.mask(speeches["year"])]
        frame = actors.exposure(subset, has_column)
        if problems := actors.reconcile_exposure(frame, subset, has_column, window.key):
            console.fail("the exposure counts do not reconcile", problems)
        frame = actors.withhold_exposure(frame, minimum)
        frames_by_period[window.key] = frame
        rows += actors.exposure_as_rows(frame, window.key)

        substantive = subset.loc[~actors.procedural_mask(subset["source_procedural"])]
        exposed, joined = int(frame["exposed"].sum()), int(frame["joined"].sum())
        after, joined_after = int(frame["exposed_after"].sum()), int(frame["joined_after"].sum())
        summaries.append(
            {
                "period": window.key,
                "meetings": int(
                    substantive.loc[substantive[has_column].astype(bool), "meeting_symbol"].nunique()
                ),
                "exposed": exposed,
                "joined": joined,
                "room_share": round(joined / exposed, 6) if exposed else None,
                "speakers_at_minimum": int(frame["sufficient"].sum()),
                # The ordered reading: only attendances with a speech after
                # another delegation's first use of the word.
                "exposed_after": after,
                "joined_after": joined_after,
                "room_share_after": round(joined_after / after, 6) if after else None,
                "speakers_at_minimum_after": int(frame["sufficient_after"].sum()),
            }
        )

    whole = next(s for s in summaries if s["period"] == actors.WHOLE)
    parts = [s for s in summaries if s["period"] != actors.WHOLE]
    for column in ("meetings", "exposed", "joined", "exposed_after", "joined_after"):
        got, want = sum(int(s[column]) for s in parts), int(whole[column])
        if got != want:
            console.fail(
                "the exposure periods do not add up to the whole corpus",
                [f"{column}: the periods hold {got:,}, the whole corpus {want:,}"],
            )

    room = float(whole["room_share"] or 0.0)
    required = actors.informative_zero_minimum(room) if 0 < room < 1 else minimum
    if minimum < required:
        console.warn(
            f"the declared exposure minimum {minimum} is below the {required} meetings the "
            "corpus now requires for a zero to mean anything; re-declare "
            "actors.MIN_EXPOSED_MEETINGS"
        )
    console.info(
        f"silence         {whole['meetings']:,} meetings use the word; speakers joined "
        f"{whole['joined']:,} of {whole['exposed']:,} exposed attendances ({room:.1%}); "
        f"{whole['speakers_at_minimum']:,} speakers have {minimum} or more"
    )

    payload = {
        "measure": HEADLINE,
        "minimum_meetings": minimum,
        "informative_zero_minimum": required,
        "rule": (
            "A meeting counts for a speaker when the speaker took the floor in it and at "
            "least one other speaker used the word. The share is the part of those "
            "meetings in which the speaker used the word too. Procedural turns by the "
            "presidency are left out on both sides, because they read agenda titles "
            "aloud and some titles contain the word. A meeting in which the speaker was "
            "the only one to use the word does not count: nobody else had made the word "
            f"available. No share is given below {minimum} meetings; across the corpus "
            f"speakers join in {room:.1%} of such meetings, and seeing none in fewer than "
            f"{required} meetings is what that average would predict."
        ),
        "rule_after": (
            "The stricter reading follows the order of speaking. A meeting counts when the "
            "speaker took the floor after another speaker had already used the word, and "
            "the share is the part of those meetings in which the speaker then used it. "
            f"Across the corpus {whole['exposed_after']:,} of the {whole['exposed']:,} "
            "attendances counted above meet that test; in the rest the speaker had "
            "finished before anyone else used the word. Under it speakers join in "
            f"{float(whole['room_share_after'] or 0.0):.1%} of such meetings."
        ),
        "periods": summaries,
        "rows": rows,
    }
    return payload, frames_by_period


def build_note(
    speeches: pd.DataFrame,
    payload: dict,
    computed: dict[str, dict[str, pd.DataFrame]],
    standing_frames: dict[str, pd.DataFrame],
    speakers: list[dict[str, object]],
    minimum: int,
    required: int,
    prevalence: float,
    silence_frames: dict[str, pd.DataFrame],
) -> str:
    whole = computed[HEADLINE][actors.WHOLE]
    quiet_whole = silence_frames[actors.WHOLE]
    quiet_summary = next(s for s in payload["silence"]["periods"] if s["period"] == actors.WHOLE)
    quiet_cleared = quiet_whole[quiet_whole["sufficient"]].sort_values("share")
    permanent = [
        name
        for name in ("China", "France", "Russia", "United Kingdom", "United States of America")
        if name in quiet_whole.index
    ]

    def quiet_rows(frame: pd.DataFrame) -> list[list[object]]:
        return [
            [
                name,
                f"{int(row.exposed):,}",
                f"{int(row.joined):,}",
                "—" if pd.isna(row.share) else f"{row.share:.1%}",
            ]
            for name, row in frame.iterrows()
        ]
    cleared = whole[whole["sufficient"]].sort_values("speech_rate", ascending=False)
    types = pd.Series({s["country_org"]: s["entity_type"] for s in speakers})
    groups = pd.Series({s["country_org"]: s["un_regional_group"] or "—" for s in speakers})

    def ranked(frame: pd.DataFrame, limit: int) -> list[list[object]]:
        return [
            [
                name,
                types.get(name, "?"),
                f"{row.held:,.0f}",
                f"{row.speeches:,.0f}",
                f"{row.speech_rate:.2%}",
                f"{row.token_rate:.2f}",
                groups.get(name, "—"),
            ]
            for name, row in frame.head(limit).iterrows()
        ]

    # Whether a *rate* map has to resolve a shared code is a fact about the data,
    # not a hope. Count, per period, how many of the speakers sharing a code
    # carry a rate at all; if that is never more than one, the ambiguity binds on
    # a count map and nowhere else, and the note may say so.
    def carries_rate(key: str, name: str) -> bool:
        frame = computed[HEADLINE][key]
        return bool(name in frame.index and frame.loc[name, "sufficient"])

    contested = max(
        (
            sum(carries_rate(key, name) for name in names)
            for key in computed[HEADLINE]
            for names in payload["iso3_collisions"].values()
        ),
        default=0,
    )

    # Who changed standing, and how often. A speaker whose seated share sits
    # strictly between 0 and 1 spoke on both sides of the table at some point,
    # which is the case a single membership label would erase.
    seats = standing_frames[actors.WHOLE]
    both = seats[(seats["seated_share"] > 0) & (seats["seated_share"] < 1)]
    always = seats[seats["seated_share"] == 1]
    never = seats[seats["seated"] == 0]
    swung = both.assign(
        elected=lambda f: f[council.ELECTED],
        outside=lambda f: f[council.NON_MEMBER],
    ).sort_values("held", ascending=False)

    # The subtraction, sized from the rows this artefact publishes rather than
    # from the lexicon's prose. The minuend is tracked beside the derived
    # measure, so the difference is a figure the artefact carries and every
    # consumer can recompute — which is what lets the actor view state it
    # without a component holding a literal.
    def corpus_total(name: str, column: str) -> int:
        return int(computed[name][actors.WHOLE][column].sum())

    subtractions = [
        (
            name,
            str(attributes["derived_from"]),
            [str(one) for one in attributes.get("derived_minus", [])],
            corpus_total(str(attributes["derived_from"]), "speeches")
            - corpus_total(name, "speeches"),
            corpus_total(str(attributes["derived_from"]), "occurrences")
            - corpus_total(name, "occurrences"),
        )
        for name, attributes in payload["measures"].items()
        if attributes.get("derived_from") in computed
    ]

    silent = cleared[cleared["speeches"] == 0]
    states = [s for s in speakers if s["entity_type"] == "state"]
    mappable = [s for s in speakers if s["mappable"]]
    collisions = payload["iso3_collisions"]
    below = whole[~whole["sufficient"]]
    non_state_cleared = [
        name for name in cleared.index if types.get(name) != "state"
    ]

    return "\n".join(
        [
            "# 11 — Per-country table",
            "",
            f"{len(speeches):,} speeches attributed to {len(speakers):,} canonical speakers, "
            f"cut into {len(payload['periods'])} periods and {len(computed)} measures: "
            f"`{HEADLINE}` and the raw term it is a subtraction of, so that the actor view "
            "can be read against the chronology rather than only against itself. This is the "
            "table that view's ranking and locator map are drawn from, and the "
            "`iso3_collisions` block below is what lets a consumer keyed on ISO3 refuse a "
            "shared code instead of overdrawing it.",
            "",
            "## The minimum sample, and why it is this number",
            "",
            f"**{minimum} speeches.** A rate needs a denominator that can carry it, and the "
            "usual failure of a per-country map is that the loudest colour belongs to a "
            "country that spoke three times.",
            "",
            "The threshold is set by asking what a *blank* country claims. Observing no "
            f"`{HEADLINE}`-bearing speech in n tries puts a 95% ceiling of roughly 3/n on that "
            f"speaker's underlying rate. The corpus-wide prevalence is **{prevalence:.2%}**, so "
            f"a zero only means \"quieter than the Council\" once n reaches **{required}**; "
            f"below that it means the sample was too short to tell. {minimum} is the round "
            f"number above {required}.",
            "",
            "**Rates below the minimum are withheld, not shrunk.** `speech_rate` and "
            "`token_rate` are written as `null` and `sufficient` is `false`; `held`, "
            "`speeches` and `occurrences` are always written, because a count is a fact and a "
            "rate is an estimate. This follows `lib.series.measure`, which returns an empty "
            "occurrence count for a set rather than a plausible-looking one.",
            "",
            "**The withholding is the same in every measure.** The minimum governs a "
            "denominator, and a speaker's denominator is the speeches it delivered, whatever "
            "vocabulary is counted inside them, so every measure blanks the same speakers in "
            "the same periods. `lib.actors.reconcile_withholding` checks "
            "it rather than inferring it from the fact that both were cut from one corpus, "
            "because a rate published under one measure and withheld under the other would "
            "read as a finding about the words.",
            "",
            "## What clears it",
            "",
            *notes.table(
                [
                    "Period",
                    "Speeches",
                    "Speakers",
                    "At or above the minimum",
                    "Share of speeches covered",
                ],
                [
                    [
                        p["key"],
                        f"{p['speeches']:,}",
                        f"{p['speakers']:,}",
                        f"{p['speakers_at_minimum']:,}",
                        # A period without speeches has no share to show, rather than a crash.
                        format(p["speeches_at_minimum"] / p["speeches"], ".1%")
                        if p["speeches"]
                        else "—",
                    ]
                    for p in payload["periods"]
                ],
                "lrrrr",
            ),
            "",
            f"{len(below):,} of {len(whole):,} speakers fall below the minimum over the whole "
            f"corpus and carry no rate. They account for "
            f"{int(below['held'].sum()):,} speeches "
            f"({int(below['held'].sum()) / len(speeches):.1%}) — the exclusion is wide in "
            "speakers and narrow in speeches, which is the shape a long tail of "
            "single-appearance civil-society briefers produces.",
            "",
            "**A whole-corpus row is not a sum of the period rows.** A speaker can clear the "
            "minimum over thirty-two years and clear it in none of them, and the periods have "
            "different denominators, so the two must not be mixed in one chart.",
            "",
            "## Highest rates over the whole corpus",
            "",
            "Speakers at or above the minimum, ranked by the share of their own speeches that",
            "carry `genocid*`. Read the denominator column: this is a rate table, and the",
            "countries at the top are not the ones that said the word most often.",
            "",
            *notes.table(
                [
                    "Speaker",
                    "Type",
                    "Speeches",
                    "With `genocid*`",
                    "Rate",
                    "Per 100k words",
                    "UN group",
                ],
                ranked(cleared, 15),
                "llrrrrl",
            ),
            "",
            f"{len(silent)} speakers clear the minimum and never use the word at all"
            + (f": {', '.join(silent.index[:6])}." if len(silent) else "."),
            "",
            "## Who held a seat when they spoke",
            "",
            "P5 and E10 are the Charter's two kinds of membership, and both are properties "
            "of a *speech*: the elected ten rotate, so a speaker has no single status. "
            f"{len(both):,} speakers spoke both from a seat and from outside one, "
            f"{len(always):,} only ever from a seat, and {len(never):,} never from one at "
            "all. A view that shades a speaker with one membership colour is wrong about "
            f"the first group, which is where the interesting cases are.",
            "",
            *notes.table(
                ["Speaker", "Speeches", "As E10", "As non-member", "Seated share"],
                [
                    [
                        name,
                        f"{int(row.held):,}",
                        f"{int(row.elected):,}",
                        f"{int(row.outside):,}",
                        f"{row.seated_share:.0%}",
                    ]
                    for name, row in swung.head(12).iterrows()
                ],
                "lrrrr",
            ),
            "",
            "The composition is written per speaker and per period in `standing`, as five "
            "counts that sum to the speaker's own denominator. All five are kept rather "
            "than only the seated total, because 'not seated' covers three different "
            "things: a state that was not on the Council, the UN Secretariat which never "
            "can be, and an invited non-state speaker.",
            "",
            "**These counts are written at every denominator**, unlike the rates above. A "
            "share of a speaker's own known speeches is a fact about the record — of the "
            "twelve speeches it gave, twelve were from a seat — not an estimate of a "
            "latent propensity from a sample of twelve. The minimum guards the second and "
            "has nothing to say about the first.",
            "",
            "## Who stays silent when others say it",
            "",
            f"In {quiet_summary['meetings']:,} meetings at least one substantive speech uses "
            "the word. A speaker is *exposed* in such a meeting when it took the floor and "
            "someone else used the word; it *joined* when it used the word too. Across the "
            f"corpus speakers joined in **{quiet_summary['joined']:,} of "
            f"{quiet_summary['exposed']:,}** exposed attendances "
            f"({(quiet_summary['room_share'] or 0):.1%}). Shares are withheld below "
            f"{actors.MIN_EXPOSED_MEETINGS} exposed meetings; "
            f"{quiet_summary['speakers_at_minimum']:,} speakers clear that over the whole corpus.",
            "",
            "The permanent members:",
            "",
            *notes.table(
                ["Speaker", "Exposed meetings", "Joined", "Share"],
                quiet_rows(quiet_whole.loc[permanent]),
                "lrrr",
            ),
            "",
            "The quietest and the most outspoken among speakers at the minimum:",
            "",
            *notes.table(
                ["Speaker", "Exposed meetings", "Joined", "Share"],
                quiet_rows(pd.concat([quiet_cleared.head(6), quiet_cleared.tail(6)])),
                "lrrr",
            ),
            "",
            "Not using the word is a fact about the record, not about intent. For speakers "
            "of other languages the word is the UN translator's, and a delegation may have "
            "spoken to a different point of the same meeting.",
            "",
            "## Non-state speakers",
            "",
            f"{len(speakers) - len(states):,} of {len(speakers):,} speakers are not states: "
            "IGOs, UN bodies, NGOs, local associations, universities and a handful of firms. "
            "They are in the table, with `entity_type`, and they are excluded from any map by "
            "the `mappable` flag rather than by having a null coordinate that a consumer might "
            "read as missing data. `config/entities.csv` refuses to give them a centroid at "
            "all, which is why the flag exists: there is nowhere on a globe that the UN "
            "Secretariat is.",
            "",
            f"{len(non_state_cleared)} non-state speakers clear the minimum"
            + (f" ({', '.join(non_state_cleared[:6])})." if non_state_cleared else "."),
            "",
            "## Historical states",
            "",
            *(
                [
                    "The following ISO 3166 codes are shared by more than one source affiliation:",
                    "",
                    *notes.table(
                        ["Code", "Speakers sharing it"],
                        [[f"`{code}`", ", ".join(names)] for code, names in sorted(collisions.items())],
                        "ll",
                    ),
                    "",
                    f"In every period, at most **{contested}** of the speakers sharing a code carries a "
                    "rate at all — the rest are below the minimum and blank.",
                ]
                if collisions
                else [
                    "No ISO 3166 code is shared across multiple affiliations in this build. "
                    "Note that in Sakamoto-Matsuoka v6.0, COW code 345 maps Yugoslavia, "
                    "Serbia and Montenegro (2003-2006), and Serbia (2006-2026) onto a single "
                    "`Yugoslavia` label (and similarly merges Ukrainian SSR into Ukraine and "
                    "Zaire into the Democratic Republic of the Congo); see `docs/ROADMAP.md` #69.",
                ]
            ),
            "",
            "## Reconciliation",
            "",
            "Every aggregate is checked against the corpus it was cut from before anything is "
            "written — speeches, words, term-bearing speeches and occurrences, per measure "
            "and per period. A speaker lost to a failed join leaves a table that still looks "
            "complete and every rate in it still correct, so the total is the only place the "
            "loss shows.",
            "",
            *notes.table(
                ["Check", "Table", "Corpus"],
                [
                    ["Speeches", f"{int(whole['held'].sum()):,}", f"{len(speeches):,}"],
                    ["Words", f"{int(whole['words'].sum()):,}", f"{int(speeches['words'].sum()):,}"],
                    *[
                        line
                        for kind, name in TRACKED
                        for line in (
                            [
                                f"`{name}` speeches",
                                f"{corpus_total(name, 'speeches'):,}",
                                f"{int(speeches[series.columns_for(kind, name)[0]].sum()):,}",
                            ],
                            [
                                f"`{name}` occurrences",
                                f"{corpus_total(name, 'occurrences'):,}",
                                f"{int(speeches[series.columns_for(kind, name)[1]].sum()):,}",
                            ],
                        )
                    ],
                ],
                "lrr",
            ),
            "",
            *[
                f"`{name}` is `{minuend}` less {' and '.join(f'`{s}`' for s in subtrahends)}, "
                f"and the two rows above size that subtraction: **{occurrences:,} "
                f"occurrences**, and **{speeches_lost:,} speeches** that said nothing else the "
                "minuend matches and so leave the count altogether. The actor view states "
                "those from these rows rather than from numbers written into a component."
                for name, minuend, subtrahends, speeches_lost, occurrences in subtractions
            ],
            "",
            "The source affiliation crosswalk is built directly from the corpus flags; "
            "optional geography rows from `config/entities.csv` are validated before enrichment, "
            "and speakers without a reviewed state centroid remain in the tables with `mappable = false`.",
            "",
            "## What a map may and may not do with this",
            "",
            f"- **Do not draw a slice below the minimum.** {len(below):,} speakers have no "
            "rate here on purpose; a map that fills them in has invented the number.",
            f"- **Filter on `mappable`, not on coordinates.** {len(mappable):,} speakers are "
            "states with a code and a centroid; the rest are not places.",
            "- **A centroid is navigation, not location.** `docs/PLAN.md` §3 is explicit: a "
            "centroid may help a reader find a country, and must never imply that the "
            "diplomat who spoke is at that point. The delegate speaks in New York.",
            "- **Colour what the table supports.** `speech_rate` is the share of a speaker's "
            "own speeches; `token_rate` is occurrences per 100,000 of its own words. Neither "
            "is a share of the Council, and a legend that says otherwise is wrong about the "
            "denominator rather than about the shading.",
            "- **Attribution is uneven.** `docs/CORPUS.md` §3 records that `country_org` is "
            "reliable for Council members and shakier for invited speakers, and OCR loss makes "
            "every count a floor. Both fall hardest on the small denominators this table "
            "already withholds.",
            "",
        ]
    ) + "\n"


def run(minimum: int) -> None:
    ensure_dirs()

    console.step("Reading the flagged corpus and the crosswalk")
    speeches, crosswalk = load_corpus(minimum)
    lex = lexicon.load()
    console.info(f"lexicon version {lex.version}, {len(lex.active)} active terms")

    prevalence = float(speeches[f"has_{HEADLINE}"].mean())
    required = actors.informative_zero_minimum(prevalence)
    console.info(
        f"corpus prevalence {prevalence:.2%}; a zero is informative from {required} speeches"
    )
    if minimum < required:
        console.warn(
            f"the declared minimum {minimum} is below the {required} the corpus now requires "
            "for a zero to mean anything — re-declare actors.MIN_SPEECHES"
        )

    console.step("Aggregating by speaker")
    slices = actors.periods(int(speeches["year"].min()), int(speeches["year"].max()))
    measures, computed = actors.build_measures(speeches, lex, slices, minimum)

    console.step("Reading who held a seat")
    standing, standing_frames = build_standing(speeches, slices, computed)

    console.step("Aggregating substantive turns (excluding procedural presidency turns)")
    substantive_speeches = speeches.loc[~actors.procedural_mask(speeches["source_procedural"])]
    sub_measures, sub_computed = actors.build_measures(substantive_speeches, lex, slices, minimum)
    sub_standing, _ = build_standing(substantive_speeches, slices, sub_computed)
    sub_periods = actors.build_periods(substantive_speeches, slices, sub_computed, minimum)

    console.step("Reading who stays silent when others say it")
    silence, silence_frames = build_silence(speeches, slices)

    console.step("Summarising periods")
    period_totals = actors.build_periods(speeches, slices, computed, minimum)

    console.step("Describing speakers")
    try:
        speakers = actors.describe_speakers(speeches, crosswalk)
    except KeyError as exc:
        console.fail("a speaker would be dropped from the table", [str(exc.args[0])])
    collisions = actors.iso3_collisions(speakers)
    console.info(f"{sum(1 for s in speakers if s['mappable']):,} speakers are mappable states")
    for code, names in sorted(collisions.items()):
        console.warn(f"{code} is carried by {len(names)} speakers: {', '.join(names)}")

    console.step("Writing")
    meta = artifacts.provenance(
        ROOT,
        "11_countries.py",
        inputs=[SPEECHES_FLAGGED],
        configs=[LEXICON, ENTITIES],
        extra={
            "lexicon_version": lex.version,
            "speeches": len(speeches),
            "words": int(speeches["words"].sum()),
            "codebook_tokens": int(speeches["tokens"].sum()),
            "speakers": int(speeches["country_org"].nunique()),
            "minimum_speeches": minimum,
            "informative_zero_minimum": required,
            "corpus_speech_prevalence": round(prevalence, 6),
            "rate_per_tokens": series.RATE_PER,
        },
    )
    payload = {
        "minimum_speeches": minimum,
        "minimum_speeches_rule": (
            f"A speaker gets no rate for any period in which it delivered fewer than "
            f"{minimum} speeches. That threshold is the point at which a zero starts to "
            f"mean something: across the corpus as a whole, {prevalence:.2%} of speeches "
            f"use this vocabulary, so seeing none of it in fewer than {required} speeches "
            f"is exactly what the Council average would predict. The counts are published "
            f"either way, because a count is a fact and a rate is an estimate."
        ),
        "rate_per_tokens": series.RATE_PER,
        "centroid_rule": (
            "A country's position on this map is a way of finding it, nothing more. It "
            "does not locate the speaker: every speech in this corpus was delivered in "
            "the Security Council chamber in New York."
        ),
        "iso3_collisions": collisions,
        "periods": period_totals,
        "countries": speakers,
        "standing": standing,
        "silence": silence,
        "measures": measures,
        "substantive": {
            "periods": sub_periods,
            "standing": sub_standing,
            "measures": sub_measures,
        },
    }

    with artifacts.atomic_directory(COUNTRIES) as staged:
        path = staged / "countries.json"
        artifacts.atomic_write_json(path, {"meta": meta, **payload})
        console.info(f"wrote countries.json  ({path.stat().st_size / 1e3:,.0f} kB)")

    note = write_note(
        "11_countries.md",
        build_note(
            speeches,
            {**payload, "periods": period_totals},
            computed,
            standing_frames,
            speakers,
            minimum,
            required,
            prevalence,
            silence_frames,
        ),
    )
    console.info(f"wrote {note.name}")
    console.info(f"payload in {rel(COUNTRIES)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--minimum",
        type=int,
        default=actors.MIN_SPEECHES,
        help="speeches a speaker needs in a period before its rates are published",
    )
    args = parser.parse_args()
    run(args.minimum)


if __name__ == "__main__":
    main()
