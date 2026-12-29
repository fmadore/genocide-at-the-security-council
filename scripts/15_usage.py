"""Aggregate the committed model runs into the artefacts the usage view reads.

`14_llm_annotate.py` is the only step that spends money or a GPU and the only one
CI and the deploy can never re-run. What it leaves behind —
`model_annotations/genocide/runs/<run_id>/` — is therefore a *committed input*,
read here exactly as the human annotations under `annotations/` are read by 03.
This step is the opposite of that one in every respect: deterministic, offline,
free, and re-runnable by anyone with the corpus and the repository.

**Every run is aggregated the same way.** `published_runs.txt` names the runs the
site shows, and each gets its own complete pair of artefacts:

- `usage.json` — the aggregate. Who invoked the word about what, with what
  position, when each delegation first reached each case, how much of the run was
  eligible to be counted at all, how the runs agree with each other, and how each
  scored against the human gold sample.
- `occurrences.json` — one row per annotated occurrence, so a reader can get
  from a cell of the matrix to the passages behind it, with the readings of the
  other runs where they differ. The evidence *offsets* stay in the run's JSONL:
  the view highlights from the KWIC index it already loads, and republishing two
  coordinate systems for the same string is two chances to disagree.

The first run named is the default, written to `data/derived/usage/` itself; each
other run is written to `data/derived/usage/runs/<run_id>/`. The default is what
a page opens on and nothing more: no run is the reference, none is merged into
another, and agreement between them is stability across instruments rather than
accuracy. The human gold sample remains the only calibration.

**Everything is refused rather than repaired.** A run made against a lexicon
that enumerated the term differently, a row naming an occurrence this corpus
does not have, a row whose `source_sha256` says the speech has changed
underneath it, a label the current referent list no longer holds, an occurrence
annotated twice — each stops the step. So does a run whose recorded prompt digest
matches neither `PROMPT.md` nor any superseded wording under `prompts/`, because
`usage.json` publishes that prompt verbatim, and a run made with another prompt
than the default's, which would confound the instrument with the questionnaire.

The single tolerated gap is coverage. The default must reach every occurrence
unless `allow_partial_run.txt` names it or `--allow-partial` is given. Any other
run may fall short, and its artefacts and the switch that leads to it say by how
much.

Usage:
    python scripts/15_usage.py                      # the runs in published_runs.txt
    python scripts/15_usage.py --run 2026-11-03-qwen-131k   # one run, or several,
                                                            # the first the default
    python scripts/15_usage.py --run-dir data/interim/synthetic_run \
        --run-dir data/interim/synthetic_run_comparison

Requires an x64 Python 3.12 — pyarrow publishes no 32-bit wheel.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import (
    artifacts,
    audit,
    console,
    frames,
    gold_estimates,
    lexicon,
    llm,
    model_runs,
    prompts,
    schema,
    usage,
    usage_comparison,
    usage_note,
    usage_refusals,
    victim_groups,
)
from lib import occurrences as occurrences_lib
from lib import referents as referents_lib
from lib.paths import (
    INTERIM,
    LEXICON,
    MANIFESTS,
    ROOT,
    SPEECHES_NORM,
    USAGE,
    ensure_dirs,
    rel,
    write_note,
)

# The refusals a run must pass, and the resolutions that read an older run in
# today's vocabulary, live in `lib.usage_refusals`; the counting, and the model
# block that describes a run, in `lib.usage`; the gold block in
# `lib.gold_estimates`, the agreement between runs in `lib.usage_comparison` and
# the note in `lib.usage_note`. All are tested there on constructed manifests
# and rows, which this step cannot be.

TERM = model_runs.TERM

PROMPT = model_runs.PROMPT
RUNS = model_runs.RUNS
PUBLISHED_RUNS = model_runs.PUBLISHED_RUNS

REFERENTS = model_runs.REFERENTS
#: The person-checked grouping of the model's free-text `victim_group`, read by
#: `lib.victim_groups`, and the list of every label with its count for a coder.
VICTIM_GROUPS = REFERENTS.parent / "victim_groups.csv"
VICTIM_GROUP_REVIEW = INTERIM / "victim_groups_review.csv"
GOLD_ANNOTATIONS = model_runs.GOLD_ANNOTATIONS
GOLD_CANDIDATES = model_runs.GOLD_CANDIDATES
GOLD_DESIGN = model_runs.GOLD_DESIGN
#: The passages read against a model's labels before coding, and the column 13
#: marks them with in the candidate file this step reads.
PRIOR_REVIEW = model_runs.PRIOR_REVIEW
PRIOR_REVIEW_FLAG = model_runs.PRIOR_REVIEW_FLAG


def reviewed_before_coding(
    candidates: pd.DataFrame, design: pd.DataFrame | None = None
) -> set[str]:
    """The occurrences 13 marked as read against a model's labels before coding.

    When `design` is available (all corpus occurrences), read the full set of
    reviewed occurrences (59) rather than only the subset drawn into the sample
    so `gold_without_prior_review["reviewed"]` reports the true count and the
    same exclusion applies cleanly to both `candidates` and `design`.
    """
    source = design if design is not None and PRIOR_REVIEW_FLAG in design else candidates
    if PRIOR_REVIEW_FLAG not in source:
        console.fail(
            f"{rel(GOLD_CANDIDATES)} has no `{PRIOR_REVIEW_FLAG}` column",
            ["re-run 13_gold_sample.py; it marks the passages read before coding"],
        )
    marked = source[PRIOR_REVIEW_FLAG].astype(str) == "True"
    return set(source.loc[marked, "occurrence_id"].astype(str))

#: Columns this step needs. The normalised frame is 99 columns and 389 MB of
#: text; the eleven below are the enumeration's inputs plus the speaker
#: attributes every actor row is cut on.
COLUMNS = [
    "filename",
    "body_start",
    "text",
    "year",
    "date",
    "meeting_symbol",
    "country_org",
    "iso3",
    "speaker_group",
    "entity_type",
    "participanttype",
    "agenda_item_manual",
]

#: Speaker attributes carried onto every occurrence. `country_org` is the actor
#: identity; the rest describe it and are read modally or first-observed by
#: `lib.usage`, never re-derived per row.
SPEAKER_COLUMNS = ["country_org", "iso3", "entity_type", "speaker_group"]

#: Those, plus the one attribute of the *meeting* any block here counts on: the
#: date, which is the axis the diffusion block's first-events are ordered and
#: published on. Named separately because it describes the sitting rather than
#: the speaker, and a reader of `SPEAKER_COLUMNS` should not find a date in it.
OCCURRENCE_COLUMNS = [*SPEAKER_COLUMNS, "date"]

#: The model's fields, in the order `occurrences.json` writes them.
#:
#: The six after `referent_source` are annotation schema 3's, and a row from a
#: run coded against schema 2 carries them as empty strings — `lib.llm.resolve_row`
#: does not guess them, and the view renders a field it finds empty as absent
#: rather than as an answer. That is what "a v1 run keeps working" looks like at
#: the row level: everything schema 2 measured is here, and everything it did
#: not is visibly not here.
ROW_FIELDS = (
    "verdict",
    "quotation",
    "concrete_case",
    "speaker_position",
    "function",
    "referent",
    "proposed_referent",
    "referent_source",
    "accused_actor",
    "victim_group",
    "own_state_accused",
    "salience",
    "rationale",
    "evidence_quote",
    "evidence_valid",
)


# --- Reading the inputs ------------------------------------------------------


def read_referents(path: Path) -> tuple[audit.ReferentList, list[dict[str, object]]]:
    """The controlled referent list, as the run is checked against it and as published.

    Parsed once by `lib.referents`, which holds every reader of the file to the
    same rules. The first view is the versions a run must be compatible with;
    the second is every row with the columns the artefact publishes, `iso3`
    included because the usage view puts a case on a map. Retired referents are
    published too, and marked, so a run made before a retirement still has a
    row for each identifier it counted under.

    A cell that breaks a rule stops the step with the rule, the row and the
    file named, rather than with a traceback.
    """
    try:
        parsed = referents_lib.read(path)
        return parsed.listing(), parsed.published()
    except referents_lib.ReferentFileError as error:
        console.fail(str(error))


@dataclass
class Run:
    """One model run, from the directory it is committed in to the rows it is counted from."""

    directory: Path
    run_id: str
    manifest: dict[str, object]
    #: The run's rows as `lib.usage_refusals.validated` resolves them.
    raw: list[dict[str, object]]
    schema_counts: dict[str, int] = field(default_factory=dict)
    #: The rows joined to the corpus, one per annotated occurrence.
    rows: pd.DataFrame = field(default_factory=pd.DataFrame)
    labels: usage_comparison.Labels = field(default_factory=usage_comparison.Labels)

    @property
    def model(self) -> str:
        return str(self.manifest.get("model", ""))

    @property
    def files(self) -> list[Path]:
        return model_runs.files(self.directory)


def uncommitted_run(run_dir: Path) -> Path:
    """A run directory named by a path rather than by a committed run id.

    The escape hatch behind `--run-dir`, for a run that is not committed under
    `model_annotations/` — the synthetic fixtures `tools/synthetic_usage_run.py`
    builds are the only ones in the repository.
    """
    # Resolved, because the provenance block describes the run's files by their
    # path relative to the repository root and a bare `data/interim/...` typed at
    # a shell is relative to nothing the artefact can name.
    run_dir = run_dir.resolve()
    if not run_dir.is_dir():
        console.fail(
            f"--run-dir {rel(run_dir)} is not a directory",
            ["it must hold a manifest.json and an annotations.jsonl"],
        )
    if not run_dir.is_relative_to(ROOT):
        console.fail(
            f"--run-dir {run_dir} is outside the repository",
            [
                "every artefact records the sha256 and the repository-relative path "
                "of each input it read, and a path outside the tree has no such name",
                "copy the run under data/interim/ and point at it there",
            ],
        )
    return run_dir


def select_runs(
    runs: Sequence[str] | None = None, run_dirs: Sequence[Path] | None = None
) -> list[tuple[Path, str]]:
    """The runs to publish and their committed ids, the default first.

    `--run-dir` if given, else `--run`, else every line of `published_runs.txt`.
    A directory given by path has no committed id: it is read back out of the
    manifest, so the artefact still says which run it came from. An empty
    selection is a corpus no model has read yet, which the step publishes as
    such.
    """
    if run_dirs:
        return [(uncommitted_run(path), "") for path in run_dirs]
    selected = list(dict.fromkeys(runs or model_runs.pointers(PUBLISHED_RUNS)))
    for run_id in selected:
        if not (RUNS / run_id).is_dir():
            console.fail(
                f"run '{run_id}' has no directory under {rel(RUNS)}",
                [
                    f"{rel(RUNS / run_id)} does not exist",
                    "a run is a committed input; commit it before publishing it, or "
                    f"take its line out of {rel(PUBLISHED_RUNS)}",
                ],
            )
    return [(RUNS / run_id, run_id) for run_id in selected]


def read_run(directory: Path) -> tuple[dict[str, object], list[dict[str, object]]]:
    """The run's manifest and its rows, refusing an incomplete directory."""
    manifest_path = directory / "manifest.json"
    rows_path = directory / "annotations.jsonl"
    if not manifest_path.is_file():
        console.fail(
            f"{rel(manifest_path)} is missing",
            ["a run without its manifest cannot say which model or prompt produced it"],
        )
    if not rows_path.is_file():
        console.fail(
            f"{rel(rows_path)} is missing",
            ["the run directory holds no annotations to aggregate"],
        )
    return model_runs.read(directory)


def check_population(
    found: list[occurrences_lib.Occurrence], expected: tuple[int, int] | None = None
) -> list[str]:
    """Reasons the enumeration cannot be the committed one, if any.

    Asserted here as 13 and 14 assert it: a run whose rows were drawn from a
    different enumeration cannot be joined to the published counts.
    """
    return model_runs.population_problems(
        (occurrence.filename for occurrence in found), len(found), expected
    )


def enumerated_frame(
    speeches: pd.DataFrame, found: list[occurrences_lib.Occurrence]
) -> pd.DataFrame:
    """Every occurrence with the attributes its row will be counted under.

    In corpus order — speech order, then match order within a speech — which is
    the order `occurrences.json` is written in and the order the matrix's cells
    are ultimately cut from.
    """
    frame = occurrences_lib.frame(found)
    attributes = (
        speeches.loc[frame["index"].tolist(), OCCURRENCE_COLUMNS]
        .reset_index(drop=True)
        .astype("object")
    )
    return pd.concat([frame.reset_index(drop=True), attributes], axis=1)


# --- The artefacts -----------------------------------------------------------


def _same_instrument(sibling: Mapping[str, object], current: Mapping[str, object]) -> bool:
    """Two manifests represent the same instrument when model, prompt, and declared
    sampling/reasoning settings agree (missing legacy fields do not falsely reject)."""
    if not all(
        str(sibling.get(key, "")) == str(current.get(key, ""))
        for key in ("model", "prompt_sha256")
    ):
        return False
    for key in ("reasoning_effort", "referents_version"):
        a, b = sibling.get(key), current.get(key)
        if a is not None and b is not None and str(a) != str(b):
            return False
    s_rt, c_rt = sibling.get("runtime"), current.get("runtime")
    if isinstance(s_rt, Mapping) and isinstance(c_rt, Mapping):
        s_samp, c_samp = s_rt.get("sampling"), c_rt.get("sampling")
        if isinstance(s_samp, Mapping) and isinstance(c_samp, Mapping):
            for key in ("temperature", "top_p", "top_k"):
                if s_samp.get(key) != c_samp.get(key):
                    return False
    return True


def earlier_run(run: Run) -> tuple[str, list[dict[str, object]]] | None:
    """The other committed run of the same model and prompt with most passages asked again.

    Discovered rather than named: a run of the same instrument answering the same
    questionnaire is a retest, whatever it is called. Carry-over mappings are
    applied before comparison so v5.0 runs align to v6.0 identities, and
    candidates are ranked by genuinely re-asked passages (breaking ties by total
    overlap) so a smaller dedicated retest run is never shadowed by an older
    predecessor whose rows were mostly carried over. Resolved onto the current
    vocabulary like everything else, or every label of an older schema would
    count as a disagreement.
    """
    best: tuple[int, int, str, list[dict[str, object]]] | None = None
    for candidate in sorted(RUNS.glob("*/manifest.json")):
        sibling = json.loads(candidate.read_text(encoding="utf-8"))
        if not _same_instrument(sibling, run.manifest) or str(sibling.get("run_id")) == run.run_id:
            continue
        carried_rows = model_runs.carried(
            model_runs.read_rows(candidate.parent / "annotations.jsonl"),
            run_id=candidate.parent.name,
        )
        rows = [llm.resolve_row(row) for row in carried_rows]
        shared = len(usage_comparison.overlap(run.raw, rows))
        if not shared:
            continue
        same_day = str(sibling.get("run_id", ""))[:10] == run.run_id[:10]
        fresh, _ = usage_comparison.asked_again(run.raw, rows, same_day_retest=same_day)
        rank = (len(fresh), shared)
        if best is None or rank > best[:2]:
            best = (len(fresh), shared, str(sibling.get("run_id", "")), rows)
    return None if best is None else best[2:]


def retest_block(runs: Sequence[Run]) -> list[dict[str, object]]:
    """Each model asked the same thing twice, wherever one has been."""
    return [
        usage_comparison.retest_row(
            run.raw,
            rows,
            run_id=run.run_id,
            retest_run_id=run_id,
            same_day_retest=run_id[:10] == run.run_id[:10],
        )
        for run in runs
        if (found := earlier_run(run)) is not None
        for run_id, rows in (found,)
    ]


def occurrence_rows(
    rows: pd.DataFrame,
    contested: dict[str, tuple[list[str], dict[str, dict[str, str]]]],
    groups: victim_groups.VictimGroups | None = None,
) -> list[dict[str, object]]:
    """One row per annotated occurrence, in corpus order.

    `id` is the KWIC line id, which is what joins these to
    `kwic/genocide.json` and to the reader view; `occurrence_id` is the SHA-256
    identity, which is what joins them to the gold sample and to any other run.
    Both are written because the two answer different questions and neither can
    be derived from the other.

    No evidence offsets. They exist, in the run's JSONL, and they are relative to
    the speech *body* while everything the reader view highlights is in whole-text
    coordinates; shipping a second coordinate system for the same string is a
    second chance to be wrong about it.

    `contested` lists the fields at least one other published run labels
    otherwise, and `alts` gives each such run's six labels by run id. An
    occurrence no other run reached and one every run agrees on write the same
    empty pair; the `contested` block of `usage.json` says how many were compared.

    `victim_group_grouped` follows `victim_group`: the group `groups` gives the
    label, or `""` where the table lists none. The label itself is never changed.
    """
    out: list[dict[str, object]] = []
    for row in rows.to_dict(orient="records"):
        entry: dict[str, object] = {
            "id": str(row["line_id"]),
            "occurrence_id": str(row["occurrence_id"]),
        }
        for name in ROW_FIELDS:
            value = row.get(name, "")
            entry[name] = bool(value) if name == "evidence_valid" else str(value or "")
            if name == "victim_group":
                entry["victim_group_grouped"] = (
                    groups.group(str(value or ""), str(row.get("referent", "") or ""))
                    if groups is not None
                    else ""
                )
        entry["contested"], entry["alts"] = contested.get(str(row["occurrence_id"]), ([], {}))
        out.append(entry)
    return out


def read_victim_groups(
    path: Path, known_referents: Collection[str] | None = None
) -> victim_groups.VictimGroups:
    """The grouping table, or the step stops with the rule the table broke."""
    try:
        return victim_groups.read(path, known_referents=known_referents)
    except (OSError, ValueError) as error:
        console.fail(
            "the victim-group table cannot be read",
            [str(error), "every label is published as written; the table only groups them"],
        )


def write_victim_group_review(
    groups: victim_groups.VictimGroups, runs: Sequence[Run]
) -> None:
    """Every distinct label any run wrote, with its count and group, for a coder."""
    pairs = [
        pair
        for run in runs
        for eligible_rows in (run.rows.loc[usage.eligible_mask(run.rows)],)
        for pair in zip(
            eligible_rows["victim_group"].fillna("").astype(str),
            eligible_rows["referent"].fillna("").astype(str),
            strict=True,
        )
    ]
    records = victim_groups.review_rows(groups, pairs)
    artifacts.atomic_write_csv(VICTIM_GROUP_REVIEW, pd.DataFrame(records))
    filled = sum(int(str(record["occurrences"])) for record in records)
    grouped = sum(int(str(record["grouped"])) for record in records)
    console.info(
        f"wrote {rel(VICTIM_GROUP_REVIEW)}: {len(records):,} labels over {len(runs)} run(s); "
        f"{grouped:,} of {filled:,} filled victim groups grouped"
    )


def diffusion_block(
    rows: pd.DataFrame, referent_order: list[str], speeches: pd.DataFrame | None = None
) -> dict[str, object]:
    """The dated first-events, under the referent block's own order.

    That order is read back off the block `usage.aggregate` has already built
    rather than recomputed from the referent table, so there is one answer to
    "which referent comes first" and the curves are ordered like everything else
    in the artefact.

    An undated assigned row is a refusal, as everything else in this step is:
    `lib.usage` raises, and the traceback is turned into the same kind of message
    every other refusal here produces.
    """
    try:
        referents = usage.diffusion_rows(rows, referent_order)
    except ValueError as error:
        console.fail(
            "the run cannot be laid on a timeline",
            [
                str(error),
                "01_build_parquet.py refuses a speech with no date, so an undated row "
                "here means the join above lost one",
                "a first mention on an invented date is worse than no curve at all",
            ],
        )
    # The risk set beside each curve: who sat in a debate that named the case,
    # both as a cumulative total and as a dated series for time-varying adoption.
    exposure = {} if speeches is None else usage.exposure_rows(rows, speeches)
    for entry in referents:
        exposed_list = exposure.get(str(entry["id"]), [])
        entry["exposed"] = len(exposed_list)
        by_date: dict[str, int] = {}
        for item in exposed_list:
            date = str(item["date"])
            if date:
                by_date[date] = by_date.get(date, 0) + 1
        cumulative = 0
        series_points: list[dict[str, object]] = []
        for date in sorted(by_date):
            cumulative += by_date[date]
            series_points.append({"date": date, "exposed": cumulative})
        entry["exposed_series"] = series_points
    return {"milestones": list(usage.MILESTONES), "referents": referents}


#: Every dated first the diffusion figure draws under each run, for a coder to
#: check against the record. A first is a minimum over dates, so a single mislabelled early
#: occurrence moves it, and there are few enough of them to read them all.
FIRST_EVENTS = INTERIM / "genocide_first_events.csv"


def first_events(run: Run, diffusion: dict[str, object]) -> list[dict[str, object]]:
    """One run's first events for the review list, each with its evidence quotation."""
    quotes = {
        str(line): (str(identifier), str(quote))
        for line, identifier, quote in zip(
            run.rows["line_id"], run.rows["occurrence_id"], run.rows["evidence_quote"], strict=True
        )
    }
    return [
        {
            "run_id": run.run_id,
            "referent": entry["id"],
            "actor": event["actor"],
            "milestone": event["milestone"],
            "date": event["date"],
            "line_id": event["id"],
            "occurrence_id": quotes.get(str(event["id"]), ("", ""))[0],
            "evidence_quote": quotes.get(str(event["id"]), ("", ""))[1],
            "verified": "",
            "note": "",
        }
        for entry in diffusion["referents"]  # type: ignore[attr-defined]
        for event in entry["events"]
    ]


# --- Orchestration -----------------------------------------------------------


@dataclass
class Gold:
    """The human sample, read once and reported beside every run."""

    candidates: pd.DataFrame
    annotations: pd.DataFrame
    design: pd.DataFrame | None
    #: The sampled passages read against a model's labels before coding.
    reviewed: set[str]

    def block(self, shown: pd.DataFrame, runs: Sequence[Run]) -> dict[str, object]:
        """The gold block of one run's artefact, with every run's scores in it."""
        return gold_estimates.gold_block(
            self.annotations,
            shown,
            sample_size=len(self.candidates),
            unique_occurrences=int(self.candidates["occurrence_id"].nunique()),
            # The frames are reported separately or not at all: the probability
            # frame is weighted back to the corpus and estimates accuracy over
            # it, the purposive frames' inclusion probabilities differ by a
            # factor of seven, and a figure pooled over both would estimate
            # nothing. 13 records the probability per row.
            candidates=self.candidates,
            runs=[(run.run_id, run.rows) for run in runs],
            design=self.design,
        )

    def without_review(self, shown: pd.DataFrame, runs: Sequence[Run]) -> dict[str, object]:
        """Every gold figure again without the passages read before coding.

        docs/EVALUATION_PLAN.md §4. Written to the note and the manifest rather
        than the payload, whose shape is the contract the dashboard is built
        against: nothing on it reads these figures yet.
        """
        return gold_estimates.without_prior_review(
            self.annotations,
            shown,
            reviewed=self.reviewed,
            runs=[(run.run_id, run.rows) for run in runs],
            design=self.design,
            candidates=self.candidates,
        )


def read_gold(*, need_design: bool) -> Gold:
    for path in (GOLD_CANDIDATES, *([GOLD_DESIGN] if need_design else [])):
        if not path.is_file():
            console.fail(
                f"{rel(path)} is missing",
                ["run 13_gold_sample.py first; the gold block reports on a sample that exists"],
            )
    candidates = pd.read_csv(GOLD_CANDIDATES, dtype="string", keep_default_na=False)
    design = (
        pd.read_csv(GOLD_DESIGN, dtype={"occurrence_id": "string"}, keep_default_na=False)
        if need_design
        else None
    )
    return Gold(
        candidates=candidates,
        annotations=audit.read_annotations(GOLD_ANNOTATIONS),
        design=design,
        reviewed=reviewed_before_coding(candidates, design),
    )


def enumerate_corpus() -> tuple[pd.DataFrame, lexicon.Lexicon, pd.DataFrame]:
    """The corpus, the lexicon, and every occurrence of the term with its speaker."""
    speeches = frames.read(SPEECHES_NORM, columns=COLUMNS)
    lex = lexicon.load()
    if TERM not in lex.terms or not lex.terms[TERM].enabled:
        console.fail(f"'{TERM}' is not an active term in {rel(LEXICON)}")
    console.info(f"lexicon version {lex.version} ({lex.updated})")
    found = occurrences_lib.enumerate_term(speeches, frames.body(speeches), lex.terms[TERM])
    if problems := check_population(found):
        console.fail("the enumeration disagrees with config/lexicon.counts.json", problems)
    console.info(
        f"{len(found):,} occurrences in "
        f"{len({occurrence.filename for occurrence in found}):,} speeches"
    )
    return speeches, lex, enumerated_frame(speeches, found)


CONFIGS = [LEXICON, REFERENTS, VICTIM_GROUPS, PROMPT, GOLD_ANNOTATIONS]


def run_without_model() -> None:
    """Write an explicit empty usage layer while the corpus has no published run."""
    console.step("No published model run; writing the empty state")
    _, _, enumerated = enumerate_corpus()
    total = len(enumerated)
    gold = read_gold(need_design=False)
    empty = pd.DataFrame()
    referent_list, published = read_referents(REFERENTS)
    state = {
        "state": "awaiting_new_model_run",
        "occurrences_total": total,
        "occurrences_annotated": 0,
    }
    inputs = [SPEECHES_NORM, GOLD_CANDIDATES]
    meta = artifacts.provenance(
        ROOT, "15_usage.py", inputs=inputs, configs=CONFIGS, extra={**state, "outputs": []}
    )
    payload = {
        "meta": meta,
        "runs": [],
        "model": {
            "id": "not-run",
            "label": "",
            "hosted": False,
            "run_id": "",
            "run_date": "",
            "prompt_version": "",
            "referents_version": str(referent_list.version),
            "prompt_sha256": prompts.prompt_sha256(PROMPT) if PROMPT.is_file() else "",
            "reasoning_effort": "",
            "requests": 0,
            "requests_recounted": False,
            "occurrences_total": total,
            "occurrences_annotated": 0,
            "parse_failures": 0,
            "evidence_invalid": 0,
            "abstention": {"verdict_uncertain": 0, "referent_unclear": 0, "position_unclear": 0},
            "tokens": {"input": 0, "output": 0},
        },
        "prompt": PROMPT.read_text(encoding="utf-8") if PROMPT.is_file() else "",
        "referents": [{**row, "occurrences": 0} for row in published],
        "actors": [],
        "minimum_occurrences": usage.MINIMUM_OCCURRENCES,
        "matrix": [],
        "position_by_actor": [],
        "diffusion": {"milestones": list(usage.MILESTONES), "referents": []},
        "timeline": {"answers": list(usage.CASE_ANSWERS), "years": [], "cells": []},
        "victims": {
            "table": {"rows": 0, "checked": 0},
            "groups": [],
            "decades": [],
            "cells": [],
            "by_actor": [],
        },
        "contested": usage_comparison.contested_block({}),
        "agreement": usage_comparison.agreement_block([]),
        "gold": gold.block(empty, []),
    }
    with artifacts.atomic_directory(USAGE) as staged:
        artifacts.atomic_write_json(staged / "usage.json", payload)
        artifacts.atomic_write_json(
            staged / "occurrences.json", {"meta": meta, "occurrences": []}
        )
    write_note(
        "15_usage.md",
        f"# 15 — Usage\n\nNo model run is named in `{rel(PUBLISHED_RUNS)}`. "
        f"The empty artefact records {total:,} occurrences awaiting annotation.\n",
    )
    artifacts.atomic_write_json(
        MANIFESTS / "15_usage.json",
        artifacts.provenance(
            ROOT,
            "15_usage.py",
            inputs=inputs,
            configs=CONFIGS,
            extra={
                **state,
                "outputs": [
                    artifacts.describe_file(USAGE / "usage.json", ROOT),
                    artifacts.describe_file(USAGE / "occurrences.json", ROOT),
                ],
                # The coders' agreement is all there is to repeat without a model.
                "gold_without_prior_review": gold.without_review(empty, []),
            },
        ),
        indent=1,
    )
    console.info(f"wrote an empty, explicit usage layer in {rel(USAGE)}")


def load_runs(selected: Sequence[tuple[Path, str]]) -> list[Run]:
    usage_refusals.refuse_repeated_run([directory for directory, _ in selected])
    runs = []
    for directory, run_id in selected:
        manifest, raw = read_run(directory)
        run = Run(directory, run_id or str(manifest.get("run_id", "")), manifest, raw)
        runs.append(run)
        console.info(
            f"{rel(directory)}: {len(raw):,} rows, model {run.model}, "
            f"status {manifest.get('status')}"
        )
        if manifest.get("synthetic"):
            console.warn(
                "this run declares itself synthetic: every label in it was fabricated by "
                "tools/synthetic_usage_run.py. The artefacts are a shape, not a finding."
            )
    return runs


def check_runs(
    runs: Sequence[Run],
    lex: lexicon.Lexicon,
    enumerated: pd.DataFrame,
    referent_list: audit.ReferentList,
    allowed_by: str,
) -> prompts.PromptPack:
    """Hold every run to this corpus, this vocabulary and one prompt, and join it."""
    default = runs[0]
    prompt = usage_refusals.resolve_prompt(default.manifest)
    console.info(
        f"prompt v{prompt.version}, sha256 {prompt.sha256[:12]}, published from {prompt.name}"
    )
    for run in runs:
        usage_refusals.refuse_other_prompt(run.manifest, prompt.sha256, what=f"run {run.run_id}")
        run.raw, run.schema_counts, superseded = usage_refusals.validated(
            run.manifest,
            run.raw,
            lex=lex,
            enumerated=enumerated,
            referent_list=referent_list,
            what=f"run {run.run_id}",
        )
        if superseded:
            console.info(
                f"{run.run_id}: {superseded:,} rows carry a superseded referent and are read "
                "under its successor; the run's own version is in the artefact's provenance"
            )
        if unanswered := run.schema_counts["unanswered"]:
            console.info(
                f"{run.run_id}: {unanswered:,} rows were coded against annotation schema "
                f"{schema.LEGACY_SCHEMA_VERSION} and carry none of the six fields schema "
                f"{llm.SCHEMA_VERSION} adds; they are read, never guessed at"
            )
        if split := run.schema_counts["split_decision"]:
            console.info(
                f"{run.run_id}: {split:,} rows record a position on a passage their own "
                f"referent says names no case — the split decision schema "
                f"{llm.SCHEMA_VERSION} locks"
            )
        if run is default:
            usage_refusals.refuse_partial(
                len(run.raw), len(enumerated), allowed_by, run_id=run.run_id
            )
        elif len(run.raw) < len(enumerated):
            console.warn(
                f"{run.run_id} annotates {len(run.raw):,} of {len(enumerated):,} occurrences; "
                "its artefacts and the switch that leads to it say so"
            )
        # The five dropped columns are the enumeration's own, written into every
        # row by 14 and already checked against it above. Keeping both copies
        # would suffix them and leave two answers to "where is this occurrence".
        run.rows = enumerated.merge(
            pd.DataFrame(run.raw).drop(
                columns=["filename", "line_id", "start", "end", "source_sha256"]
            ),
            on="occurrence_id",
            how="inner",
            validate="one_to_one",
        ).reset_index(drop=True)
        run.labels = usage_comparison.labels(run.raw)
    return prompt


def run_entry(run: Run, total: int, *, default: bool) -> dict[str, object]:
    """What the model switch and every comparison need to know about one run."""
    block = usage.model_block(run.manifest, run.run_id, "", run.rows, total)
    return {
        "run_id": run.run_id,
        "model": run.model,
        "label": model_runs.model_label(run.model),
        "default": default,
        # Where this run's artefacts are, from `usage/`.
        "path": "" if default else f"runs/{run.run_id}/",
        **{
            key: block[key]
            for key in (
                "hosted",
                "run_date",
                "reasoning_effort",
                "occurrences_annotated",
                "evidence_invalid",
                "abstention",
            )
        },
        "eligible": int(usage.eligible_mask(run.rows).sum()),
    }


@dataclass
class Shared:
    """Everything the runs' artefacts have in common, computed once."""

    speeches: pd.DataFrame
    lex: lexicon.Lexicon
    prompt: prompts.PromptPack
    referent_list: audit.ReferentList
    referent_table: list[dict[str, object]]
    groups: victim_groups.VictimGroups
    entries: list[dict[str, object]]
    agreement: dict[str, object]
    gold: Gold
    minimum: int
    total: int
    allow_partial: bool


@dataclass
class Published:
    """One run's two artefacts and the figures the note and manifest repeat."""

    payload: dict[str, object]
    occurrences: list[dict[str, object]]
    funnel: dict[str, int]
    firsts: list[dict[str, object]]


def aggregate_run(run: Run, runs: Sequence[Run], shared: Shared) -> Published:
    """One run's whole artefact, computed the same way whichever run it is."""
    contested = usage_comparison.contested_rows(
        run.labels, [(other.run_id, other.labels) for other in runs if other is not run]
    )
    disputed = frozenset(key for key, (fields, _) in contested.items() if fields)
    blocks = usage.aggregate(run.rows, shared.referent_table, shared.minimum, contested=disputed)
    order = [str(row["id"]) for row in blocks["referents"]]  # type: ignore[attr-defined]
    diffusion = diffusion_block(
        run.rows, order, shared.speeches[["filename", "meeting_symbol", "country_org", "date"]]
    )
    try:
        timeline = usage.timeline_block(run.rows, order, contested=disputed)
        victims = victim_groups.victims_block(run.rows, shared.groups)
    except ValueError as error:
        console.fail(f"run {run.run_id} cannot be counted", [str(error)])
    counts = usage.funnel(run.rows)
    summary = usage_comparison.contested_block(contested)
    positions = blocks["position_by_actor"]
    console.table(
        [
            ("annotated", f"{counts['annotated']:,}"),
            ("eligible", f"{counts['eligible']:,}"),
            ("assigned", f"{counts['assigned']:,}"),
            ("speakers", f"{len(blocks['actors']):,}"),  # type: ignore[arg-type]
            ("matrix cells", f"{len(blocks['matrix']):,}"),  # type: ignore[arg-type]
            (
                "shares withheld",
                f"{sum(1 for row in positions if not row['sufficient']):,} "  # type: ignore[attr-defined]
                f"of {len(positions):,}",  # type: ignore[arg-type]
            ),
            ("contested", f"{summary['any']:,} of {summary['compared']:,} compared"),
        ]
    )
    meta = artifacts.provenance(
        ROOT,
        "15_usage.py",
        # Every published run is an input of each run's artefact: the contested
        # readings and the agreement block are cut from all of them.
        inputs=[SPEECHES_NORM, *run.files, *(p for r in runs if r is not run for p in r.files)],
        configs=CONFIGS,
        extra={
            "lexicon_version": shared.lex.version,
            # Both: the list the counts were cut on, and the list the run was
            # made against, because a run whose superseded identifiers were
            # resolved is reported under names its own prompt never showed it.
            "referents_version": shared.referent_list.version,
            "run_referents_version": int(str(run.manifest.get("referents_version", "") or 1)),
            # The prompt has no such pair: nothing is resolved onto a later
            # wording, so what is published is the run's own version and the
            # file it was found in.
            "prompt_version": shared.prompt.version,
            "prompt_file": shared.prompt.name,
            # The schema the counts are reported in, and the schema the run was
            # coded against, for the reason the referent pair is carried.
            "schema_version": llm.SCHEMA_VERSION,
            "run_schema_version": str(
                run.manifest.get("schema_version", "") or schema.LEGACY_SCHEMA_VERSION
            ),
            "rows_without_schema_3_fields": run.schema_counts["unanswered"],
            "rows_with_split_case_decision": run.schema_counts["split_decision"],
            "term": TERM,
            "run_id": run.run_id,
            "run_dir": rel(run.directory),
            "model": run.model,
            "minimum_occurrences": shared.minimum,
            "occurrences_total": shared.total,
            "occurrences_annotated": len(run.rows),
            "allow_partial": shared.allow_partial,
            "state": (
                "partial_model_run" if len(run.rows) < shared.total else "annotated_model_run"
            ),
            # Output file hashes live in the stage manifest; payloads cannot hash themselves.
            "outputs": [],
        },
    )
    # Written in reading order rather than in the order the blocks were computed.
    # JSON objects are unordered and every consumer here reads by key, so this is
    # for whoever opens the file.
    payload = {
        "meta": meta,
        "runs": shared.entries,
        "model": usage.model_block(
            run.manifest, run.run_id, shared.prompt.sha256, run.rows, shared.total
        ),
        "prompt": shared.prompt.text,
        "referents": blocks["referents"],
        "actors": blocks["actors"],
        "minimum_occurrences": shared.minimum,
        "matrix": blocks["matrix"],
        "position_by_actor": positions,
        "diffusion": diffusion,
        "timeline": timeline,
        "victims": victims,
        "contested": summary,
        "agreement": shared.agreement,
        "gold": shared.gold.block(run.rows, runs),
    }
    return Published(
        payload=payload,
        occurrences=occurrence_rows(run.rows, contested, shared.groups),
        funnel=counts,
        firsts=first_events(run, diffusion),
    )


def report_agreement(agreement: dict[str, object], names: dict[str, str]) -> None:
    for pair in agreement["pairs"]:  # type: ignore[attr-defined]
        console.info(
            f"{names[pair['left_run_id']]} and {names[pair['right_run_id']]}: "
            f"{pair['overlap']:,} shared, {pair['contested_any']:,} read differently on at "
            "least one field"
        )
        for row in pair["fields"]:
            kappa = "—" if row["kappa"] is None else format(row["kappa"], ".3f")
            console.info(f"  {row['field']:<16s} observed {row['observed']:.3f}, kappa {kappa}")
    consensus = agreement["consensus"]
    if consensus["state"] == "computed":  # type: ignore[index]
        console.info(
            f"all {len(consensus['run_ids'])}: {consensus['unanimous_all']:,} of "  # type: ignore[index]
            f"{consensus['overlap']:,} read the same on every field"  # type: ignore[index]
        )
    for row in agreement["retest"]:  # type: ignore[attr-defined]
        console.info(
            f"{names[row['run_id']]} asked twice about {row['asked_again']:,} passages, "
            f"{row['identical']:,} answered the same; {row['carried']:,} rows carried over"
            + ("" if row["sufficient"] else f"; withheld below {row['minimum']}")
        )


def run(args: argparse.Namespace) -> None:
    ensure_dirs()
    selected = select_runs(args.run, args.run_dir)
    if not selected:
        run_without_model()
        return

    console.step("Reading the runs")
    runs = load_runs(selected)
    # Decided on the committed id, before a run read by path borrows the id its
    # manifest records: the allowance names a committed run.
    allowed_by = (
        "--allow-partial"
        if args.allow_partial
        else f"{rel(model_runs.ALLOW_PARTIAL_RUN)} names this run"
        if model_runs.partial_allowed(selected[0][1])
        else ""
    )

    console.step("Reading the corpus and the lexicon")
    speeches, lex, enumerated = enumerate_corpus()

    console.step("Checking the runs against this corpus")
    referent_list, referent_table = read_referents(REFERENTS)
    prompt = check_runs(runs, lex, enumerated, referent_list, allowed_by)
    console.info(
        f"referent list v{referent_list.version}: {len(referent_list.current)} current, "
        f"{len(referent_list.retired_in)} retired, every row validated against them"
    )

    console.step("Comparing the runs with each other")
    agreement = usage_comparison.agreement_block(
        [(run.run_id, run.labels) for run in runs], retest_block(runs)
    )
    report_agreement(
        agreement, {run.run_id: model_runs.model_label(run.model) for run in runs}
    )

    console.step("Reading the gold sample")
    gold = read_gold(need_design=True)
    known_referents = set(referent_list.current) | set(referent_list.retired_in)
    groups = read_victim_groups(VICTIM_GROUPS, known_referents=known_referents)
    write_victim_group_review(groups, runs)
    shared = Shared(
        speeches=speeches,
        lex=lex,
        prompt=prompt,
        referent_list=referent_list,
        referent_table=referent_table,
        groups=groups,
        entries=[
            run_entry(run, len(enumerated), default=position == 0)
            for position, run in enumerate(runs)
        ],
        agreement=agreement,
        gold=gold,
        minimum=args.minimum,
        total=len(enumerated),
        allow_partial=bool(allowed_by),
    )

    published = []
    for run_ in runs:
        console.step(f"Aggregating {run_.run_id}")
        published.append(aggregate_run(run_, runs, shared))
    firsts = [row for item in published for row in item.firsts]
    artifacts.atomic_write_csv(FIRST_EVENTS, pd.DataFrame(firsts))
    console.info(f"wrote {rel(FIRST_EVENTS)}: {len(firsts):,} first events to verify")

    console.step("Writing")
    outputs = []
    with artifacts.atomic_directory(USAGE) as staged:
        for entry, item in zip(shared.entries, published, strict=True):
            folder = staged / str(entry["path"])
            folder.mkdir(parents=True, exist_ok=True)
            artifacts.atomic_write_json(folder / "usage.json", item.payload)
            artifacts.atomic_write_json(
                folder / "occurrences.json",
                {"meta": item.payload["meta"], "occurrences": item.occurrences},
            )
            for name in ("usage.json", "occurrences.json"):
                size = (folder / name).stat().st_size / 1e3
                outputs.append(USAGE / str(entry["path"]) / name)
                console.info(f"wrote {entry['path']}{name}  ({size:,.0f} kB)")

    without_review = [gold.without_review(run_.rows, runs) for run_ in runs]
    note = write_note(
        "15_usage.md",
        usage_note.build(
            [item.payload for item in published],
            [item.funnel for item in published],
            synthetic=any(bool(run_.manifest.get("synthetic")) for run_ in runs),
            prior_review=without_review[0],
        ),
    )
    console.info(f"wrote {note.name}")
    artifacts.atomic_write_json(
        MANIFESTS / "15_usage.json",
        artifacts.provenance(
            ROOT,
            "15_usage.py",
            inputs=[SPEECHES_NORM, *(run_.directory / "annotations.jsonl" for run_ in runs)],
            configs=CONFIGS,
            extra={
                "default_run_id": runs[0].run_id,
                "lexicon_version": lex.version,
                "minimum_occurrences": args.minimum,
                "outputs": [artifacts.describe_file(path, ROOT) for path in outputs],
                "gold_state": gold_state(published[0].payload),
                "runs": [
                    {
                        "run_id": run_.run_id,
                        "run_dir": rel(run_.directory),
                        "model": run_.model,
                        "funnel": item.funnel,
                        "contested": item.payload["contested"],
                        "diffusion_events": len(item.firsts),
                        "gold_without_prior_review": without,
                    }
                    for run_, item, without in zip(runs, published, without_review, strict=True)
                ],
            },
        ),
        indent=1,
    )
    console.info(f"payload in {rel(USAGE)}")


def gold_state(payload: dict[str, object]) -> str:
    return str(payload["gold"]["state"])  # type: ignore[index]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument(
        "--run",
        action="append",
        help=f"run id under {rel(RUNS)}; repeat it for several, the default first. "
        "Without it, the runs published_runs.txt names",
    )
    selection.add_argument(
        "--run-dir",
        action="append",
        type=Path,
        help="read a run directory anywhere (repeatable), for a fixture that is not committed",
    )
    parser.add_argument(
        "--allow-partial",
        action="store_true",
        help="publish a default run that has not reached every occurrence, and record the "
        "gap; implied for the run allow_partial_run.txt names",
    )
    parser.add_argument(
        "--minimum",
        type=int,
        default=usage.MINIMUM_OCCURRENCES,
        help="occurrences a speaker needs before a share of them is published",
    )
    run(parser.parse_args())


if __name__ == "__main__":
    console.main(main)
