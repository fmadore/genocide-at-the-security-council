# Genocide at the Security Council

A corpus study of the use of **genocide** and its semantic neighbourhood at the
United Nations Security Council: when it is invoked, by whom, about what, and
with which discursive function.

The canonical corpus is now **Sakamoto & Matsuoka, _The UNSC Meetings and
Speeches_, v6.0**, covering 1946–2026. The former Schoenfeld 1992–2023 corpus has
been fully removed from the pipeline inputs.

Website: <https://fmadore.github.io/genocide-at-the-security-council/>

## Start here

The model labels on the site are an **unvalidated preview**: they cover every
occurrence of the word, but the human gold sample is not yet coded. Read the
claims guide before citing a figure.

| If you want to know… | Read |
|---|---|
| where the project stands, what comes next, and the release gates | [Project focus and release gates](docs/PLAN.md) |
| what each published figure rests on, and whether it is validated | [Claims and their status](docs/CLAIMS.md) |
| what the derived data contain, and what each field means | [Data sheet](docs/DATASHEET.md) |
| how to query the static data or build an MCP server | [Machine-readable access and MCP](docs/MCP.md) |
| the source corpus, its schema and its limits | [Canonical corpus](docs/CORPUS.md) |
| how the model labels will be checked (proposal for the two coders) | [Evaluation plan](docs/EVALUATION_PLAN.md) |
| the proposed next version of the annotation instrument | [Instrument v4 proposal](docs/INSTRUMENT_V4_PROPOSAL.md) |
| which checks have been made, and which need a person | [Validation register](docs/VALIDATION.md) |
| the model runs, and how the published one was assembled | [Model annotations](model_annotations/README.md) |
| how to cut a citable release | [Releasing](docs/RELEASING.md) |
| what to do when the rebuild fails | [If the rebuild breaks](docs/RUNBOOK.md) |
| the GPU cluster | [Cluster guide](docs/CLUSTER.md) |
| open review items | [Review roadmap](docs/ROADMAP.md), and the reviews of [8 October](docs/REVIEW_2026-10-08.md), [9 November](docs/REVIEW_2026-11-09.md) and [21 December 2026](docs/REVIEW_2026-12-21.md) |

## Corpus

| | |
|---|---|
| Source | [Sakamoto & Matsuoka, Harvard Dataverse](https://doi.org/10.7910/DVN/CKPTRB) |
| Version | 6.0, pinned by file identifiers, sizes, and MD5 checksums |
| Source licence | CC0 1.0 |
| Coverage | 1946-01-17 to 2026-06-23 |
| Speeches | 182,684 |
| Meetings with speeches | 9,919 |
| Analytical words | 92,547,091 |
| `g[eé]nocid*` (lexicon v8) | 4,576 speeches · 8,611 occurrences |

Every term's committed counts are in
[`config/lexicon.counts.json`](config/lexicon.counts.json); step 03 fails if the
corpus and the lexicon no longer produce them.

Detailed documentation of the schema, source categories, and limitations is in
[`docs/CORPUS.md`](docs/CORPUS.md).

## Migration principles

- One source covers the entire period, with no artificial splice in 1992.
- Text, segmentation, identifiers, and affiliations come from dataset v6.0.
- The `state`, `un`, `igo`, `ngo`, and `other` types come from the dataset's
  row-level indicators.
- P5 and E10 status comes from the dataset's membership indicators, rather than
  from our former manually maintained calendar.
- `config/entities.csv` no longer classifies or renames speakers. It remains an
  optional mapping enrichment based on exact matches.
- Former LLM runs are archived but disabled. They cannot be joined to the new
  identifiers and must be recomputed.

## Reproducing the analysis

Python 3.12 x64 is required (`pyarrow` must be available).

```bash
python -m pip install --require-hashes -r requirements.lock
make payload
```

The deterministic pipeline is declared in [`Makefile`](Makefile):

```text
00_fetch_data.py       verifies/downloads speeches.tsv and meetings.tsv
01_build_parquet.py    adapts the source to the canonical schema
02_normalise.py        counts words and attaches source categories
03_lexicon.py          applies the lexicon
04_series.py           rebuilds the 1946–2026 series
05_lexical.py          computes collocations, keyness, and the lexical network
08_kwic.py             builds the concordance
09_export_speeches.py  exports meeting-level reading files
11_countries.py        builds affiliation aggregates
12_speaker_keyness.py  computes matched affiliation-level keyness
13_gold_sample.py      creates a new human-annotation sample
15_usage.py            builds the LLM layer, only after a new run exists
17_frames.py           extracts grammatical constructions, with or without LLM data
export_web.py          assembles and validates the dashboard payload
```

Steps 06, 07, and 10 (embeddings, topics, and lemmatisation) remain optional and
require the environment described in [`docs/CLUSTER.md`](docs/CLUSTER.md).
Step 14 asks a language model to label each occurrence, on university hardware or through
a hosted service, and is never run by CI.
The GPU steps use *festus*, the cluster of the Bayreuth Centre for High Performance
Computing; the acknowledgement they carry is in
[`docs/CLUSTER.md`](docs/CLUSTER.md#acknowledgement).
The semantic map is generated by step 21 after embeddings. To include the published
map in a clean local build, run `python scripts/fetch_semantic.py` before
`make payload`. GitHub Pages restores this checksummed release automatically.
The pinned release, `semantic-2026-11-03`, maps all 182,684 speeches of v6.0
([`config/semantic-release.json`](config/semantic-release.json)).

## Produced data

Raw and derived data are gitignored and reproducible:

```text
data/raw/                         unchanged v6.0 TSV files
data/derived/speeches.parquet     canonical source adaptation
data/derived/speeches_norm.parquet
data/derived/speeches_flagged.parquet
data/derived/{series,lexical,kwic,countries,frames,usage}/
web/static/data/                  dashboard payload
```

Each step writes a manifest recording its inputs, hashes, software versions,
and outputs. Validation rejects incorrect population totals, checksum drift,
and annotation runs built against a different occurrence population.

## Verification

```bash
python -m ruff check scripts tests
python -m pytest
npm --prefix web ci
npm --prefix web run lint
npm --prefix web run check
npm --prefix web run build
```

## LLM annotations

The four hosted 2026-08 runs under
[`model_annotations/genocide/runs/`](model_annotations/genocide/runs/) remain
versioned for provenance of the retired corpus. [`published_runs.txt`](model_annotations/genocide/published_runs.txt) lists the
runs the site shows, all unvalidated previews that answer the same questions.
The first line is the default, the one the site opens on; none is a reference,
and readers switch between them on the Usage page and in the Concordance:

| Run | Model | Covers |
|---|---|---|
| `2026-12-18-mistral5-flash` (default) | `mistral-5-0-flash`, through Mistral's Batch API | all 8,611 occurrences |
| `2026-11-03-gemma4` | `google/gemma-4-31B-it`, pinned revision, vLLM | 8,573; seven documented speeches missing |
| `2026-11-03-qwen-131k` | `Qwen/Qwen3.8-27B`, pinned revision, vLLM | all 8,611 occurrences |

To change the default, move a line to the top; to add or withdraw a model, add or
remove a line; then run `make payload`. The Mistral run cannot be repeated
exactly: the service pins no revision and the model samples at temperature 1.0.

The Gemma and Qwen runs were merged on 3 November 2026. The September runs
(`2026-09-08-qwen-131k`, `2026-09-09-gemma4`) were asked about v5.0:
[`tools/carry_over_runs.py`](tools/carry_over_runs.py) carries their labels to
v6.0 where the text around each occurrence is unchanged, and the remaining
speeches were asked again in top-up batches on Festus. A run must cover every current occurrence (the
population in `config/lexicon.counts.json`) unless its coverage gap is
authorised in `allow_partial_run.txt`, which names the Gemma run;
see [`model_annotations/README.md`](model_annotations/README.md)
and [`scripts/README.md`](scripts/README.md).
`deepseek-ai/DeepSeek-V4-Flash-0731` remains a declared but unused profile, and
`Qwen/Qwen4-35B-A3B-FP8` (profile `qwen4`) is declared and not yet run.

## Licence and citation

The code is licensed under MIT. Derived artefacts are licensed under CC BY 4.0;
the source corpus remains CC0. See [`LICENSE-DATA.md`](LICENSE-DATA.md) and
[`CITATION.cff`](CITATION.cff). No citable release has been made yet; the site
changes with every push. [`docs/RELEASING.md`](docs/RELEASING.md) describes how
the first one, "v0.1 — unvalidated preview", is to be cut.
