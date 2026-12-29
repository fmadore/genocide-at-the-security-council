/**
 * Fetching the pipeline's artefacts.
 *
 * Everything is a static JSON file under `static/data/`, so there is no API and
 * no server. What there is instead is a cache: the concordance for one term is
 * up to 10 MB, and a reader who moves between views should not pay for it
 * twice. It has a ceiling — see `KEEP` — because the two artefacts fetched by
 * name have no natural one, and a session that opened every term used to hold
 * all of them.
 */

import { browser } from '$app/env';
import { asset } from '$app/paths';
import type { AssetPath } from '$app/types';
import { offlineCeilings } from './offline';
import type {
	AnnualSeries,
	Breakdowns,
	ChangePoints,
	Collocates,
	Countries,
	Decomposition,
	Events,
	Institutional,
	Keyness,
	KwicFile,
	KwicIndex,
	Meeting,
	MeetingIndex,
	MonthlySeries,
	Network,
	NodeFrames,
	PeriodSeries,
	SlicedCollocates,
	ScopeIndex,
	SpeakerKeyness,
	Usage,
	UsageOccurrences,
	UsageReferents
} from './types';

const cache = new Map<string, Promise<unknown>>();

type JsonRecord = Record<string, unknown>;
type Validator = (payload: JsonRecord, path: string) => void;

/**
 * The four kinds the boundary can check without knowing what an artefact means.
 *
 * `REQUIRED` names a kind per key, and `json()` enforces it, which is why the
 * validators below hold no `must be an array` lines: a structural requirement
 * stated twice is two statements that can disagree, and the one that loses is
 * always the one further from the fetch.
 *
 * `number` is `Number.isFinite` rather than `typeof === 'number'`: NaN and the
 * infinities are all of type number, and a coverage that failed to compute
 * upstream would otherwise pass the boundary and reach a figure as "NaN%".
 */
type Kind = 'object' | 'array' | 'number' | 'string';
type Shape = Readonly<Record<string, Kind>>;

const isRecord = (value: unknown): value is JsonRecord =>
	typeof value === 'object' && value !== null && !Array.isArray(value);

/** The test for each kind, and the sentence a payload that fails it earns. */
const KINDS: Record<Kind, { holds: (value: unknown) => boolean; must: string }> = {
	object: { holds: isRecord, must: 'must be an object' },
	array: { holds: Array.isArray, must: 'must be an array' },
	number: { holds: (value) => Number.isFinite(value), must: 'must be a finite number' },
	string: { holds: (value) => typeof value === 'string', must: 'must be a string' }
};

/**
 * Read a top-level key the shape has already vouched for.
 *
 * Not a check: `json()` has run every entry in the artefact's `REQUIRED` shape
 * over the record before any validator sees it, so re-testing the kind here
 * would be the duplication this arrangement removed. Nested keys are a
 * different matter — `REQUIRED` describes the top level only — and those still
 * go through `requireRecord`/`requireArray`.
 */
const arrayAt = (record: JsonRecord, key: string) => record[key] as unknown[];
const recordAt = (record: JsonRecord, key: string) => record[key] as JsonRecord;

function requireRecord(record: JsonRecord, key: string, path: string): JsonRecord {
	const value = record[key];
	if (!isRecord(value)) throw new Error(`${path}.${key} must be an object.`);
	return value;
}

function requireArray(record: JsonRecord, key: string, path: string): unknown[] {
	const value = record[key];
	if (!Array.isArray(value)) throw new Error(`${path}.${key} must be an array.`);
	return value;
}

/**
 * Every artefact carries a `meta`, and every one of them must say what wrote it
 * and when. Run for all of them from `json()` rather than as the first line of
 * fifteen validators: provenance is the one requirement this project does not
 * let an artefact opt out of.
 */
function validateMeta(record: JsonRecord, path: string): void {
	const meta = recordAt(record, 'meta');
	if (typeof meta.script !== 'string' || typeof meta.generated !== 'string') {
		throw new Error(`${path}.meta must identify its script and generation time.`);
	}
}

/** A series over periods: every column as long as the periods it is read against. */
const validatePeriods = (record: Record<string, unknown>, path: string, fields: string[]) => {
	const periods = arrayAt(record, 'periods');
	const corpus = recordAt(record, 'corpus');
	for (const field of ['speeches', 'words', 'meetings']) {
		if (requireArray(corpus, field, `${path}.corpus`).length !== periods.length) {
			throw new Error(`${path}.corpus.${field} must align with periods.`);
		}
	}
	if ('corpora' in record) {
		for (const [name, corpusSlice] of Object.entries(recordAt(record, 'corpora'))) {
			if (!isRecord(corpusSlice)) throw new Error(`${path}.corpora.${name} must be an object.`);
			for (const field of ['speeches', 'speech_rate', 'speech_rate_low', 'speech_rate_high']) {
				if (requireArray(corpusSlice, field, `${path}.corpora.${name}`).length !== periods.length) {
					throw new Error(`${path}.corpora.${name}.${field} must align with periods.`);
				}
			}
		}
	}
	// A band drawn from bounds one period short would slide every later year's
	// interval onto the wrong year without failing anywhere.
	for (const [name, measure] of Object.entries(recordAt(record, 'terms'))) {
		if (!isRecord(measure)) throw new Error(`${path}.terms.${name} must be an object.`);
		for (const field of fields) {
			if (requireArray(measure, field, `${path}.terms.${name}`).length !== periods.length) {
				throw new Error(`${path}.terms.${name}.${field} must align with periods.`);
			}
		}
	}
};

const BOUNDED = ['speeches', 'speech_rate', 'speech_rate_low', 'speech_rate_high'];

const validateQuarterly: Validator = (record, path) => validatePeriods(record, path, BOUNDED);

const validateAnnual: Validator = (record, path) => {
	validatePeriods(record, path, BOUNDED);
	// The same shares without the procedural turns, read against the same years.
	const periods = arrayAt(record, 'periods');
	const substantive = recordAt(record, 'substantive');
	const aligned = (owner: Record<string, unknown>, fields: string[], where: string) => {
		for (const field of fields) {
			if (requireArray(owner, field, where).length !== periods.length) {
				throw new Error(`${where}.${field} must align with periods.`);
			}
		}
	};
	aligned(substantive, ['speeches', 'sufficient'], `${path}.substantive`);
	for (const [name, measure] of Object.entries(recordAt(substantive, 'terms'))) {
		if (!isRecord(measure)) throw new Error(`${path}.substantive.terms.${name} must be an object.`);
		aligned(measure, BOUNDED, `${path}.substantive.terms.${name}`);
	}
};

const validateMonthly: Validator = (record, path) => {
	// A month carries no interval: most hold too few speeches for a rate at all.
	validatePeriods(record, path, ['speeches', 'speech_rate']);
	const periods = arrayAt(record, 'periods');
	const years = arrayAt(record, 'years');
	const sufficient = arrayAt(record, 'sufficient');
	// The grid must be complete. The view indexes a cell by (year, month) and a
	// ragged payload would not fail — it would draw January's figure in
	// February's square for every year after the gap.
	if (periods.length !== years.length * 12) {
		throw new Error(
			`${path} must hold a complete grid: ${years.length} years is ${years.length * 12} ` +
				`months, and it carries ${periods.length}.`
		);
	}
	if (sufficient.length !== periods.length) {
		throw new Error(`${path}.sufficient must align with periods.`);
	}
	requireRecord(recordAt(record, 'month_of_year'), 'measures', `${path}.month_of_year`);
	// Substantive rather than structural, and the same check `validateCountries`
	// makes: the figure draws exactly the cells that claim to be sufficient, so a
	// sufficient cell with no rate would reach the grid as a null — and on a
	// heatmap a null is drawn in the colour a measured zero has.
	for (const [name, measure] of Object.entries(recordAt(record, 'terms'))) {
		if (!isRecord(measure)) throw new Error(`${path}.terms.${name} must be an object.`);
		const rates = requireArray(measure, 'speech_rate', `${path}.terms.${name}`);
		if (rates.length !== periods.length) {
			throw new Error(`${path}.terms.${name}.speech_rate must align with periods.`);
		}
		const wrong = rates.findIndex((rate, index) => sufficient[index] && !Number.isFinite(rate));
		if (wrong >= 0) {
			throw new Error(
				`${path}.terms.${name} claims ${periods[wrong]} is sufficient without a rate.`
			);
		}
	}
};

const validateChangePoints: Validator = (record, path) => {
	requireRecord(recordAt(record, 'inference'), 'series', `${path}.inference`);
};

const validateEvents: Validator = (record, path) => {
	for (const [index, event] of arrayAt(record, 'events').entries()) {
		if (
			!isRecord(event) ||
			typeof event.date !== 'string' ||
			typeof event.source_url !== 'string'
		) {
			throw new Error(`${path}.events[${index}] lacks a date or primary-source URL.`);
		}
	}
};

const validateMeetingIndex: Validator = (record, path) => {
	const corpus = recordAt(record, 'corpus');
	const corpusSpeeches = corpus.speeches;
	const corpusMeetings = corpus.meetings;
	if (!Number.isInteger(corpusSpeeches) || !Number.isInteger(corpusMeetings)) {
		throw new Error(`${path}.corpus must carry integer speech and meeting denominators.`);
	}

	const expected = ['word', 'vocabulary', 'debate'];
	const scopes = arrayAt(record, 'scopes');
	const ids: string[] = [];
	for (const [index, value] of scopes.entries()) {
		if (!isRecord(value)) throw new Error(`${path}.scopes[${index}] must be an object.`);
		ids.push(String(value.id));
		if (
			!Number.isInteger(value.speeches) ||
			!Number.isInteger(value.meetings) ||
			Number(value.speeches) > Number(corpusSpeeches) ||
			Number(value.meetings) > Number(corpusMeetings)
		) {
			throw new Error(`${path}.scopes[${index}] must fit inside the fixed corpus denominator.`);
		}
	}
	if (ids.join(',') !== expected.join(',')) {
		throw new Error(`${path}.scopes must declare word, vocabulary and debate in that order.`);
	}
	if (Number((scopes[0] as JsonRecord).speeches) > Number((scopes[1] as JsonRecord).speeches)) {
		throw new Error(`${path}.scopes.word must be contained by scopes.vocabulary.`);
	}
};

/**
 * The meeting index's refusals, plus the two cuts the scope control drives.
 *
 * Each cut is checked against its own `held` rather than against the corpus
 * total, because that is the number the site divides by: a reading set larger
 * than the population it was selected from would draw a share above one and
 * look like a finding.
 */
const validateScopeIndex: Validator = (record, path) => {
	validateMeetingIndex(record, path);
	for (const key of ['years', 'delegations']) {
		for (const [index, cut] of arrayAt(record, key).entries()) {
			if (!isRecord(cut) || !Number.isInteger(cut.held)) {
				throw new Error(`${path}.${key}[${index}] must carry its own integer denominator.`);
			}
			const sets = recordAt(cut, 'scopes');
			for (const id of ['word', 'vocabulary', 'debate']) {
				if (!Number.isInteger(sets[id]) || Number(sets[id]) > Number(cut.held)) {
					throw new Error(`${path}.${key}[${index}].scopes.${id} must fit inside its own held.`);
				}
			}
		}
	}
};

const validateCountries: Validator = (record, path) => {
	// The membership block is drawn as a composition: five bands that fill a
	// speaker's own denominator. If they do not sum to it, the bar comes up short
	// and the missing speeches are drawn as background — a gap that reads as a
	// sixth, unnamed status. 11 reconciles this upstream; the interface refuses a
	// payload it cannot draw honestly rather than trusting that it ran.
	const standing = recordAt(record, 'standing');
	const groups = requireArray(standing, 'groups', `${path}.standing`);
	requireArray(standing, 'seated_groups', `${path}.standing`);
	for (const [index, row] of requireArray(standing, 'rows', `${path}.standing`).entries()) {
		if (!isRecord(row)) throw new Error(`${path}.standing.rows[${index}] must be an object.`);
		const counts = row.groups;
		if (!isRecord(counts)) {
			throw new Error(`${path}.standing.rows[${index}] must carry a count for every group.`);
		}
		const total = groups.reduce<number>(
			(sum, group) => sum + Number(counts[String(group)] ?? 0),
			0
		);
		if (total !== row.held) {
			throw new Error(
				`${path}.standing.rows[${index}] (${row.country_org}, ${row.period}) has group ` +
					`counts summing to ${total} against a denominator of ${row.held}.`
			);
		}
	}
	// The silence block divides by exposed meetings, and `joined` is a subset of
	// them; a share drawn for a row that claims sufficiency without one would be
	// drawn as a zero, which on this figure reads as a delegation that never
	// joined in.
	const silence = recordAt(record, 'silence');
	for (const [index, row] of requireArray(silence, 'rows', `${path}.silence`).entries()) {
		if (!isRecord(row)) throw new Error(`${path}.silence.rows[${index}] must be an object.`);
		if (Number(row.joined) > Number(row.exposed)) {
			throw new Error(
				`${path}.silence.rows[${index}] (${row.country_org}, ${row.period}) joined more ` +
					`meetings than it was exposed to.`
			);
		}
		if (row.sufficient === true && !Number.isFinite(row.share)) {
			throw new Error(`${path}.silence.rows[${index}] claims to be sufficient without a share.`);
		}
	}
	// Substantive, not structural: the interface draws exactly the rows that
	// claim to be sufficient, so a sufficient row without a rate would reach a
	// chart as a null and be drawn as a zero.
	for (const [name, measure] of Object.entries(recordAt(record, 'measures'))) {
		if (!isRecord(measure)) throw new Error(`${path}.measures.${name} must be an object.`);
		for (const [index, row] of requireArray(
			measure,
			'rows',
			`${path}.measures.${name}`
		).entries()) {
			if (isRecord(row) && row.sufficient === true && !Number.isFinite(row.speech_rate)) {
				throw new Error(
					`${path}.measures.${name}.rows[${index}] claims to be sufficient without a rate.`
				);
			}
		}
	}
};

const validateSpeakerKeyness: Validator = (record, path) => {
	// Substantive rather than structural, and the same check `validateCountries`
	// makes for a different reason: the view draws exactly the rows that claim to
	// be sufficient, so a sufficient row with no table would reach the figure as a
	// null and be rendered as an empty ranking rather than as a refusal.
	for (const [index, row] of arrayAt(record, 'speakers').entries()) {
		if (!isRecord(row)) throw new Error(`${path}.speakers[${index}] must be an object.`);
		if (!Number.isFinite(row.coverage)) {
			throw new Error(`${path}.speakers[${index}].coverage must be a finite number.`);
		}
		if (!Array.isArray(row.withheld_because)) {
			throw new Error(`${path}.speakers[${index}] must say why it was withheld, or say nothing.`);
		}
		if (row.sufficient === true && !Array.isArray(row.keywords)) {
			throw new Error(`${path}.speakers[${index}] claims to be sufficient without a table.`);
		}
		if (row.sufficient === false && row.keywords !== null) {
			throw new Error(`${path}.speakers[${index}] is withheld but carries a table.`);
		}
	}
};

const validateNodeFrames: Validator = (record, path) => {
	// Two refusals, both substantive, and both about a figure that would be wrong
	// rather than absent.
	//
	// The composition is drawn as a share of the node's occurrences, so the frame
	// counts have to exhaust them. If they do not, every dot is drawn against a
	// denominator larger than the evidence behind it and the picture is quietly
	// flattened. 17 reconciles the classification against 03's count upstream;
	// this refuses a payload it cannot draw honestly rather than trusting that it
	// ran.
	const total = Number(record.occurrences);
	const rows = requireArray(recordAt(record, 'totals'), 'frames', `${path}.totals`);
	let counted = 0;
	for (const [index, row] of rows.entries()) {
		if (!isRecord(row)) throw new Error(`${path}.totals.frames[${index}] must be an object.`);
		counted += Number(row.occurrences ?? 0);
		// A share without its interval would be drawn as a dot with no whisker,
		// which is the one reading the figure exists to prevent.
		if (row.share !== null && !Number.isFinite(row.share_low)) {
			throw new Error(`${path}.totals.frames[${index}] has a share with no interval.`);
		}
	}
	if (counted !== total) {
		throw new Error(
			`${path}.totals.frames sum to ${counted} against ${total} occurrences of the node.`
		);
	}
	if (!requireArray(record, 'codebook', path).length) {
		throw new Error(`${path}.codebook is empty, so no frame on the figure can be explained.`);
	}
};

/** The three states the gold sample may honestly be in. Nothing else is one. */
const GOLD_STATES = new Set(['not_started', 'in_progress', 'complete']);

/**
 * The fields the models are compared on, in the order `lib/usage.py`
 * writes them into a row.
 *
 * Declared here rather than in `usage.ts` because it is the artefact's own
 * vocabulary and this is the boundary that refuses a row outside it — and
 * because `usage.ts` already imports from this module, so one list can serve
 * both without the two files importing each other.
 */
export const COMPARED_FIELDS = [
	'verdict',
	'quotation',
	'concrete_case',
	'speaker_position',
	'function',
	'referent'
] as const;

const COMPARED = new Set<string>(COMPARED_FIELDS);

/**
 * The run list, which the model switch is drawn from.
 *
 * Every link and every fetch for another model is built from it, so it has to
 * name the run the file aggregates and exactly one default.
 */
const validateRuns = (record: JsonRecord, path: string): ReadonlySet<string> => {
	const ids = new Set<string>();
	let defaults = 0;
	for (const [index, run] of requireArray(record, 'runs', path).entries()) {
		if (!isRecord(run) || typeof run.run_id !== 'string' || !run.run_id) {
			throw new Error(`${path}.runs[${index}] must name its run.`);
		}
		if (typeof run.label !== 'string' || !run.label.trim()) {
			throw new Error(`${path}.runs[${index}] (${run.run_id}) must name its model.`);
		}
		if (ids.has(run.run_id)) throw new Error(`${path}.runs lists ${run.run_id} twice.`);
		ids.add(run.run_id);
		if (run.default === true) defaults += 1;
	}
	if (defaults !== 1) throw new Error(`${path}.runs has ${defaults} default runs instead of one.`);
	return ids;
};

/** The models against each other: every id a published run, every part within its whole. */
const validateAgreement = (record: JsonRecord, path: string, runs: ReadonlySet<string>): void => {
	const contested = recordAt(record, 'contested');
	if (Number(contested.any) > Number(contested.compared)) {
		throw new Error(
			`${path}.contested contests ${contested.any} of ${contested.compared} compared occurrences.`
		);
	}
	const agreement = recordAt(record, 'agreement');
	const at = `${path}.agreement`;
	const known = (id: unknown, where: string) => {
		if (!runs.has(String(id))) throw new Error(`${where} names ${id}, which is not a listed run.`);
	};
	for (const [index, pair] of requireArray(agreement, 'pairs', at).entries()) {
		const where = `${at}.pairs[${index}]`;
		if (!isRecord(pair)) throw new Error(`${where} must be an object.`);
		known(pair.left_run_id, where);
		known(pair.right_run_id, where);
		if (Number(pair.contested_any) > Number(pair.overlap)) {
			throw new Error(
				`${where} contests ${pair.contested_any} of ${pair.overlap} compared occurrences.`
			);
		}
		for (const [row, field] of requireArray(pair, 'fields', where).entries()) {
			if (!isRecord(field)) throw new Error(`${where}.fields[${row}] must be an object.`);
			if (Number(field.contested) > Number(field.n)) {
				throw new Error(
					`${where}.fields[${row}] (${field.field}) contests ${field.contested} of ${field.n}.`
				);
			}
		}
	}
	const consensus = requireRecord(agreement, 'consensus', at);
	for (const id of requireArray(consensus, 'run_ids', `${at}.consensus`)) {
		known(id, `${at}.consensus`);
	}
	for (const part of ['unanimous_all', 'contested_any']) {
		if (Number(consensus[part]) > Number(consensus.overlap)) {
			throw new Error(
				`${at}.consensus.${part} is ${consensus[part]} out of ${consensus.overlap} occurrences.`
			);
		}
	}
	for (const [index, row] of requireArray(agreement, 'retest', at).entries()) {
		const where = `${at}.retest[${index}]`;
		if (!isRecord(row)) throw new Error(`${where} must be an object.`);
		// Rates over a few dozen passages are what this flag exists to stop.
		if (row.sufficient !== true && requireArray(row, 'fields', where).length) {
			throw new Error(`${where} carries rates over too few passages asked twice.`);
		}
	}
};

/** The GPU and the server settings of a self-hosted run. */
const validateServer = (runtime: JsonRecord, path: string): void => {
	const hardware = requireRecord(runtime, 'hardware', `${path}.model.runtime`);
	if (typeof hardware.gpu_model !== 'string' || !hardware.gpu_model.trim()) {
		throw new Error(`${path}.model.runtime.hardware.gpu_model must name the GPU.`);
	}
	if (!Number.isInteger(hardware.gpu_count) || Number(hardware.gpu_count) < 1) {
		throw new Error(`${path}.model.runtime.hardware.gpu_count must be a positive integer.`);
	}

	const serving = requireRecord(runtime, 'serving', `${path}.model.runtime`);
	for (const field of ['max_model_len', 'tensor_parallel_size']) {
		if (!Number.isInteger(serving[field]) || Number(serving[field]) < 1) {
			throw new Error(`${path}.model.runtime.serving.${field} must be a positive integer.`);
		}
	}
	if (typeof serving.reasoning_parser !== 'string' || !serving.reasoning_parser.trim()) {
		throw new Error(`${path}.model.runtime.serving.reasoning_parser must be a non-empty string.`);
	}
	if (typeof serving.prefix_caching !== 'boolean') {
		throw new Error(`${path}.model.runtime.serving.prefix_caching must be a boolean.`);
	}
};

/**
 * How the model was served, refused where it is half-written.
 *
 * A self-hosted run is reproducible only with its weights, its server and its
 * hardware, so all of them are required. A hosted run has none of those to
 * give, and the page says so instead of printing a blank.
 */
const validateUsageRuntime = (model: JsonRecord, path: string): void => {
	if (!('runtime' in model)) return;
	const runtime = requireRecord(model, 'runtime', `${path}.model`);
	const own = model.hosted !== true;
	for (const field of [
		'route',
		'served_model',
		...(own ? ['model_revision', 'quantization', 'vllm_version'] : [])
	]) {
		if (typeof runtime[field] !== 'string' || !runtime[field].trim()) {
			throw new Error(`${path}.model.runtime.${field} must be a non-empty string.`);
		}
	}
	if (own && !/^[0-9a-f]{40}$/i.test(runtime.model_revision as string)) {
		throw new Error(`${path}.model.runtime.model_revision must be a 40-character commit SHA.`);
	}
	const environments = requireRecord(runtime, 'environments', `${path}.model.runtime`);
	for (const field of ['annotator', 'server']) {
		if (typeof environments[field] !== 'string' || !environments[field].trim()) {
			throw new Error(`${path}.model.runtime.environments.${field} must be a non-empty string.`);
		}
	}

	if (own) validateServer(runtime, path);

	const reasoning = requireRecord(runtime, 'reasoning', `${path}.model.runtime`);
	for (const field of ['parameter', 'value', 'location']) {
		// Gemma's switch is on or off, where the others name a level.
		if (typeof reasoning[field] === 'boolean') continue;
		if (typeof reasoning[field] !== 'string' || !reasoning[field].trim()) {
			throw new Error(`${path}.model.runtime.reasoning.${field} must be a non-empty string.`);
		}
	}

	const sampling = requireRecord(runtime, 'sampling', `${path}.model.runtime`);
	for (const field of ['temperature', 'top_p']) {
		if (!Number.isFinite(sampling[field])) {
			throw new Error(`${path}.model.runtime.sampling.${field} must be a finite number.`);
		}
	}
	if (!Number.isInteger(runtime.max_output_tokens) || Number(runtime.max_output_tokens) < 1) {
		throw new Error(`${path}.model.runtime.max_output_tokens must be a positive integer.`);
	}
};

/**
 * The experimental layer, refused on the four things it can get wrong quietly.
 *
 * This artefact is model output, which is exactly why the boundary is stricter
 * here rather than more forgiving: the interface's whole claim is that it
 * publishes what a model said and no more, and each of the refusals below is a
 * case where it would end up publishing something the model did not say.
 */
const validateUsage: Validator = (record, path) => {
	// A run nobody can identify is a run nobody can repeat or reject. The page
	// prints both of these as its own credentials, and `undefined` in a mono
	// span reads as a model identifier to anyone who does not know better.
	const model = recordAt(record, 'model');
	if (typeof model.id !== 'string' || typeof model.prompt_sha256 !== 'string') {
		throw new Error(`${path}.model must name the model it ran and the prompt it ran with.`);
	}
	validateUsageRuntime(model, path);
	const runs = validateRuns(record, path);
	if (!runs.has(String(model.run_id))) {
		throw new Error(`${path} aggregates ${model.run_id}, which its own run list leaves out.`);
	}

	const gold = recordAt(record, 'gold');
	if (typeof gold.state !== 'string' || !GOLD_STATES.has(gold.state)) {
		throw new Error(
			`${path}.gold.state is ${JSON.stringify(gold.state)}; it must be one of ` +
				`${[...GOLD_STATES].join(', ')}, because the page says which of those three it is.`
		);
	}

	const actors = new Set<string>();
	for (const [index, actor] of arrayAt(record, 'actors').entries()) {
		if (!isRecord(actor) || typeof actor.country_org !== 'string') {
			throw new Error(`${path}.actors[${index}] must name a speaker.`);
		}
		actors.add(actor.country_org);
	}
	const referents = new Set<string>();
	for (const [index, referent] of arrayAt(record, 'referents').entries()) {
		if (!isRecord(referent) || typeof referent.id !== 'string') {
			throw new Error(`${path}.referents[${index}] must carry an id.`);
		}
		referents.add(referent.id);
	}

	for (const [index, cell] of arrayAt(record, 'matrix').entries()) {
		if (!isRecord(cell)) throw new Error(`${path}.matrix[${index}] must be an object.`);
		// A cell naming a speaker or a referent that is not in the tables above is
		// a join failure upstream. Drawn anyway it would be a row or a column the
		// matrix has no heading for, and the figure would silently lose it.
		if (!actors.has(String(cell.actor))) {
			throw new Error(
				`${path}.matrix[${index}] names ${cell.actor}, who is not in the actor table.`
			);
		}
		if (!referents.has(String(cell.referent))) {
			throw new Error(
				`${path}.matrix[${index}] names the referent ${cell.referent}, which is not on the list.`
			);
		}
		const positions = requireRecord(cell, 'positions', `${path}.matrix[${index}]`);
		const total = Object.values(positions).reduce<number>(
			(sum, value) => sum + Number(value ?? 0),
			0
		);
		// Short is drawable and over is not: the speaker_position bands are parts of the
		// cell's own count, and a part larger than the whole is a bar that runs
		// past the number printed beside it.
		if (total > Number(cell.count)) {
			throw new Error(
				`${path}.matrix[${index}] (${cell.actor} × ${cell.referent}) divides ${cell.count} ` +
					`occurrences into ${total} positions.`
			);
		}
	}

	for (const [index, row] of arrayAt(record, 'position_by_actor').entries()) {
		if (!isRecord(row)) throw new Error(`${path}.position_by_actor[${index}] must be an object.`);
		if (!actors.has(String(row.actor))) {
			throw new Error(
				`${path}.position_by_actor[${index}] names ${row.actor}, who is not in the actor table.`
			);
		}
		// The same substantive check `validateCountries` makes: the figure ranks
		// exactly the rows that claim to be sufficient, so a sufficient row with
		// no share would be ranked at the top or the bottom by a null.
		if (row.sufficient === true && !Number.isFinite(row.share_rejects)) {
			throw new Error(
				`${path}.position_by_actor[${index}] (${row.actor}) claims to be sufficient without a share.`
			);
		}
	}

	// The chronology, held to what the other blocks are held to: the two joins it
	// makes, and the identifier the figure builds a link out of.
	const diffusion = recordAt(record, 'diffusion');
	const milestones = new Set(
		requireArray(diffusion, 'milestones', `${path}.diffusion`).map(String)
	);
	for (const [index, entry] of requireArray(
		diffusion,
		'referents',
		`${path}.diffusion`
	).entries()) {
		const at = `${path}.diffusion.referents[${index}]`;
		if (!isRecord(entry)) throw new Error(`${at} must be an object.`);
		// The same join failure the matrix is refused for. Drawn anyway it would be
		// a curve the picker has no name for.
		if (!referents.has(String(entry.id))) {
			throw new Error(`${at} names the referent ${entry.id}, which is not on the list.`);
		}
		for (const [position, event] of requireArray(entry, 'events', at).entries()) {
			const where = `${at}.events[${position}]`;
			if (!isRecord(event)) throw new Error(`${where} must be an object.`);
			if (!actors.has(String(event.actor))) {
				throw new Error(`${where} names ${event.actor}, who is not in the actor table.`);
			}
			// The milestones are the artefact's own list, so a fourth one is a series
			// this figure would draw nothing for and never mention.
			if (!milestones.has(String(event.milestone))) {
				throw new Error(
					`${where} is a ${event.milestone} event, which is not one of the milestones ` +
						`this run declares.`
				);
			}
			// The chronology's link into the record is built from this identifier
			// alone. Empty, it would offer a reader a speech that cannot exist rather
			// than no link at all.
			if (typeof event.id !== 'string' || !event.id) {
				throw new Error(`${where} carries no line id, so nothing can be read back from it.`);
			}
		}
	}

	// The timeline: a year's three case answers are its eligible occurrences
	// divided, and a cell's referent must be one the list can name. Short is not
	// tolerated here as it is in the matrix: the answers are a partition, and the
	// figure prints the no-case share as one part of the year's whole.
	const timeline = recordAt(record, 'timeline');
	for (const [index, year] of requireArray(timeline, 'years', `${path}.timeline`).entries()) {
		const at = `${path}.timeline.years[${index}]`;
		if (!isRecord(year)) throw new Error(`${at} must be an object.`);
		const answers = requireRecord(year, 'concrete_case', at);
		const total = Object.values(answers).reduce<number>((sum, value) => sum + Number(value), 0);
		if (total !== Number(year.eligible)) {
			throw new Error(
				`${at} (${year.year}) divides ${year.eligible} eligible occurrences into ${total} answers.`
			);
		}
	}
	for (const [index, cell] of requireArray(timeline, 'cells', `${path}.timeline`).entries()) {
		const at = `${path}.timeline.cells[${index}]`;
		if (!isRecord(cell)) throw new Error(`${at} must be an object.`);
		if (!referents.has(String(cell.referent))) {
			throw new Error(`${at} names the referent ${cell.referent}, which is not on the list.`);
		}
		if (Number(cell.contested) > Number(cell.count)) {
			throw new Error(`${at} contests ${cell.contested} of ${cell.count} occurrences.`);
		}
	}

	// The victims: a decade's four kinds are its eligible occurrences divided, as
	// the timeline's answers are, and a speaker must be one the actor table holds.
	const victims = recordAt(record, 'victims');
	for (const [index, decade] of requireArray(victims, 'decades', `${path}.victims`).entries()) {
		const at = `${path}.victims.decades[${index}]`;
		if (!isRecord(decade)) throw new Error(`${at} must be an object.`);
		const total = ['people', 'unspecified', 'ungrouped', 'none'].reduce(
			(sum, kind) => sum + Number(decade[kind]),
			0
		);
		if (total !== Number(decade.eligible)) {
			throw new Error(
				`${at} (${decade.decade}s) divides ${decade.eligible} eligible occurrences into ${total}.`
			);
		}
	}
	for (const [index, cell] of requireArray(victims, 'by_actor', `${path}.victims`).entries()) {
		if (!isRecord(cell) || !actors.has(String(cell.actor))) {
			throw new Error(
				`${path}.victims.by_actor[${index}] names a speaker who is not in the actor table.`
			);
		}
	}

	validateAgreement(record, path, runs);
};

/** The quotations behind the matrix, refused where they could not be quoted. */
const validateUsageOccurrences: Validator = (record, path) => {
	for (const [index, occurrence] of arrayAt(record, 'occurrences').entries()) {
		if (!isRecord(occurrence) || typeof occurrence.id !== 'string' || !occurrence.id) {
			throw new Error(
				`${path}.occurrences[${index}] carries no line id, so nothing can be quoted from it.`
			);
		}
		// The drill-down prints this span as the model's own evidence. A row that
		// says the span was found and hands over nothing would print an empty
		// quotation under a heading claiming the model verified it.
		if (occurrence.evidence_valid === true && !String(occurrence.evidence_quote ?? '').trim()) {
			throw new Error(
				`${path}.occurrences[${index}] (${occurrence.id}) claims a verified evidence span and ` +
					`carries no quotation.`
			);
		}
		// The other readings, per row. The drill-down marks an occurrence with the
		// fields it names here and prints who read each of them how, so a field no
		// other model differs on is a disagreement with nothing behind it.
		const contested = requireArray(occurrence, 'contested', `${path}.occurrences[${index}]`).map(
			String
		);
		const unknown = contested.filter((field) => !COMPARED.has(field));
		if (unknown.length) {
			throw new Error(
				`${path}.occurrences[${index}] (${occurrence.id}) is contested on ${unknown.join(', ')}, ` +
					`which is not among the compared fields ${COMPARED_FIELDS.join(', ')}.`
			);
		}
		const alts = Object.values(
			requireRecord(occurrence, 'alts', `${path}.occurrences[${index}]`)
		).filter(isRecord);
		if (!contested.length && alts.length) {
			throw new Error(
				`${path}.occurrences[${index}] (${occurrence.id}) is contested on nothing and carries ` +
					`${alts.length} other readings.`
			);
		}
		const silent = contested.filter(
			(field) =>
				!alts.some((alt) => typeof alt[field] === 'string' && alt[field] !== occurrence[field])
		);
		if (silent.length) {
			throw new Error(
				`${path}.occurrences[${index}] (${occurrence.id}) is contested on ${silent.join(', ')} ` +
					`and no other model reads it differently there.`
			);
		}
	}
};

/** The referent filter's map: a placement that names no referent would filter on nothing. */
const validateUsageReferents: Validator = (record, path) => {
	validateRuns(record, path);
	for (const [id, referent] of Object.entries(recordAt(record, 'placements'))) {
		if (typeof referent !== 'string' || !referent) {
			throw new Error(`${path}.placements places ${id} on no referent.`);
		}
	}
};

/**
 * How many of the families fetched by name a session may hold at once.
 *
 * The cache exists so a reader moving between views does not fetch and parse a
 * 10 MB concordance twice, and for the dozen or so artefacts a route needs to
 * render at all that property is worth keeping for the whole session: they are
 * small, and every one of them is wanted again the moment the reader goes back.
 *
 * The two families fetched by name are the ones with no ceiling of their own —
 * 29 concordances and 9,919 speech files—and a reader who opens every term
 * held all of them at once, in the parsed form, which is several times the
 * transferred size. Those get a least-recently-used bound instead: enough to
 * make going back to the previous term or the previous speech free, not enough
 * to accumulate the corpus in a tab.
 */
const KEEP: { matches: (path: string) => boolean; keep: number }[] = [
	{ matches: (path) => path.startsWith('kwic/') && path !== 'kwic/index.json', keep: 3 },
	{ matches: (path) => path.startsWith('speeches/'), keep: 8 },
	// Ten megabytes for each model a reader switches to.
	{ matches: (path) => /^usage\/.*occurrences\.json$/.test(path), keep: 2 }
];

/** Paths in the order they were last asked for, oldest first. Bounded families only. */
const recent = new Map<string, string>();

function evict(path: string, url: string): void {
	const family = KEEP.find((f) => f.matches(path));
	if (!family) return;
	// Re-inserting moves the key to the end of a Map's iteration order, which is
	// what makes this least-*recently-used* rather than first-in-first-out: a
	// reader returning to a term keeps it.
	recent.delete(url);
	recent.set(url, path);
	const mine = [...recent].filter(([, held]) => family.matches(held));
	for (const [stale] of mine.slice(0, Math.max(0, mine.length - family.keep))) {
		recent.delete(stale);
		cache.delete(stale);
	}
}

/**
 * What a reader is told when the request got no answer at all.
 *
 * A rejected fetch is not an HTTP status: it is offline, a dropped connection,
 * or a request the service worker could not satisfy from its cache. The
 * browser's own words for it are "Failed to fetch", which name neither the
 * problem nor the way out — and three views print this string straight to the
 * reader.
 *
 * Deliberately not the status sentence below. A 404 says the file is not in
 * this release and there is nothing to wait for; this says the file is probably
 * there and we could not reach it, and the two recoveries are different.
 *
 * Exported because `/semantic` fetches its 8.7 MB map itself, outside this
 * cache, and a second wording of the same failure is how two pages start
 * disagreeing about what offline means.
 */
export const unreachable = (path: string) =>
	`Could not reach ${path}. There is no connection to the site, and this file ` +
	`is not in the offline cache. Reconnect and reload the page. Pages already ` +
	`visited stay available offline, but the cache keeps only the ` +
	`${offlineCeilings()} opened most recently.`;

/**
 * A failure this boundary has already put into words for the reader.
 *
 * Every refusal `json()` produces — no connection, a status, a missing field, a
 * validator's objection — reaches its caller as one of these, so a consumer can
 * tell a sentence written for a reader from an accident in the code. The page
 * error hook relies on that distinction: it passes these messages through and
 * leaves anything else to SvelteKit's generic wording.
 *
 * `status` is the HTTP status when the server answered and refused, and null
 * otherwise, which is what lets `optional` tell a file this release does not
 * carry from one that is there and wrong.
 */
export class DataError extends Error {
	readonly status: number | null;

	constructor(message: string, status: number | null = null) {
		super(message);
		this.name = 'DataError';
		this.status = status;
	}
}

/**
 * An artefact a page can draw without, and only when it is absent.
 *
 * A payload built before an optional artefact existed answers 404 for it, and
 * the page should draw everything else. A file that is present and refused by
 * the boundary is a different fact: the release carries it and it is wrong, so
 * the refusal goes on to the page rather than becoming a quiet "no data".
 */
export function optional<T>(request: Promise<T>): Promise<T | null> {
	return request.catch((error: unknown) => {
		if (error instanceof DataError && error.status === 404) return null;
		throw error;
	});
}

/**
 * A response body as JSON, decompressing a gzip member the server did not.
 *
 * The speech files are stored gzipped (`speeches/*.json.gz`) because they are
 * most of the payload. A static host may serve them as opaque bytes, or a dev
 * server may already have decoded them, so the magic number decides rather
 * than the extension or a header.
 */
async function parse(response: Response): Promise<unknown> {
	const bytes = new Uint8Array(await response.arrayBuffer());
	const gzipped = bytes.length > 1 && bytes[0] === 0x1f && bytes[1] === 0x8b;
	const text = gzipped
		? await new Response(
				new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))
			).text()
		: new TextDecoder().decode(bytes);
	return JSON.parse(text) as unknown;
}

/**
 * Fetch a JSON payload and hold it to its shape, its provenance and its
 * validator. Every refusal leaves as a `DataError`.
 */
function request<T>(
	path: string,
	url: string,
	fetcher: typeof fetch,
	shape: Shape,
	validate?: Validator
): Promise<T> {
	return fetcher(url)
		.catch(() => {
			throw new DataError(unreachable(path));
		})
		.then((response) => {
			if (!response.ok) {
				// Two readers, one sentence. A visitor who followed a stale link
				// needs to know the file is not there and that nothing they did
				// caused it; whoever is building the site locally needs the
				// second half, which is why the missing path is named first.
				throw new DataError(
					`Could not load ${path} (HTTP ${response.status}). ` +
						`Try again or reload the page. If the problem persists, this data file may be unavailable in the current release.`,
					response.status
				);
			}
			return path.endsWith('.gz') ? parse(response) : (response.json() as Promise<unknown>);
		})
		.then((payload) => {
			if (!payload || typeof payload !== 'object') {
				throw new Error(`${path} is not a JSON object.`);
			}
			const record = payload as Record<string, unknown>;
			const keys = Object.keys(shape);
			// Absence first, and all of it at once: a reader repairing an
			// artefact by hand should not have to reload three times to find
			// out what else is not there.
			const missing = keys.filter((key) => !(key in record));
			if (missing.length) {
				throw new Error(`${path} is missing required field(s): ${missing.join(', ')}.`);
			}
			// Then the kinds. Present-but-wrong is a different failure from
			// absent — a field renamed upstream reads as missing, a field whose
			// type changed reads as this — so it gets its own sentence.
			const wrong = keys
				.filter((key) => !KINDS[shape[key]!].holds(record[key]))
				.map((key) => `${path}.${key} ${KINDS[shape[key]!].must}.`);
			if (wrong.length) throw new Error(wrong.join(' '));
			validateMeta(record, path);
			validate?.(record, path);
			return payload as T;
		})
		.catch((error: unknown) => {
			// The shape and validator refusals above are plain `Error`s with a
			// sentence written for the reader; they leave as `DataError`s so
			// every refusal this function makes is recognisable as one.
			if (error instanceof DataError) throw error;
			throw new DataError(error instanceof Error ? error.message : String(error));
		});
}

/**
 * Fetch and cache a JSON payload, keyed on its path.
 *
 * The cache is the browser's only. Prerendering builds every page in one
 * process, and a module-level cache there would hand the second page to ask
 * for a file the first page's response, so the second page's own `fetch` — the
 * one SvelteKit records and inlines into that page's HTML — would never be
 * called. Each prerendered page would then carry only the files no earlier
 * page had asked for, and the browser would fetch the rest again on
 * hydration. On the server every call goes through the page's own `fetch`, so
 * every page inlines all of its data.
 */
/**
 * The URL of a payload file under the deployment's base path.
 *
 * `asset` takes an `AssetPath`, a union SvelteKit generates from the files in
 * `static/` when it syncs. The payload is not among them where the checks run,
 * because the deploy builds `static/data/` after them, and its paths are only
 * known at run time, so the name is asserted here once rather than at each
 * call.
 */
export function dataUrl(path: string): string {
	return asset(`data/${path}` as AssetPath);
}

export function json<T>(
	path: string,
	fetcher: typeof fetch = fetch,
	shape: Shape = { meta: 'object' },
	validate?: Validator
): Promise<T> {
	const url = dataUrl(path);
	if (!browser) return request<T>(path, url, fetcher, shape, validate);
	evict(path, url);
	if (!cache.has(url)) {
		cache.set(
			url,
			request<T>(path, url, fetcher, shape, validate).catch((error: unknown) => {
				// Evicted, so that a retry asks the network again rather than being
				// handed the same refusal for the rest of the session.
				cache.delete(url);
				recent.delete(url);
				throw error;
			})
		);
	}
	return cache.get(url) as Promise<T>;
}

/**
 * What each artefact must carry, keyed on its path under `static/data/`, and of
 * what kind.
 *
 * This is the boundary's whole structural requirement: `json()` refuses a
 * payload that is missing a key or carries it as the wrong kind, and the
 * validators below start from a record all of that is already true of. Adding a
 * key here is the entire edit needed to make the dashboard require it.
 *
 * Exported because it is one half of a contract whose other half is written in
 * Python, and until this was a value rather than an argument list nothing could
 * compare the two. `contract.test.ts` checks every entry below against
 * `tests/contract/payload.json` — the committed shape of what the pipeline
 * actually writes — so a field required here that the pipeline does not produce
 * fails a test instead of blanking a figure.
 *
 * The two artefacts fetched by name (`kwic/<term>`, `speeches/<basename>`) are
 * keyed on the pattern their callers build, and the test resolves them against
 * the representative file the contract samples.
 */
export const REQUIRED = {
	'series/annual.json': {
		meta: 'object',
		periods: 'array',
		corpus: 'object',
		terms: 'object',
		substantive: 'object'
	},
	'series/quarterly.json': { meta: 'object', periods: 'array', corpus: 'object', terms: 'object' },
	'series/monthly.json': {
		meta: 'object',
		periods: 'array',
		corpus: 'object',
		terms: 'object',
		sufficient: 'array',
		years: 'array',
		minimum_speeches: 'number',
		month_of_year: 'object'
	},
	'series/breakdowns.json': { meta: 'object', measures: 'object' },
	'series/change_points.json': { meta: 'object', series: 'object', inference: 'object' },
	'series/events.json': { meta: 'object', events: 'array' },
	'series/decomposition.json': {
		meta: 'object',
		term: 'string',
		populations: 'array',
		splits: 'object'
	},
	'lexical/collocates.json': { meta: 'object' },
	'lexical/collocates_sliced.json': { meta: 'object' },
	'lexical/keyness.json': {
		meta: 'object',
		keywords: 'array',
		stability: 'object',
		coverage: 'number'
	},
	'lexical/network.json': {
		meta: 'object',
		terms: 'array',
		edges: 'array',
		by_period: 'object'
	},
	'countries/countries.json': {
		meta: 'object',
		countries: 'array',
		periods: 'array',
		measures: 'object',
		standing: 'object',
		silence: 'object',
		minimum_speeches: 'number',
		iso3_collisions: 'object'
	},
	'countries/speaker_keyness.json': {
		meta: 'object',
		speakers: 'array',
		minimum_pairs: 'number',
		minimum_coverage: 'number'
	},
	'usage/usage.json': {
		meta: 'object',
		runs: 'array',
		model: 'object',
		prompt: 'string',
		referents: 'array',
		actors: 'array',
		minimum_occurrences: 'number',
		matrix: 'array',
		position_by_actor: 'array',
		diffusion: 'object',
		timeline: 'object',
		victims: 'object',
		contested: 'object',
		agreement: 'object',
		gold: 'object'
	},
	'usage/occurrences.json': { meta: 'object', occurrences: 'array' },
	'usage/referents.json': { meta: 'object', runs: 'array', placements: 'object' },
	'frames/frames.json': {
		meta: 'object',
		codebook: 'array',
		totals: 'object',
		morphology: 'object',
		by_year: 'object',
		slices: 'object',
		occurrences: 'number',
		minimum_occurrences: 'number'
	},
	'institutional/institutional.json': {
		meta: 'object',
		outcomes: 'array',
		presidency: 'array',
		un_roles: 'object',
		substitution: 'object',
		agenda_crosswalk: 'object',
		ocr_quality: 'object'
	},
	'kwic/index.json': { meta: 'object', terms: 'array' },
	'kwic/*.json': { meta: 'object', term: 'string', lines: 'array' },
	'meetings.json': { meta: 'object', corpus: 'object', scopes: 'array', meetings: 'array' },
	'scopes.json': {
		meta: 'object',
		corpus: 'object',
		scopes: 'array',
		years: 'array',
		delegations: 'array'
	},
	'speeches/*.json': { meta: 'object', speeches: 'array' }
} as const satisfies Record<string, Shape>;

export type Artefact = keyof typeof REQUIRED;

/** An accessor for a fixed artefact: its path, what it must carry, and its validator. */
const at =
	<T>(path: Artefact, validate?: Validator) =>
	(f?: typeof fetch) =>
		json<T>(path, f, REQUIRED[path], validate);

export const annual = at<AnnualSeries>('series/annual.json', validateAnnual);
export const quarterly = at<PeriodSeries>('series/quarterly.json', validateQuarterly);
export const monthly = at<MonthlySeries>('series/monthly.json', validateMonthly);
export const breakdowns = at<Breakdowns>('series/breakdowns.json');
export const changePoints = at<ChangePoints>('series/change_points.json', validateChangePoints);
export const events = at<Events>('series/events.json', validateEvents);

export const collocates = at<Collocates>('lexical/collocates.json');
export const slicedCollocates = at<SlicedCollocates>('lexical/collocates_sliced.json');
export const keyness = at<Keyness>('lexical/keyness.json');
export const network = at<Network>('lexical/network.json');

export const countries = at<Countries>('countries/countries.json', validateCountries);
export const speakerKeyness = at<SpeakerKeyness>(
	'countries/speaker_keyness.json',
	validateSpeakerKeyness
);

/* The experimental layer, in two files rather than one: the summary is a few
   tens of kilobytes and every reader of the view needs it, while the annotated
   occurrences behind it are wanted only by a reader who opens a cell.
   The concordance splits its index from its lines for the same reason. */
/**
 * An accessor for one of the layer's three files, for one of the published runs.
 *
 * The default run's files are at the paths the layer has always had; another
 * run's are beside them under `usage/runs/<run_id>/`, in the same shape.
 */
const ofRun =
	<T>(name: 'usage' | 'occurrences' | 'referents', validate: Validator) =>
	(f?: typeof fetch, run = '') =>
		json<T>(
			run ? `usage/runs/${encodeURIComponent(run)}/${name}.json` : `usage/${name}.json`,
			f,
			REQUIRED[`usage/${name}.json`],
			validate
		);

const aggregates = ofRun<Usage>('usage', validateUsage);

/** A run's aggregates, refused where the folder of one run holds another's. */
export const usage = async (f?: typeof fetch, run = ''): Promise<Usage> => {
	const data = await aggregates(f, run);
	if (run && data.model.run_id !== run) {
		throw new DataError(`usage/runs/${run}/usage.json holds the run ${data.model.run_id}.`);
	}
	return data;
};

export const usageOccurrences = ofRun<UsageOccurrences>('occurrences', validateUsageOccurrences);
/* The referent filter needs one field of those rows, so the concordance and
   the reader fetch it alone: a few hundred kilobytes rather than seven
   megabytes of labels, rationales and quotations. */
export const usageReferents = ofRun<UsageReferents>('referents', validateUsageReferents);

/* 17's composition of the node's occurrences. The per-occurrence assignments are
   not in the payload: the figure is an aggregate, and a megabyte of rows nobody
   draws is a megabyte nobody should download. They stay in the derived tables
   for a reader who wants to check the table by hand. */
export const nodeFrames = at<NodeFrames>('frames/frames.json', validateNodeFrames);

/* 22's zero-new-data institutional, UN-role, substitution and OCR diagnostics. */
export const institutional = at<Institutional>('institutional/institutional.json');

/* 04's decade-to-decade decomposition of the genocide rate (RV18). */
export const decomposition = at<Decomposition>('series/decomposition.json');

export const kwicIndex = at<KwicIndex>('kwic/index.json');
export const meetingIndex = at<MeetingIndex>('meetings.json', validateMeetingIndex);
export const scopeIndex = at<ScopeIndex>('scopes.json', validateScopeIndex);

/**
 * The payload's own manifest, `data/manifest.json`, as JSON — or null.
 *
 * Not one of the artefacts above, and deliberately not held to `REQUIRED`:
 * `export_web.py` writes it after the contract check, to say when the payload
 * was built and from which commit, and the only thing drawn from it is the
 * footer's build line. A payload without one (a development tree, an older
 * build) loses that line and nothing else, so every failure here is a null
 * rather than a refusal. `readBuild` in `#lib/build` decides what of it to use.
 */
export async function payloadManifest(fetcher: typeof fetch = fetch): Promise<unknown> {
	try {
		const response = await fetcher(dataUrl('manifest.json'));
		return response.ok ? ((await response.json()) as unknown) : null;
	} catch {
		return null;
	}
}

/* Fetched by name rather than fixed, so the path is built per call. */
export const kwic = (term: string, f?: typeof fetch) =>
	json<KwicFile>(`kwic/${encodeURIComponent(term)}.json`, f, REQUIRED['kwic/*.json']);

export const meeting = (basename: string, f?: typeof fetch) =>
	json<Meeting>(`speeches/${encodeURIComponent(basename)}.json.gz`, f, REQUIRED['speeches/*.json']);

/**
 * A speech identifier, split into the meeting it belongs to and its ordinal
 * within that meeting: `SC00232-01-005` → `SC00232-01` and `005`.
 *
 * The meeting half keeps its own trailing number — a record is `SC00232-01`,
 * the `-01` being the part of the meeting rather than a speech — so the
 * pattern requires the two numeric tails a speech has and a record does not.
 * That is what makes `meetingOf` idempotent: handed a meeting basename it
 * returns it unchanged rather than stripping the part number off it.
 */
const SPEECH_ID = /^(.+-\d+)-\d+$/;

/** `SC00232-01-005#1` → the meeting file that speech lives in. */
export function meetingOf(lineId: string): string {
	const speech = speechOf(lineId);
	return SPEECH_ID.exec(speech)?.[1] ?? speech;
}

/** `SC00232-01-005#1` → `SC00232-01-005`. */
export function speechOf(lineId: string): string {
	return lineId.split('#')[0]!;
}

/** `SC00232-01-005#3` → the one-based occurrence ordinal `3`. */
export function occurrenceOf(lineId: string): number | null {
	const match = /#([1-9]\d*)$/.exec(lineId);
	return match ? Number(match[1]) : null;
}
