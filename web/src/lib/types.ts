/**
 * The shapes the Python pipeline writes.
 *
 * These are hand-kept in step with `scripts/`, and the file names below say
 * which script owns each one. If a field here is wrong the failure is a blank
 * chart, not an error, so `types.contract.test.ts` holds every interface an
 * accessor in `data.ts` fetches to the committed skeleton in
 * `tests/contract/payload.json`: a field declared here must be written there,
 * under the same name, on every row unless it is declared optional, and in a
 * kind the declaration accepts. The skeleton is the schema; the reasons stay
 * here, where they were written.
 *
 * A field the skeleton cannot show — one the pipeline writes only for a case
 * the current data does not hold — carries an `@uncontracted` tag saying so,
 * and the test refuses the tag the day the skeleton starts carrying the field.
 */

export interface BaseMeta {
	script: string;
	generated: string;
	/** Stable across regeneration time and Git dirtiness; present on newly written artifacts. */
	analysis_hash?: string;
	[key: string]: unknown;
}

/** Provenance for an artifact whose analytical meaning depends on the lexicon. */
export interface LexiconMeta extends BaseMeta {
	lexicon_version: number;
}

/* --- 04_series.py -------------------------------------------------------- */

export interface Measure {
	speeches: number[];
	/**
	 * Null wherever `AnnualSeries.sufficient` is false. Since the record was
	 * extended to 1946 a year can hold 86 speeches and a quarter none at all,
	 * so the annual and quarterly series withhold on the monthly grid's rule.
	 */
	speech_rate: (number | null)[];
	/**
	 * Wilson 95% bounds of `speech_rate`, period by period, written by
	 * `lib/series.py::measure` beside the rate itself. A share of 60 speeches
	 * and a share of 6,000 are not the same number, and the band is how a
	 * chart says so. Null exactly where the rate is.
	 */
	speech_rate_low: (number | null)[];
	speech_rate_high: (number | null)[];
	/**
	 * 95% bounds from resampling whole meetings within each period, on the
	 * annual and quarterly series. Wider than Wilson where a period's rate rests
	 * on several uneven sessions, and narrower — 0 to 0 — where no meeting used
	 * the term, so a figure draws the envelope of the two (`bandBounds`).
	 * Absent from the monthly grid and from older payloads.
	 */
	speech_rate_cluster_low?: (number | null)[];
	speech_rate_cluster_high?: (number | null)[];
	/**
	 * Optional only for an archived payload: every measure written since
	 * lexicon v5 is one term and carries both. The register and set roll-ups
	 * that had no occurrence count of their own are gone — R7.
	 */
	occurrences?: number[];
	token_rate?: (number | null)[];
	tier?: string;
	/** The shelf the term picker groups and colours by. Never a measure. */
	register?: string;
	/**
	 * The term a *derived* measure subtracts from, absent on a term itself.
	 *
	 * `config/lexicon.yml`'s `derived` block writes it, and it is the only thing
	 * that tells a consumer apart a measure standing for a pattern from one
	 * standing for a subtraction. That distinction is load-bearing wherever a
	 * figure offers to open its own evidence: `08_kwic.py` writes a concordance
	 * per active term, and a derived measure "has no pattern, enumerates no
	 * occurrence and appears in no concordance". Its lines are its minuend's,
	 * which is what `heatmap.termsOf` and `actors.occurrences` resolve through.
	 *
	 * @uncontracted Written only on a derived measure, and the lexicon declares none since v7.
	 */
	derived_from?: string;
	/**
	 * What is taken out of `derived_from`. Those spans are in the minuend's lines.
	 *
	 * @uncontracted Written only on a derived measure, and the lexicon declares none since v7.
	 */
	derived_minus?: string[];
}

/** A named population of speeches, not a summed vocabulary measure. */
export interface CorpusSlice {
	label: string;
	definition: string;
	members: string[];
	excludes: string[];
	speeches: number[];
	speech_rate: (number | null)[];
	speech_rate_low: (number | null)[];
	speech_rate_high: (number | null)[];
}

/** Where the record begins and ends, as the series step read it off the corpus. */
export interface SeriesRecord {
	/** ISO dates of the first and last speech. */
	first_date: string;
	last_date: string;
	/** `YYYY-MM`, on the monthly grid only. */
	first_period?: string;
	last_period?: string;
}

/** One share per period, for the year and the quarter alike. */
export interface PeriodSeries {
	meta: LexiconMeta;
	freq: 'year' | 'quarter';
	/**
	 * Years as numbers; quarters as `2014Q3`, a complete grid from the first
	 * observed quarter to the last, so a quarter nobody spoke in is a position
	 * on the axis rather than a missing label.
	 */
	periods: (number | string)[];
	corpus: { speeches: number[]; words: number[]; meetings: number[] };
	/**
	 * Per period, whether its speeches reach `minimum_speeches`. Optional only
	 * for a payload written before November 2026, which withheld nothing.
	 */
	sufficient?: boolean[];
	minimum_speeches?: number;
	/** Optional only for a payload written before November 2026. */
	record?: SeriesRecord;
	/** Present on artifacts written after R8; optional so archived payloads remain readable. */
	corpora?: Record<string, CorpusSlice>;
	/** One entry per lexicon term and per derived measure, and nothing else. */
	terms: Record<string, Measure>;
}

export interface AnnualSeries extends PeriodSeries {
	/**
	 * The same shares over the substantive turns alone: the presidency's
	 * announcements, thanks and calls to vote are left out of both halves of the
	 * division. How many of those a year holds changed far more than the word's
	 * use did, so decades are compared on this population.
	 */
	substantive: SubstantiveSeries;
}

export interface SubstantiveSeries {
	id: 'substantive';
	label: string;
	definition: string;
	/** Per period: the substantive turns held, and whether they clear the minimum. */
	speeches: number[];
	sufficient: boolean[];
	terms: Record<string, SubstantiveMeasure>;
}

export interface SubstantiveMeasure {
	speeches: number[];
	speech_rate: (number | null)[];
	speech_rate_low: (number | null)[];
	speech_rate_high: (number | null)[];
	speech_rate_cluster_low?: (number | null)[];
	speech_rate_cluster_high?: (number | null)[];
}

/**
 * A measure at month resolution, where a rate can be withheld.
 *
 * Deliberately not `Measure`. The annual and quarterly series never need a null
 * — the thinnest year in the corpus holds a thousand speeches — so widening
 * that type would make every consumer of a figure that cannot have a gap handle
 * one. A month can hold four speeches, and 53 of the 384 hold too few to divide
 * by, so here the null is part of the contract rather than an accident.
 */
export interface MonthlyMeasure {
	speeches: number[];
	/** Null wherever `MonthlySeries.sufficient` is false. Never `NaN`. */
	speech_rate: (number | null)[];
	occurrences?: number[];
	token_rate?: (number | null)[];
	tier?: string;
	register?: string;
	/**
	 * See `Measure.derived_from`. The chronology's grid resolves its links through it.
	 *
	 * @uncontracted Written only on a derived measure, and the lexicon declares none since v7.
	 */
	derived_from?: string;
	/** @uncontracted Written only on a derived measure, and the lexicon declares none since v7. */
	derived_minus?: string[];
}

/** One agenda item behind a calendar month's term-bearing speeches. */
export interface AgendaItem {
	item: string;
	speeches: number;
	/** Of that month's term-bearing speeches — not of everything said in it. */
	share: number;
}

interface CalendarReading {
	held: number[];
	words: number[];
	speeches: number[];
	speech_rate: (number | null)[];
	sufficient: boolean[];
	occurrences?: number[];
	token_rate?: (number | null)[];
}

export interface CalendarMeasure extends CalendarReading {
	kind: 'terms';
	tier?: string;
	register?: string;
	/**
	 * See `Measure.derived_from`.
	 *
	 * @uncontracted Written only on a derived measure, and the lexicon declares none since v7.
	 */
	derived_from?: string;
	/** @uncontracted Written only on a derived measure, and the lexicon declares none since v7. */
	derived_minus?: string[];
	/** The same twelve figures with the artefact's control years dropped. */
	excluding: CalendarReading;
	/** Twelve entries, largest item first. The confound, per month. */
	agenda: AgendaItem[][];
}

/**
 * The twelve calendar months pooled across every year.
 *
 * A second figure beside the grid, never a margin of it: pooling thirty-two
 * Junes gives a denominator no single cell has, so the two must not share a
 * colour bar. The artefact says so in `rule`, and the interface prints that
 * string rather than paraphrasing it.
 */
export interface MonthOfYear {
	months: number[];
	rule: string;
	excluded_years: number[];
	excluding_rule: string;
	agenda_column: string;
	agenda_rule: string;
	measures: Record<string, CalendarMeasure>;
}

export interface MonthlySeries {
	meta: LexiconMeta;
	freq: 'month';
	/** `YYYY-MM`, the complete grid: `years.length * 12` of them, in order. */
	periods: string[];
	corpus: { speeches: number[]; words: number[]; meetings: number[] };
	corpora?: Record<string, CorpusSlice>;
	/** Per period, whether its denominator clears `minimum_speeches`. */
	sufficient: boolean[];
	/**
	 * The record's own first and last dates and months. The grid covers whole
	 * years, so its last cells can lie after the record ends. Optional only
	 * for a payload written before November 2026.
	 */
	record?: SeriesRecord;
	terms: Record<string, MonthlyMeasure>;
	years: number[];
	months: number[];
	minimum_speeches: number;
	minimum_speeches_rule: string;
	informative_zero_minimum: number;
	corpus_speech_prevalence: number;
	coverage: {
		months: number;
		months_observed: number;
		months_at_minimum: number;
		speeches: number;
		speeches_at_minimum: number;
		share_at_minimum: number;
	};
	month_of_year: MonthOfYear;
}

export interface BreakdownRow {
	period: number | string;
	category: string;
	held: number;
	speeches: number;
	/**
	 * Whether `held` reaches `Breakdowns.minimum_speeches`. Optional only for a
	 * payload written before November 2026; the figure applies the same test to
	 * `held` itself, so an older payload is withheld from too.
	 */
	sufficient?: boolean;
	/** Null where `sufficient` is false: one speech of one is not a rate of 100%. */
	speech_rate: number | null;
	/** Wilson 95% bounds of `speech_rate` over this row's own `held`. */
	speech_rate_low: number | null;
	speech_rate_high: number | null;
	occurrences?: number;
	token_rate?: number | null;
}

export interface Breakdowns {
	meta: LexiconMeta;
	freq: string;
	/** Speeches a cell needs before its rates are written. */
	minimum_speeches?: number;
	measures: Record<string, Record<string, { categories: string[]; rows: BreakdownRow[] }>>;
	/** Same breakdowns computed over substantive turns only (~source_procedural). */
	substantive?: {
		measures: Record<string, Record<string, { categories: string[]; rows: BreakdownRow[] }>>;
	};
}

export interface Break {
	index: number;
	label: string;
	gain: number;
	p_value: number;
	before: number;
	after: number;
	ratio: number;
	interval_start: number;
	interval_stop: number;
}

/**
 * What the rate test's p-value was calibrated against. `meeting_block_permutation`
 * moves whole meetings between years, so a debate that used the word two
 * hundred times is one draw; `independent_parametric` is the older null in
 * which every speech is an independent coin flip, kept beside the block
 * p-value so the size of the clustering is visible.
 */
export type RateNull = 'meeting_block_permutation' | 'independent_parametric';

export interface RateBreak {
	index: number;
	label: string;
	family: 'binomial' | 'poisson';
	gain: number;
	null: RateNull;
	/** Meetings the block null permuted; null when the independent null was used. */
	blocks: number | null;
	/** Under `null`. `accepted` follows this one. */
	p_value: number;
	/** Under the independent-speech null, whatever `null` says. */
	p_value_independent: number;
	alpha: number;
	accepted: boolean;
	before: number;
	before_ci95: [number, number];
	/** How much a meeting's speeches repeat one another, before and after. */
	design_effect: [number, number];
	after: number;
	after_ci95: [number, number];
	ratio: number | null;
	counts: [number, number];
	exposure: [number, number];
}

export interface ChangePoints {
	meta: LexiconMeta;
	method: string;
	parameters: Record<string, number>;
	caveat: string;
	series: Record<string, Record<string, Break[]>>;
	inference: {
		method: string;
		null: RateNull;
		familywise_alpha: number;
		per_test_alpha: number;
		correction: string;
		trials: number;
		caveat: string;
		series: Record<string, Record<string, RateBreak | null>>;
		/** The speech-rate test again over the substantive turns alone, for `genocide`. */
		sensitivity: { substantive: RateBreak | null };
	};
}

export type EventKind =
	'atrocity' | 'conflict' | 'council' | 'institutional' | 'legal' | 'contested';

export interface CouncilEvent {
	date: string;
	year: number;
	label: string;
	kind: EventKind;
	source: string;
	source_url: string;
	note: string;
}

export interface Events {
	meta: LexiconMeta;
	events: CouncilEvent[];
}

/* --- 05_lexical.py ------------------------------------------------------- */

/**
 * One row of a collocate or keyword table.
 *
 * G² is a floor the row cleared, never its rank: tables are ordered by effect
 * (`log_dice` for collocates, `lrc` for keywords; `log_ratio` for keyword
 * payloads written before 10 November 2026). The three dispersion
 * fields say how evenly the word is spread over the speeches the table was
 * cut from — `documents` it appears in, distinct `meetings` (null only where
 * the pipeline had no meeting to count), and Gries's DP, 0 for a word spread
 * as the text is and 1 for one confined to a vanishing corner of it.
 */
export interface Word {
	word: string;
	target: number;
	reference: number;
	g2: number;
	log_ratio: number;
	/**
	 * The conservative log ratio, keyword tables only: log2 of the end nearest 1
	 * of an exact interval for the rate ratio, Bonferroni over every word tested,
	 * and 0 where that interval holds 1. What keyword tables are ranked by. Absent
	 * from collocate rows and from keyword payloads older than the ranking.
	 */
	lrc?: number;
	/**
	 * Keyword tables only: the selection word's own forms, which the matched
	 * control cannot contain by construction. Marked, never removed.
	 */
	node?: boolean;
	/** logDice (Rychlý 2008), collocate tables only; 14 is a pair never seen apart. */
	log_dice?: number;
	documents: number;
	meetings: number | null;
	dp: number;
}

export interface CollocateBlock {
	occurrences: number;
	window_tokens: number;
	collocates: Word[];
	speeches?: number;
}

export interface Collocates {
	meta: LexiconMeta;
	widths: number[];
	nodes: Record<
		string,
		{ pattern: string; register: string; widths: Record<string, CollocateBlock> }
	>;
}

export interface SlicedCollocates {
	meta: LexiconMeta;
	term: string;
	width: number;
	minimum_speeches: number;
	by_period: Record<string, CollocateBlock>;
	by_speaker_group: Record<string, CollocateBlock>;
	by_country: Record<string, CollocateBlock>;
}

export interface Keyness {
	meta: LexiconMeta;
	term: string;
	matched_on: string[];
	seed: number;
	target_speeches: number;
	eligible_target_speeches: number;
	control_speeches: number;
	coverage: number;
	target_tokens: number;
	control_tokens: number;
	short_strata: { key: string[]; wanted: number; found: number }[];
	/** The column both tables are ranked by; absent before the conservative ranking. */
	rank?: 'lrc';
	/** The family-wise error rate the conservative estimate is computed at. */
	lrc_alpha?: number;
	/** Each table's Bonferroni family: the words its target was tested on. */
	tests?: { keywords: number; keywords_unmatched: number; keywords_dispersed?: number };
	keywords: Word[];
	keywords_unmatched: Word[];
	/** Speech-level document-frequency keyness (Egbert & Biber 2019), reducing burst inflation. */
	keywords_dispersed?: Word[];
	stability: {
		repetitions: number;
		seed_first: number;
		coverage_min: number;
		coverage_max: number;
		/**
		 * Percentiles only. 12 writes the observed range beside these for its
		 * per-speaker tables, because that figure is printed next to one draw;
		 * this one is not, and 05 has not been re-run.
		 */
		keyword_log_ratio: {
			word: string;
			median: number;
			p05: number;
			p95: number;
			/** The conservative estimate's observed range over the same draws. */
			lrc_low?: number;
			lrc_high?: number;
		}[];
	};
}

export interface Edge {
	source: string;
	target: string;
	speeches: number;
	pmi: number;
	npmi: number;
}

export interface Network {
	meta: LexiconMeta;
	min_speeches: number;
	terms: { name: string; tier: string; register: string; speeches: number }[];
	edges: Edge[];
	by_period: Record<string, { terms: { name: string; speeches: number }[]; edges: Edge[] }>;
	/** Pairs the graph never draws: nested, or one term matching another's example. */
	suppressed_nested_edges: { source: string; target: string; reason?: string }[];
}

/* --- 08_kwic.py ---------------------------------------------------------- */

export interface KwicLine {
	/** `<speech filename without .txt>#<one-based occurrence ordinal>` */
	id: string;
	spv: string;
	date: string;
	country: string;
	iso3: string | null;
	group: string;
	type: string;
	agenda: string;
	/** Offsets into the whole speech text, form of address included. */
	start: number;
	end: number;
	left: string;
	kw: string;
	right: string;
	sent: string;
}

export interface KwicFile {
	meta: LexiconMeta;
	term: string;
	pattern: string;
	tier: string;
	register: string;
	count: number;
	lines: KwicLine[];
}

export interface KwicIndexEntry {
	term: string;
	tier: string;
	register: string;
	file: string;
	count: number;
	speeches: number;
	bytes: number;
	sentence_median: number;
	sentence_p95: number;
	sentence_max: number;
	long_sentences: number;
}

export interface KwicIndex {
	meta: LexiconMeta;
	terms: KwicIndexEntry[];
}

/* --- 09_export_speeches.py ----------------------------------------------- */

export interface Speech {
	id: string;
	n: number;
	speaker: string | null;
	role: string | null;
	country: string;
	iso3: string | null;
	entity_type: string;
	group: string;
	type: string;
	language: string | null;
	words: number;
	/** Where the speech proper begins, past its opening form of address. */
	body_start: number;
	text: string;
	/** term → whole-text `[start, end]` spans. Absent terms are omitted. */
	hits: Record<string, [number, number][]>;
}

export interface Meeting {
	/**
	 * The short form of 09's provenance: what cites the file, with `provenance`
	 * naming `meetings.json`, which holds the block every meeting file shares.
	 * The analysis hash is taken with that block in place.
	 */
	meta: LexiconMeta;
	basename: string;
	spv: string;
	date: string;
	year: number;
	topic: string;
	/**
	 * The region of the first speech's agenda item, or null where the source
	 * leaves it blank: 46 of the 9,464 records as built on 8 October 2026.
	 *
	 * The contract samples one record, and that one has a region, so the null
	 * shows in the skeleton only through `MeetingSummary.region`, which is the
	 * same value copied into the index.
	 */
	region: string | null;
	agenda: string;
	scope_counts: Record<'word' | 'vocabulary' | 'debate', number>;
	delegations: MeetingDelegation[];
	speeches: Speech[];
}

export interface MeetingDelegation {
	country: string;
	iso3: string | null;
	group: string;
	type: string;
	speeches: number;
	terms: string[];
}

export interface CorpusScope {
	id: 'word' | 'vocabulary' | 'debate';
	label: string;
	definition: string;
	speeches: number;
	meetings: number;
}

export interface MeetingSummary {
	basename: string;
	spv: string;
	date: string;
	year: number;
	topic: string;
	/** Null where the record's is: see `Meeting.region`. */
	region: string | null;
	agenda: string;
	speeches: number;
	delegations: number;
	scope_counts: Record<'word' | 'vocabulary' | 'debate', number>;
	terms: string[];
	occurrences: number;
}

export interface MeetingIndex {
	meta: LexiconMeta;
	corpus: { speeches: number; meetings: number };
	scopes: CorpusScope[];
	meetings: MeetingSummary[];
}

/**
 * One cut of the three reading sets, carrying the population it came out of.
 * `held` is the corpus's own count and never a scope's, which is what keeps a
 * rate drawn under a scope a share of the corpus.
 */
export interface ScopeCut {
	held: number;
	scopes: Record<'word' | 'vocabulary' | 'debate', number>;
}

export interface ScopeYear extends ScopeCut {
	year: number;
	/** Whether `held` reaches `ScopeIndex.minimum_speeches`, so a rate may be drawn. */
	sufficient: boolean;
}

export interface ScopeDelegation extends ScopeCut {
	country_org: string;
}

export interface ScopeIndex extends Pick<MeetingIndex, 'meta' | 'corpus' | 'scopes'> {
	/** The fewest speeches a year must hold before a share of them is drawn. */
	minimum_speeches: number;
	years: ScopeYear[];
	delegations: ScopeDelegation[];
}

/* --- 11_countries.py ------------------------------------------------------ */

export interface CountryPeriod {
	key: string;
	label: string;
	first_year: number;
	last_year: number;
	speeches: number;
	words: number;
	speakers: number;
	/** Speakers in this period that clear `minimum_speeches`. The rest are null. */
	speakers_at_minimum: number;
	speeches_at_minimum: number;
}

export interface Speaker {
	country_org: string;
	entity_type: 'state' | 'igo' | 'ngo' | 'un' | 'civil_society' | 'academia' | 'company' | 'other';
	iso3: string | null;
	un_regional_group: string | null;
	/**
	 * `[latitude, longitude]`, the order `config/entities.csv` records and
	 * `11_countries.py` writes. MapLibre wants the opposite; `actors.ts` is the
	 * one place that flips it, so no component has to remember.
	 */
	centroid: [number, number] | null;
	/**
	 * "Is a state, has a code, and has a centroid" — not "has coordinates". The
	 * distinction is deliberate upstream: the UN Secretariat is among the largest
	 * speakers in the corpus and belongs on no globe.
	 */
	mappable: boolean;
	speeches: number;
	first_year: number;
	last_year: number;
}

export interface CountryMeasureRow {
	country_org: string;
	period: string;
	/** The speaker's own denominator: speeches it delivered in this period. */
	held: number;
	words: number;
	/** Speeches bearing the measure's terms. */
	speeches: number;
	/** Null whenever `sufficient` is false, so a withheld slice cannot be drawn. */
	speech_rate: number | null;
	/** Wilson 95% bounds of `speech_rate`; null exactly when the rate is. */
	speech_rate_low: number | null;
	speech_rate_high: number | null;
	sufficient: boolean;
	/**
	 * Optional because a row can legitimately withhold them. Until lexicon v5
	 * `atrocity_core` withheld both by construction — a union of overlapping
	 * terms cannot be counted without counting a speech twice — and reading the
	 * absence through `?? 0` published the withholding as `0.00 per 100,000
	 * words`. The union is gone; the optionality stays, so a consumer still has
	 * to decide what to show rather than read a fabricated zero.
	 */
	occurrences?: number;
	token_rate?: number | null;
}

export interface CountryMeasure {
	/**
	 * One kind since lexicon v5: a single lexicon pattern, or a derived measure
	 * published beside the terms. `sets` was the other, and a named group of
	 * terms offered as a measure is a grouping the analyst chose and the reader
	 * could not see inside.
	 */
	kind: 'terms';
	tier?: string;
	register?: string;
	/**
	 * See `Measure.derived_from`. The actor table resolves its links through it.
	 *
	 * @uncontracted Written only on a derived measure, and the lexicon declares none since v7.
	 */
	derived_from?: string;
	/** @uncontracted Written only on a derived measure, and the lexicon declares none since v7. */
	derived_minus?: string[];
	rows: CountryMeasureRow[];
}

/** One row of a speaker's keyness table. `self_reference` is a mark, not a filter. */
export interface Keyword {
	word: string;
	/** Occurrences in the speaker's own matched speeches. */
	target: number;
	/** Occurrences in the control set, or in the rest of the corpus when unmatched. */
	reference: number;
	g2: number;
	log_ratio: number;
	/**
	 * The conservative log ratio the table is ranked by; see `Word.lrc`. Absent
	 * from payloads written before that ranking, which are drawn by log ratio.
	 */
	lrc?: number;
	/** Dispersion over the speaker's matched speeches; see `Word`. */
	documents: number;
	meetings: number | null;
	dp: number;
	/**
	 * True when the word appears in the speaker's own canonical name. Mechanical
	 * and therefore partial upstream — it catches `federation` and misses
	 * `french` — so a false here is not a guarantee, and nothing may filter on it.
	 */
	self_reference: boolean;
}

export interface SpeakerAgenda {
	held: number;
	items: number;
	top: { item: string; speeches: number; share: number }[];
	other: { speeches: number; share: number };
	/** Share of the speaker's speeches in its three commonest agenda items. */
	concentration: number;
}

export interface SpeakerKeynessRow {
	country_org: string;
	/** Target speeches that found a control. The comparison's real denominator. */
	pairs: number;
	/** The speaker's own speeches, whether or not they could be matched. */
	held: number;
	coverage: number;
	short_strata: number;
	shortfall: number;
	sufficient: boolean;
	/**
	 * Which gate closed: `pairs`, `coverage`, or both. Empty when published.
	 * Two different objections, and a view that reported one for the other would
	 * tell a reader something untrue.
	 */
	withheld_because: string[];
	/**
	 * Null — never absent — whenever `sufficient` is false. The artefact writes
	 * every key at every row so that a missing table and a measured zero cannot
	 * be confused downstream.
	 */
	target_tokens: number | null;
	control_tokens: number | null;
	/** The words the speaker was tested on: the Bonferroni family of both tables. */
	tests?: number | null;
	keywords: Keyword[] | null;
	/** The same target against the whole corpus: what the matching improved on. */
	keywords_unmatched: Keyword[] | null;
	stability?: {
		repetitions: number;
		coverage_min: number;
		coverage_max: number;
		/**
		 * `low`/`high` are the observed range across the draws, and the figure
		 * prints those rather than the percentiles: at ten draws `p05` is
		 * interpolated above the smallest value, so a published draw that is the
		 * extreme of its own sample would sit outside a bracket beside it. The
		 * percentiles are kept because 05 reports the same pair for the
		 * whole-corpus keyness and the two should stay comparable.
		 */
		keyword_log_ratio: {
			word: string;
			median: number;
			low: number;
			high: number;
			p05: number;
			p95: number;
		}[];
	};
	agenda: SpeakerAgenda;
}

export interface SpeakerKeyness {
	meta: BaseMeta;
	matched_on: string[];
	minimum_pairs: number;
	minimum_pairs_rule: string;
	minimum_coverage: number;
	minimum_coverage_rule: string;
	control_rule: string;
	unmatched_rule: string;
	reading_rule: string;
	self_reference_rule: string;
	/** Absent from payloads written before the conservative ranking. */
	rank?: 'lrc';
	lrc_alpha?: number;
	rank_rule?: string;
	seed: number;
	repetitions: number;
	limit: number;
	speakers_total: number;
	speakers_considered: number;
	speakers_published: number;
	speakers_withheld: number;
	speakers: SpeakerKeynessRow[];
}

/**
 * How one speaker's own speeches divide across the five speaker groups.
 *
 * Counts and `seated_share` are written at every denominator, unlike the rates
 * in `measures`, and the asymmetry is deliberate rather than an oversight: a
 * share of a speaker's own known speeches is a fact about the record, not an
 * estimate from a sample. "Of the twelve speeches it gave, twelve were from a
 * seat" is exactly true at n=12; "33% of its speeches used the word" over three
 * speeches is not. The minimum guards the second and has nothing to say about
 * the first.
 */
export interface StandingRow {
	country_org: string;
	period: string;
	/** The speaker's own denominator. The five group counts sum to it. */
	held: number;
	seated: number;
	seated_share: number | null;
	/** Every declared group, including the zeros. An absent key would mean two things. */
	groups: Record<string, number>;
}

export interface Standing {
	groups: string[];
	/** The Charter's two kinds of membership. The other three are not one thing. */
	seated_groups: string[];
	seated_rule: string;
	membership_rule: string;
	rows: StandingRow[];
}

/**
 * Who stays silent when others say it. A speaker's denominator here is its
 * *exposed meetings*: meetings in which it took the floor while another speaker
 * used the word. `joined` counts those in which it used the word too. Procedural
 * turns are left out on both sides upstream, so an agenda title read aloud
 * neither exposes anybody nor counts as the presidency joining.
 */
export interface SilenceRow {
	country_org: string;
	period: string;
	exposed: number;
	joined: number;
	/** Null whenever `sufficient` is false, as a withheld rate is. */
	share: number | null;
	/** Wilson 95% bounds of `share`; null exactly when the share is. */
	share_low: number | null;
	share_high: number | null;
	sufficient: boolean;
	/**
	 * The ordered reading: meetings in which the speaker took the floor *after*
	 * another speaker's first use of the word, and those in which it then used
	 * it. A third of `exposed` fails that test — the speaker had finished
	 * before anyone else said the word. Optional only for a payload written
	 * before November 2026.
	 */
	exposed_after?: number;
	joined_after?: number;
	/** Null whenever `sufficient_after` is false. */
	share_after?: number | null;
	share_after_low?: number | null;
	share_after_high?: number | null;
	/** Its own flag: the stricter denominator is smaller. */
	sufficient_after?: boolean;
}

export interface SilencePeriod {
	period: string;
	/** Meetings in which at least one substantive speech used the word. */
	meetings: number;
	exposed: number;
	joined: number;
	/** `joined / exposed` over every speaker: the room's own average. */
	room_share: number | null;
	speakers_at_minimum: number;
	/** The same four figures on the ordered reading; see `SilenceRow.exposed_after`. */
	exposed_after?: number;
	joined_after?: number;
	room_share_after?: number | null;
	speakers_at_minimum_after?: number;
}

export interface Silence {
	measure: string;
	/** Below this many exposed meetings in a period, a speaker's share is withheld. */
	minimum_meetings: number;
	informative_zero_minimum: number;
	rule: string;
	/** What the ordered reading counts, with the corpus's own figures. */
	rule_after?: string;
	periods: SilencePeriod[];
	rows: SilenceRow[];
}

export interface Countries {
	meta: LexiconMeta;
	/** Below this many speeches in a period, a speaker's rates are withheld. */
	minimum_speeches: number;
	minimum_speeches_rule: string;
	rate_per_tokens: number;
	centroid_rule: string;
	/** ISO3 → the speakers sharing it. Never key a drawing on the code alone. */
	iso3_collisions: Record<string, string[]>;
	periods: CountryPeriod[];
	countries: Speaker[];
	standing: Standing;
	silence: Silence;
	measures: Record<string, CountryMeasure>;
	/** Same per-speaker periods, standing, and rates over substantive turns only. */
	substantive?: {
		periods: CountryPeriod[];
		standing: Standing;
		measures: Record<string, CountryMeasure>;
	};
}

/* --- 17_frames.py --------------------------------------------------------- *
 *
 * What the word is *doing*, as against how often it is said. Every number in
 * this block divides by occurrences of the node, never by speeches or tokens, so
 * a frame's share can rise in a year the rate falls.
 */

/** One frame's count and share of one slice. */
export interface FrameShare {
	frame: string;
	occurrences: number;
	/**
	 * Null — never absent — below the artefact's `minimum_occurrences`. The
	 * counts are written at every denominator; the share is withheld where the
	 * denominator cannot carry it, on the rule `11_countries.py` withholds a
	 * rate.
	 */
	share: number | null;
	share_low: number | null;
	share_high: number | null;
	/**
	 * Occurrences the frame's pattern reached before precedence was applied.
	 * Written on the corpus totals only: per slice it would be a second table
	 * nobody has asked a question of.
	 */
	matched?: number;
}

/** One frame's entry in the codebook, as `lib/node_frames.py` declares it. */
export interface FrameEntry {
	frame: string;
	/** Position in the order `classify()` tries the patterns; 1 is tried first. */
	precedence: number;
	/** The discursive act the construction evidences, in one sentence. */
	gloss: string;
	pattern: string;
	cased_pattern: string | null;
	/** Attested, quoted from the concordance line named by `example_line`. */
	example: string;
	example_line: string;
}

export interface FrameSlice {
	member: string;
	occurrences: number;
	sufficient: boolean;
	frames: FrameShare[];
}

export interface NodeFrames {
	meta: LexiconMeta;
	term: string;
	pattern: string;
	window: number;
	occurrences: number;
	speeches: number;
	minimum_occurrences: number;
	minimum_occurrences_rule: string;
	precedence_rule: string;
	unframed_rule: string;
	denominator_rule: string;
	codebook: FrameEntry[];
	totals: {
		frames: FrameShare[];
		frames_per_occurrence: { matched: number; occurrences: number }[];
	};
	morphology: {
		categories: { category: string; occurrences: number }[];
		forms: { form: string; occurrences: number; category: string }[];
	};
	by_year: {
		years: number[];
		occurrences: number[];
		minimum_occurrences: number;
		frames: Record<
			string,
			{
				occurrences: number[];
				share: (number | null)[];
				share_low: (number | null)[];
				share_high: (number | null)[];
			}
		>;
	};
	/** Keyed on the facet — `period`, `speaker_group` — then largest member first. */
	slices: Record<string, FrameSlice[]>;
	change: {
		method: string;
		null: string;
		minimum_occurrences: number;
		familywise_alpha: number;
		per_test_alpha: number;
		correction: string;
		trials: number;
		caveat: string;
		/** `RateBreak`, because the statistic and the null are 04's, not new ones. */
		tested: { frame: string; occurrences: number; result: RateBreak | null }[];
	};
	triangulation: {
		rule: string;
		runs: FrameRun[];
	};
}

/** One model run crossed against the frames. */
export interface FrameRun {
	run_id: string;
	model: string;
	rows: number;
	matched: number;
	coverage: number | null;
	speaker_position: FrameCrosstab;
	function: FrameCrosstab;
}

export interface FrameCrosstab {
	field: string;
	/** True for `function`, whose labels arrive pipe-joined and are split. */
	multi_label: boolean;
	labels: string[];
	rows: {
		frame: string;
		occurrences: number;
		/** Exceeds `occurrences` on a multi-label field; that is not a fault. */
		row_total: number;
		modal_label: string | null;
		modal_share: number | null;
		counts: { label: string; occurrences: number }[];
	}[];
}

/* --- 14_llm_annotate.py → 15_usage.py ------------------------------------- *
 *
 * The experimental layer, and the one place in this file where the shapes below
 * were not written by a person. A model read every occurrence of `genocide` and
 * said two things about each: which genocide it refers to, and what the speaker
 * is doing with the word. 15 aggregates those labels; nothing upstream of it
 * changes, and no figure elsewhere on this site reads any of it.
 *
 * `meta` is `BaseMeta` rather than `LexiconMeta` deliberately. The occurrence
 * identifiers are numbered by the lexicon, so a version is analytically
 * meaningful here — but the interface reads provenance through
 * `provenanceOf()`, which is total, and typing a field as present that the
 * pipeline may not write is the failure this file's own header warns about.
 */

/**
 * What a speaker is doing with the word, from the codebook's controlled list.
 *
 * Seven values, exhaustive and mutually exclusive, and the order below is the
 * order the codebook states them in — which is also the order the stacked bar
 * draws, so a reader comparing two delegations reads the same bands in the same
 * places. `not_applicable` belongs to false positives alone.
 */
export type Position =
	| 'asserts'
	| 'reports_without_position'
	| 'rejects'
	| 'conditional'
	| 'no_position'
	| 'unclear'
	| 'not_applicable';

/** Every speaker_position, always. An absent key and a measured zero cannot be confused. */
export type PositionCounts = Record<Position, number>;

/** Occurrences a model declined to place, by the field it declined on. */
export interface UsageAbstention {
	verdict_uncertain: number;
	referent_unclear: number;
	position_unclear: number;
}

/**
 * One published run, as every file of the layer lists them all.
 *
 * `model_annotations/genocide/published_runs.txt` names the runs, and the
 * first is the default: the one a page opens on. No run is the reference the
 * others are read against, so nothing here says which one is right.
 */
export interface UsageRun {
	run_id: string;
	/** The exact model identifier. */
	model: string;
	/** What the interface calls the model, e.g. "Mistral 5 Flash". */
	label: string;
	default: boolean;
	/** Where this run's three files are, under `usage/`, with its last slash; empty for the default. */
	path: string;
	/**
	 * Whether the model was asked through its maker's service.
	 *
	 * A hosted model can change behind its name, so a hosted run can be read
	 * but not repeated exactly; a self-hosted one pins the weights it used.
	 */
	hosted: boolean;
	run_date: string;
	reasoning_effort: string;
	occurrences_annotated: number;
	evidence_invalid: number;
	abstention: UsageAbstention;
	eligible: number;
}

/** What produced the labels, in enough detail to run it again or to reject it. */
export interface UsageModel {
	/** The exact API model identifier. Shown in mono, never paraphrased. */
	id: string;
	/** What the interface calls it in a sentence. */
	label: string;
	hosted: boolean;
	run_id: string;
	run_date: string;
	prompt_version: string;
	/** Controlled-list version whose rows were rendered into this run's prompt. */
	referents_version: string;
	/** 64 hex characters over the prompt text below. A changed prompt is a new run. */
	prompt_sha256: string;
	reasoning_effort: string;
	/** Requests actually sent, over every pass of the run. */
	requests: number;
	/** False where the manifest predates the recount and the number is the old one. */
	requests_recounted: boolean;
	occurrences_total: number;
	occurrences_annotated: number;
	parse_failures: number;
	evidence_invalid: number;
	abstention: UsageAbstention;
	tokens: { input: number; output: number };
	/**
	 * How the model was served. The weights revision, the server and the GPU are
	 * there for a self-hosted run alone; a hosted one names its service instead.
	 */
	runtime?: {
		route: string;
		served_model: string;
		api_base?: string;
		model_revision?: string;
		quantization?: string;
		vllm_version?: string;
		environments: { annotator: string; server: string };
		hardware?: { gpu_model: string; gpu_count: number };
		serving?: {
			max_model_len: number;
			reasoning_parser: string;
			tensor_parallel_size: number;
			prefix_caching: boolean;
			speculative_decoding: unknown;
			moe_backend: string | null;
		};
		reasoning: { parameter: string; value: string | boolean; location: string };
		sampling: { temperature: number; top_p: number };
		max_output_tokens: number;
	};
	truncation_count?: number;
}

/**
 * One entry of the controlled referent list.
 *
 * `iso3` and `years` are always strings and are often empty: they are
 * documentation on the list rather than coding, and the Holocaust has no
 * country code. `kind` is `case`, `historical` or `meta` in the list as
 * published; only `meta` is load-bearing here, because a meta referent is not a
 * genocide but a way of talking about the category, and the matrix groups those
 * columns apart rather than ranking them beside Rwanda.
 */
export interface UsageReferent {
	id: string;
	label: string;
	/** The definition shown verbatim to the model and human coders. */
	description: string;
	kind: string;
	iso3: string;
	years: string;
	/** First controlled-list version in which this identifier had this meaning. */
	since: number;
	/** First version that stopped offering it, or null while current. */
	retired_in: number | null;
	/** Assigned occurrences carrying this referent, across every speaker. */
	occurrences: number;
	/**
	 * Withdrawn from the controlled list, and kept only so that a run made
	 * before the withdrawal still has somewhere to put its counts.
	 */
	retired: boolean;
	/** What a retired referent became, or `''` when it became nothing. */
	superseded_by: string;
}

/**
 * One speaker, with the three denominators this view distinguishes.
 *
 * `occurrences` is every match; `eligible` is those the model judged a real use
 * of the word with a quotable evidence span behind it; `assigned` is the
 * eligible ones it could place on a concrete referent. The matrix counts
 * `assigned`, the speaker_position profile counts `eligible`, and the gap between the
 * three is stated rather than closed.
 */
export interface UsageActor {
	country_org: string;
	/** Null for the organisations, which hold no country code. */
	iso3: string | null;
	group: string;
	entity_type: string;
	occurrences: number;
	eligible: number;
	assigned: number;
	/** Whether `eligible` clears `minimum_occurrences`. Shares are withheld below it. */
	sufficient: boolean;
}

/** One filled square of the actor × referent table. Sparse: written only above zero. */
export interface UsageMatrixCell {
	/** The speaker's `country_org`, which is what every table here is keyed on. */
	actor: string;
	/** A `UsageReferent.id`. */
	referent: string;
	count: number;
	/**
	 * How many of this cell's occurrences any other model read differently, on
	 * any compared field. Zero where one model was published, which is not
	 * agreement: `agreement.state` tells those two apart.
	 */
	contested: number;
	/** The same occurrences divided by speaker_position. Sums to `count`. */
	positions: PositionCounts;
}

/** One speaker's whole speaker_position profile, over its eligible occurrences. */
export interface UsagePositionRow {
	actor: string;
	eligible: number;
	sufficient: boolean;
	positions: PositionCounts;
	/** Speeches holding those eligible occurrences, and those with one that rejects. */
	speeches: number;
	rejecting_speeches: number;
	/** Null — never absent — wherever `sufficient` is false. */
	share_rejects: number | null;
	/** The 95% Wilson bounds on that share. Null together with it. */
	share_low: number | null;
	share_high: number | null;
	/** The share of every other speaker's eligible occurrences that reject. */
	base_rejects?: number | null;
	/** Exact one-sided binomial p-value against `base_rejects`. */
	p_value?: number | null;
	/** Benjamini–Hochberg adjustment of `p_value` over the ranked speakers. */
	q_value?: number | null;
	/**
	 * Whether the speaker rejects more often than the rest of the Council, at a
	 * false discovery rate of 5% (`q_value <= 0.05`).
	 *
	 * **The flag a ranking has to be built on.** A share of 1 in 24 reads as
	 * more than the room, and it is a draw the room produces often.
	 */
	separated: boolean;
}

/**
 * The three moments the diffusion figure counts, in the order they rank.
 *
 * They are not three kinds of occurrence but three *firsts*, per delegation and
 * per referent: the first time it placed the word on that genocide at all, the
 * first time it asserted the characterisation, and the first time it refused the
 * word for it. One occurrence can be two of them — a delegation whose first
 * placed use already asserts crosses `mention` and `asserts` on the same line —
 * which is why the rank exists: it settles the order of two events a date and an
 * identifier cannot separate.
 */
export type UsageMilestone = 'mention' | 'asserts' | 'rejects';

/** One delegation's first crossing of one milestone, for one referent. */
export interface UsageDiffusionEvent {
	/** `YYYY-MM-DD`, the meeting's date. */
	date: string;
	/** The speaker's `country_org`, as everywhere else in this layer. */
	actor: string;
	milestone: UsageMilestone;
	/**
	 * The speaker_position of that first occurrence. Fixed under the last two milestones
	 * and any of the seven under `mention`, which is what makes it worth carrying
	 * — a first mention that is a rejection is a different fact from one that is
	 * a neutral legal reference.
	 */
	speaker_position: string;
	/** `<speech>#<ordinal>` — joins `KwicLine.id`. The locator for the event. */
	id: string;
}

/** One referent's whole chronology. Only referents with at least one event appear. */
export interface UsageDiffusionReferent {
	/** A `UsageReferent.id`. */
	id: string;
	/** Sorted by date, then identifier, then milestone rank. */
	events: UsageDiffusionEvent[];
	/**
	 * The size of the risk set: affiliations that spoke in a meeting where any
	 * assigned occurrence named this referent.
	 */
	exposed: number;
	/** Cumulative risk-set size by meeting date, for time-varying adoption shares. */
	exposed_series?: { date: string; exposed: number }[];
}

/**
 * When each delegation first said it, first asserted it, first refused it.
 *
 * The milestones are declared by the artefact rather than assumed by the
 * interface: a later run could count a fourth, and a figure that had the three
 * written into it would draw two of them and lose the third without saying so.
 */
export interface UsageDiffusion {
	milestones: UsageMilestone[];
	referents: UsageDiffusionReferent[];
}

/**
 * One year of the timeline: the eligible occurrences, divided by the model's
 * `concrete_case` answer. `no` is the word used as a legal category, inside a
 * title or a mandate, or in a general formula. The three answers sum to
 * `eligible`; a year with no occurrence is written as zeros, not left out.
 */
export interface UsageTimelineYear {
	year: number;
	eligible: number;
	concrete_case: Record<string, number>;
}

/** One (year, referent) count over assigned occurrences, as a matrix cell is. */
export interface UsageTimelineCell {
	year: number;
	referent: string;
	count: number;
	/** How many of `count` any other model labelled differently; 0 with one model. */
	contested: number;
}

/** Which cases the word is applied to, year by year, and how often to none. */
export interface UsageTimeline {
	/** The `concrete_case` answers counted, in the artefact's order. */
	answers: string[];
	years: UsageTimelineYear[];
	/** Sparse; ordered by year, then by the referent block's own order. */
	cells: UsageTimelineCell[];
}

/**
 * Who the eligible occurrences name as the victim, read from the model's
 * `victim_group` and grouped by `annotations/lexicon/victim_groups.csv`.
 *
 * Every eligible occurrence is one of four kinds, so a decade's four counts sum
 * to its eligible occurrences: `people` names a particular people, `unspecified`
 * a group that names none (civilians, victims), `ungrouped` a label the table
 * does not list yet, and `none` no victim at all.
 */
export interface UsageVictims {
	/** How many rows the grouping table holds, and how many a person has checked. */
	table: { rows: number; checked: number };
	/** Sorted by count, descending. */
	groups: { group: string; unspecified: boolean; count: number; actors: number }[];
	/** Every decade from the first eligible occurrence to the last, zero-filled. */
	decades: {
		decade: number;
		eligible: number;
		people: number;
		unspecified: number;
		ungrouped: number;
		none: number;
	}[];
	/** Sparse (group, decade) counts over `people` and `unspecified` occurrences. */
	cells: { group: string; decade: number; count: number }[];
	/** Sparse (group, speaker) counts over the same occurrences. */
	by_actor: { group: string; actor: string; count: number }[];
}

/**
 * One field two runs were compared on, over the occurrences both of them read.
 *
 * `observed` and `kappa` are the statistics `UsageAgreement` carries between the
 * two human coders, computed upstream by the same functions so that the two
 * tables can be read against each other — and null on the same degenerate
 * inputs, because "kappa could not be computed on one category" and "the two
 * runs agreed by chance" are different findings. `contested` is the count of
 * compared occurrences the two labelled differently, which is the number a
 * reader can go and look at.
 */
export interface UsageComparisonField {
	field: string;
	/** Occurrences both runs reached. The same for every field of one comparison. */
	n: number;
	observed: number | null;
	kappa: number | null;
	/**
	 * Whether kappa was suppressed rather than undefined.
	 *
	 * True where one rater's labels fell outside its commonest by less than one
	 * per cent, which is `verdict` in both runs: chance agreement under those
	 * marginals is 0.998, and 99.9% agreement divided by the 0.2% left over is
	 * the 0.000 the review found being published. A withheld kappa and one that
	 * was never defined are different findings and are written apart.
	 */
	kappa_withheld: boolean;
	/** That minority share itself, so a reader sees why rather than being told. */
	minority_share: number | null;
	/**
	 * Prevalence-adjusted kappa over the codebook's own category count.
	 *
	 * What to read where kappa is withheld: the agreement measured against a
	 * uniform chance rather than against the marginals that are the problem.
	 */
	pabak: number | null;
	contested: number;
}

/** One label's precision, recall and F1 — or its counts, below the support floor. */
export interface UsageClassRow {
	label: string;
	precision: number | null;
	recall: number | null;
	f1: number | null;
	support: number;
	predicted: number;
	correct: number;
	/**
	 * Whether the reference support cleared twenty.
	 *
	 * Below it the three rates are null and the counts are not: recall over a
	 * denominator of three moves in thirds, and an F1 computed on it has an
	 * interval wider than the scale it sits on.
	 */
	measurable: boolean;
}

/** One multi-label `function` label, taken as its own yes/no decision. */
export interface UsageLabelAgreement {
	label: string;
	/** How often each side applied it, in the order the two were handed in. */
	left: number;
	right: number;
	observed: number | null;
	kappa: number | null;
}

/**
 * One model asked the same question twice.
 *
 * A later run can carry rows over from an earlier one instead of asking again,
 * and a row compared with its own copy agrees with itself. Only `asked_again`
 * counts passages the model really answered twice; below `minimum` of them no
 * rate is published and `fields` is empty.
 */
export interface UsageRetest {
	run_id: string;
	retest_run_id: string;
	asked_again: number;
	/** Rows copied from the earlier run, which measure nothing. */
	carried: number;
	/** Passages asked twice and labelled identically on every compared field. */
	identical: number;
	minimum: number;
	sufficient: boolean;
	/**
	 * True when the compared runs were recorded on the same date (within-day retest).
	 *
	 * @uncontracted Written only when a retest pair shares a date; none of the committed pairs do.
	 */
	same_day_retest?: boolean;
	fields: UsageComparisonField[];
	function_jaccard: number | null;
}

/** How far two models place the same occurrences on one referent. Symmetric. */
export interface UsageReferentAgreement {
	referent: string;
	left: number;
	right: number;
	both: number;
	/** Null where either model placed the referent too rarely for a rate. */
	f1: number | null;
}

/**
 * Two published models over the occurrences both labelled.
 *
 * Neither side is the reference: exchanging left and right changes no figure.
 * Agreement measures how stable a label is across models and never whether it
 * is right, since both can misread a passage in the same way.
 */
export interface UsagePair {
	left_run_id: string;
	right_run_id: string;
	overlap: number;
	/** Occurrences the two differ on in at least one compared field. */
	contested_any: number;
	fields: UsageComparisonField[];
	/** `function` is multi-label: its mean set overlap, and that corrected for chance. */
	function_jaccard: number | null;
	function_alpha_masi: number | null;
	function_contested: number;
	function_labels: UsageLabelAgreement[];
	referents: UsageReferentAgreement[];
}

export interface UsageConsensusField {
	field: string;
	n: number;
	unanimous: number;
	unanimous_share: number;
	majority: number;
	majority_share: number;
	no_majority: number;
	no_majority_share: number;
	fleiss_kappa?: number | null;
}

/** Every published model at once, over the occurrences all of them labelled. */
export interface UsageConsensus {
	state: 'computed' | 'none';
	run_ids: string[];
	overlap: number;
	unanimous_all: number;
	contested_any: number;
	fields: UsageConsensusField[];
	function_unanimous: number;
	function_unanimous_share: number | null;
}

/** The published models against each other. The same block in every run's file. */
export interface UsageModelAgreement {
	state: 'computed' | 'none';
	pairs: UsagePair[];
	consensus: UsageConsensus;
	retest: UsageRetest[];
}

/** This run's occurrences that any other published model read differently. */
export interface UsageContested {
	/** Occurrences this run and at least one other both labelled. */
	compared: number;
	any: number;
	fields: Record<string, number>;
}

/** Agreement between two coders on one field, or null while it cannot be computed. */
export interface UsageAgreement {
	field: string;
	observed: number | null;
	kappa: number | null;
	kappa_withheld: boolean;
	minority_share: number | null;
	pabak: number | null;
	n: number;
}

/** The two coders on `function`, which is a set and not a label. */
export interface UsageFunctionAgreement {
	n: number;
	jaccard: number | null;
	alpha_masi: number | null;
	labels: UsageLabelAgreement[];
}

/**
 * One sampling frame of the gold sample, and how much of it has been coded.
 *
 * The three frames answer different questions and are reported separately or
 * not at all. `weighted` says which reading a frame takes: an equal-probability
 * frame is weighted back to the corpus and estimates accuracy over it; a
 * purposive one is not, because there is no population its rate is a rate of.
 */
export interface UsageGoldFrame {
	frame: string;
	rows: number;
	occurrences: number;
	coded: number;
	double_coded?: number;
	weighted: boolean;
}

export interface UsageModelScore {
	field: string;
	n: number;
	accuracy: number;
	/** Averaged over the classes clearing the support floor, or null where none does. */
	macro_f1: number | null;
	/** Each class counting for as many occurrences as it holds: the figure to read
	 * for `referent`, whose distribution is genuinely long-tailed. */
	weighted_f1: number | null;
	support_floor: number;
	classes_measured: number;
	classes_withheld: number;
	abstention_rate: number;
	/**
	 * Double-coded occurrences, and how many of them this field's score left out.
	 *
	 * The reference is the label the two coders agreed on, which is right and is
	 * also the easy subset, and it is a different subset for every field. A score
	 * read without `excluded_share` is a score over an unstated denominator.
	 */
	double_coded: number;
	excluded: number;
	excluded_share: number | null;
	classes: UsageClassRow[];
}

/**
 * The human evaluation set, and its honest state.
 *
 * The arrays are empty until there is something to put in them, and the state
 * says which of the three situations that is. An empty `human_agreement` under
 * `not_started` means nobody has coded yet; the interface says so rather than
 * drawing an empty table that reads as a measured zero.
 */
export interface UsageGold {
	sample_size: number;
	unique_occurrences: number;
	coders: { coder: string; rows: number }[];
	double_coded: number;
	adjudicated: number;
	/** One row per sampling frame. Empty where no candidate file was read. */
	frames: UsageGoldFrame[];
	human_agreement: UsageAgreement[];
	human_function: UsageFunctionAgreement;
	/** Every published run against the same human labels, in published order. */
	model_scores: { run_id: string; fields: UsageModelScore[]; function_jaccard: number | null }[];
	state: 'not_started' | 'in_progress' | 'complete';
}

export interface Usage {
	meta: BaseMeta;
	/** Every published run, the default first. The same list in every run's file. */
	runs: UsageRun[];
	/** The run this file aggregates. */
	model: UsageModel;
	/** The prompt the run was made with, verbatim. Published, not summarised. */
	prompt: string;
	/** Sorted by occurrences, descending. */
	referents: UsageReferent[];
	/** Sorted by assigned occurrences, descending. */
	actors: UsageActor[];
	/** Below this many eligible occurrences, a speaker's shares are withheld. */
	minimum_occurrences: number;
	matrix: UsageMatrixCell[];
	position_by_actor: UsagePositionRow[];
	diffusion: UsageDiffusion;
	timeline: UsageTimeline;
	victims: UsageVictims;
	contested: UsageContested;
	agreement: UsageModelAgreement;
	gold: UsageGold;
}

/**
 * Another model's compared labels for one occurrence.
 *
 * Carried in full rather than only for the fields that differ, so that a reader
 * can see the other reading whole. `function` is pipe-joined without spaces.
 */
export interface UsageAlternative {
	verdict: string;
	quotation: string;
	concrete_case: string;
	speaker_position: string;
	function: string;
	referent: string;
}

/**
 * One annotated occurrence, fetched only when a reader opens a cell.
 *
 * `id` is the KWIC line identifier and the only join this artefact offers: the
 * sentence, the date, the delegation and the record symbol all come from
 * `kwic/genocide.json`, and are not duplicated here.
 */
export interface UsageOccurrence {
	/** `<speech>#<ordinal>` — joins `KwicLine.id`. */
	id: string;
	/** 64 hex characters, stable across runs. The annotation's own key. */
	occurrence_id: string;
	verdict: string;
	quotation: string;
	/**
	 * Whether the word is applied to a determinate case here: `yes`, `no`,
	 * `unclear` or `not_applicable`. Annotation schema 3's central field.
	 */
	concrete_case: string;
	speaker_position: string;
	/** One or more rhetorical functions, pipe-joined without spaces. */
	function: string;
	referent: string;
	/** A referent the model proposed but the controlled list does not carry. */
	proposed_referent: string;
	/**
	 * The six fields annotation schema 3 added, and the reason a v2 run is worth
	 * paying for. **A run coded against schema 2 carries every one of them as an
	 * empty string** — `lib.llm.resolve_row` translates what schema 2 measured
	 * and refuses to guess what it did not, so an empty value here means "this
	 * run never asked", not "the answer is nothing". Render an empty one as
	 * absent and never as an answer.
	 */
	referent_source: string;
	accused_actor: string;
	victim_group: string;
	/**
	 * The group `annotations/lexicon/victim_groups.csv` counts `victim_group`
	 * under, so "the Jewish people" and "Jews" count together; empty where the
	 * label is empty or the table does not list it. Never a rewrite of the label.
	 */
	victim_group_grouped: string;
	own_state_accused: string;
	salience: string;
	/** One sentence on why the position and the case decision are what they are. */
	rationale: string;
	/** The span the model says supports its labels, verbatim from the speech. */
	evidence_quote: string;
	/** False when that span could not be found in the speech it names. */
	evidence_valid: boolean;
	/** The compared fields any other model read differently, in `COMPARED_FIELDS` order. */
	contested: string[];
	/** The models that differed, by run id. Empty exactly where `contested` is. */
	alts: Record<string, UsageAlternative>;
}

export interface UsageOccurrences {
	meta: BaseMeta;
	occurrences: UsageOccurrence[];
}

/* --- export_web.py: usage/referents.json, cut from usage/occurrences.json --- */

export interface UsageReferents {
	meta: BaseMeta;
	/** Every published run, so a referent filter can offer them without `usage.json`. */
	runs: UsageRun[];
	/**
	 * Line id → referent id, for every occurrence the run placed on a referent.
	 * An unplaced occurrence is absent, so a referent filter never keeps it.
	 */
	placements: Record<string, string>;
}

/* --- 04_series.py: series/decomposition.json ------------------------------ */

export interface DecompositionRow {
	from: number;
	to: number;
	rate_from: number;
	rate_to: number;
	change: number;
	/** The part of `change` from the groups' shares of speeches moving. */
	composition: number;
	composition_ci95: [number, number];
	/** The part from the rate moving inside the same groups. */
	within: number;
	within_ci95: [number, number];
	/** The share of each decade's speeches in groups that both decades have. */
	common: [number, number];
	largest: { group: string; contribution: number }[];
	group_column: string;
}

export interface Decomposition {
	meta: BaseMeta;
	term: string;
	unit: string;
	periods: string;
	method: string;
	/** The two sets of speeches the split is computed over, the preferred one first. */
	populations: { id: string; label: string; definition: string; speeches: number }[];
	/** Population id, then grouping column, then one row per pair of decades. */
	splits: Record<string, Record<string, DecompositionRow[]>>;
}

/* --- 22_institutional.py: institutional/institutional.json ---------------- */

export interface InstitutionalOutcome {
	outcome: string;
	label: string;
	meetings: number;
	speeches: number;
	words: number;
	genocide_speeches: number;
	genocide_occurrences: number;
	sufficient: boolean;
	speech_rate: number | null;
	speech_rate_low: number | null;
	speech_rate_high: number | null;
	token_rate: number | null;
	top_frames: { frame: string; occurrences: number; share: number }[];
}

export interface InstitutionalPresidency {
	country_org: string;
	years_presided: number;
	presided_meetings: number;
	presided_speeches: number;
	presided_genocide: number;
	presided_rate: number | null;
	presided_rate_low: number | null;
	presided_rate_high: number | null;
	same_year_other_speeches: number;
	same_year_other_rate: number | null;
	rate_ratio: number | null;
}

export interface InstitutionalUnBranch {
	branch: string;
	label: string;
	speeches: number;
	meetings: number;
	words: number;
	genocide_speeches: number;
	genocide_occurrences: number;
	sufficient: boolean;
	speech_rate: number | null;
	speech_rate_low: number | null;
	speech_rate_high: number | null;
	token_rate: number | null;
	top_roles: { role: string; speeches: number }[];
}

export interface SubstitutionSlice {
	meetings: number;
	non_genocide_speeches: number;
	substitute_speeches: number;
	sufficient: boolean;
	substitute_rate: number | null;
	substitute_rate_low: number | null;
	substitute_rate_high: number | null;
	by_term: Record<string, { speeches: number; rate: number | null }>;
}

export interface SubstitutionOverall extends SubstitutionSlice {
	scope: string;
}

export interface SubstitutionByGroup extends SubstitutionSlice {
	speaker_group: string;
}

export interface SubstitutionByDecade extends SubstitutionSlice {
	decade: number;
}

export interface Institutional {
	meta: LexiconMeta;
	outcomes: InstitutionalOutcome[];
	presidency: InstitutionalPresidency[];
	un_roles: {
		total_speeches: number;
		total_meetings: number;
		minimum_speeches: number;
		branches: InstitutionalUnBranch[];
	};
	substitution: {
		terms: string[];
		alternatives: string[];
		minimum_speeches: number;
		genocide_meetings: number;
		by_decade: {
			decade: number;
			substantive_speeches: number;
			atrocity_speeches: number;
			sufficient: boolean;
			counts: Record<string, number>;
			shares: Record<string, number | null>;
		}[];
		within_meeting: {
			overall: SubstitutionOverall;
			by_speaker_group: SubstitutionByGroup[];
			by_decade: SubstitutionByDecade[];
		};
	};
	agenda_crosswalk: {
		raw_distinct: number;
		canonical_distinct: number;
		collapsed_variants: number;
		speeches_remapped: number;
		unified: {
			canonical: string;
			speeches_remapped: number;
			raw_variants: { raw: string; speeches: number }[];
		}[];
	};
	ocr_quality: {
		method: string;
		baseline_decade: number | null;
		decades: {
			decade: number;
			speeches: number;
			tokens: number;
			digit_letter_per_10k: number;
			consonant_garble_per_10k: number;
			spaced_runs_per_10k: number;
			combined_noise_per_10k: number;
			ratio_to_latest: number | null;
		}[];
	};
}
