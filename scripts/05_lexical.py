"""Lexicometry: what the word travels with, and what distinguishes its speeches.

Reads speeches_flagged.parquet and writes four JSON artefacts to
data/derived/lexical/, plus a findings note.

    collocates.json         node terms at three window widths, whole corpus
    collocates_sliced.json  `genocide` at one width, by period / group / country
    keyness.json            genocide speeches against a matched control set
    network.json            PMI between the lexicon's terms, whole corpus and by period

The profile figures on the site are a rendering of these tables, not a
separate artefact: a dot plot ranked by logDice over a stated stoplist is the
collocate table drawn differently, and shipping it as its own file would
invite it to drift from the numbers it claims to depict. (docs/PLAN.md §7
asked for word clouds; the review of 1 September 2026 replaced them.)

`--vocabulary lemma` counts the lemma layer from `10_lemmatise.py` instead of
surface forms, so `killing`, `killed` and `kills` share one row rather than
competing for three. It writes to `data/derived/lexical_lemma/` and never touches
the surface tables: those are what the dashboard reads and what the
docs/PLAN.md §1.1 audit is being conducted against. Node spans are still found in
the original text, so a window still excludes the node's own words exactly.

Usage:
    python scripts/05_lexical.py [--limit 100] [--countries 8] [--seed 20260807]
    python scripts/05_lexical.py --vocabulary lemma
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import artifacts, console, frames, lemmas, lexical, lexicon
from lib.paths import (
    LEMMAS,
    LEXICAL,
    LEXICAL_LEMMA,
    ROOT,
    SPEECHES_FLAGGED,
    STOPWORDS,
    ensure_dirs,
    rel,
    write_note,
)
from lib.paths import (
    LEXICON as LEXICON_CONFIG,
)


class Counting:
    """Surface forms or lemmas — the two ways this step can count one corpus.

    Everything below asks a `Counting` for a frame's count matrix and for the
    tokeniser to hand `lexical.collocates`, so the difference between the two
    vocabularies lives here and nowhere else. Lemma mode never writes over the
    surface tables: it has its own output directory, because those tables are
    what the dashboard reads and what the docs/PLAN.md §1.1 audit is being
    conducted against.
    """

    def __init__(self, mode: str, rows: pd.Series | None = None) -> None:
        self.mode = mode
        self.rows = rows

    @property
    def directory(self) -> Path:
        return LEXICAL if self.mode == "surface" else LEXICAL_LEMMA

    @property
    def suffix(self) -> str:
        return "" if self.mode == "surface" else "_lemma"

    def matrix(self, frame: pd.DataFrame) -> lexical.DocumentTerms:
        """Every speech in `frame` counted once, row by row.

        The corpus reference, the matched comparison and each of its stability
        draws are sums over these rows, so the twenty-one draws over the same
        eight thousand speeches tokenise none of them again.
        """
        if self.mode == "surface":
            return lexical.document_terms(frames.body(frame))
        return lexical.document_terms(self.rows.loc[frame.index], tokens=lemmas.decode)

    def tokeniser(self, frame: pd.DataFrame, memory: dict | None = None):
        """A callback for `lexical.collocates` over `frame`'s speeches.

        `memory`, a dict shared between calls, keeps each speech's tokens under
        its label: the three window widths and the period, group and speaker
        slices read the same speeches again, and need not tokenise them again.
        Without one, surface counting needs no callback at all.
        """
        rows = None if self.mode == "surface" else self.rows.loc[frame.index].tolist()
        if memory is None:
            if rows is None:
                return None
            return lambda index, source: lemmas.tokens(source, rows[index])
        labels = frame.index.tolist()

        def read(index: int, source: str) -> lexical.Tokens:
            found = memory.get(labels[index])
            if found is None:
                found = memory[labels[index]] = (
                    lexical.tokenise(source) if rows is None else lemmas.tokens(source, rows[index])
                )
            return found

        return read


def load_lemmas(speeches: pd.DataFrame) -> pd.Series:
    """The lemma layer, aligned to the corpus by row_id.

    Positional alignment between two parquet files is the kind of assumption
    that yields a beautiful, meaningless table, so the join is on row_id and any
    gap is fatal.
    """
    path = LEMMAS / "lemmas.parquet"
    if not path.exists():
        console.fail(
            f"{rel(path)} is missing — run 10_lemmatise.py first",
            ["it needs spaCy; see docs/CLUSTER.md"],
        )
    series = lemmas.load_layer(LEMMAS, speeches)
    console.info(f"validated {rel(path)}  {len(series):,} rows")
    return series


#: Nodes to profile. `genocide` is the object; the two neighbours are there to
#: give its profile something to be different from.
NODES = ["genocide", "ethnic_cleansing", "crimes_against_humanity"]

#: Several windows, deliberately. ±5 is the phrase, ±15 the
#: argument the phrase sits in; ±8 is the compromise the slices use.
WIDTHS = [5, 8, 15]
SLICE_WIDTH = 8
MIN_PROFILE_SPEECHES = 20

#: Periods for the sliced views — defined once in `lib.lexical.PERIODS` and
#: shared with `lib.topics` so both chapters cover the same 1946-2026 decades.
PERIODS = lexical.PERIODS

COLUMNS = [
    "row_id",
    "year",
    "country_org",
    "agenda_item_manual",
    "speaker_group",
    "source_procedural",
    "text",
    "body_start",
    # The unit of dispersion: every table's `meetings` column counts it.
    "meeting_symbol",
]


def node_terms(lex: lexicon.Lexicon) -> list[lexicon.Term]:
    missing = [n for n in NODES if n not in lex.terms]
    if missing:
        console.fail(f"nodes not in config/lexicon.yml: {', '.join(missing)}")
    return [lex.terms[n] for n in NODES]


def build_collocates(
    holders: pd.DataFrame,
    terms: list[lexicon.Term],
    reference,
    reference_total: int,
    stopwords: frozenset[str],
    limit: int,
    counting: Counting,
) -> dict[str, object]:
    """Each node at each window width, over the whole corpus.

    `holders` are the speeches holding any of `terms`.
    """
    bodies = frames.body(holders)
    meetings = holders["meeting_symbol"].tolist()
    out: dict[str, object] = {}
    for term in terms:
        # Kept for one term's widths only, so at most one node's speeches are
        # held as tokens at a time.
        tokeniser = counting.tokeniser(holders, memory={})
        widths: dict[str, object] = {}
        for width in WIDTHS:
            rows, occurrences, tokens = lexical.collocates(
                bodies,
                term,
                width,
                reference,
                reference_total,
                stopwords,
                limit=limit,
                tokeniser=tokeniser,
                meetings=meetings,
            )
            widths[str(width)] = {
                "occurrences": occurrences,
                "window_tokens": tokens,
                "collocates": rows,
            }
            console.info(
                f"{term.name:26s} ±{width:<3d} {occurrences:>6,} occurrences  "
                f"{tokens:>8,} window tokens  {len(rows)} kept"
            )
        out[term.name] = {"pattern": term.pattern, "register": term.register, "widths": widths}
    return out


def build_slices(
    speeches: pd.DataFrame,
    term: lexicon.Term,
    reference,
    reference_total: int,
    stopwords: frozenset[str],
    limit: int,
    countries: int,
    counting: Counting,
) -> dict[str, object]:
    """`genocide` sliced by period, speaker group and speaker.

    The per-speaker slice is the one expected to be a headline:
    Rwanda, Russia and Liechtenstein use the same word to do different things.
    """
    flag = f"{lexicon.HAS}{term.name}"
    holders = speeches[speeches[flag]]
    # A speech sits in one period, one group and perhaps one speaker's slice.
    memory: dict = {}

    def profile(subset: pd.DataFrame) -> dict[str, object]:
        rows, occurrences, tokens = lexical.collocates(
            frames.body(subset),
            term,
            SLICE_WIDTH,
            reference,
            reference_total,
            stopwords,
            limit=limit,
            tokeniser=counting.tokeniser(subset, memory),
            meetings=subset["meeting_symbol"].tolist(),
        )
        return {
            "speeches": len(subset),
            "occurrences": occurrences,
            "window_tokens": tokens,
            "collocates": rows,
        }

    by_period = {}
    for label, first, last in PERIODS:
        subset = holders[holders["year"].between(first, last)]
        if len(subset):
            by_period[label] = profile(subset)
            console.info(f"period {label}: {len(subset):,} speeches")

    by_group = {}
    for group, subset in holders.groupby("speaker_group"):
        by_group[str(group)] = profile(subset)
        console.info(f"group {group}: {len(subset):,} speeches")

    ranked = holders["country_org"].value_counts()
    ranked = ranked[ranked >= MIN_PROFILE_SPEECHES].head(countries)
    by_country = {}
    for country, count in ranked.items():
        by_country[str(country)] = profile(holders[holders["country_org"] == country])
        console.info(f"speaker {country}: {count:,} speeches")

    return {
        "term": term.name,
        "width": SLICE_WIDTH,
        "minimum_speeches": MIN_PROFILE_SPEECHES,
        "by_period": by_period,
        "by_speaker_group": by_group,
        "by_country": by_country,
    }


def build_keyness(
    speeches: pd.DataFrame,
    term: lexicon.Term,
    reference,
    reference_total: int,
    stopwords: frozenset[str],
    limit: int,
    seed: int,
    repetitions: int,
    matrix: lexical.DocumentTerms,
) -> dict[str, object]:
    """Genocide speeches against a year/agenda/group-matched control set.

    The same comparison is also run against the whole corpus, unmatched. That
    second table is not a result — it is the thing the matching is supposed to
    improve on, and shipping both is what lets a reader see whether it did.

    `matrix` counts every speech of `speeches`, by position.
    """
    flag = f"{lexicon.HAS}{term.name}"
    # Exclude procedural presidency turns from the matched comparison when
    # available: targets are almost always substantive (~1.6% procedural), so
    # leaving procedural turns in the control pool pairs long substantive
    # statements with 60-word gavel turns (ROADMAP #22).
    pool = (
        speeches.loc[~speeches["source_procedural"].astype(bool)]
        if "source_procedural" in speeches.columns
        else speeches
    )
    # Grouped once for the published draw and every stability draw.
    strata = lexical.Strata.of(pool, lexical.MATCH_ON)
    positions = speeches.index.get_indexer
    control = lexical.matched_control(pool, flag, lexical.MATCH_ON, seed, strata=strata)
    console.info(
        f"matched {control.matched:,} of {control.wanted:,} targets "
        f"({control.coverage:.1%}); {len(control.short_strata)} strata short"
    )

    targets = speeches.loc[control.target_index]
    target_counts = matrix.counter(positions(control.target_index))
    control_counts = matrix.counter(positions(control.control_index))
    target_total = sum(target_counts.values())
    control_total = sum(control_counts.values())

    # Dispersion over the target speeches: a keyword is a property of the
    # register only if it is spread across them, and of one debate if not.
    documents = matrix.counters(positions(control.target_index))
    control_documents = matrix.counters(positions(control.control_index))
    spread = lexical.dispersion(
        documents,
        [sum(counts.values()) for counts in documents],
        targets["meeting_symbol"].tolist(),
    )

    # `compare` subtracts the target from its reference, so the control counts
    # are handed over as-is: the two corpora are already disjoint.
    combined = target_counts + control_counts
    rows = lexical.compare(
        target_counts,
        combined,
        target_total,
        control_total,
        stopwords,
        limit=limit,
        rank="lrc",
        dispersion=spread,
    )

    # Speech-level document-frequency keyness (Egbert & Biber 2019): each word
    # counts at most once per speech so a handful of 20,000-word marathon
    # speeches cannot dominate corpus-wide keyness.
    target_doc_freq: Counter[str] = Counter()
    for doc in documents:
        target_doc_freq.update(doc.keys())
    control_doc_freq: Counter[str] = Counter()
    for doc in control_documents:
        control_doc_freq.update(doc.keys())
    dispersed = lexical.compare(
        target_doc_freq,
        target_doc_freq + control_doc_freq,
        max(len(documents), 1),
        max(len(control_documents), 1),
        stopwords,
        limit=limit,
        rank="lrc",
        dispersion=spread,
    )

    unmatched = lexical.compare(
        target_counts,
        reference,
        target_total,
        max(reference_total - target_total, 1),
        stopwords,
        limit=limit,
        rank="lrc",
        dispersion=spread,
    )
    # The selection word's own forms are marked, never removed, as a speaker's
    # own name is in 12 (`lib.keyness.self_reference`). A control is a speech
    # the term does not match, so a word the term's pattern matches whole has a
    # reference count of zero by construction: its row is the definition of
    # the comparison, not a finding of it.
    for row in (*rows, *dispersed, *unmatched):
        row["node"] = term.regex.fullmatch(str(row["word"])) is not None
    tests = lexical.candidates(target_counts, stopwords)
    dispersed_tests = lexical.candidates(target_doc_freq, stopwords)

    primary_words = [str(row["word"]) for row in rows]
    # Vocabulary ids that are not stopwords, for counting each draw's family.
    stoppable = np.array(
        [word not in stopwords for word in matrix.words], dtype=bool
    )
    effects = {word: [] for word in primary_words}
    conservative: dict[str, list[float]] = {word: [] for word in primary_words}
    # Each draw reads its keywords' counts straight from the summed arrays.
    columns = [matrix.ids.get(word) for word in primary_words]
    coverages = []
    for repetition in range(repetitions):
        sampled = lexical.matched_control(
            pool, flag, lexical.MATCH_ON, seed + repetition, strata=strata
        )
        sampled_targets = matrix.totals(positions(sampled.target_index))
        sampled_controls = matrix.totals(positions(sampled.control_index))
        target_size = int(sampled_targets.sum())
        control_size = int(sampled_controls.sum())
        coverages.append(sampled.coverage)
        drawn = [
            (
                0 if column is None else int(sampled_targets[column]),
                0 if column is None else int(sampled_controls[column]),
            )
            for column in columns
        ]
        for word, (a, b) in zip(primary_words, drawn, strict=True):
            effects[word].append(lexical.log_ratio(a, b, target_size, control_size))
        if drawn:
            # The family is the draw's own: its candidates, counted as the
            # published table's were.
            family = int(
                np.count_nonzero(sampled_targets[stoppable] >= lexical.MIN_COUNT)
            )
            found = lexical.conservative_log_ratio(
                np.array([a for a, _ in drawn], dtype=float),
                np.array([b for _, b in drawn], dtype=float),
                target_size,
                control_size,
                tests=max(family, 1),
            )
            for word, value in zip(primary_words, found.tolist(), strict=True):
                conservative[word].append(value)

    stability = [
        {
            "word": word,
            "median": round(float(pd.Series(values).median()), 3),
            "p05": round(float(pd.Series(values).quantile(0.05)), 3),
            "p95": round(float(pd.Series(values).quantile(0.95)), 3),
            # The conservative estimate's observed range over the same draws:
            # how far the ranking statistic itself moves with the controls.
            **(
                {
                    "lrc_low": round(min(conservative[word]), 3) + 0.0,
                    "lrc_high": round(max(conservative[word]), 3) + 0.0,
                }
                if conservative[word]
                else {}
            ),
        }
        for word, values in effects.items()
    ]

    return {
        "term": term.name,
        "matched_on": lexical.MATCH_ON,
        "seed": seed,
        "target_speeches": control.matched,
        "eligible_target_speeches": control.wanted,
        "control_speeches": control.matched,
        "coverage": round(control.coverage, 4),
        "target_tokens": target_total,
        "control_tokens": control_total,
        "short_strata": [
            {"key": list(map(str, key)), "wanted": wanted, "found": found}
            for key, wanted, found in control.short_strata
        ],
        "rank": "lrc",
        "lrc_alpha": lexical.LRC_ALPHA,
        # The Bonferroni family of each table: the words the target uses at
        # least MIN_COUNT times that are not stopwords. Both tables share a
        # target, so both test the same words.
        "tests": {
            "keywords": tests,
            "keywords_dispersed": dispersed_tests,
            "keywords_unmatched": tests,
        },
        "keywords": rows,
        "keywords_dispersed": dispersed,
        "keywords_unmatched": unmatched,
        "stability": {
            "repetitions": repetitions,
            "seed_first": seed,
            "coverage_min": round(min(coverages), 4) if coverages else 0.0,
            "coverage_max": round(max(coverages), 4) if coverages else 0.0,
            "keyword_log_ratio": stability,
        },
    }


def build_network(speeches: pd.DataFrame, lex: lexicon.Lexicon, minimum: int) -> dict[str, object]:
    """PMI between lexicon terms, whole corpus and per period."""
    whole = lexical.pmi_network(speeches, lex, minimum)
    console.info(f"whole corpus: {len(whole)} edges over {len(lex.active)} terms")

    by_period = {}
    for label, first, last in PERIODS:
        subset = speeches[speeches["year"].between(first, last)]
        edges = lexical.pmi_network(subset, lex, minimum)
        by_period[label] = {
            "terms": [
                {
                    "name": term.name,
                    "speeches": int(subset[f"{lexicon.HAS}{term.name}"].sum()),
                }
                for term in lex.active
            ],
            "edges": edges,
        }
        console.info(f"{label}: {len(edges)} edges over {len(subset):,} speeches")

    return {
        "min_speeches": minimum,
        "terms": [
            {
                "name": t.name,
                "tier": t.tier,
                "register": t.register,
                "speeches": int(speeches[f"{lexicon.HAS}{t.name}"].sum()),
            }
            for t in lex.active
        ],
        "edges": whole,
        "by_period": by_period,
        # Every pair the graph does not draw, with its reason: a term nested
        # inside another, or a term whose pattern contains another's — the
        # `denial`-`genocide` edge was partly definitional and used to be drawn.
        "suppressed_nested_edges": lexical.definitional_pairs(lex),
    }


def _matching_pairs(keyness: dict, top: int = 15) -> list[tuple[str, float, float]]:
    """Top unmatched keywords, with their matched effect size beside them.

    Words the matching drops below the reporting threshold entirely count as
    zero: a word that no longer distinguishes the target at all is the clearest
    case of the control having done its job.
    """
    matched = {r["word"]: float(r["log_ratio"]) for r in keyness["keywords"]}
    return [
        (str(r["word"]), float(r["log_ratio"]), matched.get(str(r["word"]), 0.0))
        for r in keyness["keywords_unmatched"][:top]
    ]


def matching_effect(keyness: dict) -> list[str]:
    return [
        f"| `{word}` | {before:+.2f} | {after:+.2f} | {after - before:+.2f} |"
        for word, before, after in _matching_pairs(keyness)
    ]


def median_drop(keyness: dict) -> float:
    pairs = _matching_pairs(keyness)
    if not pairs:
        return 0.0
    return float(pd.Series([before - after for _, before, after in pairs]).median())


def build_note(
    collocate_payload: dict,
    slices: dict,
    keyness: dict,
    network: dict,
    stopwords: frozenset[str],
    limit: int,
    counting: Counting,
) -> str:
    def table(rows: list[dict], top: int = 15) -> list[str]:
        return [
            f"| {i} | `{r['word']}`{'†' if r.get('node') else ''} | {r['target']:,} | "
            + (f"{r['reference']:,} | " if "lrc" in r else "")
            + f"{r['g2']:,.0f} | {r['log_ratio']:+.2f} | "
            + (f"{r['lrc']:+.2f} | " if "lrc" in r else "")
            + (f"{r['log_dice']:.2f} | " if "log_dice" in r else "")
            + f"{r['documents']:,} / {r['meetings'] if r['meetings'] is not None else '—'} | "
            f"{r['dp']:.2f} |"
            for i, r in enumerate(rows[:top], start=1)
        ]

    genocide = collocate_payload["genocide"]["widths"]
    contrast = []
    for name in NODES[1:]:
        top = [r["word"] for r in collocate_payload[name]["widths"]["5"]["collocates"][:10]]
        contrast.append(f"- `{name}`: {', '.join(f'`{w}`' for w in top)}")

    speaker_lines = []
    for country, block in slices["by_country"].items():
        top = [r["word"] for r in block["collocates"][:8]]
        speaker_lines.append(
            f"| {country} | {block['speeches']:,} | {', '.join(f'`{w}`' for w in top)} |"
        )

    period_lines = []
    for label, block in slices["by_period"].items():
        top = [r["word"] for r in block["collocates"][:8]]
        period_lines.append(
            f"| {label} | {block['speeches']:,} | {', '.join(f'`{w}`' for w in top)} |"
        )

    short = keyness["short_strata"]
    shortfall = sum(s["wanted"] - s["found"] for s in short)

    return "\n".join(
        [
            f"# 05 — Lexicometry{' (lemmas)' if counting.mode == 'lemma' else ''}",
            "",
            *(
                []
                if counting.mode == "surface"
                else [
                    "Counted over **lemmas**, from the layer `10_lemmatise.py` builds. Every row",
                    "below is a lemma, so `killing`, `killed` and `kills` share one row instead of",
                    "competing for three. `data/derived/lemmas/mapping.csv` records exactly which",
                    "surface forms were merged into which, most frequent first.",
                    "",
                    "Node spans are still found in the original text, so a window still excludes the",
                    "node's own words exactly. The surface tables in `data/derived/lexical/` are",
                    "untouched — this is a second reading of the same corpus, not a replacement.",
                    "",
                ]
            ),
            f"Stoplist: {len(stopwords)} function words "
            "(`config/stopwords.txt` — function words only, and the file says why).",
            f"Top {limit} rows kept per table. Every row carries **G²** (how confidently the",
            "rates differ) and **log ratio** (by how much). On 58.9 million words almost",
            "everything is significant, so the second column is the one that decides whether",
            "a row is a finding. Keyword rows also carry the **conservative log ratio**, the",
            "smallest ratio the counts support once every word tested is allowed for, and are",
            "ranked by it.",
            "",
            "## Collocates of `genocide`",
            "",
            f"±5 tokens, {genocide['5']['occurrences']:,} occurrences, "
            f"{genocide['5']['window_tokens']:,} tokens in window.",
            "",
            "| # | Word | In window | G² | Log ratio | logDice | Speeches / meetings | DP |",
            "|---|---|---:|---:|---:|---:|---:|---:|",
            *table(genocide["5"]["collocates"]),
            "",
            f"At ±15 ({genocide['15']['window_tokens']:,} tokens): "
            + ", ".join(f"`{r['word']}`" for r in genocide["15"]["collocates"][:12])
            + ".",
            "",
            "### The neighbours, for contrast",
            "",
            "Same statistic, same reference, ±5:",
            "",
            *contrast,
            "",
            "## Collocates by period",
            "",
            f"±{slices['width']} tokens.",
            "",
            "| Period | Speeches | Strongest collocates |",
            "|---|---:|---|",
            *period_lines,
            "",
            "## Collocates by speaker",
            "",
            "Expected to be a headline: the same word, doing different",
            "work in different mouths.",
            "",
            "| Speaker | Speeches | Strongest collocates |",
            "|---|---:|---|",
            *speaker_lines,
            "",
            "## Keyness against a matched control",
            "",
            f"The comparison uses {keyness['target_speeches']:,} complete target-control pairs, "
            f"with a speech from the same **{'**, **'.join(keyness['matched_on'])}** that does "
            "not use the term.",
            "",
            f"- **{keyness['control_speeches']:,} of "
            f"{keyness['eligible_target_speeches']:,} eligible targets matched** "
            f"({keyness['coverage']:.1%} coverage), seed {keyness['seed']}.",
            f"- {len(short)} strata could not be filled, {shortfall:,} speeches short. These "
            "are debates in which nearly everyone used the word — which is itself informative, "
            "and is why the shortfall is reported rather than back-filled from elsewhere.",
            f"- {keyness['target_tokens']:,} target tokens against "
            f"{keyness['control_tokens']:,} control tokens.",
            f"- Stability rerun across {keyness['stability']['repetitions']:,} consecutive "
            "seeds; the JSON reports the 5th, median and 95th percentile log ratios, and the "
            "range of the conservative estimate.",
            f"- Ranked by the **conservative log ratio** (LRC): log2 of the end nearest 1 of "
            f"an exact interval for the rate ratio at {keyness['lrc_alpha']} / "
            f"{keyness['tests']['keywords']:,}, Bonferroni over every word tested. "
            "Only rows whose whole interval lies above 1 are kept, so a word seen a handful "
            "of times cannot rank however exclusive it is. † marks the selection word's own "
            "forms, whose reference count is zero by construction.",
            "",
            "| # | Word | In target | In control | G² | Log ratio | LRC | Speeches / meetings | DP |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|",
            *table(keyness["keywords"], 20),
            "",
            "### What the matching actually removed",
            "",
            "The same target set against the *whole corpus*, unmatched, is not a result — it",
            "is the comparison the matching is meant to improve on. Reading the two side by",
            "side is the only way to see whether it did. A word whose effect size collapses",
            "was vocabulary of the occasion; a word that holds up belongs to the concept.",
            "",
            "| Word | Log ratio, unmatched | Log ratio, matched | Change |",
            "|---|---:|---:|---:|",
            *matching_effect(keyness),
            "",
            f"Median effect size across the top {len(matching_effect(keyness))} unmatched "
            "keywords falls by "
            f"{median_drop(keyness):.2f} on the log2 scale once year, agenda item and speaker "
            "group are held constant — a factor of "
            f"{2 ** median_drop(keyness):.1f} in rate.",
            "",
            "## Co-occurrence network",
            "",
            f"{len(network['edges'])} edges between {len(network['terms'])} terms, at speech "
            f"level, minimum {network['min_speeches']} shared speeches. Normalised PMI, so a "
            "rare term cannot buy an edge with rarity alone.",
            "",
            "| Source | Target | Speeches | PMI | nPMI |",
            "|---|---|---:|---:|---:|",
            *[
                f"| `{e['source']}` | `{e['target']}` | {e['speeches']:,} | "
                f"{e['pmi']:.2f} | {e['npmi']:.3f} |"
                for e in network["edges"][:15]
            ],
            "",
        ]
    ) + "\n"


def run(
    limit: int,
    countries: int,
    seed: int,
    min_edge: int,
    repetitions: int,
    vocabulary: str = "surface",
) -> None:
    ensure_dirs()

    lex = lexicon.load()
    stopwords = lexical.load_stopwords()
    console.info(
        f"lexicon version {lex.version}, {len(lex.active)} terms; "
        f"{len(stopwords)} stopwords"
    )

    console.step("Reading the flagged corpus")
    flags = [f"{lexicon.HAS}{t.name}" for t in lex.active]
    speeches = frames.read(SPEECHES_FLAGGED, columns=[*COLUMNS, *flags])

    counting = Counting(vocabulary)
    if vocabulary == "lemma":
        console.step("Reading the lemma layer")
        counting = Counting(vocabulary, load_lemmas(speeches))

    console.step(f"Counting the corpus vocabulary ({vocabulary})")
    matrix = counting.matrix(speeches)
    reference = matrix.counter(np.arange(len(speeches)))
    reference_total = sum(reference.values())
    console.info(f"{reference_total:,} tokens, {len(reference):,} types")

    terms = node_terms(lex)

    console.step("Collocates, whole corpus")
    holders = speeches[speeches[[f"{lexicon.HAS}{t.name}" for t in terms]].any(axis=1)]
    collocate_payload = build_collocates(
        holders, terms, reference, reference_total, stopwords, limit, counting
    )

    console.step("Collocates, sliced")
    slices = build_slices(
        speeches,
        lex.terms["genocide"],
        reference,
        reference_total,
        stopwords,
        limit,
        countries,
        counting,
    )

    console.step("Keyness against a matched control")
    keyness = build_keyness(
        speeches,
        lex.terms["genocide"],
        reference,
        reference_total,
        stopwords,
        limit,
        seed,
        repetitions,
        matrix,
    )

    console.step("Co-occurrence network")
    network = build_network(speeches, lex, min_edge)

    console.step("Writing")
    meta = artifacts.provenance(
        ROOT,
        "05_lexical.py",
        inputs=[SPEECHES_FLAGGED, *([LEMMAS / "manifest.json", LEMMAS / "lemmas.parquet"] if vocabulary == "lemma" else [])],
        configs=[LEXICON_CONFIG, STOPWORDS],
        extra={
            "lexicon_version": lex.version,
            "corpus_tokens": reference_total,
            "corpus_types": len(reference),
            "stopwords": len(stopwords),
            "min_count": lexical.MIN_COUNT,
            "g2_floor": lexical.G2_FLOOR,
            "ranked_by": {"collocates": "log_dice", "keywords": "lrc"},
            "limit": limit,
            "vocabulary": vocabulary,
            **(
                {}
                if vocabulary == "surface"
                else {"lemma_manifest": str(rel(LEMMAS / "manifest.json"))}
            ),
        },
    )
    with artifacts.atomic_directory(counting.directory) as staged:
        for name, payload in (
            ("collocates.json", {"nodes": collocate_payload, "widths": WIDTHS}),
            ("collocates_sliced.json", slices),
            ("keyness.json", keyness),
            ("network.json", network),
        ):
            path = staged / name
            artifacts.atomic_write_json(path, {"meta": meta, **payload})
            console.info(f"wrote {rel(path)}  ({path.stat().st_size / 1e3:,.0f} kB)")

    note = write_note(
        f"05_lexical{counting.suffix}.md",
        build_note(collocate_payload, slices, keyness, network, stopwords, limit, counting),
    )
    console.info(f"wrote {note.name}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=100, help="rows kept per table")
    parser.add_argument("--countries", type=int, default=8, help="speakers profiled")
    parser.add_argument("--seed", type=int, default=lexical.SEED, help="control-sampling seed")
    parser.add_argument("--min-edge", type=int, default=20, help="shared speeches for an edge")
    parser.add_argument(
        "--matching-repetitions",
        type=int,
        default=20,
        help="consecutive seeds used for matched-keyness stability intervals",
    )
    parser.add_argument(
        "--vocabulary",
        default="surface",
        choices=["surface", "lemma"],
        help=(
            "what to count. `lemma` needs the layer from 10_lemmatise.py and writes to "
            "derived/lexical_lemma/, leaving the surface tables alone"
        ),
    )
    args = parser.parse_args()
    run(
        args.limit,
        args.countries,
        args.seed,
        args.min_edge,
        args.matching_repetitions,
        args.vocabulary,
    )


if __name__ == "__main__":
    main()
