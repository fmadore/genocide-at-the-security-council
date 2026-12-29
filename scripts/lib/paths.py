"""Shared paths and small helpers.

Every script imports from here so there is exactly one definition of where
things live. Import with:

    import sys; sys.path.insert(0, str(Path(__file__).parent))
    from lib.paths import RAW, DERIVED, NOTES
"""

from __future__ import annotations

import os
from pathlib import Path

from .artifacts import atomic_write_text

ROOT = Path(__file__).resolve().parents[2]


def _root(variable: str, default: Path) -> Path:
    """A directory root, overridable from the environment.

    Only the end-to-end test in `tests/test_end_to_end.py` sets these: it runs
    the numbered scripts as subprocesses over a synthetic corpus and must not
    write into the repository's own `data/`, `notes/` or `web/static/data/`.
    Everything else leaves them unset and gets the tree the docs describe.
    """
    value = os.environ.get(variable)
    return Path(value).resolve() if value else default


DATA = _root("GENOCIDE_DATA_ROOT", ROOT / "data")
RAW = DATA / "raw"          # as downloaded from Dataverse — never modified
INTERIM = DATA / "interim"  # intermediate artefacts
DERIVED = DATA / "derived"  # canonical parquet + analysis outputs

CONFIG = ROOT / "config"
NOTES = _root("GENOCIDE_NOTES_ROOT", ROOT / "notes")  # Markdown findings notes emitted by scripts
WEB_DATA = _root("GENOCIDE_WEB_DATA_ROOT", ROOT / "web" / "static" / "data")  # dashboard payloads

# The shape the dashboard is written against, committed and reviewed as a diff.
# `export_web.py` checks the payload against it at the seam; see lib/contract.py.
CONTRACT = ROOT / "tests" / "contract" / "payload.json"

# --- Canonical data -------------------------------------------------------
SPEECHES = DERIVED / "speeches.parquet"           # 01 — raw join, never edited
MEETINGS = DERIVED / "meetings.parquet"           # 01
SPEECHES_NORM = DERIVED / "speeches_norm.parquet"      # 02 — normalised
SPEECHES_FLAGGED = DERIVED / "speeches_flagged.parquet"  # 03 — lexicon columns

# --- Durable annotation stores --------------------------------------------
# Both are version-controlled inputs the pipeline reads and never rebuilds.
# `annotations/` is human-owned: no script writes there (see annotations/README.md).
# `model_annotations/` holds committed model runs: 14 writes a run once, by hand;
# every later step treats it as read-only input, like the human file.
ANNOTATIONS = ROOT / "annotations"
MODEL_ANNOTATIONS = ROOT / "model_annotations"
# The controlled list of cases and entities, shared by 03's lexicon audit and
# the model layer (13, 14, 15, 17): one list for the project, not one per sample.
REFERENTS = ANNOTATIONS / "lexicon" / "referents.csv"

# --- Hand-checked analysis inputs -----------------------------------------
# These are curated artefacts under version control, not computed outputs.
# A script that consumes one must fail loudly on any value it has never seen,
# otherwise new data silently drops out of the analysis.
LEXICON = CONFIG / "lexicon.yml"
# Digests of the lexicon's patterns beside the version each is declared to date
# from, so an edited pattern whose `pattern_since` was left behind fails at
# `lexicon.load()` rather than validating artefacts cut from the old regex.
# Written by tools/lock_lexicon.py and committed beside the config it locks.
LEXICON_LOCK = CONFIG / "lexicon.lock.json"
# What each enabled term counts on the pinned corpus, committed beside the
# lock. 03 refuses a count that differs, so a lexicon edit arrives with the
# numbers it moved, and 13, 14 and 15 read their population from here.
LEXICON_COUNTS = CONFIG / "lexicon.counts.json"
ENTITIES = CONFIG / "entities.csv"
COUNTRY_ALIASES = CONFIG / "country_aliases.csv"
COW_NAMES = CONFIG / "cow_names.csv"  # COW code -> state name, for 01
SOURCE_STATES = CONFIG / "source_states.csv"  # states the source does not code as such
COUNCIL_MEMBERSHIP = CONFIG / "council_membership.csv"
EVENTS = CONFIG / "events.csv"
STOPWORDS = CONFIG / "stopwords.txt"
# The published semantic map a build restores instead of re-running GPU
# inference, pinned by checksum; read through `lib.semantic_release.load_pin`.
SEMANTIC_PIN = CONFIG / "semantic-release.json"
# Repairs to the pinned source, each checked against the original UN record and
# applied by 01 to the frame it reads; data/raw/ itself is never edited.
SOURCE_REPAIRS = CONFIG / "source_repairs.yml"

# --- Analysis artefacts ---------------------------------------------------
# One directory per step. These are the inputs the dashboard is assembled from;
# a later export step selects and copies what web/ actually ships, so that the
# artefacts stay inspectable whether or not the application exists yet.
SERIES = DERIVED / "series"      # 04
LEXICAL = DERIVED / "lexical"    # 05
# 06 before 07: the embedding-based half of the topic comparison reads the
# vectors, so topics-then-embeddings would have made an earlier step depend on a
# later one.
EMBEDDINGS = DERIVED / "embeddings"  # 06 — GPU, see docs/CLUSTER.md
TOPICS = DERIVED / "topics"      # 07 — evaluation only, not a release artefact
LEMMAS = DERIVED / "lemmas"      # 10 — the lemma layer; feeds an optional re-run of 05
# 05 again, over lemmas instead of surface forms. A separate directory, never a
# replacement: the surface tables are what the dashboard reads and what the
# docs/PLAN.md §1.1 audit is being conducted against.
LEXICAL_LEMMA = DERIVED / "lexical_lemma"
KWIC = DERIVED / "kwic"          # 08
# 11 writes per-speaker rates, which are the actor view's and any map's only
# honest source. A directory of its own rather than another file in series/:
# series/ is cut by period, this is cut by speaker, and folding the two would
# put a table nobody asked for inside an artefact everyone already reads.
COUNTRIES = DERIVED / "countries"  # 11
# 12's keyness table, in a directory of its own rather than beside 11's.
# `artifacts.atomic_directory` stages a directory and swaps it in whole, which
# is the property the rest of the pipeline relies on — a half-written artefact
# never exists. The cost is that a directory has exactly one owner, and 12 used
# to write into 11's. Re-running 11 then deleted 12's file, the export only
# warned, and the payload shipped 19 artefacts with the actor view's fourth
# figure unable to load. Two directories cost nothing; the export puts both
# under `countries/` in the payload, where the dashboard still reads them.
SPEAKER_KEYNESS = DERIVED / "speaker_keyness"  # 12
# 15 joins the committed model run to the corpus and aggregates it for the
# usage view. Everything in it is derived from model_annotations/ plus the
# flagged parquet, so it rebuilds anywhere those two exist.
USAGE = DERIVED / "usage"          # 15
# 17 files every occurrence of the node under the construction it appears in.
# Beside kwic/ rather than inside it: 08's directory is one file per term and is
# read a term at a time, while this is one term cut every way at once, and the
# export copies a directory wholesale.
FRAMES = DERIVED / "frames"        # 17
ACTOR_YEAR = DERIVED / "actor_year"  # 20
# 21 projects the embeddings into this; a build without a GPU restores the
# pinned release here instead (`fetch_semantic.py`).
SEMANTIC = DERIVED / "semantic"      # 21
INSTITUTIONAL = DERIVED / "institutional"  # 22
MANIFESTS = DERIVED / "manifests"  # machine-readable provenance, all stages

# Harvard Dataverse
DOI = "doi:10.7910/DVN/CKPTRB"
DATAVERSE = "https://dataverse.harvard.edu"
DATASET_VERSION = "6.0"


def _expected(variable: str, default: int) -> int:
    """A corpus total the build asserts, overridable from the environment.

    Like the roots above, only `tests/test_end_to_end.py` sets these: 11 and
    12 refuse any corpus whose totals are not the codebook's, which is the
    point of them, and the synthetic corpus the test runs them over is not
    the codebook's. Everything else leaves them unset and gets the figures
    below.
    """
    value = os.environ.get(variable)
    return int(value) if value else default


# Ground truth from the codebook, asserted by the build. `EXPECTED_TOKENS` is
# quanteda's count over the full text of every speech, punctuation and numbers
# included, and it is kept as provenance: reproducing it is what says the tar
# and the TSV describe the same corpus. It is *not* the denominator of a rate —
# see `EXPECTED_WORDS`.
#
# Two pairs: the source as published, which 01 checks before it applies
# `config/source_repairs.yml`, and the repaired corpus every step from 01 on
# asserts. v6.0 needs no repair, so the two pairs are equal; under v5.0 the
# repairs took 42 speeches and 14,548 source words off 167,642 and 87,678,254.
SOURCE_SPEECHES = 182_684
SOURCE_TOKENS = 93_468_373
EXPECTED_SPEECHES = _expected("GENOCIDE_EXPECTED_SPEECHES", 182_684)
# The source calls this field a word count. The legacy name remains in the
# canonical table because downstream artefacts already carry `tokens`, but it
# is provenance only and is never used as a lexical denominator.
EXPECTED_TOKENS = _expected("GENOCIDE_EXPECTED_TOKENS", 93_468_373)

# Words in the speech bodies, counted with `lib.lexical.words` and asserted by
# 02. This is the denominator every "per 100,000 words" figure divides by, and
# it is counted once: the codebook's `tokens` include punctuation and numbers,
# which put every rate 11.3% below its label until 2 September 2026.
#
# 86,854,907 until 24 September 2026, when the tokenizer stopped cutting
# accented words at the accent and started reading both apostrophes as one
# (docs/ROADMAP.md, RV3): 42,333 fewer words, 0.05% of the denominator.
# 86,812,574 until 19 October 2026, when the source repairs dropped the copied
# records and speeches, the trimmed colophon and the turn label inside a split
# speech: 14,479 fewer. 86,798,095 until 2 November 2026, when the corpus moved
# to Sakamoto-Matsuoka v6.0: corrected OCR, restored meetings and the meetings
# of January 2025 to June 2026. 92,547,139 until 22 December 2026, when the
# Turkish capital I stopped being folded into two characters, which had counted
# "İstanbul" as two words: 48 fewer, in 38 speeches.
EXPECTED_WORDS = _expected("GENOCIDE_EXPECTED_WORDS", 92_547_091)


def ensure_dirs() -> None:
    """Create every output directory. Safe to call repeatedly."""
    for d in (RAW, INTERIM, DERIVED, NOTES, WEB_DATA):
        d.mkdir(parents=True, exist_ok=True)


def write_note(name: str, body: str) -> Path:
    """Write a Markdown findings note into notes/ and return its path."""
    NOTES.mkdir(parents=True, exist_ok=True)
    path = NOTES / name
    atomic_write_text(path, body)
    return path


def rel(path: Path) -> str:
    """Render a path relative to the repository root, for readable logs."""
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)
