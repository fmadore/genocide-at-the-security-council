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

export interface AnnualSeries {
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
	/** Null exactly where `speech_rate` is: one withholding rule blanks all three. */
	speech_rate_low: (number | null)[];
	speech_rate_high: (number | null)[];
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
	tests?: { keywords: number; keywords_unmatched: number };
	keywords: Word[];
	keywords_unmatched: Word[];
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
}

export interface ScopeDelegation extends ScopeCut {
	country_org: string;
}

export interface ScopeIndex extends Pick<MeetingIndex, 'meta' | 'corpus' | 'scopes'> {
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

/** What produced the labels, in enough detail to run it again or to reject it. */
export interface UsageModel {
	/** The exact API model identifier. Shown in mono, never paraphrased. */
	id: string;
	run_id: string;
	run_date: string;
	prompt_version: string;
	/** Controlled-list version whose rows were rendered into this run's prompt. */
	referents_version: string;
	/** 64 hex characters over the prompt text below. A changed prompt is a new run. */
	prompt_sha256: string;
	reasoning_effort: string;
	/**
	 * Requests actually sent, over every pass of the run.
	 *
	 * Not requests intended: the counter that produced the first Gemini
	 * manifest added the size of each pass's intention, whether or not the batch
	 * quota let it create a single job, and reported 7,966 over a corpus of
	 * 3,273. `requests_recounted` is true where the since-retired `tools/recount_run.py` had
	 * re-derived the figure from the run's own raw receipts, and false where the
	 * manifest predates that and the number is the old one.
	 */
	requests: number;
	requests_recounted: boolean;
	occurrences_total: number;
	occurrences_annotated: number;
	parse_failures: number;
	evidence_invalid: number;
	/** Occurrences the model declined to place, by the field it declined on. */
	abstention: { verdict_uncertain: number; referent_unclear: number; position_unclear: number };
	tokens: { input: number; output: number };
	/** Present only for self-hosted runs; historical hosted manifests stay untouched. */
	runtime?: {
		route: string;
		served_model: string;
		model_revision: string;
		quantization: string;
		vllm_version: string;
		environments: { annotator: string; server: string };
		hardware: { gpu_model: string; gpu_count: number };
		serving: {
			max_model_len: number;
			reasoning_parser: string;
			tensor_parallel_size: number;
			prefix_caching: boolean;
			speculative_decoding: unknown;
			moe_backend: string | null;
		};
		reasoning: { parameter: string; value: string; location: string };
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
	 * How many of this cell's occurrences a second instrument read differently.
	 *
	 * Zero where no comparison run was made, which is not agreement: the
	 * `comparison` block's own `state` is what tells those two apart, and every
	 * surface that draws this number has to read that first.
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
	 * The risk set: each affiliation that spoke in a meeting where any assigned
	 * occurrence named this referent, with the date of the first such meeting.
	 * Absent from payloads built before 24 September 2026.
	 */
	exposed?: { actor: string; date: string }[];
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
	/** How many of `count` the comparison run labelled differently; 0 without one. */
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
 * One model asked the same question twice: the noise floor of a single instrument.
 *
 * Two models disagreeing on a fifth of the speaker_position labels means nothing until a
 * reader knows how far one model disagrees with itself. `retest_run_id` names
 * another committed run of the same model with the byte-identical prompt, and
 * every statistic is the one the cross-model table carries, computed by the
 * same code, so the two can be laid over each other.
 */
export interface UsageRetest {
	/** `published` or `comparison`: which of the two runs this is the floor for. */
	which: string;
	model: string;
	run_id: string;
	retest_run_id: string;
	overlap: number;
	fields: UsageComparisonField[];
	function_jaccard: number | null;
	/** Occurrences the two calls labelled identically on all five fields. */
	identical: number;
}

/**
 * A second model's answers to the same questionnaire — or the empty block that
 * says none was bought.
 *
 * The keys are the same in both states: under `none` the strings are empty, the
 * counts are zero and `fields` is an empty array, the idiom `UsageGold` uses to
 * leave its own tables empty until they can be computed. Nothing downstream has
 * to special-case an absence that is the ordinary case.
 *
 * **What agreement here is.** Two models agreeing measures the stability of a
 * label across instruments and never its accuracy: both can be wrong about a
 * passage in the same way, and neither has been checked against anything. The
 * human gold sample is the only calibration in this artefact, and every surface
 * that prints one of these numbers has to say so.
 *
 * The counts describing the *run* — `occurrences_annotated`, `abstention`,
 * `evidence_invalid` — are over all of its rows. The ones describing the
 * *comparison* are over `overlap` alone, because a run that annotated half the
 * corpus and agreed on all of it is not the finding a run that annotated all of
 * it and agreed on half is.
 */
export interface UsageComparison {
	state: 'computed' | 'none';
	run_id: string;
	/** The comparison model's own API identifier. Empty under `none`. */
	model: string;
	run_date: string;
	reasoning_effort: string;
	/**
	 * The prompt the comparison was made with.
	 *
	 * Equal to the published run's, byte for byte: a second opinion made from
	 * different instructions is an answer to a different question, and 15 refuses
	 * to publish one. Carried anyway so the page can state it rather than assume it.
	 */
	prompt_sha256: string;
	occurrences_annotated: number;
	/** Occurrences carrying a label from both runs. Every statistic below is over these. */
	overlap: number;
	evidence_invalid: number;
	abstention: { verdict_uncertain: number; referent_unclear: number; position_unclear: number };
	/** The four single-label fields. Empty where the two runs overlap nowhere. */
	fields: UsageComparisonField[];
	/**
	 * Per referent, how far the two instruments place the same occurrences there.
	 *
	 * A cross-instrument F1 and never an accuracy: it says how reliably a
	 * referent survives being read by a second model. The diffusion figure
	 * withholds a curve below 0.8 on this number, because a chronology of a
	 * referent the two instruments agree on three times in five is a chronology
	 * of one model's habits.
	 */
	referents: UsageClassRow[];
	/** `function` is multi-label and carries no kappa; this is its mean set overlap. */
	function_jaccard: number | null;
	/**
	 * Krippendorff's alpha under the MASI distance, over the same field.
	 *
	 * What the mean overlap cannot say: eight labels of which two are
	 * near-universal give a comfortable overlap between readings that are barely
	 * distinguishing anything, and alpha corrects for exactly that.
	 */
	function_alpha_masi: number | null;
	/** Which label the disagreement is in, which is what a prompt is revised against. */
	function_labels: UsageLabelAgreement[];
	function_contested: number;
	/** Compared occurrences the two runs differ on in at least one of the five fields. */
	contested_any: number;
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
	model_vs_human: UsageModelScore[];
	/**
	 * The comparison run against the same human labels, scored the same way.
	 *
	 * Beside `model_vs_human` rather than instead of it: the published run is the
	 * one every count on the page is made of, and the second opinion is scored
	 * here only so that the two can be read against the same reference. Empty
	 * until there is both a coded sample and a comparison run.
	 */
	model_vs_human_comparison: UsageModelScore[];
	state: 'not_started' | 'in_progress' | 'complete';
}

export interface UsagePairwiseComparison {
	left_run_id: string;
	left_model: string;
	right_run_id: string;
	right_model: string;
	overlap: number;
	fields: UsageComparisonField[];
	referents: UsageClassRow[];
	function_alpha_masi: number | null;
	function_jaccard: number | null;
	function_contested: number;
	contested_any: number;
}

export interface UsageConsensusField {
	field: string;
	n: number;
	unanimous: number;
	majority: number;
	no_majority: number;
	unanimous_share: number;
}

export interface UsageConsensusModel {
	role: string;
	run_id: string;
	model: string;
}

export interface UsageConsensus {
	state: 'computed' | 'none';
	models: UsageConsensusModel[];
	overlap: number;
	unanimous_all: number;
	contested_any: number;
	fields: UsageConsensusField[];
	function_unanimous: number;
	function_unanimous_share: number | null;
}

export interface Usage {
	meta: BaseMeta;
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
	/** A second model over the same occurrences, or the block that says none was run. */
	comparison: UsageComparison;
	/** All comparison instruments run against the published run, in pointer order. */
	comparisons?: UsageComparison[];
	/** Pairwise cross-instrument agreement between comparison runs. */
	pairwise_comparisons?: UsagePairwiseComparison[];
	/** Multi-instrument consensus across the published run and all comparison runs. */
	consensus?: UsageConsensus;
	/** Each model against another run of itself. Empty where no sibling run exists. */
	retest: UsageRetest[];
	gold: UsageGold;
}

/**
 * The comparison run's own compared labels for one occurrence.
 *
 * Carried in full rather than only for the fields that differ, so that a reader
 * told an occurrence is contested can see the other reading whole without
 * loading a second run. `function` is pipe-joined without spaces, as the
 * published field is.
 */
export interface UsageAlternative {
	verdict: string;
	quotation: string;
	concrete_case?: string;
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
	/**
	 * The fields a second opinion read differently: a subset of `verdict`,
	 * `quotation`, `speaker_position`, `function` and `referent`, in that order.
	 *
	 * Empty in three different situations — no comparison run, a comparison run
	 * that never reached this occurrence, and one that reached it and agreed —
	 * because the state of a whole run does not belong in 6,092 rows. The
	 * `comparison` block's `state` and `overlap` are what tell those apart.
	 */
	contested: string[];
	/** The first differing comparison reading, non-null exactly where `contested` is not empty. */
	alt: UsageAlternative | null;
	/** Per-comparison-run readings keyed by `run_id`, for every comparison run that differed. */
	alts?: Record<string, UsageAlternative>;
}

export interface UsageOccurrences {
	meta: BaseMeta;
	occurrences: UsageOccurrence[];
}

/* --- export_web.py: usage/referents.json, cut from usage/occurrences.json --- */

export interface UsageReferents {
	meta: BaseMeta;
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
	/** The part from the rate moving inside the same groups. */
	within: number;
	largest: { group: string; contribution: number }[];
	group_column: string;
}

export interface Decomposition {
	meta: BaseMeta;
	term: string;
	unit: string;
	periods: string;
	method: string;
	splits: Record<string, DecompositionRow[]>;
}
