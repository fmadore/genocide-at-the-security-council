# Validation register

This register records the checks made on the corpus, the lexicon, the model runs
and the website, and the checks that still need a person. It keeps
approximations, human-review tasks and resolved discrepancies visible instead of
silently absorbing them into the pipeline. Every automatic resolution — a
relocated evidence quote, a repaired record, a tolerant match — is logged here,
so that it can be checked against the original UN record.

"Mechanically reconciled" means code and source metadata agree; it does not mean
a person has inspected the original PDF.

**How it is organised.**

1. How to inspect an original record.
2. Open human checks: work only a person can do.
3. Dated records on the current corpus, newest first: Sakamoto–Matsuoka v6.0, the
   pipeline's input since 2 November 2026, and before it v5.0, its input from
   3 September 2026. Each record names the release it was made on.
4. Mechanically reconciled checks on the current corpus.
5. Self-hosted model run gates.
6. Website checks.
7. Appendix: the retired corpus. Checks made on the Schoenfeld 1992–2023 corpus
   before the migration. Their figures are not current. They are kept because
   the rules they record (lexicon versions, the word denominator, the frames
   codebook) still apply, and because their evidence and OCR records may still
   need checking against the PDFs.

## How to inspect an original record

Records are addressed by `meeting_symbol` (`S/PV.3137`). Resumptions, parts and
corrections carry a suffix such as `S/PV.3336(Resumption2)` or `S/PV.2970(PartII)`,
rendered by the UN as `S/PV.3336 (Resumption 2)`. The source gives a link to each
record in the `record_url` column of `meetings.tsv`.

- UN Digital Library: <https://digitallibrary.un.org/search?ln=en&p=S%2FPV.3137>
- Security Council records index: <https://research.un.org/en/docs/sc/quick/meetings/>

A speech is identified by the source's `speech_id`, such as `SC00805-01-001`
(S/PV.805, 21 November 1957): the meeting record `SC00805-01` and the speech's
position in it. One meeting can have several records, numbered `-01`, `-02` and
so on, for resumptions, parts and corrections. An occurrence adds `#` and its
ordinal in the speech: `SC00805-01-001#1`. Identifiers such as
`UNSC_1992_SPV.3137_spch0009` belong to the retired corpus and resolve to
nothing in this one.

## Open human checks

### 1. OCR variant of `genocid*` — none in v6.0

The disabled tolerant pattern (`gen[eo]cid|senocid|qenocid`) finds no speech the headline
pattern misses in the v6.0 corpus (4,572 speeches, 2 November 2026), nor did it in v5.0. The retired corpus's one case (`S/PV.3137`, *genecide*)
is spelled correctly here. The check is closed; the tolerant pattern still runs in 03 and
reports any future delta.

### 2. Human lexicon audit — three sampling frames

`data/interim/lexicon_audit_candidates.csv` combines three deterministic occurrence-level
samples, also written as separate probability, coverage and high-recall-negative CSV files.
The probability sample supports an overall precision estimate; the unequal-probability
coverage sample spans term × period strata for diagnosis; the negative sample inspects
declared disabled patterns for possible misses and is not, by itself, a corpus-wide recall
estimate. Every row records its frame size, selection probability, sampling weight, seed and
frame/sample hashes.

Human work is stored separately in the versioned `annotations/lexicon/annotations.csv`; the
pipeline joins both into the generated `data/interim/lexicon_audit_review.csv` and never
writes the annotation file. Reviewers must follow
[`annotations/lexicon/CODEBOOK.md`](../annotations/lexicon/CODEBOOK.md), which separates:

- match `verdict` from quotation, `concrete_case`, `speaker_position`, rhetorical
  `function`, and controlled `referent`;
- source consultation from the evidence span and coding confidence;
- administrative coder, date, schema, and lexicon versions.

The controlled referent identifiers live in
[`annotations/lexicon/referents.csv`](../annotations/lexicon/referents.csv). The list was
seeded on 28 August 2026 (codebook v2.1) with 29 identifiers — cases invoked before the
Council, historical memory cases, meta-referents and the three reserved values — and grows
only through reviewed diffs; both coders must review it before scored coding or a model
run. It is at version 2 as of 2 September 2026: 44 rows, of which 40 are current and 4 are
retired and kept so that the runs coded against version 1 stay readable. Coding describes
discourse and does not decide whether an underlying event legally constitutes genocide.

Report precision separately for the core term and extended lexicon, with denominators and
uncertain cases. Any regex change invalidates the verdicts for that term and requires a new
lexicon version.

### 3. Delivery language — not recoverable from the source

The retired corpus carried `(spoke in French)` markers for about 40% of its speeches. The
Sakamoto–Matsuoka transcripts carry none, so no delivery language is derived or published
(24 September 2026). Language-based claims would need the PV records themselves.

### 4. Trimmed openings — 16 speeches

Source bodies open straight into the speech. The form-of-address rule written for the retired
corpus still matches 16 opening salutations in v6.0 (776 characters, none containing
`genocid*`; 24 in v5.0) and trims them from the body: SC00024-01-006, SC00104-01-007,
SC00104-01-046, SC00104-01-061, SC00527-01-004, SC00641-01-009, SC01027-01-008,
SC01051-01-006, SC01601-01-025, SC01909-01-010, SC01932-01-039, SC01940-01-006,
SC03011-01-005, SC03046-01-002, SC04772-01-031 and SC08291-01-023. Correcting it changes
16 embedded bodies, so it is done together with an embedding run and a new semantic
release (ROADMAP RV2). The v6.0 map of 3 November 2026 did not take it up.

### 5. Repaired rows in `S/PV.5225` — 36 speeches

A literal newline inside `agenda_item3` splits 36 TSV records. The parser rejoins records by
the exact column count; row count and total tokens then match the codebook. Confirm in the
source that the agenda is *The Role of the Security Council in Humanitarian Crises* and the
document contains 36 corpus speech records. Priority: low.

### 6. Genocide gold sample — 0 of 469 rows coded

`scripts/13_gold_sample.py` draws 469 candidates over 458 distinct `genocide` occurrences
(redrawn on v6.0 from the merged Qwen run `2026-11-03-qwen-131k`, 3 November 2026; 453 under
v5.0), from every occurrence except the ten behind the prompt's worked examples, in three
frames. The `model_strata` frame is cut from the run named in
`gold_run.txt`, which stays the Qwen run whatever model the site opens on; it is
ready to be frozen and coded.

| Frame | Rows | Read as |
|---|---:|---|
| probability | 120 | equal probability: an estimate of accuracy over the corpus on its own |
| coverage | 80 | one occurrence per decade × usage-cue stratum, then a random fill |
| model_strata | 269 | the Qwen run's rare labels: 100 `rejects`, all 9 pre-onset referents, 40 `other`, 60 `reports_without_position`, 60 `conditional` |

Once a second run is named in `gold_comparison_run.txt`, step 13 draws the disagreement frame
over the two runs in place of `model_strata`, which redraws the sample; it must therefore be
frozen before coding starts. Publishing a run in `published_runs.txt`, which only the site
reads, leaves the sample alone (decided by FM, 11 October 2026) ([EVALUATION_PLAN.md](EVALUATION_PLAN.md), section 3). The 59
passages read against Qwen's labels on 10 September 2026 are flagged wherever they fall in
the sample (decided by FM, 9 October 2026; same plan, section 4). Every frame is reported alone, and `genocide_gold_design.csv` records each
occurrence's probability under each frame and under their union, so every coded unit can
also be weighted back to the corpus (15's `weighted_accuracy` and `corrected_shares`, from
30 units with a reference label).

The cue and the model stratum are sampling devices and never labels, and the coders do not
see them: they work from the blinded `genocide_gold_packet.csv`, or from the offline page
`tools/coding_page.py` builds from it. Human work lives only in the versioned
[`annotations/genocide/annotations.csv`](../annotations/genocide/annotations.csv), coded by
`FM` and `JG` under the codebook's two-coder protocol. Priority: high — the `/usage` view
reports its model layer as unvalidated until this is done. The probability frame comes first,
since the weighted and corrected estimates need it; the model frame is what makes anything
per class sayable.

### 6a. First events on the diffusion curves

Step 15 writes every dated first the diffusion figure draws to
`data/interim/genocide_first_events.csv`, with its evidence quotation and empty `verified`
and `note` columns. A first is a minimum over dates, so one mislabelled early occurrence
moves it; the list is short enough to read whole. Priority: medium.

### 6b. Victim groups, grouped — 1,328 rows, none checked

A model writes `victim_group` in its own words: in Qwen's September labels, 2,070
filled ones in 889 spellings, 675 of them used once, so "the Jewish people" and "Jews" were
counted apart (raised by FM, 23 October 2026). Step 15 now publishes each label unchanged
and, beside it, `victim_group_grouped`: the group
[`annotations/lexicon/victim_groups.csv`](../annotations/lexicon/victim_groups.csv) gives it,
or nothing. The only mechanical step is the lookup form (lower case, no leading "the",
spaces collapsed); every other merge is a row in the table.

The first draft of the table was made by Claude on 23 October 2026, from keyword rules over
the labels and a reading of each rule's output; every row carries `checked=no`. It groups
1,883 of the 2,070 labels into 54 groups. The other 187, mostly labels used once, have no
group, and step 15 lists every label with its count in `data/interim/victim_groups_review.csv`.
On 22 December 2026, when Mistral became the default, 678 rows were added for its and
Gemma's spellings under the same decisions, also `checked=no`: without them its
Palestinians came out about 100 too low. The table now groups 2,314 of Mistral's 2,534
labels, 2,035 of Gemma's 2,221 and 2,310 of Qwen's 2,443. The counts in the list below are
those of the first draft.

Decisions in the draft that a reader should check first:

- **A people, not a place.** "Palestinians in Gaza", "the people of Gaza" and "the Palestinian
  people" are all Palestinians (501 labels).
- **Kept apart on purpose.** Bosniaks (Bosnian Muslims) from People of Bosnia and Herzegovina;
  Tutsi from Rwandans ("the victims of the genocide in Rwanda" is Rwandans, as written); People
  of Donbas, the population Russia speaks for, from Ukrainians.
- **Resolved by the passage's referent.** "Muslims" is Muslims in India under `india_muslims`,
  Bosniaks under `bosnia_srebrenica` and the Rohingya under `myanmar_rohingya`. Three Kashmir
  labels of 1948 ("his Muslim subjects", "the Muslim population of the State") are Muslims of
  Jammu and Kashmir.
- **Read from the quotation.** "The population of the occupied zone" is Chadians (S/PV.2721
  speaks of Libya's Islamic Legion); "those five sons" and "victims of the Serbian genocide"
  are Bosniaks; "a targeted group" (the ICTR's rape finding) is Tutsi; "Turks" and "the Turkish
  race" in the Cyprus debates are Turkish Cypriots.
- **Four groups name no particular people:** civilians and populations; women, children and
  men; victims and survivors; and the speaker's own people. "Our people" (32 labels) is resolved
  only by who speaks — 16 of them on Gaza or Israel and Palestine — and is left for a person.
- **Lists of groups** go to a combined group where one recurs (Lebanese and Palestinians,
  24 spellings), otherwise to the group named first.
- **Left without a group:** "the Palestine Liberation Organization", "Portuguese nationals in
  Angola", "victims of Nazi genocide", "this Western Christian nation" (a quotation of South
  Africa's ambassador), and lists with no leading group.

To check: read the rows from the top of the review list down, set `checked=yes` on each row
accepted, and change the group where it is wrong. Three figures on the Usage page count these
groups (published at FM's request, 23 October 2026): each is marked model-derived and says, from
the table itself, how many of its rows a person has checked. Priority: high while they are
published unchecked; start with the rows behind the largest groups.

### 7. Model annotation runs

Every run of `scripts/14_llm_annotate.py` is committed under
[`model_annotations/genocide/runs/`](../model_annotations/genocide/) with its
manifest — model id and revision, prompt version and hash, coverage, parse
failures, invalid evidence quotes, token usage and runtime — and the runs the
site shows are listed in `published_runs.txt`, the default first, as a reviewed diff.
Register of runs on the current corpus:

| Run | Model | Prompt | Coverage | Parse failures | Evidence invalid | State |
|---|---|---|---|---:|---:|---|
| `2026-09-08-qwen-131k` | `Qwen/Qwen3.8-27B` at revision `1d4bf0f2ff60`, effort xhigh | v3 `3772c44d400f` | 4,097 of 4,133 speeches, 7,694 of 7,747 occurrences (lexicon 6) | 36 | 24 (3 relocated) | stopped partial run, a published preview until 3 November 2026 |
| `2026-09-09-gemma4` | `google/gemma-4-31B-it` at revision `842da3794eaa`, thinking on | v3 `3772c44d400f` | 4,130 of 4,133 speeches, 7,725 of 7,747 occurrences (lexicon 7) | 3 | 30 (5 relocated) | merged from 17 batches on 11 October 2026 with three documented gaps; published until 3 November 2026 |
| `2026-11-03-qwen-131k` | as `2026-09-08-qwen-131k` | v3 `3772c44d400f` | 4,576 of 4,576 speeches, 8,611 of 8,611 occurrences (lexicon 8, corpus v6.0) | 0 | 24 | complete; 6,790 rows carried from `2026-09-08-qwen-131k`, 812 speeches asked again in four top-up batches; published since 3 November 2026, the site's default until 22 December 2026; the gold sample is cut from it (`gold_run.txt`) |
| `2026-11-03-gemma4` | as `2026-09-09-gemma4` | v3 `3772c44d400f` | 4,569 of 4,576 speeches, 8,573 of 8,611 occurrences (lexicon 8, corpus v6.0) | 7 | 33 | seven documented gaps; 6,818 rows carried from `2026-09-09-gemma4`, 781 speeches asked again; published since 3 November 2026, not used by the gold sample |
| `2026-12-18-mistral5-flash` | `mistral-5-0-flash` via Mistral Batch API, effort max | v3 `3772c44d400f` | 4,576 of 4,576 speeches, 8,611 of 8,611 occurrences (lexicon 8, corpus v6.0) | 0 | 17 (8 relocated) | complete; full corpus annotated in one Batch job plus one 3-speech retry; published since 18 December 2026, **the site's default** since 22 December 2026 (decided by FM), not used by the gold sample |

Of the Qwen run's 36 speeches without an accepted response, 34 carry a display
name where a referent identifier was required and 2 were cut off at the output
limit. Its `failures.jsonl` records every refused response, 77 over 72 speeches,
including the 36 speeches a later pass recovered. Its 24 unlocated evidence quotes are flagged
`evidence_valid=false` and excluded from every discourse figure; nothing was
repaired. Why its manifest still reads `in_progress` and why its commit ends in
`-dirty` is explained in [`model_annotations/README.md`](../model_annotations/README.md).
No human has checked any run (check 6).

The Gemma run leaves out three speeches, 22 occurrences in all. Each failed the
same way on all four of its batch's passes, the last on 10 October 2026. They are
named in the merge command and listed in the manifest's `gaps`:

| Speech | Batch | Occurrences | Last failure |
|---|---:|---:|---|
| SC03203-01-007 | 15 | 2 | cut off at the output limit |
| SC07155-01-013 | 5 | 16 | contradicts itself: no concrete case, yet a `conditional` speaker position, which only a concrete case can carry |
| SC09241-02-044 | 11 | 4 | names a referent that is not on the list ("genocide in general") |

They were not retried further. At temperature 0 the model gives nearly the same
answer each time, and the only ways to force one change the instrument: a larger
output allowance, or looser validation, neither of which the Qwen run had.
Nothing was repaired. Its `failures.jsonl` keeps every refused response, 79 over
58 speeches (71 cut off, 8 invalid), including the 55 speeches a later pass
recovered. Its 30 unlocated evidence
quotes are flagged `evidence_valid=false`, as Qwen's are. The run was asked under
lexicon 7 and so does not cover the 40 occurrences lexicon 8 added
(`docs/CLUSTER.md`, "A run older than the lexicon").

Both runs were asked about v5.0. Since 2 November 2026 they are read through
`model_annotations/genocide/carry_over.json`: Qwen keeps 6,884 of its rows on v6.0 and
Gemma 6,912. The other 812 and 781 speeches were asked again on Festus and merged with the
carried rows on 3 November 2026 into `2026-11-03-qwen-131k` and `2026-11-03-gemma4`, which
the site now reads; the September runs stay committed, unedited, as the carried source. The
top-up covered Qwen's 36 old gaps too, so that run is no longer partial and
needs no entry in `allow_partial_run.txt`. Gemma leaves out seven speeches (38 occurrences), named in
the merge and in its manifest's `gaps`:

| Speech | Batch | Occurrences | Last failure |
|---|---:|---:|---|
| SC01383-01-008 | 1 | 3 | cut off at the output limit |
| SC03400-01-011 | 0 | 4 | cut off at the output limit |
| SC07155-01-013 | 1 | 16 | contradicts itself, as in September |
| SC07192-01-015 | 3 | 2 | cut off at the output limit |
| SC09711-01-021 | 1 | 9 | names a referent that is not on the list ("genocide in general") |
| SC10019-01-025 | 3 | 2 | cut off at the output limit |
| SC10177-01-020 | 1 | 2 | cut off at the output limit |

Each failed twice: in its batch and in one retry pass (job 848175). Two of September's three
gaps, SC03203-01-007 and SC09241-02-044, were answered this time. The rule and the counts are
under "2 November 2026" below.

The Mistral 5 Flash run (`2026-12-18-mistral5-flash`, `mistral-5-0-flash`, `reasoning_effort=max`,
`temperature=1.0`) ran over all 4,576 speeches of v6.0 through the Mistral Batch API (50% off list
prices) after passing the reasoning-ladder probe (`low` / `high` / `max`). Batch job
`d74c2ac9-60bf-45a6-9a4f-66e8496c4a96` answered 4,573 of 4,576 speeches on the first pass (0
truncations; 3 validation failures: `SC07516-01-002`, `SC07574-01-021`, `SC09451-02-018`), and one
`--retry-failures` batch (`7d94107f-5c24-4d59-9cd1-6fda8be71704`) answered all three, leaving 0
gaps (8,611 of 8,611 occurrences; 17 unlocated evidence quotes flagged `evidence_valid=false`; 8
relocated). Total usage was 41,925,668 input tokens (26,853,376 cached) and 16,826,319 output
tokens (14,871,202 reasoning), at roughly USD 7.00 under Batch rates. Against `2026-11-03-qwen-131k`
over all 8,611 occurrences, Mistral agrees on `referent` for 92.0% (kappa 0.909), `speaker_position`
for 95.0% (kappa 0.908), `concrete_case` for 96.9% (kappa 0.929), and `quotation` for 95.3% (kappa
0.825), with 2,423 occurrences contested on at least one field. Across all three instruments
(`Qwen/Qwen3.8-27B`, `google/gemma-4-31B-it`, `mistral-5-0-flash`) over their 8,573 shared
occurrences, 4,617 (53.9%) are unanimous across all six compared fields and 3,956 (46.1%) differ on
at least one field. Nothing is merged: the `/usage` view shows one model
at a time and reports their agreement apart.

Two things about this run cannot be repaired. Its manifest lists `batch_ids` in
alphabetical order, so the retry comes first; the order of submission is the one given
above. And it did not keep the model name the service returned with each answer, the only
trace of what answered when no revision is pinned. Step 14 now records both
(`batch_jobs`, `answered_by`). At temperature 1.0 on an unpinned service, asking again
would not return the same labels.

The records of the four hosted runs made on the retired corpus in August 2026 —
their register, the recount of the Gemini manifest, the `cost_usd` check, the
unlocated quotes and the agreement tables — are in the appendix, under "Model
runs on the retired corpus".

When a run is added, record it here and re-check the artefact counts on the Methods page
against its manifest. Automatic resolutions (a relocated evidence quote, a normalised
whitespace match) are counted in the manifest, never silently absorbed.

### 8. Four source errors — fixed upstream in v6.0

S/PV.1379 filed Mali's statement, and its genocide passage, under Israel; S/PV.869 carried a
copy of S/PV.903 dated 28 June 1960, which gave Ecuador a false first on the DRC chronology;
S/PV.2622 was a copy of S/PV.2623; and S/PV.906 ran on into 18 speeches of S/PV.873. All
four were confirmed against the PDFs and repaired by `config/source_repairs.yml` on
19 October 2026 (the evidence is under that date below). FM reported them to the dataset's
authors, who fixed all four in v6.0, released on 31 October 2026 (Tomoyuki Matsuoka to FM,
received 2 November 2026). v6.0 is pinned and the repairs are removed; what was checked in
v6.0, including the real S/PV.2622 the repair could not supply, is under "2 November 2026"
below. Closed.

## Dated records on the current corpus

### 22 December 2026 — the Turkish `İ` in the word count

Lower-casing `İ` gives two characters in Python, an `i` and a combining dot, so
"İstanbul" was counted as two words and every later offset in the speech moved by one.
`lib.lexical.fold` now keeps it one character. It occurs 48 times, in 38 speeches, so the
analytical word count is 92,547,091 (from 92,547,139). The speeches are unchanged, and so
are the lexicon counts: 4,576 speeches and 8,611 occurrences of `genocide`.

### 2 November 2026 — Sakamoto–Matsuoka v6.0

**The release.** v6.0 (DOI 10.7910/DVN/CKPTRB, released 31 October 2026) runs from S/PV.1
to S/PV.10181, 17 January 1946 to 23 June 2026. `config/dataset-pin.json` records Harvard's
file ids and MD5s (`speeches.tsv` `15ddd10d…`, 631,859,757 bytes; `meetings.tsv`
`e0c045a2…`), read from the published API record on 2 November 2026. Measured against v5.0
before anything was changed:

- 182,684 speeches against 167,642; 10,636 meeting records against 10,294. 10,861 speeches
  are from 2025 and 2026, and 4,425 earlier ones are rows v5.0 did not have; 244 of v5.0's
  rows are gone, most where v6.0 cut a record into several, as `SC02977-01` into `-02` to
  `-07`.
- The text of 45,803 speeches that both releases carry under the same identifier changed,
  in every decade: corrected OCR, mostly. 1,439 of them hold `genocid*`.
- Speaker coding changed on the shared rows too: `president` on 10,569, `procedural` on
  10,418, `affiliation` on 17,715, and `position` almost everywhere.
- The columns `affiliation_cow` and `state` are gone and `cow_state` is new: v6.0 codes state
  membership strictly by the Correlates of War State System.

**The four repairs (check 8).** Each was checked in v6.0 before it was removed. S/PV.1379:
`SC01379-01-007` is Mr. Eban's turn alone (1,462 characters) and Mali's statement, with the
genocide passage, is `SC01379-01-008`; the former `-008` and `-009` are now `-009` and
`-010`. S/PV.869: 18 speeches, opening on the Federation of Mali's application for
membership, none of them S/PV.903's. S/PV.2622: the 17 speeches of the real meeting, from the
English record the UN Digital Library serves (record 107856), one of them with the PLO's
genocide passage, now counted; S/PV.2623 opens with the President's statement, which v5.0
lacked. S/PV.906 ends at `SC00906-01-042`. `config/source_repairs.yml` keeps its four lists,
empty, and the mechanism stays tested, so the next error found can be repaired the same way.

**What the pipeline had to change.**

- *State names.* v5.0's `affiliation_cow` was the name `country_org` took for a state, and
  `config/country_aliases.csv` and `config/entities.csv` are keyed on those names. v6.0
  keeps only `cow_ccode`, so `config/cow_names.csv` records v5.0's pairing of code and name
  (200 codes, each with exactly one name across v5.0's rows) and step 01 names states from it.
  Kosovo, coded 347 and as a state for the first time, takes the COW name `Kosovo`.
- *Two Soviet republics.* v6.0 does not code the Ukrainian and Byelorussian SSRs as states
  (COW does not list them), but both held UN seats from 1945 and sat on the Council, and
  `lib.council` refuses a Council member that is not a state: 528 speeches. v5.0 coded them as
  states under the codes of Ukraine and Belarus. `config/source_states.csv` keeps that coding
  (proposed by Claude and confirmed by FM, 2 November 2026), so they keep the labels Ukraine
  and Belarus.
- *Periods.* The last slice of the lexical and actor tables runs to 2026: `2020-2026`, was
  `2020-2024`.

**Totals after the rebuild.** 182,684 speeches, 9,919 meetings with speeches, 93,468,373
source words and 92,547,139 analytical words. `genocide`: 4,576 speeches and 8,611
occurrences (from 4,135 and 7,786). Every lexicon count moves, and
`config/lexicon.counts.json` is rewritten.

**The model runs (check 7).** The run files were asked about v5.0 and are not edited.
`tools/carry_over_runs.py`, which replaces `tools/remap_run_rows.py`, writes
`model_annotations/genocide/carry_over.json`, which replaces `source_repairs.json` and which
`lib.model_runs.read` applies to the two runs made on v5.0. A speech's labels carry over
together or not at all, since the model read the speech in one request. They carry when the
speech is in v6.0 word for word, under any identifier in the same meeting, or when each of its
occurrences is found exactly once in one v6.0 speech of that meeting with 500 unchanged
characters on either side of it and of every evidence span a run quoted for it, and that
speech holds no other occurrence. The 500 characters, about two sentences, are a judgement
(proposed by Claude and confirmed by FM, 2 November 2026): the model read the whole speech, so a correction
further away could in principle have changed an answer.

| Run | Rows | Carried as written | Re-pointed | Dropped |
|---|---:|---:|---:|---:|
| `2026-09-08-qwen-131k` | 7,694 | 5,218 | 1,666 | 810 |
| `2026-09-09-gemma4` | 7,725 | 5,233 | 1,679 | 813 |

Of the 4,576 speeches with the word, 3,764 keep every one of Qwen's labels and 3,795 every one
of Gemma's. The rest, 812 and 781 speeches with 1,821 and 1,793 occurrences, are new in v6.0,
changed near the word, or were never answered. They are to be asked again on Festus as top-up
runs, with the same model, prompt and settings (`scripts/annotation_batches.py plan --top-up`,
then `merge --carry`, which refuses a run that answered with other weights or settings;
docs/CLUSTER.md). Both runs are published as partial runs until then. The August 2026 runs on
the retired corpus name no v5.0 occurrence and are left as they are. The S/PV.1379 passage,
re-read as Mali's on 20 October, now carries over to `SC01379-01-008#1`.

**The reasoning probe skips a speech that is cut off (decided by FM, 2 November 2026).** The
first top-up submission failed on Festus before annotating anything. Qwen's weights had been
purged from `/workdir` and were downloaded again at the pinned revision. Gemma's tasks
(jobs 846927 and 846932) failed in the reasoning probe, which asks the first three
genocide-bearing speeches at every level: with thinking on, Gemma reasoned on `SC00211-01-007`
until the output limit. v6.0 removed one garbled footnote line from that speech ("See Official
Records of the second session of the Gen- er$l-dumbly, Resolutions"); Gemma had answered the
v5.0 text in September. The probe now draws from a pool of the first three speeches and two
spares, skips a speech cut off at any level, records it under `skipped`, and refuses to pass
with fewer than three answered; step 14 binds the whole pool. Any other invalid answer still
stops the probe. `SC00211-01-007` itself was not in Gemma's top-up: its two occurrences are
unchanged in context and keep Gemma's September labels. Gemma's resubmitted probe skipped it
in every batch and passed on the next three speeches.

**Two jobs on one port (found 3 November 2026).** Every job's vLLM server listened on port 8000,
and Festus placed several jobs on the same node (`s73c01`). A job that arrived second could not
bind its own server, and its readiness check found the first job's server instead. Gemma's
four batches (job 846944) asked Qwen's server for Gemma, were refused, and annotated nothing.
Qwen's batch 1 was answered by batch 0's server and batch 2 by batch 3's: the same weights,
revision, settings, vLLM 0.28.0 and node, so the answers stand, but those two batches' runtime
records describe a server they did not start. When the lending job finished and stopped its
server, the borrowing batch lost the requests still in flight: 28 speeches in batch 1 and 5 in
batch 2, recorded as connection errors. Of the 15 other speeches left unanswered across the four
batches, 14 were refused because the answer named a referent outside the list, and one because
the answer held no text. Each job now takes its own port
and refuses one already in use (`scripts/cluster/env.sh`, `submit_annotate.sh`). Gemma's top-up
was resubmitted (job 847561), and Qwen's four batches were rerun under the same run ids (job
847560), which asks again only the 48 speeches left unanswered. The rerun answered all 48, so
Qwen's top-up covers its 812 speeches with no gap.

**The merged runs (3 November 2026).** Gemma's four batches left 22 speeches unanswered, 19 cut
off at the output limit and 3 invalid; one retry pass under the same run ids answered 15. The
batches were merged with the carried September rows (`annotation_batches.py merge --carry`),
the batch directories kept out of git as in September, and `current_run.txt` and
`comparison_run.txt` pointed at the merged runs. Step 15 reports Qwen at 8,611 of 8,611
occurrences (24 evidence quotes not located, excluded) and Gemma at 8,573; the two agree on the
referent for 89.2% of the 8,573 they share (kappa 0.876), and 3,112 occurrences are contested
on at least one field. The gold sample was redrawn from the merged Qwen run: 469 rows over
458 occurrences, the same frame sizes as on 2 November.

**The September spot review.** `tools/prior_review.py` resolves the 59 reviewed passages to
v6.0. Four have moved to the next row of their meeting (`SC00232-01-005#1`–`#3` to
`SC00232-01-006`, `SC01174-01-002#1` to `SC01174-01-003#1`), and two are resolved by a close
context, 0.999 alike, where v6.0 corrected the OCR inside the window (`SC06028-01-006#1`,
`SC06880-01-031#10`). The tool now looks in the whole meeting when the named speech does not
carry the context, and accepts a close context of at least 0.95 that no other comes within
0.05 of, printing each such resolution.

**The semantic map (3 November 2026).** Festus embedded all 182,684 speeches of v6.0 again
(job 846919, 28 minutes; `Qwen/Qwen3-Embedding-0.6B` at revision `97b0c614be4d`, the same
model as before, 1,024 dimensions) and step 21 projected them (job 846921, from commit
`6732320`): UMAP, cosine, 30 neighbours, min_dist 0.1, seed 20260910. Retrieval recall@10 is
0.9641; on a 1,000-speech subsample (k=25) trustworthiness is 0.7907 and neighbour loss 0.69
(0.8179 and 0.6814 for the v5.0 map). The map's Parquet input differs byte for byte from the
local build, as Arrow versions do, but its content fingerprint (`199c1d5a…`) and geometry
fingerprint (`de8239c7…`) are the same computed on Festus and locally. It is published as
`semantic-2026-11-03` (`semantic-846921.zip`), and `config/semantic-release.json` pins it in
place of the pending state; the archive passed a test install against the pin before upload.
The 16 trimmed openings of check 4 are still embedded as trimmed: this run did not take up
RV2.

### 19 October 2026 — four source errors, two from an external review

An external review of the corpus reported two errors in the source and gave no error rate.
Both are confirmed below against the corpus (`data/raw/speeches.tsv`, v5.0, md5
`5851f124…`; `data/derived/speeches.parquet`), the published files (`web/static/data/`,
generated 19 October 2026) and the original UN records, downloaded from
`documents.un.org`. Both errors are already in the source TSV; the pipeline did not
introduce them. Both are now repaired in the build, never in `data/raw/`: see "The repair"
at the end of this entry.

**1. S/PV.1379 (16 November 1967): Mali's statement is filed under Israel.** Confirmed.

The source splits the meeting into nine speeches. `SC01379-01-007` is attributed to
Mr. EBAN (Israel) and is 11,456 characters long (1,933 words on the site). Only its first
1,463 characters are Eban's. At that point the text reads:

> The President (translated from French/: As the list of speakers is now exhausted and no
> delegation has asked to speak, I should like to address the Council as the
> representative of MALI.

The OCR turned the closing bracket into `/`, and the source did not split the speech
there. Everything after it — about 1,700 words — is the statement of Mr. Mamadou Boucabar
KANTE, President of the Council, speaking for Mali. It ends with "Speaking now as
PRESIDENT, I call upon the representative of Canada on a point of order", after which
`SC01379-01-008` (Canada) begins correctly. The passage with the word, at characters
8,337–8,345 (`SC01379-01-007#1`):

> If the Europe of a past era could find no better way of saving its conscience for the
> genocide perpetrated against the Jewish people in the course of history than by
> establishing a Jewish national home in Palestine, thus fulfilling the dreams of people
> like Theodor Herzl, we today find it intolerable that the bloodshed and suffering of that
> people should be paid for by reducing millions of other human beings to want, ruin and
> misery.

In the original record (S/PV.1379, printed pages 3–5), Eban speaks in paragraphs 30–34;
paragraph 35 is the President's announcement above; the passage is paragraph 49, in a
statement that says "The delegation of Mali considers…" and speaks of "the draft
resolution which has been submitted to you by India, Nigeria and Mali". The speaker is
Mali's representative, not Israel's.

What it affects on the site:

- **Concordance.** The `genocide` line `SC01379-01-007#1` is shown as Israel, non-member
  guest. It should read Mali, elected member.
- **Country rates** (`countries.json`, `genocide`). Israel, 1960–1969: 12 of 228 speeches
  with the word (5.26%), 14 occurrences, 266,465 words. Corrected: 11 of 228 (4.82%), 13
  occurrences, about 1,700 fewer words. Mali, 1960–1969: 4 of 169 (2.37%), 5 occurrences,
  67,316 words. Corrected: 5 of 170 (2.94%), 6 occurrences, about 1,700 more words — the
  split adds one speech to Mali. The 1946–2024 rows move by the same amounts (Israel 79 of
  1,290 speeches; Mali 8 of 571). Mali's 1960s speeches are mostly presidential procedure
  (110 of 169), so this one substantive statement weighs on its rate.
- **"When each delegation first said it".** On the Holocaust referent, Israel's first
  mention and first assertion are both dated 16 November 1967 from this passage. Israel's
  next occurrence coded to that referent is `SC01401-01-006#1` (S/PV.1401, 21 March 1968,
  also coded `asserts`), so both firsts would move four months later. Mali's first on that
  referent (`SC01284-01-003#1`, 20 May 1966) is earlier and does not change.
- **Model coding.** The published run coded the passage `asserts`, `holocaust`,
  `accusation_or_qualification`, with the speaker taken to be Israel. The labels may still
  hold for Mali; a coder should re-read it as Mali's. (Done on 20 October 2026: see "Not
  done" below.)
- The meeting page credits the word to Israel, and the merged speech's single embedding
  sits on the semantic map as one Israeli speech.

What correcting it would involve: a documented repair in the pipeline, logged here as the
`S/PV.5225` repair is, that splits `SC01379-01-007` at character 1,463 — the first part
stays Eban's, the second becomes a Mali speech that is not procedural — and keeps the
source's identifiers readable (the new speech needs an identifier that does not renumber
`-008` and `-009`). Then a rebuild of the concordance, rates and usage files, a remapping of
the annotation `SC01379-01-007#1` in both committed runs, a new embedding for the two
speeches, and a report upstream to Sakamoto and Matsuoka.

How common this is: a scan for a `The President (…):` turn line *inside* a speech finds 76
speeches (1947–1983), 55 of them attributed to a speaker who is not the President. Three
contain `genocid*`. In `SC01344-01-008` (Syria) and `SC01674-01-010` (MPLA) the stray turn
is a closing call to the next speaker, after every occurrence, so the word stays with the
right speaker. S/PV.1379 is the only one where a genocide passage changes hands. The scan
only catches turns whose marker sits at the start of a line; it is a floor, not a rate.

**2. Ecuador's Congo speech appears twice, under S/PV.869 and S/PV.903.** Confirmed, and
wider than one speech.

Hashing every Ecuador speech text (SHA-256, exact) finds one substantive text under two
dates (the other 40 cross-date matches are one-line procedural formulas of 8–11 words):

| Speech | Meeting | Date | Topic in the source |
|---|---|---|---|
| `SC00869-01-002` | S/PV.869 | 28 June 1960 | Admission of new Members to the United Nations |
| `SC00903-01-002` | S/PV.903 | 15 September 1960 | Situation in the Republic of the Congo |

Text hash `3b8ceab6479896442945fa3128d2a53e8f2da5eb2fdf2e4fd54d0e7d99ecae43`, 10,627
characters, 1,727 words, opening "The situation in the Congo, which in mid-July was a cause
of anxiety to world opinion … remains so two months later". It cannot date from 28 June:
the Congo became independent on 30 June 1960. The original S/PV.903 has it as
paragraphs 2 onwards of Mr. CORREA (Ecuador), the word in paragraph 7. The original S/PV.869
is the debate on admitting the Federation of Mali, where Correa spoke briefly in its
support (paragraphs 48 and 89) and said nothing about the Congo.

The whole record is copied, not one speech. All 11 speeches of `SC00869-01` repeat the 11
of `SC00903-01` word for word and in the same order (8,156 words). Only the President's
procedural lines differ in their attribution: China (Tsiang, June's President) in one,
Italy (Ortona, September's) in the other. The real S/PV.869 debate is missing from the
corpus.

What it affects on the site:

- **"When each delegation first said it" — most serious.** The published run coded the two
  identical copies differently: `SC00869-01-002#1` to the referent `drc`,
  `SC00903-01-002#1` to `other`. On the DRC chronology, the copy dated 28 June 1960 is the
  **first event of all**: Ecuador appears as the first delegation to say "genocide" about
  the Congo, two days before independence. Without it, the first DRC event is
  `SC00896-01-028#1` (United Nations, 9 September 1960). The same false date counts China,
  Ecuador, France, Russia and the United Kingdom as "exposed" to the word on that referent
  (they spoke in a meeting where it was used) from 28 June 1960, not from September.
- **Concordance.** The `genocide` line appears twice, once under each meeting.
- **Country rates.** The word, the speech and its 1,727 words count twice for Ecuador in
  1960–1969 and 1946–2024, and the other ten speeches count twice for China, France, Russia
  and the United Kingdom.
- **Meeting pages.** S/PV.869 shows a Congo debate under an agenda on admitting new
  Members.
- **Model coding.** Two codings of one passage disagree (`drc` against `other`). It is a
  free check on the run's consistency, and one more reason the gold sample comes first.

What correcting it would involve: drop the 11 speeches of `SC00869-01` as a documented
duplicate (the real S/PV.869 text is not in the source, so it cannot be restored from v5.0),
rebuild, remove `SC00869-01-002#1` from both committed runs' joins, and report upstream.
The DRC first would then come from S/PV.896. Whether `SC00903-01-002#1` should be `drc`
rather than `other` is a coding question for the gold sample.

How common this is: the same hash check over the whole corpus, kept to speeches of at least
200 words, finds three pairs of meetings sharing text across dates: S/PV.869 and S/PV.903,
S/PV.2622 and S/PV.2623, and S/PV.873 and S/PV.906. The last two were checked against the
PDFs on the same day, and both are source errors.

**3. S/PV.2622 (11 October 1985) is a copy of S/PV.2623 (17 October 1985).** Confirmed.
All 14 speeches of `SC02622-01` repeat those of `SC02623-01` word for word and in order
(4,566 source words); only the President's speaker field differs ("Mr. Vernon A. WALTERS"
against "n.a."). The Official Document System serves the same English PDF under both
symbols (SHA-256 `dab92e15…`, 8 pages): the 2623rd meeting, on UNIFIL, with the vote on
resolution 575 (1985). The corpus speeches are its paragraphs 2 onwards, Liang (para. 6) to
Netanyahu (para. 59). The real S/PV.2622 survives on ODS only in French and Spanish: a
Middle East debate continuing meetings 2619–2621, with Bangladesh, the GDR, the USSR,
Maksoud, Pakistan, the PLO, Jordan and Israel, none of whom appears in the corpus for that
day. Its paragraph 96, in the PLO's statement, uses the word ("le génocide"; "el
genocidio"), so the corpus misses one occurrence it cannot recover from v5.0. The source
also gives `SC02623-01` only the first of its two agenda items, the South African one; the
President's statement on Benjamin Moloise (para. 1) is missing, and the speeches belong to
the second, the Middle East.

**4. S/PV.906 (16–17 September 1960) runs on into S/PV.873 (13–14 July 1960).** Confirmed,
and larger than the hash check showed. Rows `SC00906-01-043` to `-060` (18 speeches, 1,801
source words) repeat `SC00873-01-053` to `-070` in order: 16 exactly, two with one OCR
word changed ("unconditioned" for "unconditional", "territory" for "territoiy"). The copied
text is S/PV.873 paragraphs 223–249: the vote on resolution 143 (8-0-3) and its explanations
of vote, by the July delegates (Lodge, Beeley, Sobolev), with every President's turn
re-attributed to Mr. Ortona, the September President. The S/PV.906 PDF ends at paragraph
205 ("we have reached the end of our deliberations"), and its colophon, "Litho in U.N.",
sits inside `SC00906-01-042` at character 399, followed by a line of S/PV.873. Nothing of
S/PV.906's own text is missing. Neither record contains `genocid*`.

**The repair (decided by FM, 19 October 2026).** `config/source_repairs.yml` names every
repair and what it expects to find, and step 01 applies them to the frame it reads;
`data/raw/` is unchanged. Step 01 checks the source against its codebook first (167,642
speeches, 87,678,254 source words), then the repaired corpus against `lib.paths`.

- **S/PV.869 and S/PV.2622.** Both records are dropped, after a check that each speech is
  word for word the matching speech of `SC00903-01` and `SC02623-01`. Ecuador's Congo speech
  now counts once, and the first DRC event on the diffusion figure is `SC00896-01-028#1`
  (9 September 1960).
- **S/PV.906.** The 18 copied speeches are dropped, each checked against its S/PV.873
  original or, for the two OCR variants, against its own SHA-256. `SC00906-01-042` is cut
  before the colophon, after a check of its SHA-256 and of the text there; it keeps 63 of
  its 88 source words.
- **S/PV.1379.** `SC01379-01-007` is cut at character 1,463, after a check of its SHA-256 and
  of the turn label there. Eban keeps the first 241 source words; the remaining 1,695 become
  `SC01379-01-010`, Mr. Kante for Mali, elected member, not procedural, read eighth in the
  meeting; `-008` and `-009` keep their identifiers. The label itself, five words, is dropped.
- **Model runs.** The run files are not edited. `model_annotations/genocide/source_repairs.json`,
  written by `tools/remap_run_rows.py`, drops `SC00869-01-002#1` and re-points
  `SC01379-01-007#1` at `SC01379-01-010#1` (body offset 6,834, evidence offsets shifted by
  1,503); `lib.model_runs.read` applies it to every run. The labels are the run's own. The
  S/PV.2622 and S/PV.906 repairs touch no annotated occurrence.
- **Semantic map.** Between the repair and the new map, the old map left out every
  repaired row (167,597 points; 584 neighbour links removed), after a check that every other
  point kept the vector of its own text. On 20 October 2026 Festus re-embedded the repaired
  corpus (job 832091, an L40 on `dev`, 54 minutes; same model and revision) and rebuilt the
  map (job 832092): 167,600 points, 1,676,000 neighbour links, recall@10 0.9742,
  trustworthiness 0.8179 (0.8000 before) and neighbour loss 0.6814 (0.6981). Its content
  fingerprint equals the local corpus's, and `config/semantic-release.json` pins the release
  `semantic-2026-10-20`, so no row is excluded any more.

Totals after the rebuild: 167,600 speeches, 9,462 meetings with speeches, 87,663,706 source
words (14,548 fewer), 86,798,095 analytical words (14,479 fewer: 8,131 in S/PV.869, 4,538 in
S/PV.2622, 1,785 in the S/PV.906 copies, 20 in its colophon and five in the S/PV.1379
label). `genocide`: 4,135 speeches and 7,786 occurrences, from 4,136 and 7,787; `massacre`:
2,868 and 4,578, from 2,870 and 4,580; no other lexicon count moves. Israel, 1960–1969: 11
of 228 speeches with the word, 13 occurrences. Mali: 5 of 170, 6 occurrences. Israel's first
Holocaust mention and assertion move to `SC01401-01-006#1` (21 March 1968). The gold sample
was redrawn from the repaired population before any coding began (decided by FM): 454
distinct occurrences in the packet, from 453. The lexicon audit sample was redrawn too, with
no annotations lost.

Not done: a report upstream to Sakamoto and Matsuoka (drafted in PR #39, not sent); the
English text of S/PV.2622, which v5.0 lacks and ODS does not serve, so its genocide passage
stays out of the counts.

**`SC01379-01-010#1` re-read as Mali's (FM, 20 October 2026).** Both committed runs label
the passage `asserts`, `holocaust` and `accusation_or_qualification`; for `own_state_accused`
Gemma answers `no` and Qwen `not_applicable`. The model input named Israel as the speaker,
but `own_state_accused` is the only field that depends on who speaks, and Mali is not the
State accused ("the Europe of a past era" is). FM read the passage as Mali's and confirmed
the labels, so neither run is repeated. The occurrence is not in the gold sample.

### 24 September 2026 — review fixes: lexicon v8, tokenizer, gold design

Item by item in [ROADMAP.md](ROADMAP.md). Measured on the pinned v5.0 corpus rebuilt in a
scratch data root; the baseline is the same pipeline at commit `c981f8b`.

- **Lexicon v8.** `genocide` is widened to `\bg[eé]nocid\w*`: 4,136 speeches and 7,787
  occurrences, from 4,133 and 7,747. The 40 added occurrences are the accented
  *génocidaires*; three speeches say the word no other way. Step 03 re-ran the v7 rule and
  every one of its spans is still counted, so no occurrence identity moved. The anchor is
  widened the same way and the seven anchored terms declare it; the `intensity` ladder is
  removed. All counts are committed in `config/lexicon.counts.json`.
- **Tokenizer.** Accented Latin, Greek and Cyrillic letters are word characters and both
  apostrophes are one. 5,383 accented word types had been cut at the accent (*régime* was
  `r` + `gime`, 1,892 times). The analytical word total is 86,812,574, 42,333 (0.05%) fewer.
- **Rejection flag.** The published run's own rejection rate is 2.74%, not the retired
  corpus's 1.74%. Of 98 speakers with a published share, 15 were flagged against the old
  constant and 11 against the run's rate; Albania, Azerbaijan, Congo and Slovakia were
  flagged by the constant alone. The flag is now an exact test against the rest of the
  Council under a 5% false discovery rate.
- **Delivery language.** v5.0 carries no `(spoke in …)` markers: every speech was
  `Unknown`, and the reader printed "spoke in Unknown" beside each one. No language is
  published now.
- **Rate bands.** Annual and quarterly speech rates carry 95% intervals from resampling
  whole meetings. For `genocide` in 1994 the band is 4.0–9.3% against Wilson's 5.4–7.8%.
- **Composition and use.** By agenda item, the 1980s-to-1990s rise in the genocide speech
  rate (+1.53 points) is more than all composition (+2.12, the Rwanda and Bosnia items)
  while use within items fell (−0.59); from the 2010s to the 2020s the +0.60 splits +0.25
  composition and +0.34 within. By speaker group the 1990s rise is within-group (+2.26).
- **Semantic map.** The release is now bound to its embedded bodies
  (`corpus_geometry_sha256`, computed from the corpus that matches its content fingerprint);
  display attributes are re-derived at export, so v8's three flipped flags reach the map.
- **Gold sample.** The prompt's ten worked examples are mapped to v5.0 occurrences and kept
  out of every frame; the third frame is drawn from the published run's labels
  (`model_strata`); the sample is 469 rows over 453 occurrences; coders get a blinded packet.
- **Matched controls.** Rebuilding with v8's three extra target speeches replaced 33 of
  the published top-100 matched keywords, because one seeded generator drew the controls of
  every stratum in turn: 52.9% of the 3,950 controls changed. Controls are now drawn per
  stratum (0.1% change under the same widening). The matched tables of 05 and 12 are
  redrawn once by this; their 20-draw stability block still carries the draw-to-draw range.
- **Frame examples.** The seventeen example lines of `lib/node_frames.py` cited retired
  corpus identifiers; fifteen are mapped to v5.0, and two taken from 2020–2021 VTC letters
  the corpus does not carry are replaced by attested examples each frame classifies.

### 12 September 2026 — lexicon v7: one genocide word-family measure

The separate `genocidaires` term and `genocide_qualification` subtraction are retired. Counts, change-point tests and actor summaries now use the unchanged full `genocid*` pattern: 7,747 occurrences in 4,133 speeches. The removed subtraction had excluded 18 occurrences and three speeches. Word-form tables retain the original strings and group the borrowed forms with other nouns. Occurrence identifiers and existing annotations remain valid.

The full corpus rebuild preserved all 28 retained annual term series and all 7,747 genocide concordance rows exactly. All 9,464 meeting files were checked for retired highlighting keys. The rebuilt payload passed all 20 dashboard contracts; the pinned semantic map remained compatible. Python tests passed (1,220 passed, six skipped), as did 544 web unit tests and 45 browser tests.

The records in the appendix describe the approach before the migration and the
retired corpus; they do not describe the current measure.

### 7 September 2026 — lexicon v6 and integrity repairs

The isolated corpus rebuild recorded in the project plan of that date
enumerates `crime(s) of aggression`: **330 mentions in 249 speeches**, comprising
256 singular and 74 plural spans. Attested examples include `SC00805-01-001#1`
(S/PV.805, India, 21 November 1957) and `SC01325-01-003#1` (S/PV.1325, plural).
Standalone *aggression* and *war(s) of aggression* do not match. This is a
measurement of explicit vocabulary, not a determination that a crime occurred.

Every pre-existing annual term series is identical to v5. All 7,747 genocide
concordance rows, including identities and context, are identical. The full
concordance and speech export both reconcile **83,341 offsets** over **167,642
speeches**. The lexicon precision sample now has 196 term/period coverage strata;
its 296 candidate rows are unscored. No precision claim follows from enumeration.

The test results and payload checks of this rebuild were recorded in the project
plan of that date (git history). References in this register to dated reviews
identify documents available in git history, not current plans.

## Mechanically reconciled

Checks on the current corpus where code and source metadata agree. The
lexicon v2 to v4, denominator, rate-test, lexical-table, frames and
document-count entries of the same heading were made on the retired corpus
and are in the appendix.

### Primary-source chronology overlay

All 43 entries in `config/events.csv` now have a non-empty `source` and an HTTPS
`source_url` pointing to the relevant UN, ICC, ICJ, ICTY/ICTR, OHCHR or archived government
record. The config loader rejects missing source URLs, and the dashboard links directly to
them. These dates are contextual annotations only; the models do not use them and the
interface does not imply causal attribution.

**Open check: eight legal milestones added on 2 September 2026** (review §3.5, item 15):
Akayesu (1998-09-02), Krstić (2001-08-02), the Darfur Commission report S/2005/60
(dated 2005-02-01 as transmitted), *Bosnia v. Serbia* (2007-02-26), the first al-Bashir
warrant (2009-03-04), S/PV.7155 (2014-04-16, kind `council`), Karadžić (2016-03-24) and
Mladić (2017-11-22). Dates and labels were written from the review and from memory of the
judgments; each `source_url` is the tribunal's, the Court's or the UN's own page for the
case or document, and the date should be read off that page before any of these is cited
from the chart. The rail under the chronology draws them by kind, with a kind filter, in
place of the full-height rules.

### Lexicon v5: the roll-ups go, and a legal ladder arrives

Lexicon v5 (7 September 2026) is item R7 of the roadmap. **No pattern and no anchor
changes**, so no occurrence identity moves, the gold sample and the four committed model
runs stand, and `15_usage.py` keeps aggregating them; `pattern_since` is untouched on every
one of the 29 terms and `config/lexicon.lock.json` differs from v4 by its version line
alone. What changes is what the pipeline is willing to add together.

**What was withdrawn.** `lib/lexicon.apply` no longer writes `n_register_*`,
`has_register_*`, `has_set_*`, `n_lexicon_total` or `n_lexicon_terms`, and the `sets:` block
has left `config/lexicon.yml` — `core`, `atrocity_core`, `rome_triad`, `r2p_quartet` and
`qualification` with it. That is 21 columns: seven registers with a count and a flag each,
five set flags, and the two lexicon totals. `03_lexicon.py` now writes 58 lexicon columns
into a `speeches_flagged.parquet` of 167,642 × 115, and `04_series.py` publishes 29 measures
a year rather than 41.

**Nothing a term measured moved.** The rebuilt annual artefact was compared term by term
against the payload published on 3 September: all 29 term series are identical in speeches
and in occurrences, and the `corpora` block R8 added is byte-identical. `03` reports 14 of
14 terms reproducing `docs/CORPUS.md` §8 exactly, `genocide` at 4,133 speeches and 7,747
occurrences as at v4.

**What the withdrawn series held, at the last version that published them.** Recorded so
that a reader of an archived payload can see what was taken away rather than infer it.
Speeches / occurrences over 1946–2024:

| Withdrawn series | Speeches | Occurrences |
|---|---:|---:|
| `register_accountability` | 16,014 | 42,305 |
| `register_legal` | 10,861 | 21,536 |
| `register_core` | 4,133 | 7,747 |
| `register_descriptive` | 3,019 | 4,807 |
| `register_preventive` | 2,945 | 4,006 |
| `register_commemorative` | 937 | 1,294 |
| `register_contentious` | 264 | 486 |
| `set_atrocity_core` | 9,146 | — (a union has none) |

**One published number moved, and it is a threshold rather than a count.** The change-point
pass ran three rate models — `genocide_qualification` and `atrocity_core` on the speech rate,
`genocide_qualification` on the token rate — and corrected its alpha for three. It now runs
two, so the per-test threshold is 0.025 where it was 0.0166. Both surviving results are
unchanged and neither is near the threshold: the speech rate splits at **1978** and the token
rate at **1992**, each at p = 0.0005 under the meeting-block null. `atrocity_core`'s own
split is no longer computed or published.

**The intensity ordinal.** Five terms gain a rung on a ladder built on legal standing:
`genocide` 5, `war_crimes` 4, `crimes_against_humanity` 3, `ethnic_cleansing` 2, `atrocity`
1. The loader refuses a scale that is not a total order over the terms carrying one — a
repeated rung or a gap — because a ladder with two terms on a step cannot answer the question
it exists for. It is hand-assigned from the instruments and reviewed by both coders, so any
figure drawn from it is **mixed** under R3 and never computed. **No view draws on it yet**;
that is an open item, not a silent one.

**What is owed.** Nothing to a human check. `03`, `04`, `05`, `08`, `09`, `11`, `12` and
`export_web.py` were re-executed on the pinned corpus for this change, and the export seam
now refuses a payload carrying a measure summed over more than one term.

*Later change:* lexicon v8 removed the intensity ordinal, which no view had
drawn (ROADMAP RV22).

### Atrocity vocabulary without `genocid*`

Step 04 now names a comparison corpus by a row-level predicate rather than by summing term
series: a speech uses `ethnic_cleansing`, `crimes_against_humanity` or `war_crimes`, and its
`has_genocide` flag is false. Applied to the 1946–2024 flagged corpus on 4 September 2026,
the union contains **4,716 speeches**. A speech carrying two member phrases enters once; a
speech carrying one of them and `genocid*` enters neither this corpus nor its denominator by
accident—it is excluded explicitly. The annual, quarterly and monthly blocks carry the
predicate's members, exclusion, counts, rates and Wilson bounds; the end-to-end golden fixes
the arithmetic on a constructed overlap and the unit test refuses a missing membership flag.

This is an overview population, not a claim that the three phrases are interchangeable. The
chronology publishes them as three separate selectable lines beside `genocide_qualification`.
No model label from the genocide occurrence layer is joined to this population.

### Meeting scopes and reconciliation

Step 09 defines R9's reading sets from the same flags as step 04 and publishes them beside a
separate, fixed corpus denominator. On the pinned 1946–2024 corpus the index records 167,642
speeches in 9,464 meetings; *the word* holds 4,133 speeches in 1,556 meetings, *the
vocabulary* 8,849 speeches in 2,629 meetings, and *the debate* all 50,735 speeches in those
1,556 word-bearing meetings. The export run of 4 September 2026 reconciled all 167,642
speeches and 83,011 occurrence offsets to `speeches_flagged.parquet` before atomically
replacing its 9,464 meeting files.

Each meeting file now lists the delegations present, the number of speeches each made, and
the terms each used. Its `scope_counts` counts speeches, not occurrences; the debate count is
the meeting's full speech count when any speech says `genocid*`, otherwise zero. Unit tests
fix the overlap rule and missing-column refusal, while the web boundary refuses a scope that
exceeds the fixed corpus denominator.

The shared layout reads the same totals from `scopes.json`, a 1.3 kB projection rather than
the 3.1 MB meeting index. Both are written from one in-memory object in step 09, and both are
covered by the payload contract; the compact projection cannot drift into a second predicate.

## Self-hosted model run gates

**Implemented gate; execution open: reasoning ladder.** `scripts/probe_reasoning.py` probes
the same bounded set of speeches at every profile level and retains latency and reported
reasoning-token counts in `data/interim/model_annotation_probes/<run-id>/probe.json`. A flat
ladder blocks the run in words; the first cluster smoke still owes the actual probe artefact.

**Open check: truncation.** Step 14 records a response stopped at `max_output_tokens` as a
truncation failure, not as an abstention, and publishes `truncation_count` in the manifest.
The first smoke must demonstrate the distinction with the pinned vLLM version and the corpus
run must finish at zero truncations or document every affected speech.

**Open check: paired abstention and refusal.** Before an agreement figure from the new pair
is published, step 15 must report per-referent abstention, transport refusal and validation
failure for each instrument with their denominators and withholding floor. Agreement remains
stability across instruments, never validation.

*Status, 8 October 2026:* the published Qwen run passed its reasoning probe (`probe.json` is
committed with the run). Its `failures.jsonl` records four truncated responses; two of
those speeches were recovered by the second pass and two remain without a response.

*Status, 11 October 2026:* the Gemma run recorded 71 cut-off responses over its four
passes. All but one of those speeches were answered on a later pass; SC03203-01-007 is
documented above as a gap. Every batch passed its reasoning probe before annotating. The
run is merged, so the paired check can now be made; it has not been.

## Website checks

### Design replacement, 14 September 2026

The site's visual world was replaced ("The Programme Grid", see
`DESIGN.md`; the design roadmap that planned it was retired on 8 October 2026
and is in git history). Nothing analytical changed: no
number, no copy, no data contract. What was checked, and how:

| Check | Result |
|---|---|
| `npm run lint` (prettier, eslint, word budgets, figure provenance) | pass, 24 figures within budget |
| `npm run check` | 0 errors, 0 warnings |
| `npm run test` | 553 passed |
| `npm run test:e2e` (Playwright, axe on every journey) | 46 passed |
| Impeccable detector over `web/src` | no findings |
| Finish review (Opus, two passes) | ship |

Two visual encodings changed and are recorded here so a reader of an older
figure export is not surprised: the sequential ramp on the calendar and the
term matrix runs from the page colour to ink instead of to amber; lines within
one register on the Chronology are now told apart by three lightness steps
crossed with solid, dashed and dotted strokes, keyed to the term's position in
its register, so the same term always draws the same stroke. One sentence of
copy changed on the semantic map, "a black diamond" to "a diamond", because
the diamond is drawn in the page's ink and is white in the dark theme.

### Design hardening and payload, 19 September 2026

Phases 5 and 6 of the design roadmap (retired 8 October 2026, in git history).
Nothing analytical changed: no
number, no copy, no data contract, no figure's geometry. What changed is what
the site does when the reader is not the reader it was built for — a 320px
window, a forced-colour display, a dead connection — and what it downloads
before it is asked to.

#### What was measured

| Check | Result |
|---|---|
| `npm run lint` (prettier, eslint, word budgets, figure provenance) | pass, 24 figures within budget |
| `npm run check` | 0 errors, 0 warnings |
| `npm run test` | 556 passed (one added: the offline sentence) |
| `npm run test:e2e` (Playwright, axe on every journey) | 46 passed |
| `npm run test:e2e:sw` (offline service worker) | 1 passed |
| Impeccable detector over `web/src` | no findings |
| Impeccable audit, five dimensions | 19/20, up from 15/20 on 14 September |

#### Reflow: three routes scrolled sideways at 320px

320 CSS pixels is the width WCAG 2.2 SC 1.4.10 measures reflow at, and what
400% zoom leaves of a 1280px window. It had never been tested. Every route
walked at 320, 390, 720 and 1440px, counting elements whose right edge passes
the document's client width and that sit inside no scroll container:

| Route | before | after |
|---|---|---|
| Overview, Chronology, Words in context, Actors, Concordance, Reader | document 367px wide in a 320px window | none |
| Usage | document 454px wide | none |
| Semantic map, Methods | none | none |

Three causes. The reading set's three cells could not fit one line and now turn
into a column below 30rem, each name opposite its count. A `<select>` in a
figure's control bar was as wide as its longest option and the bar could not
shrink it. The controlled referent list on Usage carried a `table-scroll` class
that no rule in that file defined, so the table pushed the page instead of
scrolling inside its own box; it now scrolls, and is focusable from the
keyboard like the three tables that already did.

#### Forced colours: the state marks were invisible

A forced-colour display (Windows High Contrast and its kin) replaces every
authored colour and paints no `box-shadow` at all. The Programme Grid draws
seven state marks as inset shadows, so in that mode the current section, the
current contents entry, the pressed cell of a segmented group, the chosen
reading set, the chosen delegation, a marked word's register, the reader's own
query hit and a contested reading all simply disappeared. Each now has a twin
declared under `@media (forced-colors: active)`: an underline, a border, or the
system's own `Highlight`/`HighlightText` pair. The unit field's counted squares
and their key, which were a background and would have flattened to an empty
grid, fill with `CanvasText`.

Nothing opts out with `forced-color-adjust`, the figures included. A reader who
asked the system for two colours is not answered with six; the registers
survive as the word, its title and the table under each figure, and a chart
series survives as its dash, which is geometry rather than colour. `DESIGN.md`
records this as the Two Colours Rule and the Shadow Has A Twin Rule.

#### A dead connection now says so

`data.ts` turned an HTTP status into a sentence a reader could act on, but a
rejected fetch — offline, a dropped connection, a file the service worker never
cached — went to the page as the browser's own "Failed to fetch", which names
neither the problem nor the recovery. Three views print that string to the
reader. There is now one exported sentence for it, distinct from the status
sentence because the recoveries differ: a 404 says the file is not in this
release, this says the file is probably there and we could not reach it. The
semantic map, which fetches its 8.7 MB artefact outside that cache, uses the
same sentence rather than a second wording of the same failure.

#### The Actors route no longer pays for a map it may never reach

MapLibre was imported when the page mounted, for a plate that is the third on
the route and roughly 3,000px below the fold. It now arrives when its plate
does, watched by an intersection observer with a passive scroll listener beside
it — the observer for content that shifts, the listener for the reader who
jumps straight past on a deep link, where the observer's ratio never leaves
zero and no second callback is delivered.

Measured on the same Playwright profile as `web/scripts/profile-payload.mjs`
(Chromium, service workers blocked, cache disabled, 1440x1000, unthrottled),
on two builds differing only in `CountryMap.svelte`:

| /actors, at rest before the map plate is reached | before | after |
|---|---|---|
| Transfer, total | 600.5 kB | 201.2 kB |
| Transfer, script | 480.0 kB | 90.9 kB |
| Transfer, stylesheet | 20.3 kB | 10.1 kB |
| Requests | 39 | 32 |

On the 1.6 Mbps profile the same script uses, the 399 kB that no longer arrives
is about two seconds of transfer. Reaching the map costs it back, and only
then. Overview LCP (232ms to 184ms) and the concordance filter interaction
(70/50/50ms to 81/49/50ms) are unchanged within run-to-run noise, as expected:
nothing on those paths was touched.

The e2e spec that asserts the actor table survives a failed basemap now scrolls
to the map plate before asserting, because that is what a reader does and
because without it the blocked basemap is never requested. No assertion was
removed.

#### What the re-run critiques found, and what was repaired

Phase 6.6 re-ran the three 14 September critiques as isolated dual-agent passes.
The design-specificity verdict moved from "the scaffold is interchangeable" to
**partly grounded** on all three. Scores: Overview 25/36 → 26/36, Chronology
27/40 → 28/40, Concordance 25/40 → 22/40 (the Concordance fell: Phases 3 and 4
delivered width and identity, and this route's losses are in control surface and
browser history, which neither phase touched). Full records are under
`.impeccable/critique/`.

They found defects the five-dimension audit did not. Six were repaired here,
each confirmed by measurement before and after:

- **A false number on 9,464 pages.** Every speech in the corpus carries
  `language: "Unknown"` — 9,634 sampled across 526 meetings, one distinct value.
  The Reader read that as "a language, and not English", so the apparatus
  published "N speeches carry a non-English language label" with N as the whole
  meeting, and every speaker line printed "· spoke in Unknown". A sentinel is an
  absent value wearing a name; it is now treated as absent, by a predicate in
  `$lib/format.ts` shared by the two sentences that read the field, with seven
  unit tests. No copy was rewritten — the conditional clause simply stops firing.
  It survived because the e2e fixture carries one speech labelled `French`, so
  the suite exercises the real-language path and never the sentinel.
- **Two contrast failures.** The `<mark>` in the standfirst measured 4.14:1 in
  the dark theme: the ochre's budget is written against `--ink` and the mark
  inherited `--ink-2` from the prose around it. It now takes ink, as the budget
  always assumed; all marks measure 6.45:1. And the concordance's query-hit rule
  — the only code the reader's own search term carries — was `--blue-flag` at
  3.14:1 on paper and 2.80:1 on the zebra row, under the 3:1 floor for a
  non-text indicator, and doubled as the focus-ring colour. It is now `--blue`
  at 7.0:1; the ring keeps the flag to itself.
- **Off-palette colour inside every Chronology SVG download.** The Wilson
  interval bands set `lineStyle: { opacity: 0 }` with no colour, so ECharts
  assigned its stock palette: `#5070dd`, `#b6d634`, `#505372`, `#ff994d`,
  invisible at zero opacity but present in the file, in figures governed by
  "blue is never a datum". The bands now carry their own colour.
- **Two axis overrides that dropped the design system.** Adding a percentage
  formatter by replacing the whole `axisLabel` object also discarded the
  system's quiet ink and its font family, so the numbers a reader takes off
  those axes were set in faint ink in ECharts' default face. The formatter is
  now added to the system's object rather than instead of it.
- **A deep link landing behind its own toolbar.** At 390px the Reader's sticky
  toolbar is 400px tall — 51% of the window — and a link to a specific
  occurrence parked the marked word 7.4px behind it. The programme allows two
  sticky bands, the masthead and the contents; this was a third. Below 48rem it
  now scrolls away with the page, and the measurement that publishes its height
  reports zero when it is not stuck. Re-measured: clear at 390 and at 1440.
- **Download formats offered for a figure that does not exist.** The Chronology's
  last plate arrives empty by default while CSV, SVG and PNG were all enabled;
  the image formats failed into "The figure is still loading", blaming a load
  for a state the reader chose. The buttons now ask whether there is a drawing,
  not whether an accessor was supplied.

One claim was **refuted** and no change was made: the Overview's year drill was
reported to have no pointer affordance. A control run with the proposed fix
removed measured `cursor: pointer` on hover regardless — ECharts' default was
already right, and the original reading came from unhovered shapes. The rest of
that finding stands (no hover emphasis, no focus target, no keyboard route).

**A caveat on every "detector clean" line in this record.** The Impeccable
detector routes any file outside `.html`/`.htm` to a text-only path that runs a
subset of its rules. Probed with identical content: as `.svelte`, one finding;
as `.html`, four. An empty scan of `web/src` therefore means no findings from
the rules that survive the text path, not a clean markup audit. The contrast and
target measurements it would have missed were taken in the browser instead.

### The calendar, 19 September 2026

The P0 and one P1 from the re-run critiques, both in the month-by-year grid on
the Chronology.

**The drawing is now built to the width it is given.** The grid was drawn at a
fixed 1,220 user units and left to a `viewBox` to fit whatever column it landed
in. On a desk that scaled up. On a phone it scaled to 342px — a factor of 0.28 —
and took every label with it: the year, the month initial and the key rendered
at **2.52 CSS pixels**, and a cell at 26.9 by 4.5. The figure was not small
there, it was unreadable, and the only legible form of it was a table inside a
closed disclosure that does not say so.

The cell width now follows the column instead of the column following the cell,
so the scale stays at 1 and the type can be stated in the size it is read at.
Measured after the change, with the label size raised from 9 to the 12px the
rest of the site's chart labels use:

| Viewport | Drawn scale | Label, as rendered | Cell |
|---|---|---|---|
| 320px | 1.02 | 12.3px (was 2.1) | 17.4 × 16.4 |
| 390px | 1.01 | 12.1px (was 2.5) | 23.3 × 16.2 |
| 768px | 1.01 | 12.1px (was 5.0) | 54.3 × 16.1 |
| 1440px | 1.13 | 13.5px (was 10.0) | 108.3 × 18.0 |

No two labels overlap at any of those widths, and no route gains a horizontal
scrollbar.

**A second encoding changed, and a reader of an older export should know.** The
grid drew two different refusals with one hatch: a month whose rate is withheld
under the 125-speech minimum, and a month in which the Council held no speeches
at all. Its key counted only the first. Checked against
`series/monthly.json`: of 948 months, **475 are drawn, 387 withheld and 86 held
no speeches** — so 86 hatched squares were never counted by the key that
explains the hatch, and the two facts were indistinguishable in the figure even
though the corpus, the tooltip and the table had always told them apart.

A month with no sitting is now an empty cell carrying a small mark at its
centre, and the key names both refusals: "no rate (387)" and "no sitting (86)".
The mark rather than a tint because the two things it must not be confused with
are a hatched cell and a pale drawn cell, and because a mark survives greyscale
and print. Re-measured: 387 hatched cells against a key reading 387, and 86
marked cells against a key reading 86. The visible consequence is that the
months in 2020 and 2021 when the Council did not sit now read as such instead of
as months whose rate was withheld.

`$lib/heatmap.ts` carried a docblock asserting that the no-sitting state was
"unreachable today" in this corpus. It was wrong, and it is corrected: that
claim is why one hatch stood for two facts.

**One sentence of copy is now incomplete and was not touched.** The plate's note
reads "A hatched square has no rate; it is not a zero." That is still true and no
longer complete, because there is a second refusal on the figure. It is the
author's to extend.

### Evidence from the flagship plate, 19 September 2026

The Chronology's word-list chart offers a passage on a click: select a point and
the concordance opens on that term in that year. Its own data table rendered
those numbers as plain text, so the click was the only way to them — on a page
where the grid, the pooled months and the split all carry links in their tables.
The plate a reader arrives at was the one whose evidence a keyboard could not
reach.

Every plotted value is now a link to the same destination the click reaches,
built from the same two facts. Measured: 316 links at the default four terms,
each of the form `concordance?term=<term>&from=<year>&to=<year>`, identical to
what `drillChronology` produces; inert while the disclosure is closed, so the
page's tab-stop count is unchanged; and reached by focus and Enter the link
lands on the filtered concordance with its lines drawn.

**A gap this turned up, and what closing it found.** No Playwright journey
covered the Chronology, because the route answered 500 under the fixture set:
`series/quarterly.json`, `series/monthly.json` and `series/breakdowns.json` were
absent from `web/e2e/fixtures/`. The densest page on the site — six plates, the
calendar, the change-point test — had no browser coverage at all.

The three fixtures are now committed, and building them turned up the reason the
route was failing, which was not the missing files alone. The page opens on four
named terms, and the fixture lexicon carries one. The **chart** had always
filtered its selection on three conditions — selected, present in the artefact,
drawable in the chosen unit — but the **table** filtered on two, because
`unavailable` answers "can this unit show the term" and never the prior question
of whether the payload carries it at all. An absent term therefore reached
`allMeasures[name][unit]` on an undefined measure and took the whole route down:
no figures, no apparatus, no table, and nothing on the page to say what had
happened. The guard is now derived once and both readers use it, so a release
whose lexicon drops one of the four opening terms loses a line rather than a
page.

The fixtures carry all three states the calendar can draw — 25 months divided
by, 8 too thin to divide by, 3 the Council did not sit in — because a fixture
holding only one cannot catch the day two of them merge. Five journeys now cover
the route: that it draws its six plates and passes axe, that a term the artefact
does not carry is dropped rather than fatal, that every plotted value opens its
passages and can be reached by keyboard, that the hatch marks exactly what the
key counts, and that no label on the calendar falls below 10 CSS pixels at
390px. The suite goes from 46 journeys to 51.

#### What was left open, and why

Written before the calendar repair recorded above under "The calendar, 19
September 2026": the two calendar items in this list (legibility at 390px and
the single hatch for two refusals) were fixed that day.

- A marked word's *register* is still told only by the hue of its underline.
  The key above the record names each register beside its swatch, so the
  information is on the page, but for one mark in a speech the hue is the only
  code. Giving the underline a second code — a stroke pattern per register, the
  way the Chronology's lines already cross hue with dash — is a decision about
  the record's texture, and was not made under a hardening pass.
- The Reader's "Back to the concordance" still discards the query.
- The reading set is still shown on the Concordance, where the page states it
  governs nothing.
- The calendar heatmap is illegible at 390px: the SVG scales a 1220-unit
  viewBox to 342px, so 9px labels render at 2.52 CSS px. The readable form, the
  table beneath it, is closed and its summary does not say so.
- Within a register shelf the Chronology's lines are told apart by lightness at
  1.56–2.69:1, under the 3:1 floor, and above eight series the end labels give
  way to a legend.
- The calendar's hatch draws "withheld under the minimum" and "the Council held
  no speeches" identically, and its key counts 387 of the 473 hatched cells.
- The concordance promises 150 characters of context and draws 87–90 at 1440 and
  20 at 390, and says the search is confined to what is displayed when it is
  not. Copy, so the author's.
- Back does not undo a filter on the concordance: nine narrowings use
  `replaceState` while the reading set uses `goto`.
- `.impeccable/config.json` carries a stale `ignoreValues` entry for rule
  `side-tab` on the Chronology, whose stated reason — a 3px left border — no
  longer exists in that file.
- `.impeccable/config.json` records no `buildPath`. The roadmap's log settles
  it in words (code-led, because this harness has no image generation); the key
  is unset, so the drift report will keep raising it until someone writes
  `"buildPath": "code"`.

## Appendix: the retired corpus

> **Corpus migration, 3 September 2026.** The canonical input is now
> Sakamoto–Matsuoka v5 (1946–2024). The records below were made on the
> Schoenfeld 1992–2023 corpus and are historical: their counts (for example
> 6,092 occurrences of `genocid*` in 3,273 speeches) and identifiers (for example
> `UNSC_2022_SPV.9062_spch0012`) are not current. Current invariants are
> documented in [CORPUS.md](CORPUS.md) and in the manifests of steps 01–03.

They are kept for three reasons: the rules they introduced still govern the
pipeline; the open checks they record may still apply to the same records in the
new corpus; and their evidence and OCR resolutions are what a reader needs to
check a reading against the original PDF.

### The register's status notes before the migration

The corpus is OCR-derived from two-column `S/PV.*` verbatim records. This register keeps
approximations, human-review tasks and resolved discrepancies visible instead of silently
absorbing them into the pipeline.

Status: 11 August 2026 — every count below re-checked against the current artefacts on that
date; the open human checks are unchanged, because none of them is work a re-run can do.
“Mechanically reconciled” means code and source metadata agree; it does not mean a person
has inspected the original PDF. Amended 28 August 2026: checks 6 and 7 added for Phase L
(the genocide gold sample and the model-run register), and check 2 updated for the seeded
referent list. Amended 30 August 2026: the first two model runs registered in §7. Amended 1 September 2026: lexicon v3 registered below, with
the two counting corrections it carries and the re-count it still owes. Amended 2 September
2026: the rate change-point test's meeting-block null and the Wilson intervals registered
below, with the re-calibration they owe; and, the same day, the lexical tables' floor,
effect ranking and dispersion, with the re-run and the lemma layer they owe. Amended 2
September 2026, later: the corpus run landed with the merge (deploy run 59 ran every step
through `15_usage.py` before `export_web.py` refused a hand-edited contract, corrected in
PR #6; run 61, on the push that followed, published the result); the re-count, the
re-calibration and the vocabulary
counts below are read from that run's console output, and what a log cannot show is left
open. Amended 2 September 2026, later still: lexicon v4 and the word denominator
registered below. Their effect is measured on the corpus rather than owed — both were
applied to `speeches_norm.parquet` read-only before the change was committed — and what
remains owed is the pipeline run that puts those numbers into the artefacts. The headline
figure is a derived measure, `genocide` minus `genocidaires`, rather than a narrowed
pattern: `genocide` itself is untouched at v4, so the gold sample and the four committed
model runs stay valid and 15 goes on aggregating them. Amended the same day: the
grammatical frames of the node registered below, read from a run of `17_frames.py` over
the corpus, with the human reading of the codebook left open.

### Model runs on the retired corpus

Every run of `scripts/14_llm_annotate.py` (and of the retired hosted-provider
counter-instrument, removed with the corpus migration) is committed under
[`model_annotations/genocide/runs/`](../model_annotations/genocide/) with its manifest —
model id, prompt version and hash, coverage, parse failures, invalid evidence quotes and
token usage — and the run the dashboard reads is named in `current_run.txt` as a reviewed
diff. Register of runs:

| Run | Model | Prompt | Coverage | Parse failures | Evidence invalid |
|---|---|---|---|---:|---:|
| `2026-08-30-luna-pilot` | `gpt-5.6-luna`, effort high | v1 `a44fdbb59321` | 50 speeches, 91 of 91 pilot occurrences | 0 | 0 |
| `2026-08-30-luna-v1` | `gpt-5.6-luna`, effort high | v1 `a44fdbb59321` | 6,092 of 6,092 occurrences, 3,273 of 3,273 speeches | 0 | 15 |
| `2026-08-31-gemini-pilot` | `gemini-3.7-flash`, thinking high | v1 `a44fdbb59321` | 50 speeches, 91 of 91 pilot occurrences | 0 | 0 |
| `2026-08-31-gemini-v1` | `gemini-3.7-flash`, thinking high | v1 `a44fdbb59321` | 6,092 of 6,092 occurrences, 3,273 of 3,273 speeches | 0 | 3 |

`2026-08-30-luna-v1` is the run `current_run.txt` publishes. Its 15 unlocated evidence
quotes (0.25%) are flagged `evidence_valid=false` in the run and excluded from every
discourse figure; nothing was repaired. The pilot covers the first 50 genocide-bearing
speeches in corpus order and is kept for comparison, not published.

**The eighteen unlocated quotes, read one by one (2 September 2026).** Ten of them are not
fabrications and the locator now finds them: six carry a quotation mark the model put in
front of a verbatim span the record does not have there, two straddle a word the record's
OCR hyphenates across a line break (`Secretary- General's`), and two differ from the record
in the case of one letter, where a mid-sentence clause was presented as a sentence. A third
locating pass folds NFKC, the record's curly quotes and dashes, that hyphenation and case,
and strips the model's own wrapping marks off the quote alone; on the two committed runs it
recovers eight of Luna's fifteen and two of Gemini's three, moves no other row's offsets,
and flags what it placed as `evidence_relocated`. The remaining eight stay unplaced and
should: three are false positives answered with the literal string `not_applicable`, one is
a quote found in a different sentence of the same speech, and four are passages the model
paraphrased or spliced.

**Neither committed run carries the flag or the recovery.** A run is written once and read
back as it was; `lib.llm.validate_row` holds new runs to both rules and reads these two
under `appending=False`, because refusing to aggregate them would delete the evidence
rather than improve it. The published `evidence_invalid` figures of 15 and 3 are therefore
what the locator of 30 August found, and the ten recoveries arrive with the next run. The
same applies to the three false positives whose evidence quote is the string
`not_applicable`: the codebook always required a span for a false positive, the prompt's
cascade invited a model to skip it, and it is now refused at the write seam alone.

`2026-08-31-gemini-pilot` is the counter-instrument's pilot over that same first 50
speeches, so the two pilots enumerate one population: all 91 occurrence ids join, and
every one of the 91 evidence quotes was located as an exact substring of its speech.
Per-field observed agreement against `2026-08-30-luna-pilot` is verdict 91/91,
quotation 86/91, referent 86/91, stance 81/91, function 69/91 by set equality. This is
stability across instruments and not accuracy; the gold sample remains the only
calibration. No Gemini run is published.

`2026-08-31-gemini-v1` is the counter-instrument over the whole corpus. It annotates the
same 6,092 occurrences as `2026-08-30-luna-v1` — every occurrence id is present in both
runs and in neither alone — with the byte-identical prompt, so the two are comparable
rather than merely similar. Three evidence quotes could not be located (0.05%, against
luna's 15) and are flagged rather than repaired. One speech, `UNSC_2022_SPV.9062_spch0012`,
was first refused for `MAX_TOKENS` and succeeded on a live retry; `failures.jsonl` keeps
that record.

**Its manifest was recounted on 2 September 2026** by `tools/recount_run.py`, from the raw
job outputs the run left in `data/interim/llm_raw/` (not committed, and named in the
manifest's own `recount` block). The counters it was written by added what each pass
*intended* to ask rather than what it sent, and counted every answer a `--poll`
re-downloaded:

| Figure | As written | Recounted |
|---|---:|---:|
| requests submitted / sent | 7,966 | 3,274 |
| requests returned | 4,474 | 3,273 |
| input tokens | 19,104,227 | 13,856,820 |
| output tokens | 1,298,193 | 935,939 |
| thinking tokens | 9,682,944 | 7,247,728 |

The eleven job output files hold 3,273 lines and 3,273 distinct speech keys between them —
exactly one request per speech in the documented population — plus the one live retry, so
`sent: 3274` is what the raw record evidences. **What is unrecoverable**: the per-pass
history. A pass whose first chunk the batch quota refused created no job and left no file,
and a live call that failed left no line; the manifest's 7,966 decomposes as 3,273 + 2,473
+ 1,673 + 473 over four batch passes plus 74 more from one or two live passes of which one
call is evidenced. The `recount` block says so rather than reconstructing it, and `sent` is
a floor. `2026-08-31-gemini-pilot` was recounted the same way and its figures were already
right. **Neither Luna run can be recounted**: their raw directories are gone, so their
manifests keep the old `submitted` key and `15_usage.py` reads either, publishing
`requests_recounted` so the view can say which.

**`cost_usd` is still null in all four manifests, and is owed.** Both APIs report tokens
and neither reports a price. Nothing in this repository records a rate: the roadmap's
"~$12" and "half price in Batch" are prose, and a figure computed here from a pricing page
would be a number in a research manifest that nothing in the repository produced. Recording
the price table — the URL, the date it was read, the input, output and thinking rates, the
batch discount — and computing the figure from the recounted token totals above is a
checkable half-hour that needs the author to read those rates off the two providers' pages.

Observed agreement between the two runs, over all 6,092 occurrences:

| Field | Agreement | Cohen's kappa | PABAK | Same model, twice (Luna / Gemini) |
|---|---:|---:|---:|---:|
| `verdict` | 99.9% | withheld | 0.999 | 98.9% / 100% |
| `quotation` | 90.2% | 0.615 | 0.878 | 96.7% / 98.9% |
| `referent` | 87.6% | 0.853 | 0.872 | 94.5% / 98.9% |
| `stance` | 81.2% | 0.688 | 0.781 | 94.5% / 98.9% |
| `function` (set equality) | 69.9% | α (MASI) 0.697 | — | Jaccard 0.886 / 0.969 |

3,068 occurrences (50.4%) are contested on at least one field. **`verdict`'s kappa is
withheld and not published as 0.000.** Both instruments call all but six of 6,092
occurrences a true positive; chance agreement under those marginals is 0.998, and dividing
99.9% agreement by the 0.2% left over produces a number that reads as failure about the
most stable field in the run. The rule is a floor of one per cent on the smaller rater's
non-modal mass, which catches `verdict` in both runs and `confidence` from Gemini's side
(99.06% `high`), and which the three informative fields clear by an order of magnitude.
PABAK — kappa's formula against a uniform chance over the codebook's own category counts —
is published in its place.

**The last column is the noise floor**, and the middle two cannot be read without it. It is
each model against another run of *itself* with the byte-identical prompt, over the 91
pilot occurrences: Luna writes all five fields identically on 69 of 91 and Gemini on 83, so
about a quarter of Luna's own labels move between two calls of one instrument. A
cross-model disagreement of a fifth is to be read against that and not against zero.

**Per referent, how far a label survives a second instrument.** Below 0.8 the `/usage`
diffusion figure withholds the chronology, because a first assertion is then a property of
which model was asked: `unclear` 0.08, `hypothetical_future` 0.40, `drc_great_lakes` 0.61,
`other` 0.72, `gaza` 0.75, `genocide_convention_law` 0.77. Sixteen further referents carry
fewer than twenty occurrences in the published run and are counted rather than rated.
`attributes_or_reports` and the `attributed_or_reported` quotation label are marked
instrument-dependent wherever they appear.

The whole table measures stability across two instruments and never accuracy. Both models
can be confidently wrong together, and the human gold sample — still 0 of 688 coded —
remains the only calibration either run has.

#### Referent list v2, and what it would absorb

Both runs were coded against referent list v1. The list moved to v2 on 2 September 2026, and
the figures below say what that version would take from the two runs' residue if the same
evidence were coded again. They are a projection over `proposed_referent`, not a re-coding:
nothing in either committed run was rewritten, and no run has yet been made against v2.

641 rows across the two runs carry `referent: other` with a `proposed_referent` — 346 Luna,
295 Gemini, 330 distinct strings. Clustered by the string the model wrote:

| New referent | Luna | Gemini | Both |
|---|---:|---:|---:|
| `israel_palestine` | 102 | 133 | 235 |
| `isil_iraq_syria` | 68 | 3 | 71 |
| `syria` | 21 | 18 | 39 |
| `croatia_yugoslav_wars` | 17 | 15 | 32 |
| `bangladesh` | 14 | 14 | 28 |
| `abkhazia_south_ossetia` | 13 | 13 | 26 |
| `afghanistan_hazara` | 8 | 8 | 16 |
| `khojaly` | 3 | 6 | 9 |
| `india_muslims` | 2 | 7 | 9 |
| `holodomor` | 4 | 4 | 8 |
| `apartheid_south_africa` | 4 | 4 | 8 |
| `crimean_tatars` | 3 | 4 | 7 |
| `gaza`, already on the list | 4 | 1 | 5 |
| **taken by a referent** | **263** | **230** | **493** |
| compounds, coded as the first case named | 22 | 22 | 44 |
| still `other` | 61 | 43 | 104 |

v2 takes 76.0% of Luna's `other` rows and 78.0% of Gemini's, 76.9% across both; with the
compound rule, 83.8% of the bucket leaves `other` for a controlled identifier.

The `isil_iraq_syria` column is the most informative and the least symmetric. Luna files 68
non-Yazidi ISIL proposals under `other`; Gemini files 3, and instead extends `isil_yazidi`
to cover them — 259 rows against Luna's 184. The gap is the same one seen from two sides,
and the new referent closes it in both directions.

**Pre-onset rows.** 46 assignments across the two runs place a referent on a speech earlier
than the referent's `years`: Luna's 32 `gaza` rows before 2023 (17 in the January 2009
debate, 10 in 2014, 2 in 2010, 2 in 2021, 1 in 2008), 12 `nagorno_karabakh` rows before 2020
(6 per run), and 2 Luna `ukraine_2022` rows in 2014. Under v2, `israel_palestine` takes all
32 of the Gaza rows, and the other 14 are resolved by correcting two documentation ranges
rather than by adding anything: the Nagorno-Karabakh conflict is dated from 1988 rather than
2020, and `ukraine` from 2014 rather than 2022, both of which the evidence quotes support —
the pre-2020 Nagorno-Karabakh rows are Azerbaijan's standing statement about the conflict as
a whole, and the two Ukraine rows are the Duma's 2014 accusation over Donbas. v2 therefore
leaves no pre-onset assignment possible on the same evidence.

**What v2 costs.** The rendered table grows from about 4,200 characters to 6,705, and it is
the fixed prefix of every request: at roughly four characters to the token that is some 600
more input tokens on each of 3,273 requests, about 2M per run, against Luna's 13.8M. The
review's recommendation to enable prompt caching (§4.2.8) is worth more after v2 than before
it. 3,934 rows across the two runs carry an identifier v2 renamed — 3,566 `rwanda_1994`, 199
`drc_great_lakes`, 169 `ukraine_2022` — and are read under the successor; the 126
`hypothetical_future` rows keep their own name.

**What v2 refuses.** The United States as perpetrator is proposed 5 times across both runs,
and the five are four different things: 9/11, "United States foreign interventions",
"alleged United States atrocities in listed countries", and the atomic bombings twice.
Native Americans are proposed zero times in either run, and the two `indigenous` proposals
both read *Indigenous peoples of Russia*. Neither is added. The bar every added category
cleared — proposed independently by both instruments, five rows or more, naming a
determinate case — is the bar these fail, and it is more than twice the two occurrences at
which `crime of crimes` was refused as a lexicon term.

Five clusters clear the same bar and are **not** added, because the review's list was
reviewed by both coders as L1 requires and these were not: Ba'athist Iraq outside Anfal
(9 rows, both runs), Côte d'Ivoire's post-electoral crisis (8), Argentina's dictatorship
(7), Libya (7), Yemen (6). They are the first question for the next review of the list.
Two larger residual clusters are refused on the third clause rather than on count: the
Iranian regime and its ideology (13 rows) and "Christians and religious minorities in the
Middle East" (10) name an actor and a theme, not a case.

#### Prompt v2 and annotation schema 3: the pilot, and what it must beat

Prompt v2 and codebook 3 are committed and no run has been made against either. This
section is the plan the author decides on, and everything in it is arithmetic over the four
committed runs — nothing below is a measurement of v2, because no v2 measurement exists.

**What changed, in one paragraph.** `stance` becomes `speaker_position` (asserts, rejects,
conditional, reports_without_position, no_position) and `concrete_case` (yes, no, unclear),
locked at their one shared value. Six fields arrive: `referent_source`, `accused_actor`,
`victim_group`, `own_state_accused`, `salience`, and a required one-sentence `rationale`.
Ten worked examples replace ten invented ones, every one a verbatim passage with its line
id. Three rules are stated that were not: distancing, commemoration, and what
`accountability` requires. The referent list's `years` column is declared documentation in
the prompt itself, and the compound rule arrives from the codebook.

**The ablation.** `--reasoning-effort medium` on both scripts, over the 50-speech pilot set
(91 occurrences), which is the same population the two v1 pilots annotated. Two runs per
model, so each instrument's own retest is measured at v2 as it was at v1. Four runs, about
200 requests.

**What the pilot must beat**, over those 91 occurrences. The left column is measured from
the committed runs and is the floor; the right is the reading that would decide against v2.

| Quantity | v1 figure to beat | Fails if |
|---|---:|---|
| Luna against itself, `speaker_position` | 0.945 (κ 0.885) | below it |
| Luna against itself, `referent` | 0.945 (κ 0.878) | below it |
| Luna against itself, `quotation` | 0.967 (κ 0.888) | below it |
| Gemini against itself, `speaker_position` | 0.989 (κ 0.971) | below it |
| Gemini against itself, `referent` | 0.989 (κ 0.974) | below it |
| Gemini against itself, `quotation` | 0.989 (κ 0.948) | below it |
| The two instruments, `speaker_position` | 0.890 (κ 0.745) | below it |
| The two instruments, `concrete_case` | 0.967 (κ 0.883) | below it |
| The two instruments, `referent` | 0.945 (κ 0.875) | below it |

The two `concrete_case` rows are the only ones whose v1 value is *derived* rather than
recorded: schema 2 had no such field, and `lib.audit.concrete_case_from_v1` reads it off the
recorded stance and referent. That derivation is also the strongest evidence there is that
the split is the right repair, and it is worth stating on its own. Over all 6,092
occurrences the two instruments agree on the derived case decision at 0.951 with κ 0.893,
against 0.812 and κ 0.688 for the v1 field that carried the decision together with the
position. The same two questions, asked apart, are far more stable than asked together. If
a v2 run does not clear 0.951 corpus-wide on a field the models are now asked directly, the
prompt has made a decision harder that the data says is easy, and that is a reason to stop.

**Three constructions the prompt now rules on**, and what each would show. They are
diagnostic rather than pass/fail: the pilot set is 91 occurrences and holds too few of any
of them to test.

- *Distancing*. 78 occurrences corpus-wide (`lib.node_frames`), and the two instruments part
  on them: 33 of Luna's are `attributes_or_reports` against 27 of Gemini's
  `rejects_or_denies`. v2's rule turns on what the hedge scopes over. A full v2 run should
  put most of the 78 in `rejects` in both instruments, and the *alleged genocide financier*
  family in `asserts` in both.
- *Commemoration*. Both runs already code 98% as assertions with no instruction to. v2 says
  so. The number should not move; if it does, the instruction has changed something it was
  meant to record.
- *The title*. Both runs read the Special Adviser's post as a non-case mention in 176 of 176
  occurrences. Under v2 those are `concrete_case: no`, `no_position`, referent
  `institutional_mandate`. Any drift here is the rule failing to say what the models were
  already doing.

**Tokens, and the one input that is missing.** The four committed runs report, from the
providers' own counters:

| Run | Effort | Requests | Input | Output | Thinking |
|---|---|---:|---:|---:|---:|
| `2026-08-30-luna-pilot` | high | 50 | 218,877 | 40,867 | 31,521 |
| `2026-08-30-luna-v1` | high | 3,273 | 13,849,736 | 3,514,395 | 2,927,105 |
| `2026-08-31-gemini-pilot` | high | 50 | 216,809 | 14,168 | 106,461 |
| `2026-08-31-gemini-v1` | high | 3,274 | 13,856,820 | 935,939 | 7,247,728 |

OpenAI's `output_tokens` includes its reasoning tokens; Gemini reports `thoughtsTokenCount`
beside `candidatesTokenCount`, so a Gemini run's billed output is the two added — 8,183,667
for the full run against Luna's 3,514,395.

The v2 prefix is larger, and that is the number the caching decision turns on. Rendered with
the v2 referent table, v1's system message is 13,593 characters and v2's is 30,821 — about
3,400 and 7,700 tokens at four characters to the token. Sent 3,273 times uncached, the fixed
prefix alone goes from about 9.1M input tokens (which is what the review measured inside
Luna's 13.8M) to about 25.2M, and a full v2 run's input would be roughly 30M against 13.8M:
2.2 times the v1 bill before a single new output token. Cached, the prefix is billed once at
full rate and thereafter at the cached rate, and a run whose prefix is cached is *cheaper in
input than the v1 run was* despite a prompt nearly three times as long. Prompt caching is
therefore not an optimisation for v2; it is the condition on which v2 is affordable, and the
pilot's first job is to show `cached_tokens` is not zero.

Output should rise by roughly the rationale and the five new closed fields — order 50–60
tokens an occurrence, against Luna's 449 and Gemini's 1,325 at high effort — and medium
effort is the ablation that might return more than that.

**No cost is stated here, and the reason is unchanged**: nothing in this repository records
a rate. `cost_usd` is null in all four manifests, the roadmap's "~$12" and "half price in
Batch" are prose, and a figure computed here from a pricing page would be a number in a
research artefact that nothing in the repository produced. The token counts above are the
whole of what can be said without the author reading the two providers' rates off their own
pages and recording the price table — URL, date read, input, output, thinking, cached and
batch rates — beside the runs. Given that table, the arithmetic is one multiplication.

**The gate.** The pilot needs the author's decision and the author's money; nothing in the
repository can make it. Until it is run, prompt v2 is a committed instrument that has never
been used, and every figure on `/usage` is a v1 figure.

### Lexicon v2 replaces reconnaissance counts

The earlier prose treated a mixture of primary phrases, acronyms and buggy singular/plural
patterns as one comparable set. Lexicon v2 fixes `atrocity/atrocities` and `mass
atrocity/atrocities`, declares examples and candidate literals, and treats the generated
concordance as the count authority. Current exact counts are:

| Term | Speeches | Occurrences |
|---|---:|---:|
| `genocide` | 3,273 | 6,092 |
| `war_crimes` | 4,326 | 6,241 |
| `crimes_against_humanity` | 3,465 | 4,136 |
| `atrocity` | 4,244 | 6,120 |
| `mass_atrocity` | 573 | 733 |
| `responsibility_to_protect` | 1,144 | 1,577 |
| `icc` | 4,057 | 11,739 |

`scripts/08_kwic.py` independently fails unless every one of the 22 term files reproduces
the occurrence count in `speeches_flagged.parquet`; all 22 currently agree. Differences
from old narrative counts are documented changes, not silently forced “reproductions.”

### Lexicon v3 corrects the fast path and the roll-ups

Lexicon v3 (1 September 2026) changes **no pattern**. Two corrections to how the patterns
are applied move counts, and the table above is the v2 reading they are to be compared
against:

- **A phrase broken across a line was never counted.** `Term.count` runs a pattern only on
  speeches containing one of its literal `prefilters`. The v2 literals for multi-word terms
  carried a space (`war crime`, `mass atroc`, `responsibility to protect`, `genocide
  convention`, `prevention of genocide`, `early warning`, `never again`, `international
  criminal court`), which a record's hard line break defeats while the pattern's `\s+` does
  not, so such occurrences were dropped before the regex ran. v3 makes every prefilter a
  whitespace-free literal contained in every string its pattern can match, the loader
  refuses a literal with whitespace, and `tests/test_config.py` checks the fast path
  against the bare regex over wrapped and indented examples. `08_kwic.py`'s reconciliation
  could not catch this: it compares two outputs of the same filter.
- **A nested term was counted twice in its register.** `mass_atrocity` is declared nested
  under `atrocity` and both are register `legal`, so every *mass atrocity* added two to
  `n_register_legal`, the count behind the legal register's occurrence series and token
  rate; `n_lexicon_total` double-counted all four nested pairs. v3 sums a roll-up over
  `lexicon.summable`, which drops a term whose declared parent is in the same sum. The
  `has_` flags, and so every speech rate, are unchanged. Two alternatives inside nested
  patterns (`convention on the prevention and punishment`, `special adviser on the
  prevention`) do not sit inside a parent match, so the roll-ups now understate those few
  mentions rather than inflating them; the direction is chosen, and recorded in the
  helper's docstring.

Every term carries `pattern_since: 2`, the version in which its pattern last changed.
`scripts/15_usage.py` and the annotation merge in `lib/audit.py` read a committed run's or a
coded row's `lexicon_version` against that field rather than against the lexicon's version,
so the gold sample and the two model runs registered in §7, made against v2, remain valid:
`genocide` enumerates exactly the occurrences it did (its pattern `\bgenocid\w*` and
literal `genocid` are untouched), and its row in the table above must not move. The claim
is held honest by `config/lexicon.lock.json`, which records each pattern's SHA-256 beside
its `pattern_since`: `lexicon.load()` refuses a pattern edited without its bump, so the
forgetting fails at 03 and in CI rather than validating artefacts cut from a regex the file
no longer holds. `python tools/lock_lexicon.py` rewrites the lock.

**Re-count under v3, recorded 2 September 2026** from the console output of
`03_lexicon.py` on the corpus (deploy run 59, the first run of the merged tree).
`genocide` holds at 3,273 / 6,092. The seven terms of the v2 table, and the three others
the prefilter fix reaches:

| Term | v2 speeches / occurrences | v3 speeches / occurrences | Change |
|---|---:|---:|---|
| `genocide` | 3,273 / 6,092 | 3,273 / 6,092 | none |
| `war_crimes` | 4,326 / 6,241 | 4,664 / 6,588 | +338 / +347, the prefilter |
| `crimes_against_humanity` | 3,465 / 4,136 | 3,465 / 4,136 | none |
| `atrocity` | 4,244 / 6,120 | 4,244 / 6,120 | none |
| `mass_atrocity` | 573 / 733 | 624 / 784 | +51 / +51, the prefilter |
| `responsibility_to_protect` | 1,144 / 1,577 | 1,353 / 1,795 | +209 / +218, the prefilter |
| `icc` | 4,057 / 11,739 | 4,766 / 12,476 | +709 / +737, the prefilter |
| `never_again` | 287 / 320 | 305 / 338 | +18 / +18, the prefilter |
| `genocide_convention` | 92 / 110 | 135 / 153 | +43 / +43, the prefilter |
| `ethnic_cleansing` | 1,229 / 1,705 | 1,229 / 1,705 | none |

Every term whose v2 prefilter carried a space moved, and no other term did. Three of them
(`war_crimes`, `never_again`, `genocide_convention`) now reproduce the reconnaissance
figures of `docs/CORPUS.md` §8 exactly, which were measured over the raw texts with no
prefilter at all: 03 reports 9 of its 14 documented terms reproduced, where the v2 table
gives 6, and the five that still differ (`icc`, `atrocity`, `responsibility_to_protect`,
`mass_atrocity`, `holocaust`) differ because v2 changed what those patterns mean, as
recorded above. The `n_register_legal` delta nets −343 occurrences: −733 from no longer
counting `mass_atrocity` on top of `atrocity` (the v3 count the de-duplication removes is
784, which already holds the +51), +347 `war_crimes` and +43 `genocide_convention` from
the prefilter. The `has_` unions (atrocity core, active lexicon) move with `war_crimes`,
`mass_atrocity`, `responsibility_to_protect` and `icc`; 03 does not print them, and
`docs/CORPUS.md` §8 marks the two it quotes as v2 readings until they are read from the
artefact.

### The denominator of a token rate is words, counted once

Registered 2 September 2026 (review §3.3; item 9 of its prioritised plan). Every
"per 100,000 words" figure divided a body-only regex count by the codebook's `tokens`
column, which is quanteda's count over the *full* text with punctuation and numbers in
it. Measured on `speeches_norm.parquet`: **66,392,703 codebook tokens against 58,904,180
words**, the words counted with the `lib/lexical.py::TOKEN_RE` the keyness tables and the
collocate windows already use. The word count is 88.72% of the token count, so every rate
published before this date sat **11.28% below** the label it carried, and correcting it
multiplies every token rate by **1.1271**.

Of the two remedies the review named — count words once, or relabel the unit "tokens
(codebook)" — this is the first. The numerator is a count of words in speech bodies and
the language page already reports its own universe in these units; relabelling would have
left a rate whose halves were counted by two rules over two texts. `02_normalise.py` now
writes a `words` column and asserts its total against `lib/paths.py::EXPECTED_WORDS`, as
01 asserts the codebook's token sum, and `lib/series.py::denominators` carries both
columns while `measure` divides by `words`. The codebook figure is unchanged and
unmoved: still asserted at 01 and 11, still stamped into every artefact's `meta`, now
under the name `codebook_tokens`.

The series key `token_rate` keeps its name — it is a published key, a shareable URL and a
line of `tests/contract/payload.json`, and the axis label already says which unit it is
in. What was renamed is the denominator itself: `corpus.words` in the series payloads,
`words` on an actor row, a period row and a speech, and the `words` column of the monthly
grid's CSV, whose header said `tokens` while the page called the number words.

**No count moves and no speech rate moves.** `tests/golden/end_to_end_04_08.json` was
regenerated and the diff is exactly this: every `token_rate` and the two segment means of
the Poisson change-point test scale by the ratio of the denominators; no speech rate, no
Wilson bound, no p-value, no break label and no concordance line changed.

### Lexicon v4: the actor label, the sentence anchor, five terms and five repairs

Lexicon v4 (2 September 2026) is item 9 of the review's plan and its §3.4. Unlike v3 it
changes patterns, and it adds a second half to a term's matching rule: an **anchor**. A
term declaring `anchor: sentence` is counted only where the sentence holding the match
also matches `\bgenocid\w*`. The rule for choosing is in the header of
`config/lexicon.yml`: anchor a form the Council uses right across its agenda, so that only
its co-occurrence with the node word makes it about this study's object; leave unanchored
a form already specific to atrocity talk.

**Measured on the corpus, 2 September 2026.** These are not projections. The committed v4
lexicon and a v3 rebuilt from the previous commit were both applied through
`lib/lexicon.py::apply` to the 106,302 bodies of `speeches_norm.parquet`, read-only, in a
scratch script; the figures are what `03_lexicon.py` will print. Speeches / occurrences:

| Term | v3 | v4 | What changed |
|---|---:|---:|---|
| `genocide` | 3,273 / 6,092 | 3,273 / 6,092 | nothing; the pattern is deliberately untouched |
| `genocidaires` | — | 21 / 31 | new, nested under `genocide` |
| `genocide_qualification` (derived) | — | 3,268 / 6,061 | new; `genocide` minus `genocidaires` |
| `commemoration` | 4,504 / 6,533 | 199 / 321 | anchored |
| `survivors` | 1,922 / 4,013 | 73 / 106 | anchored |
| `denial` | 1,431 / 1,653 | 186 / 269 | anchored, inflections added, `genocid` dropped |
| `glorification` | 422 / 501 | 93 / 103 | anchored |
| `ethnic_hatred` → `ethnic_violence` | 477 / 523 | 13 / 13 | renamed and anchored |
| `holocaust` | 181 / 244 | 175 / 238 | *nuclear* and *atomic holocaust* excluded |
| `tribunals` | 2,568 / 11,392 | 2,626 / 13,030 | Residual Mechanism in, Law of the Sea out |
| `massacre` | — | 1,588 / 2,313 | new |
| `mass_killing` | — | 149 / 158 | new |
| `icj` | — | 1,447 / 2,399 | new |
| `incitement` | — | 47 / 49 | new, anchored |
| `intent_to_destroy` | — | 16 / 23 | new, anchored |

Every other term is untouched and reads identically under both versions.

**Both numbers are published, and neither has to be reconstructed.** `n_genocide` is the
v3 column unchanged, 6,092 across 3,273 speeches; `n_genocidaires` is 31 across 21
speeches; and `n_genocide_qualification` is the difference, 6,061 across 3,268 — five
speeches drop out because the only `genocid*` word they hold is the actor label. The
`core` register counts the raw term's spans once (`genocidaires` is nested under it, so
`summable` drops the child) and is therefore 6,092, the union of the node word in all its
forms; it is no longer a duplicate of `has_genocide` only in the sense that the register
now has two members, and the *derived* measure is what the chronology and the actor table
publish. The French spelling *génocidaires* occurs 8 further times and is deliberately
left out of `genocidaires`: no earlier count held it, and absorbing it here would confound
the split with a widening. It is recorded as a known limitation, alongside the one
*International Commission of Jurists* that `\bICJ\b` will match.

**Registers, and the effect of both changes at once.** The rate column combines the new
denominator with the new counts, which is what the site will publish:

| Register | v3 occurrences | v4 occurrences | v3 per 100k | v4 per 100k |
|---|---:|---:|---:|---:|
| accountability | 37,484 | 41,521 | 56.46 | 70.49 |
| commemorative | 11,128 | 1,003 | 16.76 | 1.70 |
| contentious | 2,716 | 424 | 4.09 | 0.72 |
| core | 6,092 | 6,092 | 9.18 | 10.34 |
| descriptive | — | 2,471 | — | 4.20 |
| legal | 18,983 | 19,006 | 28.59 | 32.27 |
| preventive | 3,992 | 4,041 | 6.01 | 6.86 |

`n_lexicon_total` falls from 79,966 to 74,129 occurrences (125.85 per 100k under the new
denominator, against 120.44 under the old). `core` is unmoved at 6,092 because
`genocidaires` is nested under `genocide` and `summable` counts the parent's spans once;
the derived `genocide_qualification` sits beside the register at 6,061 and enters no
roll-up. The `atrocity_core`, `rome_triad` and `r2p_quartet` unions are unmoved for the
same reason — 7,981, 7,155 and 7,700 speeches, exactly v3 — since the term they are built
on did not change.

**What the anchors cost, and what they bought.** The commemorative register as v3 built it
was 91% not about genocide memory: the commonest completion of `anniversar\w+` is the
anniversary of resolution 1325 and of the Charter, and the commonest words after
`survivors` are *of sexual violence*, 478 times. `denial` was worse: *denial of
humanitarian access* and *denial of access* account for 478 of its 1,636 bare-`denial`
matches, and `deny\w*` had been missing *denies* and *denied* entirely. Two commemorative
terms are deliberately **not** anchored, and the cost of anchoring them is recorded here so
the decision can be argued with: `never_again` would fall from 338 occurrences to 30 and
`holocaust` from 238 to 25. Both are formulae of atrocity memory in their own right; the
Council does not use them for anything else, and Holocaust Remembrance Day is discussed on
its own terms.

**Two terms the review asked us to consider were measured and not added.** `crime of
crimes` occurs **twice** in thirty-two years — both genuine, and far too few to carry a
series or to clear any minimum on the site. `persecut\w*` occurs 1,006 times across 814
speeches and is religious persecution, persecution of minorities and of journalists: a
human-rights register rather than an atrocity-qualification one. Anchored it would be 19
occurrences, which is `ethnic_violence`'s problem without `ethnic_violence`'s argument.

**Known limitations, recorded rather than repaired.** `ethnic_violence` anchored is 13
occurrences: it stops the contentious register being a measure of how often the Council
says *ethnic conflict*, but it supports no series of its own and will be withheld under
every minimum. `intent_to_destroy` anchored loses the Article II(c) quotations that do not
repeat the word in the same sentence. `holocaust`'s exclusion of *nuclear holocaust* uses
fixed-width lookbehinds, so the phrase broken across a double space would still count —
the record's line breaks are single characters and are covered. And an anchored term
co-occurs with `genocide` by construction, so `lib/lexical.py::definitional_pairs`
suppresses those edges from the co-occurrence network and names the reason, as it already
did for the `denial` pattern that used to carry `genocid` inside itself.

**The split is published as a subtraction, and `genocide`'s pattern does not move.** The
review asked for `genocidaires` as its own term so that `\bgenocid\w*` would stop folding
an actor label into the count of the word as event qualification. There were two ways to
do that and they cost very different things. Narrowing `genocide` to `\bgenocid(?!aire)\w*`
would have changed the term's `pattern_since`, and `15_usage.py` refuses a run whose
recorded `lexicon_version` predates the version its term's pattern last changed in: all
four runs in `model_annotations/genocide/runs/` record version 2, so `/usage` would have
gone dark and `make payload` would have stopped at 15 until a fresh run was paid for — to
move a published figure by 31 occurrences in 6,092, half a per cent. v4 does the other
thing. `genocide` keeps `\bgenocid\w*` and `pattern_since: 2`, so every occurrence
identity in the corpus is the one the gold sample and the four runs were annotated under,
the concordance keeps its 6,092 lines, and 15 keeps aggregating. `genocidaires` is a term
of its own, declared `nested_under: genocide` so no roll-up counts its spans twice, and
the published headline is the **derived measure** `genocide_qualification` =
`n_genocide` − `n_genocidaires`, declared in the `derived` block of
`config/lexicon.yml` and computed by `lib/lexicon.py::apply`.

A derived measure has no pattern, enumerates no occurrence and appears in no concordance.
That separation is the point: what a published *figure* should report and what an
*occurrence* is are different questions, and the `pattern_since` gate exists to protect
the second. The subtraction is exact because the two patterns partition the union —
`genocidaires` matches only where `genocide` matches, once per span — which
`tests/test_config.py` asserts on the forms the corpus holds rather than leaving in a
comment, and which `apply` re-checks at runtime by refusing a negative difference. The
consequence worth stating plainly is that the disjoint-pattern version is available for
free the day a v4 model run exists: narrowing the pattern then is a two-line edit that
reproduces exactly the numbers this derived measure already publishes.

The evidence is not hidden by the choice. The raw `genocide` series is published beside
the derived one in every artefact that carries either; the concordance enumerates the raw
term, and the 31 actor-label lines read under `genocidaires`, which has its own
concordance file. The chronology's evidence links point at the raw term on purpose, since
those are the lines behind the rate.

**What is owed.** The measurements above were taken by applying the committed lexicon to
the committed corpus, so they are the run's numbers rather than an estimate of them. What
has not happened is the run: `03` through `12` and `export_web.py` have not been
re-executed, so `data/derived/` and the published site still carry v3 counts over the
codebook denominator. Nothing else is owed by this change — no new human check, and no
figure whose value could not be read off the corpus in advance.

### The rate tests under a meeting-block null

Registered 2 September 2026 (roadmap S1, first slice; review §3.1, §3.3, §5.2). Two
changes to what the published series carry, neither of which moves a count:

- **The rate change-point p-values are calibrated by permuting meetings across years.**
  `lib/series.py::rate_change_point` used to simulate every no-change series by drawing each
  year's speeches independently at the pooled rate. Speeches are not independent: whether
  *genocide* can be said at all is fixed by the agenda of the debate, and S/PV.7155 alone
  holds 198 occurrences. The null now shuffles which meeting fell in which year, each year
  keeping its number of meetings and each meeting travelling with all of its speeches and
  hits, and repeats the search. The artefact names the null it used (`inference.null`), the
  number of blocks, and keeps the independent-speech p-value beside the block one
  (`p_value_independent`); `accepted` follows the block p. The partition, the two rates and
  their ratio are the same statistic as before and do not move.
- **Every speech rate carries Wilson 95% bounds** (`speech_rate_low`, `speech_rate_high`),
  from the one implementation in `lib/series.py::wilson_interval`, blanked exactly where the
  rate is withheld. They describe sampling width given the denominator; they do not correct
  for clustering, and the site says so.

On a synthetic 32-year corpus with two dense debates, the token-rate split read p = 0.015
under the independent null and 0.69 under the block null — the direction the review
predicted, on data built to show it.

**Re-calibrated on the corpus, 2 September 2026** (`04_series.py` and `11_countries.py`,
deploy run 59 over lexicon v3; then, later the same day, a rehearsal of 02 through 04 over
the corpus in a scratch data root at lexicon v4 with the headline moved to
`genocide_qualification`, whose numbers are the ones below and which the next deploy
reproduces or contradicts in its log; 2,000 permutations, Bonferroni over the three
planned tests):

| Test | Best split | Later / earlier rate | p, independent null | p, meeting-block null | Accepted |
|---|---|---:|---:|---:|---|
| `genocide_qualification` speech rate | 2017 | 0.71 | 0.0005 | 0.0005 | yes |
| `genocide_qualification` token rate | 2016 | 0.65 | 0.0005 | 0.0095 | yes |
| `atrocity_core` speech rate | 1996 | 0.72 | 0.0005 | 0.0255 | no |

The partitions and the ratios did not move, as the design says they cannot: the v3 run
over the raw `genocide` term gave the same three splits with block-null p-values of 0.0010,
0.0095 and 0.0255, and the token rate's denominator change scales both halves of the ratio
alike. The two headline splits survive the corrected threshold (0.05 / 3); the 1996
`atrocity_core` split does not, and the site shows it as the best split rather than as a
break. Under the
independent null all three sat at the floor of 2,000 draws; the block null lifts them by
two to fifty times, which is the size of the clustering the review predicted.
`README.md`'s change-point paragraph is rewritten from this artefact. The exploratory
raw-count breaks are unchanged in kind (`genocide` speeches 2013, occurrences 2014;
`atrocity_core` speeches 1999 and 2013, speech rate 1996, 2013 and 2017) and stay
labelled exploratory. 11 reports the same 133 speakers at or above 100 speeches over the
whole corpus and the same 96-speech threshold for an informative zero.

### Lexical tables: a floor, an effect ranking, and dispersion

Registered 2 September 2026 (roadmap S5, first slice; review §3.2). Four changes to what a
collocate or keyword row is:

- **G² is a floor.** A row must clear |G²| ≥ 10.83 (p < 0.001, one degree of freedom) to
  appear, and the rows that clear it are ranked by effect — log ratio for keyword tables,
  logDice for collocate tables, which now carry it. Tables used to be ranked by G², which
  on 59 million tokens puts the commonest words first however small their rate difference.
  Every table on the site and in the notes therefore re-orders on the next run of 05 and
  12; the words do not change, their order and their cut-off do.
- **Dispersion per row.** `documents`, distinct `meetings` and Gries's DP over the target
  speeches (keywords) or the windows (collocates), from `lib/lexical.py::dispersion` and
  its vectorised twin `DocumentTerms.dispersion`, held equal by a test.
- **The tokeniser.** `TOKEN_RE` cannot end on an apostrophe or hyphen and may carry a digit
  after its first letter. `'genocide'` in scare quotes was `genocide'`, a separate type,
  and `R2P` was `r` and `p`; both now count as the words they are. Every vocabulary count
  moves by the number of such tokens, which the re-run will state here.
- **Definitional edges.** `lexical.definitional_pairs` names every pair whose co-occurrence
  is written into the lexicon — nesting, or one term's regex matching another's declared
  example — and the network does not draw them. On the current lexicon the rule adds one
  pair the nesting rule missed: `genocide`–`denial`, because `denial`'s pattern contains
  `genocid`. `war_crimes`–`crimes_against_humanity` is not caught, and should not be.

**Re-run on the corpus, 2 September 2026, in part** (`05_lexical.py` and
`12_speaker_keyness.py`, deploy run 59). What the console output records: the surface
vocabulary is 58,904,180 tokens and 109,949 types over 106,302 speeches (25,184,530
document–type entries); `genocide`'s windows hold 60,050 (±5), 94,790 (±8) and 171,194
(±15) tokens over 6,092 occurrences, and every whole-corpus collocate table kept its 100
rows, so the floor did not shorten one; the matched control is unchanged at 3,104 of 3,273
(94.8%); the network draws 160 edges over 22 terms (32, 70, 126 and 88 in the four
periods); speaker keyness publishes 126 of 133 candidates, withholds 7 and never pairs
468.

**Open check: what the log cannot show.** The number of tokens the tokeniser change moved
(types ending on `'`, `’` or `-`, and tokens carrying a digit): the previous run's counts
were never committed and its log is out of this environment's reach, so the comparison
needs the pre-change commit re-run beside this one. The floor's effect on the shorter
sliced and per-speaker tables. The new top collocates against the old order: read them
from the published language page and set them beside the profile sentences in `README.md`
and `docs/CORPUS.md` §8.5. And the lemma layer (`data/interim/lemmas/lemmas.parquet`),
aligned token by token to the old pattern: `lemmas.tokens` will refuse it, and
`10_lemmatise.py` must run on the cluster before `05 --vocabulary lemma` is read again.

### Grammatical frames of the node

Registered 2 September 2026 (review §3.6, item 2; plan item 6). `17_frames.py` classifies
every one of the 6,092 occurrences of `genocide` into one of seventeen constructions or an
`unframed` residue, from a ±90-character window round the node. The codebook is
`lib/node_frames.py`: each frame carries the discursive act it evidences, its pattern, and
an example quoted from the concordance with the line it was taken from, and
`tests/test_node_frames.py` re-classifies each of those examples so that a pattern edited
without its gloss fails rather than ships.

Three things about the numbers, in each case a way for the table to be wrong while looking
right:

- **The classification reconciles to 03's count.** The step asserts its 6,092 against
  `n_genocide` in `speeches_flagged.parquet` and refuses to write otherwise, which is the
  same reconciliation `08_kwic.py` makes and for the same reason.
- **Precedence is a decision, and its cost is published.** An occurrence can satisfy
  several patterns; the first frame in codebook order wins, and every frame's `matched`
  count — what its pattern reached before the ordering was applied — is written beside the
  count it won. `crime_of` matched 409 occurrences and won 259; `prevention` matched 700
  and won 297. The order runs citation, footing, catalogue, modality, bare nominal, so that
  the Convention's own title is not counted as prevention and a hedge is not swallowed by
  the atrocity triad.
- **The residue is a category and it drifts.** 1,231 occurrences (20.2%) match nothing.
  Its share runs at 34% in 1993 and 16.8% in 2016–2023, so a frame that gained share may
  have gained it from the codebook's reach rather than from another frame. The residue is
  therefore put through the same change-point test as the frames, and its split is reported
  beside theirs.

**Read from the corpus, 2 September 2026** (`17_frames.py` over
`speeches_flagged.parquet`, lexicon v3, 2,000 permutations):

| Frame | Won | Matched | Frame | Won | Matched |
|---|---:|---:|---|---:|---:|
| `atrocity_triad` | 1,446 | 1,786 | `accountability` | 194 | 369 |
| `unframed` | 1,231 | — | `legal_instrument` | 179 | 179 |
| `perpetration` | 495 | 785 | `mandate_or_office` | 176 | 176 |
| `named_case` | 480 | 949 | `risk_or_threat` | 108 | 147 |
| `prevention` | 297 | 700 | `directed_against` | 107 | 239 |
| `crime_of` | 259 | 409 | `distancing` | 78 | 79 |
| `commemoration` | 258 | 272 | `occurrence` | 58 | 81 |
| `denial_or_ideology` | 252 | 262 | `intent_or_definition` | 36 | 49 |
| `acts_of` | 237 | 256 | `qualification` | 201 | 204 |

The **morphological split** partitions the same 6,092: noun 5,747 (`genocide` 5,685,
`genocides` 62), adjective 313 (`genocidal`), perpetrator noun 31 (`genocidaires` 29,
`genocidaire` 2), other 1 (`genocida`, an OCR spelling in a 1992 Venezuelan intervention,
reported rather than reassigned). The perpetrator noun is the category §3.4 of the review
names: it labels the ex-FAR and Interahamwe of the Great Lakes debates rather than
qualifying an event, so the count of the word as event qualification is the other **6,061**.
Both numbers are published, because the enumeration this step is cut from is the whole
pattern and the headline the study quotes is not.

**Share change points, under the meeting-block null** (occurrence as the trial, meeting as
the exchangeable unit; Bonferroni across the eight frames holding 250 occurrences or more,
so α = 0.00625):

| Frame | Best split | Before → after | p, independent | p, block | Accepted |
|---|---|---|---:|---:|---|
| `atrocity_triad` | 2002 | 12.4% → 26.6% | 0.0005 | 0.0005 | yes |
| `unframed` | 2002 | 34.1% → 16.7% | 0.0005 | 0.0005 | yes |
| `perpetration` | 2008 | 12.6% → 5.8% | 0.0005 | 0.0005 | yes |
| `commemoration` | 2004 | 1.1% → 5.2% | 0.0005 | 0.0005 | yes |
| `denial_or_ideology` | 2018 | 1.8% → 10.4% | 0.0005 | 0.0005 | yes |
| `named_case` | 2016 | 9.1% → 5.6% | 0.0005 | 0.0240 | no |
| `prevention` | 2001 | 7.7% → 4.3% | 0.0005 | 0.1509 | no |
| `crime_of` | 2016 | 3.7% → 5.3% | 0.0495 | 0.1889 | no |

The triad's rise and the residue's fall share a split year, which is the caveat the
artefact states about itself: part of what the catalogue gained after 2002 is what the
codebook stopped missing. `prevention` and `named_case` are the clearest cases of the
clustering the block null exists to price — both would have been accepted under the
independent-occurrence null.

**Triangulated against the two committed model runs.** Both runs join all 6,092
occurrences on `occurrence_id` (100% coverage), and the frames are read off the text with
no model involved, so the cross-tabulation is two instruments on the same rows. Where they
agree:

- `mandate_or_office` is `neutral_legal_reference` in **176 of 176** occurrences in both
  runs, and `institutional_title_or_mandate` in 100% of both runs' function labels;
  `legal_instrument` is 170/179 and 163/179. The citation tier of the codebook is a
  category both models already had.
- `commemoration` is `asserts` in 254/258 (Luna) and 252/258 (Gemini), and the
  `commemoration` function in 81% and 83%. This is §4.2's third point measured: the prompt
  says nothing about commemorations and both models code them as assertions.
- `distancing` holds 78 occurrences, 1.3% of the corpus, and **26 of Luna's 106 and 27 of
  Gemini's 106** `rejects_or_denies` — a twentyfold concentration, and the strongest
  external evidence that the frame is finding what it says it is.
- `risk_or_threat` is `hypothetical_or_conditional` in 82/108 and 72/108.

Where they do not:

- `atrocity_triad` splits four ways. Luna reads it `neutral_legal_reference` 630,
  `asserts` 439, `hypothetical` 192, `attributes` 174; Gemini 811, 404, 155, 60. The 114-row
  gap on `attributes_or_reports` inside this one frame is a visible piece of the 445-row
  report/assert disagreement §4.1 reports.
- `distancing` itself: Luna's modal stance is `attributes_or_reports` (33 of 78), Gemini's
  is `rejects_or_denies` (27 of 78). The construction is unambiguous and the label is not.
- `crime_of` and `acts_of` change function between runs — Luna
  `accusation_or_qualification` (53%, 65%), Gemini `accountability` (59%, 47%) — which is
  §4.1's accusation/accountability split, located in two constructions.

**Open check: the codebook against the concordance.** No human has read a sample of the
classifications. The check to run: draw twenty occurrences from each of the four cells
where a frame and a stance disagree most (`distancing` coded `asserts`, `commemoration`
coded `neutral_legal_reference`, `atrocity_triad` coded `attributes_or_reports`, and the
residue coded `rejects_or_denies`), read them against `kwic/genocide.json`, and record
which instrument erred. If the frame is right and the label is not, the prompt's category
definitions are where §4.2 says the fix belongs; if the label is right, the pattern is in
`lib/node_frames.py`. A second open check is cheaper and equally unmade: read fifty of the
1,231 unframed occurrences and say whether they are a construction the codebook should hold
or genuinely nothing.

### Documents versus meeting symbols

The source distribution contains 6,595 document records but 6,582 distinct
`meeting_symbol` values. The web reader therefore exports 6,595 files; aggregate Council
statistics use 6,582 distinct symbols. Documentation and UI must name the relevant unit.
