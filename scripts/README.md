# Pipeline

Numbered steps, run in order. Each is **idempotent** — safe to re-run — reads from
`data/`, writes to `data/derived/` and drops a Markdown findings note in `notes/`.

The numbered scripts are thin orchestrators. All the logic lives in [`lib/`](lib), which
is importable and unit-tested, so a step reads as a sequence of named operations and the
operations themselves can be checked without a 131 MB parquet.

Analysis inputs that are meant to be edited by hand live in [`../config/`](../config/);
one-off maintenance helpers live in [`../tools/`](../tools).

Use an x64 Python 3.12 — `pyarrow` publishes no 32-bit wheel, and a 32-bit interpreter
fails at install time rather than at import.

Install the exact, hashed environment with `python -m pip install --require-hashes -r
requirements.lock` from the repository root. `requirements.txt` and
`requirements-dev.txt` declare supported ranges; the lock is the reproducibility record.

## Running the pipeline

`make payload` at the repository root runs every step below in dependency order, from the
fetch to the exported payload; `make -n payload` prints what would run. The `Makefile` is
the graph: each target is the file its step writes, declared against every input the step
reads, so an edited config rebuilds what it invalidates and nothing more. `make raw`
always runs 00, which MD5-checks a corpus already on disk; `make cluster` is the GPU and
spaCy steps (`docs/CLUSTER.md`). The deploy workflow runs the same target.

Three environment variables move the tree a run writes to — `GENOCIDE_DATA_ROOT`,
`GENOCIDE_NOTES_ROOT`, `GENOCIDE_WEB_DATA_ROOT` — and exist for one caller:
`tests/test_end_to_end.py`, which runs 04, 08 and 17 as subprocesses over a synthetic corpus
and compares their analytical values with `tests/golden/`. Leave them unset otherwise.

## Steps

| # | Script | Reads | Writes | State |
|---|---|---|---|---|
| 00 | `00_fetch_data.py` | Dataverse API | `data/raw/` | ✅ |
| 01 | `01_build_parquet.py` | `data/raw/` | `derived/speeches.parquet`, `meetings.parquet` | ✅ |
| 02 | `02_normalise.py` | `speeches.parquet` and its source metadata flags | `derived/speeches_norm.parquet` | ✅ |
| 03 | `03_lexicon.py` | `speeches_norm.parquet`, `config/lexicon.yml` | `derived/speeches_flagged.parquet` | ✅ |
| 04 | `04_series.py` | `speeches_flagged.parquet`, `config/events.csv` | `derived/series/*.json` | ✅ |
| 05 | `05_lexical.py` | `speeches_flagged.parquet`, `config/stopwords.txt` | `derived/lexical/*.json` | ✅ |
| 06 | `06_embed.py` | `speeches_flagged.parquet`, `config/embedding_models.yml` | `derived/embeddings/` | 🖥️ GPU |
| 07 | `07_topics.py` | `speeches_flagged.parquet`, `derived/embeddings/` | `derived/topics/` | 🔬 evaluation only |
| 08 | `08_kwic.py` | `speeches_flagged.parquet` | `derived/kwic/*.json` | ✅ |
| 09 | `09_export_speeches.py` | `speeches_flagged.parquet`, `meetings.parquet` | `web/static/data/{scopes.json,meetings.json,speeches/*.json.gz}` | ✅ |
| 10 | `10_lemmatise.py` | `speeches_flagged.parquet` | `derived/lemmas/` | 🔬 optional |
| 11 | `11_countries.py` | `speeches_flagged.parquet`; `config/entities.csv` for optional geography only | `derived/countries/countries.json` | ✅ |
| 12 | `12_speaker_keyness.py` | `speeches_flagged.parquet`, `config/stopwords.txt` | `derived/countries/speaker_keyness.json` | ✅ |
| 13 | `13_gold_sample.py` | `speeches_norm.parquet`, `config/lexicon.yml`, `config/lexicon.counts.json`, `annotations/genocide/`, `model_annotations/genocide/` | `data/interim/genocide_gold_*.csv`, including the blinded `packet` and the `design` | ✅ |
| 14 | `14_llm_annotate.py` | `speeches_norm.parquet`, prompt, a local vLLM, Ollama, or Mistral API endpoint | `model_annotations/genocide/runs/<id>/` | ✋ scheduled, experimental |
| 15 | `15_usage.py` | `model_annotations/genocide/`, `annotations/genocide/`, `speeches_norm.parquet`, the gold design | `derived/usage/*.json`, `data/interim/genocide_first_events.csv` | 🧪 experimental |
| 17 | `17_frames.py` | `speeches_flagged.parquet`, `config/lexicon.yml`, `model_annotations/genocide/` | `derived/frames/*.json` | ✅ |
| 18 | `18_lexical_robustness.py` | `speeches_flagged.parquet`, `config/stopwords.txt`; with `--lemma-layer`, a validated 10 layer | `derived/lexical_robustness/`, or `derived/lexical_robustness_lemma/` | 🔬 diagnostic, `make robustness` |
| 19 | `19_extended_robustness.py` | `speeches_flagged.parquet`, `config/stopwords.txt`, `config/lexicon.yml` | `derived/extended_robustness/` | 🔬 diagnostic, `make robustness-extended` |
| 20 | `20_actor_year.py` | `speeches_flagged.parquet` | `derived/actor_year/` | ✅ |
| 21 | `21_semantic_map.py` | `speeches_flagged.parquet`, complete schema-2 embeddings | `derived/semantic/` | 🖥️ CPU projection |
| 22 | `22_institutional.py` | `speeches_flagged.parquet`, `meetings.parquet`, `config/lexicon.yml` | `derived/institutional/institutional.json` | ✅ |
| — | `fetch_semantic.py` | `config/semantic-release.json`, GitHub release asset | `derived/semantic/` | ✅ verified restore |
| — | `export_web.py` | `derived/{series,lexical,kwic,countries,usage,frames,actor_year,semantic,institutional}/` | `web/static/data/` | ✅ |
| — | `score_intrusion.py` | `derived/topics/intrusion_{task,key}.csv` | `derived/topics/intrusion_score.json` | 🔬 after a human |
| — | `probe_sampling.py` | the prompt, the population, a local vLLM endpoint | `data/interim/model_annotation_sampling/<id>/sampling.json` | 🖥️ before a run |
| — | `run_mac_annotate.py` | `speeches_norm.parquet`, local or SSH-tunnelled Ollama | `data/interim/model_annotation_probes/<id>/`, `model_annotations/genocide/runs/<id>/` | 🖥️ Mac Ollama runner |
| — | `run_mistral_annotate.py` | `speeches_norm.parquet`, Mistral 5 API (synchronous or Batch) | `data/interim/model_annotation_probes/<id>/`, `model_annotations/genocide/runs/<id>/` | 🌐 Mistral API runner |

**06, 07 and 10 are not part of the release pipeline.** They need the extra dependencies in
[`../requirements-cluster.txt`](../requirements-cluster.txt) — and, for 06, a GPU — and they
run on the Bayreuth cluster; see [`../docs/CLUSTER.md`](../docs/CLUSTER.md). None is read by
`export_web.py` directly. Step 21 turns complete embeddings into a validated
speech-similarity map; the release workflow restores its reviewed output with
`python scripts/fetch_semantic.py` before `make payload`. Run the same restore
command locally to include the published map without another GPU run.

**18 and 19 test the lexical tables rather than feed them.** 18 redraws 05's matched
genocide comparison, deletes each meeting in turn and reports how far each top word moves;
19 adds meeting-block bootstrap intervals for the matched comparison, the collocates and
the speaker profiles. Both write beside the published tables and never replace them. **20** is part of the release:
it writes each source affiliation's annual counts and rates, withheld below the same
minimum as 11, and `export_web.py` copies them to `actor_year/`.

**11 builds the table [`../docs/PLAN.md`](../docs/PLAN.md) §7 requires before anything is
drawn on a map.** Per speaker and per period: the speaker's own denominator, its
term-bearing speeches and occurrences, both rates, its ISO3 and centroid where the
crosswalk has them, and a `sufficient` flag against a declared minimum sample. It draws
nothing and changes nothing 04 wrote — a rate is *withheld* below the minimum rather than
published small, because the alternative is a map whose brightest country spoke twice.

**12 is the other half of the same requirement, for language rather than rates.** For every
speaker with enough of a record, it pairs each of that speaker's speeches with one from the
same year, agenda item and speaker group given by somebody else, and reports what
distinguishes the two vocabularies — plus the unmatched comparison beside it, so a reader
can see what holding the occasion constant removed. The step draws nothing; the figure over
it is `SpeakerKeyness.svelte` on the actor view, written after the table as §7 requires.
Two gates withhold a table rather than publish a weak one, and the second exists because of
a case the first does not catch: the UN Secretariat is the only speaker in its speaker
group, so the matching found partners for 123 of its 4,709 speeches (2.6%) — comfortably
past a minimum counted in pairs, and a profile of a delegation resting on a non-random
fortieth of what it said. Seven of the 133 eligible speakers are withheld this way; the
artefact names which gate closed for each.

**10 is numbered after 09 although it feeds 05.** The numbers are creation order, and 00–09
were already referenced from the dashboard, the notes and CI before it existed; renumbering
would have moved five committed steps to make room for an optional one. Its dependency is
stated instead — it needs 03, and it enables `05_lexical.py --vocabulary lemma`, which
writes to `derived/lexical_lemma/` and never touches the surface tables.

06 produces vectors. 07 produces the *comparison and the evaluation*
[`../docs/PLAN.md`](../docs/PLAN.md) §4 requires before a topic model may be believed —
a count-based baseline against an embedding-based approach on a frozen sample, with
coherence, stability under resampling, sensitivity to `k`, topic composition, and a
blinded word-intrusion task for a human to complete. §4 still defers adoption: a topic
model enters the release only once there is a research question collocates and agenda
labels cannot answer. The model-assisted extraction scripts are described below;
their output remains experimental until the human-validation gate is met.

`score_intrusion.py` is unnumbered and deliberately a separate run: it turns a completed
intrusion task into the interpretability number §4 wants, and keeping it out of 07 means no
unattended job can ever produce one as a side effect of fitting a model. 07 writes the task
and its key as two files so that the file a human opens does not contain the answer.

**13, 14 and 15 are the model-assisted usage layer** (section 5 in
[`../docs/PLAN.md`](../docs/PLAN.md)). 13 draws the human
gold sample and is deterministic. **14 is never run by CI or the deploy**: it reads a local
OpenAI-compatible vLLM endpoint on a cluster compute node and needs no key. A full run sends every
`genocide` occurrence to one model. The Mistral runner below is the exception: it calls a
hosted service with a key. Its output is committed
under `model_annotations/`, which is why the deploy can rebuild the payload without a GPU.
15 is deterministic again: it joins the committed run, the human gold rows and the
corpus into `derived/usage/`, refusing a run whose term pattern, occurrence identities or
source digests no longer match. Besides the actor × referent matrix and the position
profiles, its `usage.json` carries a `diffusion` block (Phase L7): per referent, the dated
first occurrence per delegation in three milestone classes — first mention, first
assertion, first rejection of the word — from which the `/usage` view draws its cumulative
adoption curves and their clickable chronology.

## The model annotation run

```bash
# If the corpus environments already exist, this installs only the two
# annotation environments; otherwise setup_env.sh prepares everything.
bash scripts/cluster/setup_annotation_env.sh
UNSC_ANNOTATION_MODEL=qwen bash scripts/cluster/download_annotation_model.sh
UNSC_ANNOTATION_MODEL=qwen UNSC_RUN_ID=<date>-qwen-smoke \
  UNSC_LIMIT=12 UNSC_SMOKE=1 sbatch --partition=dev --time=01:30:00 \
  scripts/cluster/submit_annotate.sh
# Read data/interim/model_annotation_probes/<run-id>/probe.json and
# data/interim/model_annotation_smoke/<run-id>/; neither can be published.
UNSC_ANNOTATION_MODEL=qwen UNSC_RUN_ID=<date>-qwen-v3 \
  sbatch scripts/cluster/submit_annotate.sh
# Resume with the identical command after walltime; completed speeches are skipped.
# Commit the finished run, then add it to published_runs.txt as a reviewed diff.
python scripts/15_usage.py
python scripts/export_web.py
```

To preview the `/usage` view before paying for a run,
[`../tools/synthetic_usage_run.py`](../tools/synthetic_usage_run.py) fabricates a clearly
labelled synthetic run under `data/interim/synthetic_run/`;
`python scripts/15_usage.py --run-dir data/interim/synthetic_run` aggregates it. Synthetic
runs are never committed under `model_annotations/`.

A run of another model (Phase L8) is the same procedure through the same transport. Only the
model profile changes, so the enumeration, prompt, validator and row shape cannot drift:

```bash
UNSC_ANNOTATION_MODEL=gemma bash scripts/cluster/download_annotation_model.sh
UNSC_ANNOTATION_MODEL=gemma VLLM_TENSOR_PARALLEL_SIZE=2 UNSC_RUN_ID=<date>-gemma-smoke \
  UNSC_LIMIT=12 UNSC_SMOKE=1 sbatch --gres=gpu:h100:2 scripts/cluster/submit_annotate.sh
# After smoke validation, use the fixed batch plan and array in docs/CLUSTER.md.
# Commit the run, then add it to published_runs.txt as a reviewed diff.
python scripts/15_usage.py && python scripts/export_web.py
```

A third instrument, **Qwen4-35B-A3B** (profile `qwen4`, December 2026), is declared but
not yet run. It is served from the official FP8 checkpoint on one H100, and from a vLLM
of its own: no vLLM release loads `qwen4_moe` yet, so `requirements-vllm-qwen4.txt` pins
the per-commit wheel of the merge that added it, by hash, into `venv-vllm-qwen4`. The
profile must be named before `env.sh` is sourced, which every command below does:

```bash
UNSC_ANNOTATION_MODEL=qwen4 bash scripts/cluster/setup_annotation_env.sh
UNSC_ANNOTATION_MODEL=qwen4 bash scripts/cluster/download_annotation_model.sh
UNSC_ANNOTATION_MODEL=qwen4 UNSC_RUN_ID=<date>-qwen4-smoke \
  UNSC_LIMIT=12 UNSC_SMOKE=1 sbatch --partition=dev --time=01:30:00 \
  scripts/cluster/submit_annotate.sh
# Then a --limit 25 pilot, then the batch plan in docs/CLUSTER.md with --model qwen4.
```

The vLLM recipe lists the H100 as supported, not verified, and the wheel is built for
CUDA 13.2; the smoke job is where either would fail.

#### Running step 14 on a local Mac (Ollama)

Instead of Festus/vLLM, step 14 also runs against Ollama's `/v1/responses` endpoint via
[`run_mac_annotate.py`](run_mac_annotate.py) using only the repository's locked Python
environment (no `openai` overlay and no vLLM environment). It runs directly on macOS
(`http://localhost:11434`, or `--local`) or from another machine through an SSH tunnel
defined in your own `~/.ssh/config` (`LocalForward 11435 127.0.0.1:11434`, named with
`--ssh-host` or `UNSC_OLLAMA_SSH`), checks the corpus and context window, runs the
reasoning ladder probe (`probe_reasoning.py`) and step 14, records the model's
64-character SHA-256 weight digest, Ollama version, runner and quantisation in
`manifest.json`, and unloads the model (`keep_alive: 0`) on exit:

```bash
python scripts/run_mac_annotate.py --ssh-host <alias> --list-models
python scripts/run_mac_annotate.py --ssh-host <alias> --profile qwen4 --run-id <date>-qwen4-mac-smoke --limit 3 --smoke
python scripts/run_mac_annotate.py --ssh-host <alias> --profile qwen4 --run-id <date>-qwen4-mac
# On macOS itself, omit --ssh-host (connects directly to localhost:11434).
# Other built-in profiles: gemma (gemma4:31b), gemma4-26b (gemma4:26b).
```

#### Running step 14 on the Mistral 5 API (synchronous or Batch)

Step 14 also runs against Mistral's API (`mistral-5-0-flash` or `mistral-5-0-nano`) via
[`run_mistral_annotate.py`](run_mistral_annotate.py), using only the locked Python
environment and `MISTRAL_API_KEY` (from the environment or the git-ignored `.env`).
Mistral 5 accepts `reasoning_effort` in `low`, `high` or `max` (default `max`, matching
the top level verified by `probe_reasoning.py`), and requires `temperature=1.0`. Pass `--batch` for Mistral's asynchronous Batch API at **50% off list
prices** (the run of December 2026 over all 4,576 speeches with `mistral-5-0-flash` came to
about USD 7, computed from its tokens rather than read off a bill; pass `--no-wait` to
submit and collect later with `--poll`):

```bash
python scripts/run_mistral_annotate.py --profile mistral5-flash --run-id <date>-mistral5-smoke --limit 3 --smoke
python scripts/run_mistral_annotate.py --profile mistral5-flash --run-id <date>-mistral5-flash --batch
python scripts/run_mistral_annotate.py --profile mistral5-flash --run-id <date>-mistral5-flash --poll
```

A batch job is paid for when it is submitted, so `manifest.json` lists each one under
`batch_jobs`, in submission order, with its state and whether its answers are collected:

- `--poll` collects every job not collected yet, or the one it names. It implies `--batch`
  and never submits or asks anything.
- `--batch` submits a job only when none is left to collect. Otherwise it collects that job
  and stops, so repeating an interrupted command is safe. Asking directly, without
  `--batch`, is refused until the job is collected.
- A job that fails, expires or is cancelled is collected first and reported after, with a
  non-zero exit. Repeat `--batch` for the speeches it did not reach. Collecting a job twice
  changes nothing.
- Busy or broken connections (429, 5xx) are retried for about a minute, or as long as
  `Retry-After` asks, up to 15 minutes. Creating a job is never retried: if its answer is
  lost, the next `--batch` or `--poll` looks for the job by its request file.
- `--abandon-job <id>` gives up on a job the server has lost, or, named by its request
  file, on one that was never created, so that `--batch` can submit again. Any answers it
  held are lost.

`answered_by` in the manifest counts the answers by the model name the server returned:
Mistral pins no revision, so it is the only trace of what answered. The API key is sent
only over HTTPS, or to this machine.

15 then computes where every pair of published models disagrees — per-field agreement with PABAK
beside a withheld kappa, the per-referent cross-instrument F1, Krippendorff's α under MASI
for `function`, per-occurrence `contested` flags — and refuses a comparison made against a
different prompt hash. It also computes the **retest**: each model against another
committed run of itself with the byte-identical prompt, leaving out rows carried over from
it, and published only from 200 passages really asked twice. Nothing is merged: every
matrix, position and diffusion figure is drawn from one run, and agreement between models
is stability across instruments, never accuracy.

**Choosing the model the site opens on.**
[`published_runs.txt`](../model_annotations/genocide/published_runs.txt) lists the
published runs, one id a line, the default first. Move a line to change the default; add
or remove one to publish or withdraw a model. 15 writes the default's files to
`derived/usage/` and each other run's to `derived/usage/runs/<run_id>/`.

**The gold sample has its own pointer.** 13's third sampling frame is cut from the pair
named in `gold_run.txt` and `gold_comparison_run.txt`; with the second empty, it is cut
from the first alone. Changing `published_runs.txt` does not touch the sample. The
frames are written to one file each under `data/interim/`, and nothing under `annotations/`
is touched by any of it.

**A run's manifest records effort and the instrument.** Alongside request and token counts,
new self-hosted runs record the model repository revision, vLLM version, GPU, context,
reasoning parser and parameter placement, quantisation and sampling parameters. A manifest
does not take the requested reasoning level on trust: the unattended job first asks the same
three speeches at every level declared by the selected profile, records median latency and
reasoning-token counts under `data/interim/model_annotation_probes/<run-id>/probe.json`, and
refuses to start annotation when every level is flat. A successful probe is reused when an
identical run resumes after walltime.

The Gemini manifest of 31 August was repaired from its raw job outputs by
`tools/recount_run.py`, which was removed on 24 September 2026 once its hosted-provider
module had gone; its `recount` block records what it did. `cost_usd` stays null until
a price table is recorded beside the run: both APIs report tokens and neither reports a
price, and `docs/VALIDATION.md` §7 carries the check that owes it.

Human coding proceeds in parallel: `FM` and `JG` fill
`annotations/genocide/annotations.csv` per the codebook; after each tranche, rerun 15 and
`export_web.py` and the agreement tables on `/usage` update. Record every run in
[`../docs/VALIDATION.md`](../docs/VALIDATION.md) §7.

See [`../docs/PLAN.md`](../docs/PLAN.md) for what each step is meant to establish.

## Changing the lexicon

The word list is the study's central scholarly choice, and
[`../docs/PLAN.md`](../docs/PLAN.md) calls it a proposal rather than a result. Adding or
removing a term is therefore a recorded decision, not a configuration tweak.

1. **Edit [`../config/lexicon.yml`](../config/lexicon.yml).** A term needs a `pattern`
   (Python regex), `prefilters`, `examples`, a `tier`, a `register` and a `pattern_since`,
   and may declare an `anchor`.
   A prefilter is a literal contained in *every* string the pattern can match: it only
   decides which speeches are worth running the regex on, so one that is not in every
   match loses occurrences silently rather than merely slowing the scan down. It must
   contain no whitespace — the records keep their hard line breaks, and `\s+` spans a
   break that `war crime` never will — and no non-ASCII character, because the fast path
   is upper-case containment while the pattern runs under `re.IGNORECASE`, and the two
   agree only on ASCII. `pattern_since` is the version in which that term's `pattern` last
   changed; leave it alone unless you edit the pattern or the anchor, and set it to the
   new `version` when you do. `anchor: sentence` counts a match only where the sentence
   holding it also says `genocid*`. It is the other half of the matching rule, not a
   display option: an anchored term enumerates strictly fewer occurrences than its pattern
   matches, so anchoring or unanchoring one invalidates an artefact keyed to it exactly as
   a regex edit does, and `pattern_since` and the lock cover both. The rule for deciding
   is stated in the file's own header — anchor a form the Council uses right across its
   agenda, leave unanchored a form already specific to atrocity talk — and the note of each
   anchored term records what the anchor cost it, measured. Use `note` for the rationale — why this term belongs to this study, and
   what it is expected to catch that the existing terms do not. That sentence is the part
   a reader of the published figures will want and cannot reconstruct.
2. **Bump `version` and `updated`** in the same file. The version travels into every
   artefact's `meta` and into every CSV header, so a figure and the word list that produced
   it can always be matched. The bump on its own invalidates nothing keyed to a single
   term: `15` reads a committed run's recorded version against that term's `pattern_since`,
   so a release that edited other terms leaves the gold sample and the model runs standing.
   Editing a `pattern` — and so bumping its `pattern_since` — does invalidate them.
3. **Run `python tools/lock_lexicon.py`** if you edited a `pattern`, an `anchor` or the
   `anchor:` block. A change that only *adds* matches may be declared with `widened_since`
   and `widened_from` instead of a new `pattern_since`: 03 re-runs the old rule over the
   corpus and refuses the declaration unless every old span is still counted, and committed
   runs and coding then stay compatible, reporting the added occurrences as a coverage gap.
   Then run `python scripts/03_lexicon.py --update-counts` and commit
   `config/lexicon.counts.json` with the change: 03 fails on any count that differs from it,
   and 13, 14 and 15 take their population from it. It
   rewrites [`../config/lexicon.lock.json`](../config/lexicon.lock.json), which records each
   pattern's digest and each term's anchor beside the `pattern_since` they are declared to
   date from, and it refuses to write while an edited rule still carries an old one. The
   anchor is recorded in words rather than folded into the digest, so a lock diff says
   which terms changed what they count and which changed a regex. `lexicon.load()` reads the
   lock, so a forgotten bump fails at `03` and in CI instead of validating artefacts cut
   from a regex the file no longer holds. Commit the lock with the config.
4. **Run `make payload`, then `python scripts/export_web.py --check`.** The graph runs
   `03`, `04`, `05`, `08`, `09`, `11`, `12`, `13`, `15`, `17` and the export as their
   inputs require; `make -n payload` previews the recipes. Known multi-file outputs
   are grouped, and referent files, model runs and archived prompts are inputs too.
   Each step asserts its own output, so a broken
   pattern fails at 03 rather than surfacing as an empty column in the dashboard. A change
   to the `genocide` pattern additionally invalidates `13`'s gold sample and any committed
   model run: `15` refuses a run recorded against a version older than that term's
   `pattern_since`, or whose occurrence identities no longer match, so the price of editing
   that term is a new sample, new coding and a new run.

What follows from that, worth knowing before you start:

- **Every downstream number the term enters changes**, and no others. Since lexicon v5
  nothing sums over more than one term, so adding a word moves that word's series and the
  figures measured against the corpus as a whole, and leaves every other term's series
  exactly where it was. A `register` is a shelf label for grouping and colouring the term
  picker; it is not a column, and joining one recounts nothing.
- **Measure the change before you commit it.** `data/` is not in the repository, but the
  corpus is a parquet file and `lib.lexicon.apply` is one call: applying the edited
  lexicon to `speeches_norm.parquet` in a throwaway script says exactly what moved, per
  term, and costs a few minutes. Lexicon v4 was measured that way and its
  table is in [`../docs/VALIDATION.md`](../docs/VALIDATION.md). A version bump recorded
  without its numbers leaves the reader of the register to take the change on trust.
- **Narrowing a term is expensive; subtracting one is free.** Editing a `pattern` moves
  every occurrence identity that term enumerates, and `15` then refuses every committed
  model run recorded against an older version. When what you want is a different
  *published figure* rather than a different *occurrence*, declare a **derived measure**
  in the `derived` block instead: `from` a term, `minus` one or more terms declared
  `nested_under` it, and `lib/lexicon.py::apply` writes `n_<name>` and `has_<name>` as the
  subtraction. That is how v4 took the actor label out of the headline without touching
  `genocide`'s pattern. A derived measure has no pattern, enumerates no occurrence and gets
  no concordance file; it is a statement about a figure, and the subtraction is only sound
  where the subtrahends partition the minuend, which the tests assert and `apply` re-checks
  at runtime. It is also the only arithmetic in the pipeline that reads two terms at once,
  and it subtracts rather than adds — see the note on `sets` below.
- **A new `register` needs a hue.** `web/src/lib/theme.ts::REGISTER_ORDER` and the
  `--reg-*` custom properties in `web/src/app.css` are the two places that decide it;
  without an entry a register falls back to ink and collides with `core`. This is the one
  lexicon edit the dashboard does not absorb by itself.
- **There is no `sets:` block, and the loader refuses one.** It was removed at v5 by item R7
  of [`../docs/PLAN.md`](../docs/PLAN.md), with the register
  and total roll-ups. A named group of terms published as a measure is a grouping this file
  chose on the reader's behalf, and a line summed over six words moves without saying which
  word moved it. The chronology's picker takes any number of terms at once, so composing a
  group is the reader's to do; `export_web.py` refuses a payload that carries such a measure,
  so a revival fails at the seam as well as at the loader.
- **Existing annotations do not carry over automatically across an incompatible pattern
  change.** That is the A2 rule in
  [`../docs/PLAN.md`](../docs/PLAN.md): an occurrence ID is
  built from the span and matched text, and the lexicon version is stored beside it, so a
  changed pattern produces new occurrences rather than silently inheriting old verdicts.
  `pattern_since` is what makes "incompatible" decidable — a bump that left the term's
  pattern alone carries over, an edited pattern does not.
- **The dashboard needs no code change.** The concordance builds its term list from
  `kwic/index.json`, and no view hardcodes a term. A new term appears in the selects, the
  chronology measures and the co-occurrence network on its own.
- **The contract should not need editing either.** It tracks one representative term file
  rather than every term, and the lexicon-keyed collections — `terms`, `measures`,
  `series`, speech `hits` — are contracted on presence and type only,
  precisely so an ordinary lexicon edit does not read as a breaking change. Run
  `python -m pytest tests/test_contract.py` to prove it rather than assuming it; if it does
  fail, that is a real shape change and `python scripts/export_web.py --update-contract` is
  the deliberate second step.

## Modules

| Module | Responsibility |
|---|---|
| [`lib/paths.py`](lib/paths.py) | Where everything lives. One definition, imported everywhere. |
| [`lib/console.py`](lib/console.py) | Uniform reporting, and UTF-8 stdout on Windows. |
| [`lib/notes.py`](lib/notes.py) | The Markdown table the findings notes are written with, refusing a row that does not fit its header. |
| [`lib/artifacts.py`](lib/artifacts.py) | Atomic files/directories, hashes and provenance manifests. |
| [`lib/contract.py`](lib/contract.py) | The payload's shape, and whether it still has it. Enforced at the export seam. |
| [`lib/frames.py`](lib/frames.py) | Parquet read/write; `body()` reconstructs a speech minus its form of address. |
| [`lib/sakamoto.py`](lib/sakamoto.py) | Step 01's adapter from the Sakamoto–Matsuoka v6 tables to the canonical speech and meeting columns, refusing unknown booleans and integers. |
| [`lib/text.py`](lib/text.py) | Line endings, the opening form of address, sentence segmentation, case collisions. |
| [`lib/entities.py`](lib/entities.py) | Source-derived affiliation types; optional legacy ISO3/centroid enrichment without renaming. |
| [`lib/council.py`](lib/council.py) | Council membership by year; the P5 / E10 / non-member / UN / non-state split. |
| [`lib/lexicon.py`](lib/lexicon.py) | Loads, compiles and counts `config/lexicon.yml`; `Term.spans` applies a term's whole rule, pattern and sentence anchor together. |
| [`lib/lexicon_lock.py`](lib/lexicon_lock.py) | The lexicon's two committed records: the pattern lock `load` holds the file to, and the counts 03 holds the corpus to and 13, 14 and 15 read their population from. |
| [`lib/audit.py`](lib/audit.py) | The lexicon audit: stable occurrence identities, the probability, coverage and negative frames 03 draws, and the merge with human annotations. |
| [`lib/schema.py`](lib/schema.py) | The annotation schema: its version, the closed vocabularies a human or model row is coded in, the false-positive cascade, and how a schema-2 row is read at schema 3. |
| [`lib/sampling.py`](lib/sampling.py) | Samples drawn by a seeded hash of each occurrence's identity, with their inclusion probabilities: equal-probability, stratified and coverage frames, and the chance of entering any of several. |
| [`lib/series.py`](lib/series.py) | Periods, denominators (words, not the codebook's tokens), rates with their Wilson 95% bounds, breakdowns; change-point detection with a meeting-block null (`meeting_blocks`, `rate_change_point`); the event overlay. |
| [`lib/series_payload.py`](lib/series_payload.py) | Step 04's artefacts: the annual and quarterly series, the monthly grid with its calendar block, the breakdowns, the decade decomposition and the change-point tests. |
| [`lib/scopes.py`](lib/scopes.py) | R9's three reading sets and their cuts by year and speaker; 09's per-meeting counts and `scopes.json` payload; R8's genocide-free comparison corpus, which 04 publishes. |
| [`lib/actors.py`](lib/actors.py) | Per-speaker aggregation over `lib/series.py`'s arithmetic; the minimum-sample rule; ISO3 collisions and what may be mapped; 11's tracked measures, built and reconciled per period; 20's annual table. |
| [`lib/kwic.py`](lib/kwic.py) | Concordance-line extraction; re-exports the sentence segmentation it used to own. |
| [`lib/occurrences.py`](lib/occurrences.py) | One enumeration of a term's occurrences, carrying both the audit `occurrence_id` and the KWIC line id; 13, 14 and 15 share it. |
| [`lib/gold_sample.py`](lib/gold_sample.py) | Step 13's sampling design: the cue and model-label strata, the three frames, each unit's inclusion probability under their union, and the blinded packet. |
| [`lib/llm.py`](lib/llm.py) | The model annotation layer's logic: request building, response validation against the codebook's vocabularies, row assembly and the row gate. No network, no SDK import at module level. |
| [`lib/prompts.py`](lib/prompts.py) | The prompt file and its archive of superseded versions: parsing, placeholders, declared constraints, and resolution by digest. |
| [`lib/evidence.py`](lib/evidence.py) | Evidence-quote location in three passes (exact, whitespace-collapsed, then folded and flagged `evidence_relocated`), and the bounds on a sentence-number answer. |
| [`lib/annotate.py`](lib/annotate.py) | Step 14's provider-independent population, output ceiling, manifest and refusal rules. No SDK is imported here. |
| [`lib/annotation_transport.py`](lib/annotation_transport.py) | How step 14 and its probes reach a model: the vLLM, Ollama and Mistral clients, and one way to read their answers. |
| [`lib/annotation_runtime.py`](lib/annotation_runtime.py) | What a step 14 run records: the instrument that answered, the validated rows, the refusals and the manifest's counters. |
| [`lib/annotation_jobs.py`](lib/annotation_jobs.py) | Mistral Batch jobs: submitting one, waiting for it, and collecting it once. Not `lib/annotation_batches.py`, which divides a run between Slurm jobs. |
| [`lib/annotation_runner.py`](lib/annotation_runner.py) | The options and commands shared by `run_mac_annotate.py` and `run_mistral_annotate.py`. |
| [`lib/probes.py`](lib/probes.py) | What the two pre-run probes decide: whether a reasoning ladder climbs, the sampling settings, the speeches compared and how far two settings agree. No server, no socket. |
| [`lib/model_runs.py`](lib/model_runs.py) | The model-annotation store's files and pointers, the population check against the committed counts, the read-only validation every run reader shares, and the run file itself: read, appended to, and checked for a resumed run. |
| [`lib/usage.py`](lib/usage.py) | Aggregation for the usage layer: the model block, eligible/assigned funnel, the actor × referent matrix, withholding, diffusion and exposure. |
| [`lib/agreement.py`](lib/agreement.py) | The agreement arithmetic every comparison shares: kappa with its withholding rule, PABAK, Krippendorff's α under MASI, per-label kappa, the per-class support floor, Jaccard. |
| [`lib/gold_estimates.py`](lib/gold_estimates.py) | The gold block: the human reference label, agreement between the coders, the model scored against them, and the design-weighted accuracy and corrected shares. |
| [`lib/usage_comparison.py`](lib/usage_comparison.py) | A second run read against the published one, over the overlap: agreement per field and per referent, and the contested occurrences. |
| [`lib/usage_refusals.py`](lib/usage_refusals.py) | Step 15's refusals — lexicon, rows, codebook, referent list, prompt, comparison, coverage — and the resolutions that read an older run in today's vocabulary. |
| [`lib/lexical.py`](lib/lexical.py) | Tokens, log-likelihood as a floor with the conservative log ratio (keywords) and logDice (collocates) as the rank, an exact Clopper–Pearson bound in plain numpy, dispersion (documents, meetings, DP), matched controls, PMI with definitional pairs suppressed. |
| [`lib/keyness.py`](lib/keyness.py) | One speaker against the room: the corpus as a count matrix, the strata, the two gates, agenda composition. |
| [`lib/embeddings.py`](lib/embeddings.py) | The model registry, the chunking policy for long speeches, pooling, neighbours. |
| [`lib/topics.py`](lib/topics.py) | The frozen sample, both topic models, and the evaluation: NPMI coherence, adjusted Rand, c-TF-IDF, word intrusion. |
| [`lib/projection.py`](lib/projection.py) | The 2D projection as a diagnostic against a thematic reading: neighbourhood purity, trustworthiness, neighbour loss, and the figures. Step 21 reads it as well as 07. |
| [`lib/lemmas.py`](lib/lemmas.py) | The lemma layer: offset alignment to `lexical.tokenise`, the stored form, the audit mapping. |
| [`lib/institutional.py`](lib/institutional.py) | Zero-new-data institutional analyses over existing Sakamoto v6.0 columns: outcomes vs. deliberation, rotating Presidency, UN institutional roles, within-meeting lexical substitution, canonical agenda crosswalk and per-decade OCR-artifact diagnostic. |
| [`lib/download_models.py`](lib/download_models.py) | Prefetches weights on the cluster login node. |

`embeddings.py`, `topics.py`, `projection.py` and `lemmas.py` import torch, scikit-learn,
umap-learn, matplotlib and spaCy *inside* the functions that need them, so the test suite and steps 00–05 run without
the cluster extras installed. Everything that decides what a model sees, and what is done
with what it returns, is plain Python and is tested on any machine.

## Cluster

[`cluster/`](cluster) holds the Slurm harness for steps 06, 07, 10 and 14 —
`setup_env.sh`, `download_models.sh`, `submit_*.sh`, plus `push_code.sh` and
`fetch_results.sh`, which run on your own machine. Nothing in it names an account or a
host: the cluster is addressed through an ssh alias you define in `~/.ssh/config`, and
machine-specific paths live in `.env` (git-ignored; copy `.env.example`).
[`../docs/CLUSTER.md`](../docs/CLUSTER.md) is the walkthrough.

## Tools

| Tool | Purpose |
|---|---|
| [`../tools/bootstrap_entities.py`](../tools/bootstrap_entities.py) | Proposes rows for `config/entities.csv`. Downloads ISO 3166 codes and centroids once; never edits the checked-in file. Run with `--missing` when the corpus gains new speakers. |
| [`../tools/lock_lexicon.py`](../tools/lock_lexicon.py) | Rewrites `config/lexicon.lock.json`, the digests that hold each term's `pattern_since` (or `widened_since`) to its `pattern`, and the anchor's. Run it after editing a pattern; `--check` verifies and exits non-zero. The output is committed beside the config it locks. |
| [`../tools/lib_deps.py`](../tools/lib_deps.py) | Rewrites `scripts/deps.mk`, each step's `lib` prerequisites for the Makefile, from the imports. `--check` verifies; a test runs it. |
| [`../tools/map_prompt_examples.py`](../tools/map_prompt_examples.py) | Finds the corpus occurrences behind the prompt's worked examples, which 13 keeps out of the gold frames. `--write` rewrites the committed mapping. |
| [`../tools/carry_over_runs.py`](../tools/carry_over_runs.py) | Checks `model_annotations/genocide/carry_over.json`, which carries the rows of the runs asked about corpus v5.0 to v6.0 where the text around each occurrence is unchanged. `--write` rebuilds it from the v5.0 corpus. |
| [`../tools/coding_page.py`](../tools/coding_page.py) | Builds `data/interim/genocide_coding.html`, the offline page the coders use on the blinded packet. Serve it with the `coding-page` launch configuration. `--import <csv>` checks a coder's export with `lib.audit.merge`, and `--write` folds it into `annotations/genocide/annotations.csv`. |

## Tests

```bash
python -m pytest
```

Seconds, no data required, and run in CI on every push and pull request
([`checks.yml`](../.github/workflows/checks.yml), alongside the dashboard's own `prettier`,
`eslint`, `svelte-check` and `vitest` gates). CI is the source of truth for how many there
are; a count written down here is one that goes stale on the next commit.
[`tests/test_config.py`](../tests/test_config.py) runs against the real `config/` files, so
a bad alias or a mistyped Council term fails here rather than halfway through a pipeline
run. [`tests/test_series.py`](../tests/test_series.py) checks exploratory segmentation and
the denominator-aware binomial/Poisson breakpoint models against constructed series with
known answers — including that the meeting-block null is harder to clear than the
independent-speech one when the word clusters into a few debates, and no harder when every
meeting shifts — and that the Wilson bounds every speech rate carries bracket the rate,
narrow with the denominator, and are blanked exactly where the rate is withheld. [`tests/test_actors.py`](../tests/test_actors.py) does the same for the
per-country table, on the cases that would leave it looking right while being wrong: an
untyped speaker, a blank ISO3, a denominator one short of the minimum, and a historical
state sharing a living one's code.

## Conventions

- **Validate loudly.** A script that cannot assert its output is correct should exit
  non-zero rather than write a plausible-looking artefact. `01` asserts row count, token
  sum, join completeness and date parsing against the published codebook; `02` asserts the
  analytical word-count denominator against `EXPECTED_WORDS` and derives entity types and
  speaker groups strictly from the source's flags.
- **No magic constants in scripts.** Lexicons, aliases and thresholds live in `config/`
  under version control, so a changed number is a reviewable diff.
- **Record parameters and lineage in outputs.** Every stage records settings, input and
  config hashes, package versions, Git commit and generation time. A figure that cannot be
  traced to its inputs is not usable in a publication.
- **Report the approximate path.** Where a step resolves OCR damage by fuzzy means, it
  counts and lists what it absorbed, and the cases go to
  [`../docs/VALIDATION.md`](../docs/VALIDATION.md) to be checked against the original
  PDFs. A silent fix is unfalsifiable.
- **The payload's shape is a contract, not a convention.** The dashboard reads these
  artefacts through hand-written TypeScript types, so a renamed or dropped field used to
  fail as a blank chart rather than as an error.
  [`../tests/contract/payload.json`](../tests/contract/payload.json) records the shape —
  keys, nesting and the type at each leaf, with the data thrown away — and
  `export_web.py` refuses to publish a payload that has drifted from it. Growth is not
  drift: a new field passes, and so does a lexicon edit that changes which measures carry
  what. When a change *is* intended, `python scripts/export_web.py --update-contract`
  rewrites the file so it arrives as a diff somebody reads.
- **Notes are for humans.** Every script writes `notes/NN_name.md` summarising what it
  found, not just what it did.
