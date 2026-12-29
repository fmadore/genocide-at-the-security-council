# Claims and their status

A guide for reviewers and collaborators. It lists each kind of figure the website
publishes, what the figure rests on, and how far it can be trusted today. State on
29 December 2026.

## Three kinds of status

| Status | Meaning | On the site |
|---|---|---|
| **Computed** | Produced by fixed, published rules from the speech text and the source's metadata, and rebuilt identically from the pinned corpus. Not a guarantee of correctness: the limits below still apply. | "Computed from the record" |
| **Model-derived, unvalidated** | Rests on labels a language model assigned, or on embeddings a model produced. No person has yet checked the labels against the text. | "Model-derived · experimental", or "Computed and model-derived" where both enter |
| **Validated** | Model labels whose accuracy has been measured on the coded gold sample and passed the thresholds of [EVALUATION_PLAN.md](EVALUATION_PLAN.md). | — |

**No figure is validated yet.** The gold sample is uncoded (0 of 469 rows). Three
model runs cover the same occurrences — default Mistral 5 Flash
(`2026-12-18-mistral5-flash`), Gemma 4 31B (`2026-11-03-gemma4`), and Qwen 3.8 27B
(`2026-11-03-qwen-131k`) — and none has had a human check yet
([model_annotations/README.md](../model_annotations/README.md)).

## Limits that apply to every figure

- **Counts are minimums** of words in the English record: scanning can damage a
  word. True OCR recall against page images is unmeasured, though `22_institutional.py`
  tracks deterministic per-decade OCR-artefact proxies (shown on the Methods page).
- **The record is English.** For speakers of other languages, *genocide* is the UN
  translator's word.
- **Formal meetings only.** Informal consultations leave no record.
- **No lexicon term has a measured precision**, and recall is not estimated. The
  pattern for *genocide* is narrow, but this has not been checked by sampling.
- **A state label is not a government**, a leader or a policy.

Details: [CORPUS.md](CORPUS.md#limitations-that-must-remain-visible).

## Figure by figure

### Overview and Chronology

| Figure | Rests on | Status |
|---|---|---|
| Occurrences and share of speeches, 1946–2026 | Lexicon matches of `g[eé]nocid*` (step 03), counted per year against all speeches held (step 04); Wilson intervals; the change-point test | Computed |
| The vocabulary, word by word | The same, for every lexicon term | Computed |
| The word list over time | Annual or quarterly counts and rates per term, with Wilson intervals and intervals from resampling whole meetings; an optional overlay of dated events | Computed. The events (`config/events.csv`) are hand-chosen context from primary sources, not explanations; eight legal milestones still need their dates checked ([VALIDATION.md](VALIDATION.md), "Primary-source chronology overlay"). |
| Composition and use (drawn under the chronology) | The change in the speech rate split into agenda composition and use within agenda items | Computed |
| Testing for a change in the rate | A search for the year the rate changes most, tested against shuffled meetings and corrected for the number of tests | Computed. "No accepted split" means not enough evidence under the test, not a constant rate. |
| The vocabulary's calendar; The same twelve months, pooled | Monthly counts and rates; months with too few speeches have no rate | Computed |
| Who says it, and in what debate | Rates by speaker group and agenda category (with meeting-clustered Wilson intervals and a substantive-turn toggle) | Computed |
| The reading set, year by year | Speeches and meetings that use the word, the vocabulary, or belong to a debate where it is used (step 09) | Computed |

### Words in context (Language page)

| Figure | Rests on | Status |
|---|---|---|
| What the word is doing | Seventeen grammatical constructions found by fixed patterns around each occurrence, with meeting-clustered Wilson intervals (step 17) | Computed. No person has yet read a sample of the classifications, and occurrences that match no construction form a residue whose share drifts over time. |
| The words that sit near a term; The profile of a term; The same word in two mouths | Collocates within a window, filtered by G² ≥ 10.83 and ranked by logDice (step 05) | Computed. The G² cut-off is a filter, not a significance test of each word. |
| Compared with a like-for-like speech | Keyness of genocide-bearing speeches against matched speeches from the same stratum (both token-level conservative log ratio and speech-level dispersed binary keyness), filtered by G² ≥ 10.83 with 50-draw stability intervals (step 05) | Computed. The matched controls are a seeded draw; the stability block shows how much the list varies between draws. The selection word's own forms are marked: the controls cannot contain them. |
| Which terms travel together | Co-occurrence of lexicon terms in speeches; pairs linked by the lexicon's own definitions are left out | Computed |
| Saying atrocity without saying genocide | Within-meeting lexical substitution in genocide-bearing meetings: share of non-genocide substantive speeches that use *crimes against humanity*, *war crimes*, *ethnic cleansing*, or *massacre*, by speaker group and decade with meeting-clustered Wilson intervals (step 22) | Computed. Measures co-occurrence of alternative atrocity vocabulary in the same meeting, not speaker intent or avoidance. |

### Actors

| Figure | Rests on | Status |
|---|---|---|
| The reading set, by delegation | Step 09's reading sets per source affiliation | Computed |
| Speakers by rate | Each affiliation's rate against its own speeches (all turns or without procedural turns) with meeting-clustered Wilson intervals; rates withheld below 125 speeches (step 11). The map is navigation only. | Computed |
| What a delegation says that the room does not | Keyness of a delegation's speeches against matched speeches by others, filtered by G² ≥ 10.83 and ranked by the conservative log ratio (step 12) | Computed. Translation affects delegations that did not speak English. A word used a handful of times cannot rank, so some tables hold fewer than 40 words. |
| Who held a seat when they spoke | The source's permanent and elected member flags, per speech (all turns or without procedural turns) | Computed |
| Who stays silent when others say it | For each delegation, the meetings in which it took the floor while another speaker used the word, and the share of them in which it used the word too; procedural turns by the presidency left out on both sides; Wilson intervals; shares withheld below 30 such meetings (step 11) | Computed. Not using the word is a fact about the record, not about intent: for speakers of other languages the word is the UN translator's, and a delegation may have spoken to another point of the same meeting. |
| Inside the United Nations seat | Deterministic disaggregation of the UN-affiliated participant bucket into six institutional branches (judicial/tribunals, prevention/human rights, humanitarian, Executive Secretariat, peacekeeping/political, other) using speaker titles and names, with meeting-clustered Wilson intervals (step 22) | Computed |
| Deliberation vs. decision: outcomes and the Presidency | Genocide speech shares and top rhetorical frames across meeting outcomes (deliberative debate, PRST, adopted resolution, vetoed/rejected draft) and rotating Presidency same-year non-procedural speech ratios (step 22) | Computed. Observational comparisons; agenda timing and draft scheduling vary across outcomes and Presidencies. |

### Methods

| Figure | Rests on | Status |
|---|---|---|
| Scanning-quality proxy by decade | Deterministic per-decade text-level OCR artefact rates (digit-letter hybrids, internal punctuation, consonant runs, replacement glyphs) per 10,000 words and indexed against the 2020s (step 22) | Computed. Tracks surface scanning noise, not direct recall of *genocide*. |

### Concordance and Reader

| Figure | Rests on | Status |
|---|---|---|
| Keyword in context | Every lexicon match, with its sentence and context (step 08) | Computed |
| Keyword in context, filtered by referent | The model's referent label for each occurrence (step 15) | Model-derived, unvalidated |
| The meeting reader | The source's speech text, with matches highlighted at their recorded positions | Computed (the text is the source's) |

### Usage (model labels)

Every figure on this page shows one model at a time, and the reader chooses which.
The default is Mistral 5 Flash, `2026-12-18-mistral5-flash`; Gemma 4 31B
(`2026-11-03-gemma4`) and Qwen 3.8 27B (`2026-11-03-qwen-131k`) answered the same
prompt, v3. None is a reference and no person has checked any of them. A claim
taken from this page names its model and says whether the others support it.

| Figure | Rests on | Status |
|---|---|---|
| Which genocide each delegation means | The model's `referent` for each occurrence, counted per delegation; only occurrences the model called a use of the word, with a located evidence quote | Model-derived, unvalidated |
| When each delegation first said it | The earliest dated occurrence per delegation and referent for three milestones: first use, first assertion, first rejection. A referent is withheld where its labels are unstable between the model shown and any other. | Model-derived, unvalidated. A first is a minimum over dates, so one wrong label moves it; the list of firsts has not been checked ([VALIDATION.md](VALIDATION.md), check 6a). |
| Who rejects the word | The model's `speaker_position: rejects`, counted per delegation by speeches, with the occurrences beside them | Model-derived, unvalidated. **Decided by FM, 9 October 2026:** until the gold sample measures how often `rejects` is right, the figure shows plain counts per delegation, without the "unusual" markers and without ordering by rejection share. The markers return only when `rejects` passes the threshold in [EVALUATION_PLAN.md](EVALUATION_PLAN.md). The prompt's rule that sends "allegations of genocide" to `rejects` is itself under review ([INSTRUMENT_V4_PROPOSAL.md](INSTRUMENT_V4_PROPOSAL.md)). |
| Cases over time | Per year, the model's `referent` for each occurrence it called a use of the word, with a located evidence quote; beside it, the share of those occurrences it applied to no case (`concrete_case: no`: a legal category, a title or mandate, a general formula). The tooltip, the table and the CSV download also give, for each case and year, how many of its occurrences another model labelled differently. That count covers a difference in any compared label, not only the case. | Model-derived, unvalidated. Years before 1992 rest on few occurrences. The disagreement counts measure stability between models, never accuracy. |
| Who is named as the victim; Naming a people, or not; Which delegations name which people | The model's `victim_group` label for each occurrence, grouped across spellings through `annotations/lexicon/victim_groups.csv`, counted by decade, by naming kind, and by delegation | Model-derived, unvalidated. Both the victim labels and the grouping table (`victim_groups.csv`, 1,328 rows, drafted by AI and not yet checked by a person) are unvalidated. |
| The contested passages | Where another model, given the same prompt, labels an occurrence differently from the one shown; every reading is listed under its model | Model-derived. It measures stability between models, never accuracy. |
| How far the models agree | Every pair of models over the occurrences both answered, and all of them together | Model-derived. The models share a prompt, so they can share its mistakes. Neither Gemma nor Qwen was asked twice about more than 63 passages, so no rate of a model agreeing with itself is published. |
| Agreement and accuracy tables | The coded gold sample | Waiting: nothing coded |

### Similar speeches (semantic map)

| Figure | Rests on | Status |
|---|---|---|
| Semantic map | Embeddings of every speech from Qwen3-Embedding-0.6B, projected to two dimensions (steps 06 and 21) | Model-derived, experimental. Diagnostics for the 182,684-speech release: neighbour recall@10 0.9641 against exact search; trustworthiness 0.7907 and neighbour loss 0.69 on a 1,000-speech subsample (k = 25), which describes the broad layout, not local neighbourhoods. Distance on the map is not diplomatic alignment or shared meaning ([PLAN.md](PLAN.md#4-optional-topics-and-embeddings)). |

## Downloads

Every CSV download and image carries its provenance: the step that produced it,
the analysis hash, the commit and the input checksums. Downloads of model-derived
figures name the model and run, and carry a status line directly below the title
(on both the CSV and the image) stating that the labels are unvalidated and, where
a run leaves occurrences out, partial (review of 8 October 2026, A1). Anyone quoting such a download should
quote its status with it.

## When this guide changes

Update a row when its status changes: when the gold sample is coded and a category
passes or fails the evaluation plan, when a comparison run is published, or when a
figure is withdrawn. The decision rules are in
[EVALUATION_PLAN.md](EVALUATION_PLAN.md), section 9.
