/**
 * What the usage view decides, tested apart from how it is drawn.
 *
 * Four things here can be wrong while looking entirely right on screen, and all
 * four are pinned below: a share published for a speaker heard from three
 * times; a meta referent ranked among the cases as though it were one; a row
 * cap that silently turns a hundred delegations into forty; and a drill-down
 * that shows an annotation it cannot quote. The fifth — that these are a
 * model's labels and not measurements — is a sentence in the interface, and the
 * only thing a unit test can hold is that the sentence has numbers behind it.
 */

import { describe, expect, it } from 'vitest';
import {
	CONTESTED_CAP,
	CONTESTED_COLUMNS,
	DIFFUSION_BOX,
	DIFFUSION_COLUMNS,
	MATRIX_COLUMNS,
	MILESTONES,
	NAVIGATION_KEYS,
	ROW_CAP,
	POSITIONS,
	POSITION_COLUMNS,
	USAGE_DEFAULTS,
	USAGE_TERM,
	consensusSummary,
	contestedExportRows,
	contestedList,
	diffusionChronology,
	diffusionExportRows,
	diffusionPlan,
	drillDown,
	emptyPositions,
	goldProgress,
	instrumentOccurrences,
	instrumentReferents,
	instrumentVersion,
	isModelDependent,
	listOf,
	matrixExportRows,
	matrixPlan,
	milestoneLabel,
	milestoneRank,
	orderReferents,
	pairAgreements,
	POSITION_BANDS,
	readUsageState,
	retestNotes,
	runFile,
	runStatus,
	selectUsage,
	positionExportRows,
	positionLabel,
	positionProfiles,
	stepFocus,
	unpublishedRun,
	usageParams,
	victimGroup
} from './usage';
import type { UsageState } from './usage';
import type {
	KwicLine,
	PositionCounts,
	Usage,
	UsageActor,
	UsageAlternative,
	UsageComparisonField,
	UsageDiffusion,
	UsageDiffusionEvent,
	UsageMatrixCell,
	UsageMilestone,
	UsageOccurrence,
	UsagePair,
	UsageReferent,
	UsagePositionRow,
	UsageRun
} from './types';

const meta = { script: '15_usage.py', generated: '2026-09-01T00:00:00Z' };

const model: Usage['model'] = {
	id: 'alder-1-0',
	label: 'Alder 1',
	hosted: true,
	run_id: 'run-alder',
	run_date: '2026-09-01',
	prompt_version: '1',
	referents_version: '1',
	prompt_sha256: 'a'.repeat(64),
	reasoning_effort: 'high',
	requests: 3273,
	requests_recounted: true,
	occurrences_total: 6092,
	occurrences_annotated: 6092,
	parse_failures: 0,
	evidence_invalid: 0,
	abstention: { verdict_uncertain: 0, referent_unclear: 0, position_unclear: 0 },
	tokens: { input: 0, output: 0 }
};

const gold: Usage['gold'] = {
	sample_size: 200,
	unique_occurrences: 197,
	coders: [],
	double_coded: 0,
	adjudicated: 0,
	frames: [],
	human_agreement: [],
	human_function: { n: 0, jaccard: null, alpha_masi: null, labels: [] },
	model_scores: [],
	state: 'not_started'
};

const run = (run_id: string, label: string, extra: Partial<UsageRun> = {}): UsageRun => ({
	run_id,
	model: label.toLowerCase(),
	label,
	default: false,
	path: `runs/${run_id}/`,
	hosted: false,
	run_date: '2026-09-01',
	reasoning_effort: 'high',
	occurrences_annotated: 6092,
	evidence_invalid: 0,
	abstention: { verdict_uncertain: 0, referent_unclear: 0, position_unclear: 0 },
	eligible: 6000,
	...extra
});

const ALDER = run('run-alder', 'Alder 1', { default: true, path: '', hosted: true });
const BIRCH = run('run-birch', 'Birch 2');
const CEDAR = run('run-cedar', 'Cedar 3');

/** One compared field, with the three statistics 15 writes beside kappa. */
const field = (
	name: string,
	observed: number,
	kappa: number | null,
	contested: number,
	extra: Partial<UsageComparisonField> = {}
): UsageComparisonField => ({
	field: name,
	n: 5800,
	observed,
	kappa,
	kappa_withheld: kappa === null,
	minority_share: kappa === null ? 0.001 : 0.4,
	pabak: 2 * observed - 1,
	contested,
	...extra
});

const pair = (left: UsageRun, right: UsageRun, extra: Partial<UsagePair> = {}): UsagePair => ({
	left_run_id: left.run_id,
	right_run_id: right.run_id,
	overlap: 5800,
	contested_any: 1800,
	fields: [field('verdict', 0.99, null, 58), field('speaker_position', 0.86, 0.74, 812)],
	function_jaccard: 0.72,
	function_alpha_masi: 0.61,
	function_contested: 1204,
	function_labels: [
		{ label: 'accountability', left: 10, right: 12, observed: 0.9, kappa: 0.78 },
		{ label: 'commemoration', left: 4, right: 4, observed: 1, kappa: null }
	],
	referents: [{ referent: 'rwanda_1994', left: 120, right: 121, both: 114, f1: 0.945 }],
	...extra
});

const alone: Pick<Usage, 'runs' | 'agreement' | 'contested'> = {
	runs: [ALDER],
	contested: { compared: 0, any: 0, fields: {} },
	agreement: {
		state: 'none',
		pairs: [],
		consensus: {
			state: 'none',
			run_ids: [],
			overlap: 0,
			unanimous_all: 0,
			contested_any: 0,
			fields: [],
			function_unanimous: 0,
			function_unanimous_share: null
		},
		retest: []
	}
};

/** Three models over the same occurrences, the ordinary state of a release. */
const three = (
	pairs: UsagePair[] = [pair(ALDER, BIRCH), pair(ALDER, CEDAR), pair(BIRCH, CEDAR)]
): typeof alone => ({
	runs: [ALDER, BIRCH, CEDAR],
	contested: { compared: 5800, any: 2100, fields: { referent: 700 } },
	agreement: {
		state: 'computed',
		pairs,
		consensus: {
			state: 'computed',
			run_ids: [ALDER, BIRCH, CEDAR].map((entry) => entry.run_id),
			overlap: 5600,
			unanimous_all: 2800,
			contested_any: 2800,
			fields: [
				{
					field: 'referent',
					n: 5600,
					unanimous: 4200,
					unanimous_share: 0.75,
					majority: 1300,
					majority_share: 1300 / 5600,
					no_majority: 100,
					no_majority_share: 100 / 5600
				}
			],
			function_unanimous: 4000,
			function_unanimous_share: 4000 / 5600
		},
		retest: [
			{
				run_id: BIRCH.run_id,
				retest_run_id: 'run-birch-pilot',
				asked_again: 63,
				carried: 5170,
				identical: 55,
				minimum: 200,
				sufficient: false,
				fields: [],
				function_jaccard: null
			}
		]
	}
});

const positions = (partial: Partial<PositionCounts> = {}): PositionCounts => ({
	...emptyPositions(),
	...partial
});

const actor = (name: string, extra: Partial<UsageActor> = {}): UsageActor => ({
	country_org: name,
	iso3: name.slice(0, 3).toUpperCase(),
	group: 'E10',
	entity_type: 'state',
	occurrences: 10,
	eligible: 8,
	assigned: 6,
	sufficient: true,
	...extra
});

const referent = (id: string, extra: Partial<UsageReferent> = {}): UsageReferent => ({
	id,
	label: id,
	description: `${id} definition`,
	kind: 'case',
	iso3: '',
	years: '',
	since: 1,
	retired_in: null,
	occurrences: 1,
	retired: false,
	superseded_by: '',
	...extra
});

const cell = (
	actorName: string,
	referentId: string,
	count: number,
	partial: Partial<PositionCounts> = {},
	contested = 0
): UsageMatrixCell => ({
	actor: actorName,
	referent: referentId,
	count,
	contested,
	positions: positions(partial)
});

const moment = (
	date: string,
	actorName: string,
	milestone: UsageMilestone,
	speaker_position: string,
	id: string
): UsageDiffusionEvent => ({ date, actor: actorName, milestone, speaker_position, id });

/**
 * A chronology whose shape is the one the figure has to get right: a meta
 * referent first in the block, so a default that took the first entry would show
 * the Convention rather than a genocide; a delegation whose first placed use is
 * already an assertion, and another whose first is a refusal and who asserts six
 * years later; and one referent's events spanning the whole axis while the
 * other's sit inside it.
 */
const diffusion: UsageDiffusion = {
	milestones: ['mention', 'asserts', 'rejects'],
	referents: [
		{
			id: 'convention',
			exposed: 0,
			events: [moment('1996-02-02', 'Alpha', 'mention', 'no_position', 'SC03600-01-001#1')]
		},
		{
			id: 'rwanda_1994',
			exposed: 0,
			events: [
				moment('1994-04-21', 'Alpha', 'mention', 'asserts', 'SC03368-01-005#1'),
				moment('1994-04-21', 'Alpha', 'asserts', 'asserts', 'SC03368-01-005#1'),
				moment('1998-06-01', 'Bravo', 'mention', 'rejects', 'SC03888-01-002#1'),
				moment('1998-06-01', 'Bravo', 'rejects', 'rejects', 'SC03888-01-002#1'),
				moment('2004-04-07', 'Bravo', 'asserts', 'asserts', 'SC04940-01-011#1')
			]
		}
	]
};

const corpus = (overrides: Partial<Usage> = {}): Usage => ({
	meta,
	model,
	prompt: 'Read the occurrence and say what it refers to.',
	referents: [
		referent('rwanda_1994', { occurrences: 5, iso3: 'RWA', years: '1994' }),
		referent('convention', { kind: 'meta', occurrences: 2 }),
		referent('bosnia', { occurrences: 1 }),
		referent('holocaust', { kind: 'historical', occurrences: 0 })
	],
	actors: [
		actor('Alpha'),
		actor('Bravo', { occurrences: 4, eligible: 3, assigned: 2, sufficient: false }),
		actor('Charlie', { occurrences: 2, eligible: 1, assigned: 0, sufficient: false })
	],
	minimum_occurrences: 4,
	matrix: [
		cell('Alpha', 'rwanda_1994', 4, { asserts: 3, rejects: 1 }),
		cell('Alpha', 'bosnia', 1, { asserts: 1 }),
		cell('Alpha', 'convention', 1, { no_position: 1 }),
		cell('Bravo', 'rwanda_1994', 1, { rejects: 1 }),
		cell('Bravo', 'convention', 1, { no_position: 1 })
	],
	position_by_actor: [
		{
			actor: 'Alpha',
			eligible: 8,
			speeches: 8,
			rejecting_speeches: 0,
			sufficient: true,
			positions: positions({ asserts: 5, rejects: 2, unclear: 1 }),
			share_rejects: 0.25,
			share_low: null,
			share_high: null,
			separated: false
		},
		{
			actor: 'Bravo',
			eligible: 3,
			speeches: 3,
			rejecting_speeches: 0,
			sufficient: false,
			positions: positions({ asserts: 3 }),
			share_rejects: null,
			share_low: null,
			share_high: null,
			separated: false
		}
	],
	diffusion,
	// Exercised in `timeline.test.ts`; present because the payload carries it.
	timeline: { answers: ['yes', 'no', 'unclear'], years: [], cells: [] },
	// Exercised in `victims.test.ts`.
	victims: {
		table: { rows: 0, checked: 0 },
		groups: [],
		decades: [],
		cells: [],
		by_actor: []
	},
	...alone,
	gold,
	...overrides
});

const state = (partial: Partial<UsageState> = {}): UsageState => ({
	...USAGE_DEFAULTS,
	...partial
});

describe('the speaker_position vocabulary', () => {
	it('holds the codebook’s seven values in the codebook’s order', () => {
		// Fixed rather than derived: the stacked bar is only comparable between
		// delegations if the same band is in the same place in every one of them.
		expect(POSITIONS).toEqual([
			'asserts',
			'reports_without_position',
			'rejects',
			'conditional',
			'no_position',
			'unclear',
			'not_applicable'
		]);
		expect(Object.keys(emptyPositions())).toEqual([...POSITIONS]);
		expect(Object.values(emptyPositions()).every((value) => value === 0)).toBe(true);
	});

	it('names a speaker_position for a reader, and degrades a value it has never seen', () => {
		expect(positionLabel('rejects')).toBe('Rejects');
		expect(positionLabel('some_future_label')).toBe('some future label');
	});

	it('annotates exactly one term, and says which', () => {
		expect(USAGE_TERM).toBe('genocide');
	});
});

describe('usage URL state', () => {
	it('round-trips every analytical control', () => {
		const data = corpus(three());
		const wanted = state({
			actor: 'Alpha',
			referent: 'rwanda_1994',
			unit: 'share',
			sort: 'name',
			columns: 'Bravo',
			contested: true,
			run: 'run-cedar'
		});
		expect(readUsageState(usageParams(wanted), data)).toEqual(wanted);
		expect(usageParams(wanted).get('contested')).toBe('1');
	});

	it('drops a contested filter on a build with one model', () => {
		// The same rule a referent this artefact does not carry is dropped under:
		// the control is not on the page, so the filter would narrow the list to
		// nothing with nothing on screen saying why.
		expect(readUsageState(new URLSearchParams('actor=Alpha&contested=1'), corpus())).toMatchObject({
			actor: 'Alpha',
			contested: false
		});
		expect(
			readUsageState(new URLSearchParams('actor=Alpha&contested=1'), corpus(three())).contested
		).toBe(true);
		// Only `1` turns it on, and only `true` is written back.
		expect(readUsageState(new URLSearchParams('contested=yes'), corpus(three())).contested).toBe(
			false
		);
		expect(usageParams(state({ contested: false })).toString()).toBe('');
	});

	it('writes nothing for a view that is already the default', () => {
		expect(usageParams(USAGE_DEFAULTS).toString()).toBe('');
	});

	it('drops a selection this artefact cannot fill, and unreadable controls', () => {
		const data = corpus();
		// A stale link naming a delegation that is no longer in the payload would
		// open a drill-down that can never fill, and a reader would have no way to
		// tell that from an empty cell.
		const read = readUsageState(
			new URLSearchParams(
				'actor=Atlantis&referent=narnia&unit=furlongs&sort=vibes&columns=Atlantis'
			),
			data
		);
		expect(read).toEqual(USAGE_DEFAULTS);
		expect(usageParams(read).toString()).toBe('');
	});
});

describe('whose labels are on screen', () => {
	const data = corpus(three());
	const read = (query: string) => readUsageState(new URLSearchParams(query), data).run;

	it('writes the default as nothing, so an address follows the default when it changes', () => {
		expect(read('')).toBe('');
		expect(read('run=run-alder')).toBe('');
		expect(usageParams(state({ run: '' })).has('run')).toBe(false);
		expect(read('run=run-birch')).toBe('run-birch');
		expect(usageParams(state({ run: 'run-birch' })).toString()).toBe('run=run-birch');
	});

	it('falls back to the default for a run that is not published, and can say so', () => {
		expect(read('run=run-elm')).toBe('');
		expect(unpublishedRun(new URLSearchParams('run=run-elm'), data.runs)).toBe('run-elm');
		expect(unpublishedRun(new URLSearchParams('run=run-birch'), data.runs)).toBe('');
		expect(unpublishedRun(new URLSearchParams(''), data.runs)).toBe('');
	});

	it('names the file a run’s figures come from', () => {
		expect(runFile(data, 'usage')).toBe('usage/usage.json');
		const birch = { ...data, model: { ...model, run_id: 'run-birch' } };
		expect(runFile(birch, 'occurrences')).toBe('usage/runs/run-birch/occurrences.json');
	});

	it('lists any number of models as a sentence does', () => {
		expect(listOf(['A'])).toBe('A');
		expect(listOf(['A', 'B', 'C'])).toBe('A, B and C');
	});
});

describe('picking a cell, a row or a column', () => {
	it('selects a pairing, an axis on its own, and releases what is already in force', () => {
		const start = state();
		expect(selectUsage(start, 'Alpha', 'bosnia')).toMatchObject({
			actor: 'Alpha',
			referent: 'bosnia'
		});
		// A row heading names one axis and clears the other, so a delegation and
		// one of its cells are the same operation with different arguments.
		expect(selectUsage(state({ actor: 'Alpha', referent: 'bosnia' }), 'Alpha', '')).toMatchObject({
			actor: 'Alpha',
			referent: ''
		});
		// The cell that opened the drill-down closes it.
		expect(
			selectUsage(state({ actor: 'Alpha', referent: 'bosnia' }), 'Alpha', 'bosnia')
		).toMatchObject({ actor: '', referent: '' });
	});

	it('leaves the unit and the ordering alone', () => {
		const picked = selectUsage(state({ unit: 'share', sort: 'name' }), 'Alpha', 'bosnia');
		expect(picked.unit).toBe('share');
		expect(picked.sort).toBe('name');
	});
});

describe('the controlled list a run was offered', () => {
	const versioned = (referentsVersion: string) =>
		corpus({
			model: { ...model, referents_version: referentsVersion },
			referents: [
				referent('rwanda_1994', { occurrences: 5 }),
				// Retired in version 2, and handed to `bosnia` there.
				referent('srebrenica', {
					retired_in: 2,
					retired: true,
					superseded_by: 'bosnia',
					occurrences: 0
				}),
				referent('bosnia', { since: 2, occurrences: 7 }),
				referent('darfur', { since: 3, occurrences: 2 })
			]
		});

	it('reads the version off the run, and stands in 1 for one it cannot read', () => {
		expect(instrumentVersion(versioned('2'))).toBe(2);
		expect(instrumentVersion(versioned(''))).toBe(1);
		expect(instrumentVersion(versioned('v?'))).toBe(1);
	});

	it('offers exactly the identifiers current at the run’s version', () => {
		expect(instrumentReferents(versioned('1')).map((r) => r.id)).toEqual([
			'rwanda_1994',
			'srebrenica'
		]);
		expect(instrumentReferents(versioned('2')).map((r) => r.id)).toEqual(['rwanda_1994', 'bosnia']);
		expect(instrumentReferents(versioned('3')).map((r) => r.id)).toEqual([
			'rwanda_1994',
			'bosnia',
			'darfur'
		]);
	});

	it('counts a retired identifier under what superseded it', () => {
		const data = versioned('1');
		const [rwanda, srebrenica] = instrumentReferents(data);
		expect(instrumentOccurrences(data, rwanda!)).toBe(5);
		expect(instrumentOccurrences(data, srebrenica!)).toBe(7);
	});

	it('stops at a successor the list does not carry, and on a loop', () => {
		const data = corpus({
			referents: [
				referent('a', { superseded_by: 'b', occurrences: 1 }),
				referent('b', { superseded_by: 'a', occurrences: 2 }),
				referent('c', { superseded_by: 'missing', occurrences: 3 })
			]
		});
		expect(instrumentOccurrences(data, data.referents[0]!)).toBe(2);
		expect(instrumentOccurrences(data, data.referents[2]!)).toBe(3);
	});
});

describe('the column order', () => {
	it('ranks the cases by weight and groups the meta referents after them', () => {
		const data = corpus();
		// `convention` outranks `bosnia` on count and still comes last: it is not
		// a genocide but a way of talking about the category, and ranked among the
		// cases it would read as one more of them.
		expect(orderReferents(data.referents).map((r) => r.id)).toEqual([
			'rwanda_1994',
			'bosnia',
			'holocaust',
			'convention'
		]);
	});

	it('keeps a retired referent only while a run still has counts under it', () => {
		// The list is versioned so an older run stays readable: on that run the
		// column is full and belongs here. On a run made after the withdrawal it is
		// empty, and the empty-column sentence would call it a case the delegations
		// declined to invoke rather than one the instrument was never offered.
		const withCounts = orderReferents([
			referent('rwanda', { occurrences: 5 }),
			referent('rwanda_1994', { occurrences: 3, retired: true, superseded_by: 'rwanda' })
		]);
		expect(withCounts.map((r) => r.id)).toEqual(['rwanda', 'rwanda_1994']);

		const withoutCounts = orderReferents([
			referent('rwanda', { occurrences: 5 }),
			referent('rwanda_1994', { occurrences: 0, retired: true, superseded_by: 'rwanda' }),
			referent('holocaust', { occurrences: 0 })
		]);
		expect(withoutCounts.map((r) => r.id)).toEqual(['rwanda', 'holocaust']);
	});

	it('keeps a referent nothing was assigned to, rather than hiding it', () => {
		const plan = matrixPlan(corpus(), state());
		expect(plan.columns.map((column) => column.referent.id)).toContain('holocaust');
		expect(plan.columns.find((column) => column.referent.id === 'holocaust')?.drawn).toBe(0);
		expect(plan.disclosure.emptyColumns).toBe(1);
	});

	it('gives an abstention code no column, and the uncontrolled referent one', () => {
		const data = corpus({
			referents: [
				referent('rwanda_1994', { occurrences: 5 }),
				referent('other', { kind: 'reserved', occurrences: 3 }),
				referent('unclear', { kind: 'reserved', occurrences: 0 }),
				referent('not_applicable', { kind: 'reserved', occurrences: 0 }),
				referent('convention', { kind: 'meta', occurrences: 2 })
			],
			matrix: [cell('Alpha', 'rwanda_1994', 4, { asserts: 4 })]
		});
		// `unclear` and `not_applicable` are how the codebook lets a coder decline;
		// an occurrence carrying either is by definition not assigned, so those
		// columns could never fill and would be described wrongly by the empty-
		// column disclosure — as cases the list offered and nobody invoked.
		expect(orderReferents(data.referents).map((r) => r.id)).toEqual([
			'rwanda_1994',
			'other',
			'convention'
		]);
		const plan = matrixPlan(data, state());
		expect(plan.columns.map((column) => column.referent.id)).not.toContain('unclear');
		// `other` names a real referent that has no identifier yet, so it keeps a
		// column — grouped away from the cases, because it is not one of them.
		expect(plan.groupedFrom).toBe(1);
		expect(plan.columns.map((column) => column.grouped)).toEqual([false, true, true]);
	});
});

describe('the matrix', () => {
	it('draws a row per speaker with something assigned, ranked, and no others', () => {
		const plan = matrixPlan(corpus(), state());
		expect(plan.rows.map((row) => row.actor.country_org)).toEqual(['Alpha', 'Bravo']);
		expect(plan.disclosure.speakers).toBe(2);
		// Charlie has an eligible occurrence and no referent for it, so it is not a
		// row at all. Reported rather than dropped.
		expect(plan.disclosure.silent).toBe(1);
		expect(plan.refusal).toBeNull();
		expect(plan.groupedFrom).toBe(3);
	});

	it('re-ranks on the ordering asked for, and breaks every tie on the name', () => {
		const data = corpus({
			actors: [
				actor('Bravo', { occurrences: 40, assigned: 2 }),
				actor('Alpha', { occurrences: 40, assigned: 2 }),
				actor('Charlie', { occurrences: 1, assigned: 9 })
			]
		});
		expect(
			matrixPlan(data, state({ sort: 'occurrences' })).rows.map((row) => row.actor.country_org)
		).toEqual(['Alpha', 'Bravo', 'Charlie']);
		expect(
			matrixPlan(data, state({ sort: 'assigned' })).rows.map((row) => row.actor.country_org)
		).toEqual(['Charlie', 'Alpha', 'Bravo']);
		expect(
			matrixPlan(data, state({ sort: 'name' })).rows.map((row) => row.actor.country_org)
		).toEqual(['Alpha', 'Bravo', 'Charlie']);
	});

	it('orders the columns by one delegation, its empty columns keeping their usual places', () => {
		// Bravo filled Rwanda and the Convention only, one each: those two lead in
		// the default order, and Bosnia and the Holocaust follow as they were.
		const plan = matrixPlan(corpus(), state({ columns: 'Bravo' }));
		expect(plan.columns.map((column) => column.referent.id)).toEqual([
			'rwanda_1994',
			'convention',
			'bosnia',
			'holocaust'
		]);
		expect(plan.columnSort).toBe('Bravo');
		// The meta column now sits among the cases, so there is no one place for
		// the rule; the cells still follow their columns.
		expect(plan.groupedFrom).toBe(-1);
		expect(plan.rows[0]!.cells.map((c) => c.referent)).toEqual([
			'rwanda_1994',
			'convention',
			'bosnia',
			'holocaust'
		]);
		// A tie between two filled columns keeps the default order too.
		expect(
			matrixPlan(corpus(), state({ columns: 'Alpha' })).columns.map((c) => c.referent.id)
		).toEqual(['rwanda_1994', 'bosnia', 'convention', 'holocaust']);
	});

	it('counts a sparse payload’s missing cells as empty rather than as zero data', () => {
		const plan = matrixPlan(corpus(), state());
		const alpha = plan.rows[0];
		expect(alpha!.cells.map((c) => c.count)).toEqual([4, 1, 0, 1]);
		expect(alpha!.cells.map((c) => c.state)).toEqual(['drawn', 'drawn', 'empty', 'drawn']);
		expect(alpha!.cells[2]!.positions).toEqual(emptyPositions());
	});

	it('publishes a count for every speaker and a share only above the minimum', () => {
		const counted = matrixPlan(corpus(), state({ unit: 'count' }));
		const shared = matrixPlan(corpus(), state({ unit: 'share' }));
		const bravoCounted = counted.rows[1]!.cells[0];
		const bravoShared = shared.rows[1]!.cells[0];
		// A count of one is a fact about the record; one out of two is not "50% of
		// this delegation's uses". The same cell is drawn under one unit and
		// hatched under the other.
		expect(bravoCounted!.state).toBe('drawn');
		expect(bravoShared!.state).toBe('withheld-share');
		expect(bravoShared!.share).toBeNull();
		expect(counted.disclosure.withheldRows).toBe(1);
		expect(counted.rows[0]!.cells[0]!.share).toBeCloseTo(4 / 6, 12);
	});

	it('runs the ramp from zero to the largest cell that may actually be drawn', () => {
		const counted = matrixPlan(corpus(), state({ unit: 'count' }));
		expect(counted.high).toBe(4);
		expect(counted.rows[0]!.cells[0]!.weight).toBe(1);
		expect(counted.rows[0]!.cells[0]!.tone).toBe(1);
		expect(counted.rows[0]!.cells[2]!.tone).toBe(0);

		const shared = matrixPlan(corpus(), state({ unit: 'share' }));
		// A hatched cell must never set the top of a scale it is not on: Bravo's
		// withheld 1-of-2 would otherwise be the highest share in the figure.
		expect(shared.high).toBeCloseTo(4 / 6, 12);
		expect(shared.rows[1]!.cells[0]!.weight).toBe(0);
	});

	it('marks the selected pair, its row and its column, and nothing when nothing is selected', () => {
		const selected = matrixPlan(corpus(), state({ actor: 'Alpha', referent: 'bosnia' }));
		expect(selected.rows.filter((row) => row.selected).map((row) => row.actor.country_org)).toEqual(
			['Alpha']
		);
		expect(
			selected.columns.filter((column) => column.selected).map((column) => column.referent.id)
		).toEqual(['bosnia']);
		expect(selected.rows.flatMap((row) => row.cells).filter((c) => c.selected).length).toBe(1);

		const none = matrixPlan(corpus(), state());
		expect(none.rows.flatMap((row) => row.cells).some((c) => c.selected)).toBe(false);
		expect(none.rows.some((row) => row.selected)).toBe(false);
	});

	it('caps the rows and hands the interface what the cap cost', () => {
		const many = Array.from({ length: ROW_CAP + 5 }, (_, index) =>
			actor(`Speaker ${String(index).padStart(3, '0')}`, {
				assigned: 100 - index,
				// The tail is the part the cap is for: below the minimum, and so
				// carrying no share the figure could have published anyway.
				sufficient: index < ROW_CAP
			})
		);
		const plan = matrixPlan(corpus({ actors: many, matrix: [] }), state());
		expect(plan.rows).toHaveLength(ROW_CAP);
		expect(plan.cap).toBe(ROW_CAP);
		// A cut that does not say it is a cut is the display decision the exports
		// refuse, and the objection holds on screen.
		expect(plan.disclosure.hiddenRows).toBe(5);
		expect(plan.disclosure.hiddenOccurrences).toBe(
			many.slice(ROW_CAP).reduce((total, row) => total + row.assigned, 0)
		);
		expect(plan.disclosure.hiddenSufficient).toBe(0);
	});

	it('counts a publishable share the cap cut, so the figure can never drop one quietly', () => {
		// The cap is a flat number and sufficiency is counted on a different
		// denominator, so the two can disagree. When they do, the interface has to
		// be able to say so rather than let the row disappear.
		const many = Array.from({ length: ROW_CAP + 2 }, (_, index) =>
			actor(`Speaker ${String(index).padStart(3, '0')}`, {
				assigned: 100 - index,
				sufficient: index !== ROW_CAP - 1
			})
		);
		const plan = matrixPlan(corpus({ actors: many, matrix: [] }), state());
		expect(plan.disclosure.hiddenSufficient).toBe(2);
	});

	it('reports the three denominators the figure does not draw', () => {
		const plan = matrixPlan(corpus(), state());
		// eligible but unplaced: (8-6) + (3-2) + (1-0)
		expect(plan.disclosure.unassigned).toBe(4);
		// never eligible: (10-8) + (4-3) + (2-1)
		expect(plan.disclosure.ineligible).toBe(4);
		// everything inside a drawn row's cells
		expect(plan.disclosure.drawn).toBe(8);
	});

	it('refuses in words when the model placed nothing at all', () => {
		const plan = matrixPlan(
			corpus({ actors: [actor('Alpha', { assigned: 0 })], matrix: [] }),
			state()
		);
		expect(plan.rows).toEqual([]);
		expect(plan.refusal).toBe('no-assignments');
		expect(plan.high).toBe(0);
	});
});

describe('moving through the matrix from the keyboard', () => {
	const plan = matrixPlan(corpus(), state());

	it('intercepts the six keys a grid owns and no others', () => {
		expect([...NAVIGATION_KEYS].sort()).toEqual([
			'ArrowDown',
			'ArrowLeft',
			'ArrowRight',
			'ArrowUp',
			'End',
			'Home'
		]);
		const at = { row: 0, column: 0 };
		expect(stepFocus(plan, at, 'Enter')).toBe(at);
	});

	it('steps between cells and out into the headings', () => {
		expect(stepFocus(plan, { row: 1, column: 2 }, 'ArrowUp')).toEqual({ row: 0, column: 2 });
		expect(stepFocus(plan, { row: 0, column: 2 }, 'ArrowUp')).toEqual({ row: -1, column: 2 });
		expect(stepFocus(plan, { row: 0, column: 0 }, 'ArrowLeft')).toEqual({ row: 0, column: -1 });
		expect(stepFocus(plan, { row: 0, column: 0 }, 'End')).toEqual({ row: 0, column: 3 });
		expect(stepFocus(plan, { row: 0, column: 3 }, 'Home')).toEqual({ row: 0, column: -1 });
	});

	it('stops at the edges rather than wrapping, and never lands on the corner', () => {
		expect(stepFocus(plan, { row: -1, column: 0 }, 'ArrowUp')).toEqual({ row: -1, column: 0 });
		expect(stepFocus(plan, { row: 1, column: 3 }, 'ArrowDown')).toEqual({ row: 1, column: 3 });
		expect(stepFocus(plan, { row: 1, column: 3 }, 'ArrowRight')).toEqual({ row: 1, column: 3 });
		// The corner heading carries nothing, so a move that would land there is
		// refused: the reader stays where they can still see themselves.
		const corner = { row: -1, column: 0 };
		expect(stepFocus(plan, corner, 'ArrowLeft')).toBe(corner);
		const edge = { row: 0, column: -1 };
		expect(stepFocus(plan, edge, 'ArrowUp')).toBe(edge);
	});
});

describe('who rejects the word', () => {
	it('bands only the speakers at the minimum, and lists the rest apart', () => {
		const rows: UsagePositionRow[] = [
			{
				actor: 'Alpha',
				eligible: 8,
				speeches: 8,
				rejecting_speeches: 0,
				sufficient: true,
				positions: positions({ asserts: 5, rejects: 2, unclear: 1 }),
				share_rejects: 0.25,
				share_low: null,
				share_high: null,
				separated: false
			},
			{
				actor: 'Delta',
				eligible: 10,
				speeches: 10,
				rejecting_speeches: 0,
				sufficient: true,
				positions: positions({ asserts: 5, rejects: 5 }),
				share_rejects: 0.5,
				share_low: null,
				share_high: null,
				separated: false
			},
			{
				actor: 'Bravo',
				eligible: 3,
				speeches: 3,
				rejecting_speeches: 0,
				sufficient: false,
				positions: positions({ asserts: 3 }),
				share_rejects: null,
				share_low: null,
				share_high: null,
				separated: false
			}
		];
		const result = positionProfiles(corpus({ position_by_actor: rows }));
		// Ordered by the count of rejections, which is not a claim that one
		// delegation rejects more often than the other.
		expect(result.rows.map((row) => row.actor)).toEqual(['Delta', 'Alpha']);
		expect(result.rows.map((row) => row.rejects)).toEqual([5, 2]);
		// Under the minimum: its counts kept, no band, and not among the others.
		expect(result.withheld.map((row) => row.actor)).toEqual(['Bravo']);
		expect(result.withheld[0]!.total).toBe(3);
		expect(result.withheld[0]).not.toHaveProperty('bands');
		expect(result.minimum).toBe(4);
	});

	it('withholds by the minimum alone, never by the share', () => {
		const result = positionProfiles(
			corpus({
				position_by_actor: [
					{
						actor: 'Alpha',
						eligible: 9,
						speeches: 9,
						rejecting_speeches: 0,
						sufficient: true,
						positions: positions({ asserts: 9 }),
						share_rejects: null,
						share_low: null,
						share_high: null,
						separated: false
					},
					{
						actor: 'Bravo',
						eligible: 2,
						speeches: 2,
						rejecting_speeches: 0,
						sufficient: false,
						positions: positions({ rejects: 2 }),
						share_rejects: 1,
						share_low: 0.34,
						share_high: 1,
						separated: true
					}
				]
			})
		);
		// The figure no longer reads a share, so a missing one changes nothing,
		// and a flag the pipeline still writes cannot lift a row over the minimum.
		expect(result.rows.map((row) => row.actor)).toEqual(['Alpha']);
		expect(result.withheld.map((row) => row.actor)).toEqual(['Bravo']);
	});

	it('starts every bar with its rejections and leaves empty bands out', () => {
		const [alpha] = positionProfiles(corpus()).rows;
		expect(alpha!.total).toBe(8);
		expect(alpha!.bands).toEqual([
			{ id: 'rejects', label: 'Rejects', count: 2 },
			{ id: 'asserts', label: 'Asserts', count: 5 },
			{ id: 'unclear', label: 'Unclear', count: 1 }
		]);
	});

	it('puts every position in exactly one band', () => {
		expect(POSITION_BANDS.flatMap((band) => band.positions).sort()).toEqual([...POSITIONS].sort());
	});
});

describe('the quotations behind a cell', () => {
	const line = (id: string, extra: Partial<KwicLine> = {}): KwicLine => ({
		id,
		spv: 'S/PV.7000',
		date: '2014-06-11',
		country: 'Rwanda',
		iso3: 'RWA',
		group: 'E10',
		type: 'Mentioned',
		agenda: 'Protection of civilians',
		start: 0,
		end: 8,
		left: 'We warned that ',
		kw: 'genocide',
		right: ' could occur.',
		sent: 'We warned that genocide could occur.',
		...extra
	});

	const annotation = (id: string, extra: Partial<UsageOccurrence> = {}): UsageOccurrence => ({
		id,
		occurrence_id: 'f'.repeat(64),
		verdict: 'true_positive',
		quotation: 'not_quoted',
		concrete_case: 'yes',
		speaker_position: 'conditional',
		function: 'warning_or_prevention|accountability',
		referent: 'rwanda_1994',
		proposed_referent: '',
		// A run coded against annotation schema 2 answers none of the six fields
		// schema 3 added, and this is what that looks like on a row.
		referent_source: '',
		accused_actor: '',
		victim_group: '',
		victim_group_grouped: '',
		own_state_accused: '',
		salience: '',
		rationale: '',
		evidence_quote: 'We warned that genocide could occur.',
		evidence_valid: true,
		contested: [],
		alts: {},
		...extra
	});

	const data = corpus({
		...three(),
		referents: [
			referent('rwanda_1994'),
			referent('bosnia', { label: 'Bosnia and Srebrenica' }),
			referent('convention', { kind: 'meta' })
		]
	});
	const drill = (
		...args: Parameters<typeof drillDown> extends [unknown, ...infer Rest] ? Rest : never
	) => drillDown(data, ...args).rows;

	const reading = (extra: Partial<UsageAlternative> = {}): UsageAlternative => ({
		verdict: 'true_positive',
		quotation: 'not_quoted',
		concrete_case: 'yes',
		speaker_position: 'conditional',
		function: 'accountability|warning_or_prevention',
		referent: 'rwanda_1994',
		...extra
	});

	const lines = [
		line('SC07000-01-001#1'),
		line('SC07481-01-007#1', {
			spv: 'S/PV.7481',
			date: '2015-07-08',
			country: 'France',
			group: 'P5',
			sent: 'The Council must call this genocide by its name.'
		})
	];

	it('shows nothing at all until something is selected', () => {
		expect(drill([annotation('SC07000-01-001#1')], lines)).toEqual([]);
	});

	it('joins an annotation to the sentence it labels, on the line identifier alone', () => {
		const rows = drill([annotation('SC07000-01-001#1')], lines, 'Rwanda', 'rwanda_1994');
		expect(rows).toHaveLength(1);
		expect(rows[0]).toMatchObject({
			country: 'Rwanda',
			spv: 'S/PV.7000',
			sentence: 'We warned that genocide could occur.',
			positionLabel: 'Conditional',
			functions: ['warning_or_prevention', 'accountability'],
			quoteDiffers: false
		});
	});

	it('drops an annotation whose line is not in the concordance file', () => {
		// The view's whole promise is that a label reads back to a sentence. An
		// annotation with no line would be a row of labels under no quotation.
		expect(drill([annotation('SC04011-01-003#2')], lines, 'Rwanda')).toEqual([]);
	});

	it('narrows on the speaker, on the referent, or on both', () => {
		const all = [
			annotation('SC07000-01-001#1'),
			annotation('SC07481-01-007#1', {
				referent: 'bosnia',
				speaker_position: 'asserts'
			})
		];
		expect(drill(all, lines, 'France').map((row) => row.id)).toEqual(['SC07481-01-007#1']);
		expect(drill(all, lines, '', 'rwanda_1994').map((row) => row.id)).toEqual(['SC07000-01-001#1']);
		expect(drill(all, lines, 'France', 'rwanda_1994')).toEqual([]);
		expect(drill(all, lines, '', 'bosnia')).toHaveLength(1);
	});

	it('says when the model’s evidence span is not simply the sentence', () => {
		const [same] = drill(
			[
				annotation('SC07000-01-001#1', {
					evidence_quote: '  we WARNED that genocide could occur. '
				})
			],
			lines,
			'Rwanda'
		);
		// Whitespace and case are not a difference worth printing the span twice for.
		expect(same!.quoteDiffers).toBe(false);

		const [narrower] = drill(
			[
				annotation('SC07000-01-001#1', {
					evidence_quote: 'warned that genocide could occur'
				})
			],
			lines,
			'Rwanda'
		);
		expect(narrower!.quoteDiffers).toBe(true);
	});

	it('carries a link into the record and a link back into the concordance', () => {
		const [row] = drill([annotation('SC07000-01-001#1')], lines, 'Rwanda');
		expect(row!.reader.meeting).toBe('SC07000-01');
		expect(row!.reader.query).toBe(
			'term=genocide&speech=SC07000-01-001&occurrence=SC07000-01-001%231'
		);
		// The concordance cannot name one line, so the link lands on the smallest
		// set it can express that certainly contains it.
		expect(row!.concordance.query).toBe('term=genocide&country=Rwanda&spv=S%2FPV.7000');
	});

	it('carries every other reading of a contested occurrence, each under its model', () => {
		const rows = drill(
			[
				annotation('SC07000-01-001#1', {
					contested: ['referent', 'speaker_position'],
					alts: {
						'run-birch': reading({ speaker_position: 'rejects', referent: 'bosnia' }),
						'run-cedar': reading({ speaker_position: 'rejects' })
					}
				}),
				annotation('SC07481-01-007#1')
			],
			lines,
			'',
			'rwanda_1994'
		);
		// In the compared fields' own order rather than the row's, so two
		// occurrences contested on the same pair read the same way.
		expect(rows[0]!.contested).toEqual([
			{
				field: 'speaker_position',
				label: 'speaker position',
				shown: 'Conditional',
				readings: [
					{ runId: 'run-birch', model: 'Birch 2', value: 'Rejects' },
					{ runId: 'run-cedar', model: 'Cedar 3', value: 'Rejects' }
				]
			},
			{
				field: 'referent',
				label: 'referent',
				shown: 'rwanda_1994',
				// Cedar read the case as the shown model did, so it is not listed; a
				// referent is named from the controlled list, not printed as its id.
				readings: [{ runId: 'run-birch', model: 'Birch 2', value: 'Bosnia and Srebrenica' }]
			}
		]);
		expect(rows[1]!.contested).toEqual([]);
	});

	it('names a contested referent in readable words when the list does not carry it', () => {
		const [row] = drill(
			[
				annotation('SC07000-01-001#1', {
					contested: ['referent'],
					alts: { 'run-birch': reading({ referent: 'genocide_convention_law' }) }
				})
			],
			lines,
			'Rwanda'
		);
		expect(row!.contested[0]!.readings[0]!.value).toBe('genocide convention law');
	});

	it('lists what the cell counted, and counts what it left out', () => {
		// The matrix leaves out a quotation the pipeline could not find and an
		// occurrence placed on nothing. Listing either made a cell of 246 open 247.
		const evidence = drillDown(
			data,
			[annotation('SC07000-01-001#1'), annotation('SC07481-01-007#1', { evidence_valid: false })],
			lines,
			'',
			'rwanda_1994'
		);
		expect(evidence.rows.map((row) => row.id)).toEqual(['SC07000-01-001#1']);
		expect(evidence.uncounted).toBe(1);
		const unplaced = drillDown(
			data,
			[annotation('SC07000-01-001#1', { referent: 'unclear' })],
			lines,
			'Rwanda'
		);
		expect(unplaced).toEqual({ rows: [], uncounted: 1 });
	});

	it('orders by date and settles every tie on the identifier', () => {
		const rows = drill(
			[annotation('SC07481-01-007#1', { referent: 'bosnia' }), annotation('SC07000-01-001#1')],
			lines,
			'',
			''
		);
		expect(rows).toEqual([]);
		const both = drill(
			[annotation('SC07481-01-007#1', { referent: 'rwanda_1994' }), annotation('SC07000-01-001#1')],
			lines,
			'',
			'rwanda_1994'
		);
		expect(both.map((row) => row.date)).toEqual(['2014-06-11', '2015-07-08']);
	});

	it('carries the non-default run id onto reader and concordance links', () => {
		const birchData = corpus({
			...three(),
			model: { ...model, run_id: BIRCH.run_id, label: BIRCH.label }
		});
		const evidence = drillDown(birchData, [annotation('SC07000-01-001#1')], lines, 'Rwanda');
		expect(evidence.rows[0]!.reader.query).toContain(`run=${BIRCH.run_id}`);
		expect(evidence.rows[0]!.concordance.query).toContain(`run=${BIRCH.run_id}`);
	});
});

describe('the milestones a diffusion curve counts', () => {
	it('holds three firsts, in the order that settles a tie between two of them', () => {
		expect(MILESTONES).toEqual(['mention', 'asserts', 'rejects']);
		expect(milestoneRank('mention')).toBeLessThan(milestoneRank('asserts'));
		// A fourth milestone added upstream sorts last rather than displacing these.
		expect(milestoneRank('first_referral')).toBe(MILESTONES.length);
		expect(milestoneLabel('rejects')).toBe('Refused the word for it');
		expect(milestoneLabel('some_future_first')).toBe('some future first');
	});
});

describe('how a referent spread through the Council', () => {
	const only = (events: UsageDiffusionEvent[], id = 'rwanda_1994'): Usage =>
		corpus({ diffusion: { milestones: [...MILESTONES], referents: [{ id, events, exposed: 0 }] } });

	it('refuses an empty chronology, and one whose referents carry no events', () => {
		expect(
			diffusionPlan(corpus({ diffusion: { milestones: [...MILESTONES], referents: [] } }), state())
				.refusal
		).toBe('no-diffusion');
		// A referent carried with an empty list is the same nothing: kept as an
		// option it would refuse the moment a reader picked it.
		expect(diffusionPlan(only([], 'bosnia'), state()).refusal).toBe('no-diffusion');
		expect(diffusionPlan(only([], 'bosnia'), state()).options).toEqual([]);
	});

	it('defaults to the first named case rather than to the first entry in the block', () => {
		const plan = diffusionPlan(corpus(), state());
		// `convention` comes first in the block and is not a genocide: a chronology
		// of the Convention is a real thing and not a diffusion of anything.
		expect(plan.referent).toBe('rwanda_1994');
		expect(plan.options.map((option) => option.id)).toEqual(['convention', 'rwanda_1994']);
		expect(plan.options[1]).toMatchObject({ kind: 'case', events: 5, delegations: 2 });
		expect(plan.refusal).toBeNull();
	});

	it('carries the risk set the curves are read against, and zero without one', () => {
		expect(diffusionPlan(corpus(), state()).exposed).toBe(0);
		const exposed = corpus({
			diffusion: {
				...diffusion,
				referents: diffusion.referents.map((entry) => ({
					...entry,
					exposed: 3
				}))
			}
		});
		expect(diffusionPlan(exposed, state()).exposed).toBe(3);
	});

	it('follows the selection the matrix sets, and says when it has nothing for it', () => {
		expect(diffusionPlan(corpus(), state({ referent: 'convention' })).referent).toBe('convention');

		const missing = diffusionPlan(corpus(), state({ referent: 'bosnia' }));
		expect(missing.refusal).toBe('no-events');
		expect(missing.referent).toBe('bosnia');
		expect(missing.drawn).toEqual([]);
		// The picker still carries what is in force. Dropping it would leave the
		// control showing a referent nobody selected while the figure refused.
		expect(missing.options.map((option) => option.id)).toEqual([
			'convention',
			'rwanda_1994',
			'bosnia'
		]);
		expect(missing.options.at(-1)).toMatchObject({ events: 0, delegations: 0 });
	});

	it('refuses a referent whose events are all on a milestone it cannot draw', () => {
		// A run declaring a fourth milestone would put every event of it on a
		// series this figure has no reading for. Empty axes under a key with
		// nothing in it would be the one outcome that says nothing at all.
		const later = only([
			{
				date: '1994-04-21',
				actor: 'Alpha',
				milestone: 'first_referral' as UsageMilestone,
				speaker_position: 'asserts',
				id: 'SC03368-01-005#1'
			}
		]);
		const plan = diffusionPlan(later, state());
		expect(plan.drawn).toEqual([]);
		expect(plan.refusal).toBe('no-events');
	});

	it('counts each delegation once, at its first, and never falls', () => {
		const plan = diffusionPlan(corpus(), state({ referent: 'rwanda_1994' }));
		const asserts = plan.series.find((series) => series.milestone === 'asserts');
		expect(asserts?.points.map((point) => [point.actor, point.value])).toEqual([
			['Alpha', 1],
			['Bravo', 2]
		]);
		expect(plan.totals).toEqual({ mention: 2, asserts: 2, rejects: 1 });
		expect(plan.high).toBe(2);
		expect(plan.events).toBe(5);
	});

	it('draws nothing for a milestone nobody crossed, and says the zero in a number', () => {
		const plan = diffusionPlan(corpus(), state({ referent: 'convention' }));
		// A flat line along the floor reads as a measured nothing rather than as
		// an absence, so the count goes in the prose and not on the drawing.
		expect(plan.drawn.map((series) => series.milestone)).toEqual(['mention']);
		expect(plan.series.map((series) => series.drawn)).toEqual([true, false, false]);
		expect(plan.totals.asserts).toBe(0);
		expect(plan.series[1]!.path).toBe('');
	});

	it('marks every step while the steps can be told apart, and none once they cannot', () => {
		const sparse = diffusionPlan(corpus(), state({ referent: 'rwanda_1994' }));
		expect(sparse.series.every((series) => series.marker > 0)).toBe(true);

		const crowded = only(
			Array.from({ length: 120 }, (_, index) =>
				moment(
					`${1994 + Math.floor(index / 12)}-01-${String((index % 12) + 1).padStart(2, '0')}`,
					`Speaker ${index}`,
					'asserts',
					'asserts',
					`SC04100-01-${String(index).padStart(3, '0')}#1`
				)
			)
		);
		// A hundred and twenty marks four units wide five units apart are a bead
		// chain along a line that already shows the same thing.
		const asserts = diffusionPlan(crowded, state()).series.find(
			(series) => series.milestone === 'asserts'
		);
		expect(asserts?.points).toHaveLength(120);
		expect(asserts?.marker).toBe(0);
	});

	it('draws the assertion curve last, over the counter-curve and the envelope', () => {
		const plan = diffusionPlan(corpus(), state({ referent: 'rwanda_1994' }));
		expect(plan.drawn.map((series) => series.milestone)).toEqual(['mention', 'rejects', 'asserts']);
	});

	it('drops the envelope when it is the assertion curve drawn a second time', () => {
		const folded = only([
			moment('1994-04-21', 'Alpha', 'mention', 'asserts', 'SC03368-01-005#1'),
			moment('1994-04-21', 'Alpha', 'asserts', 'asserts', 'SC03368-01-005#1')
		]);
		const plan = diffusionPlan(folded, state());
		expect(plan.drawn.map((series) => series.milestone)).toEqual(['asserts']);
		// Dropped from the drawing, kept in the totals: it is still a fact about
		// the record that one delegation placed the word here.
		expect(plan.totals.mention).toBe(1);
	});

	it('lays the steps out on a time axis every referent in the block shares', () => {
		const plan = diffusionPlan(corpus(), state({ referent: 'rwanda_1994' }));
		expect(plan.span).toEqual({ from: '1994-04-21', to: '2004-04-07' });
		const asserts = plan.series.find((series) => series.milestone === 'asserts');
		expect(asserts?.points[0]!.x).toBeCloseTo(DIFFUSION_BOX.left, 6);
		expect(asserts?.points[1]!.x).toBeCloseTo(DIFFUSION_BOX.right, 6);
		expect(asserts?.points[1]!.y).toBeCloseTo(DIFFUSION_BOX.top, 6);
		expect(asserts?.points[0]!.y).toBeCloseTo((DIFFUSION_BOX.top + DIFFUSION_BOX.bottom) / 2, 6);
		// A floor, a jump at each event, and a flat run to the right-hand edge.
		// Nothing joined between two delegations, and no sloped segment says it did.
		expect(asserts?.path).toBe('M 5.0,175.0 H 5.0 V 90.0 H 715.0 V 5.0 H 715.0');

		// The Convention's single event sits inside that span rather than at the
		// left edge of a span of its own, so switching referents moves the curve
		// along a fixed axis instead of rescaling it.
		const convention = diffusionPlan(corpus(), state({ referent: 'convention' }));
		expect(convention.span).toEqual(plan.span);
		const at = convention.series[0]!.points[0]!.x;
		expect(at).toBeGreaterThan(DIFFUSION_BOX.left);
		expect(at).toBeLessThan(DIFFUSION_BOX.right);
	});

	it('puts round years on that axis and anchors the ones at its ends', () => {
		const plan = diffusionPlan(corpus(), state());
		expect(plan.ticks.map((tick) => tick.label)).toEqual(['1996', '1998', '2000', '2002', '2004']);
		// 1994 is on the axis and its January is not: the span is the data's, so a
		// rule outside it would be a year the figure does not cover.
		expect(plan.ticks.every((tick) => tick.x >= DIFFUSION_BOX.left)).toBe(true);
		expect(plan.ticks[0]!.anchor).toBe('middle');
		// The last one all but touches the right edge, where a centred label would
		// hang off the figure and push a scrollbar onto its body.
		expect(plan.ticks.at(-1)?.anchor).toBe('end');
	});

	it('draws a block holding one dated event down the middle rather than dividing by zero', () => {
		const single = only([moment('1994-04-21', 'Alpha', 'asserts', 'asserts', 'SC03368-01-005#1')]);
		const plan = diffusionPlan(single, state());
		expect(plan.ticks).toEqual([]);
		expect(plan.series[1]!.points[0]!.x).toBeCloseTo(
			(DIFFUSION_BOX.left + DIFFUSION_BOX.right) / 2,
			6
		);
	});
});

describe('the chronology the curve summarises', () => {
	const record = (id: string, extra: Partial<KwicLine> = {}): KwicLine => ({
		id,
		spv: 'S/PV.3368',
		date: '1994-04-21',
		country: 'Rwanda',
		iso3: 'RWA',
		group: 'E10',
		type: 'Mentioned',
		agenda: 'The situation concerning Rwanda',
		start: 0,
		end: 8,
		left: '',
		kw: 'genocide',
		right: '',
		sent: 'What is happening is genocide.',
		...extra
	});

	const plan = () => diffusionPlan(corpus(), state({ referent: 'rwanda_1994' }));

	it('lists every step of every drawn curve, oldest first, milestone last', () => {
		const rows = diffusionChronology(plan());
		expect(rows.map((row) => [row.date, row.actor, row.milestone])).toEqual([
			['1994-04-21', 'Alpha', 'mention'],
			['1994-04-21', 'Alpha', 'asserts'],
			['1998-06-01', 'Bravo', 'mention'],
			['1998-06-01', 'Bravo', 'rejects'],
			['2004-04-07', 'Bravo', 'asserts']
		]);
		// One occurrence can be two firsts, and the date and the identifier cannot
		// separate them; the rank can.
		expect(rows[0]!.id).toBe(rows[1]!.id);
		expect(rows.map((row) => row.ordinal)).toEqual([1, 1, 2, 1, 2]);
		expect(rows[3]!.positionLabel).toBe('Rejects');
	});

	it('omits a milestone the figure folded away, whose events are already listed', () => {
		const folded = corpus({
			diffusion: {
				milestones: [...MILESTONES],
				referents: [
					{
						id: 'rwanda_1994',
						exposed: 0,
						events: [
							moment('1994-04-21', 'Alpha', 'mention', 'asserts', 'SC03368-01-005#1'),
							moment('1994-04-21', 'Alpha', 'asserts', 'asserts', 'SC03368-01-005#1')
						]
					}
				]
			}
		});
		expect(diffusionChronology(diffusionPlan(folded, state())).map((row) => row.milestone)).toEqual(
			['asserts']
		);
	});

	it('links into the record from the identifier alone, and into the concordance only with a line', () => {
		const [first] = diffusionChronology(plan());
		expect(first!.reader.meeting).toBe('SC03368-01');
		expect(first!.reader.query).toBe(
			'term=genocide&speech=SC03368-01-005&occurrence=SC03368-01-005%231'
		);
		// The concordance cannot be addressed without a record symbol, and the
		// symbol lives in a file this page fetches only on demand. A null rather
		// than a link built out of the identifier, which would be a guess.
		expect(first!.concordance).toBeNull();
		expect(first!.spv).toBe('');

		const joined = diffusionChronology(plan(), [record('SC03368-01-005#1')]);
		expect(joined[0]!.spv).toBe('S/PV.3368');
		expect(joined[0]!.concordance?.query).toBe('term=genocide&country=Rwanda&spv=S%2FPV.3368');
		// A row whose line is not in the file keeps its reader link and loses only
		// the concordance one: the chronology is not a list of quotations.
		expect(joined.at(-1)?.concordance).toBeNull();
		expect(joined).toHaveLength(5);

		// A non-default model carries its run id onto both reader and concordance links.
		const birchJoined = diffusionChronology(plan(), [record('SC03368-01-005#1')], BIRCH.run_id);
		expect(birchJoined[0]!.reader.query).toContain(`run=${BIRCH.run_id}`);
		expect(birchJoined[0]!.concordance?.query).toContain(`run=${BIRCH.run_id}`);
	});
});

describe('the published models against each other', () => {
	it('says nothing where one model was published', () => {
		expect(pairAgreements(corpus())).toEqual([]);
		expect(consensusSummary(corpus())).toBeNull();
		expect(retestNotes(corpus())).toEqual([]);
	});

	it('names the model on screen first, and turns its counts with it', () => {
		const shown = corpus({ ...three(), model: { ...model, run_id: CEDAR.run_id } });
		const pairs = pairAgreements(shown);
		expect(pairs.map((entry) => [entry.left, entry.right])).toEqual([
			['Cedar 3', 'Alder 1'],
			['Cedar 3', 'Birch 2'],
			['Alder 1', 'Birch 2']
		]);
		// `accountability` was given 10 times by the left run and 12 by the right.
		expect(pairs[0]!.functions[0]).toMatchObject({ left: 12, right: 10 });
		expect(pairs[2]!.functions[0]).toMatchObject({ left: 10, right: 12 });
		// The address of a pair is its own, whichever model is on screen.
		expect(pairs[0]!.id).toBe('run-alder:run-cedar');
	});

	it('writes a statistic that could not be computed as a dash, never as a zero', () => {
		const [first] = pairAgreements(corpus(three()));
		expect(first!.contestedShare).toBeCloseTo(1800 / 5800, 12);
		// With nearly every row in one category kappa is withheld; PABAK is not.
		expect(first!.fields[0]).toMatchObject({
			label: 'verdict',
			observedText: '99.00%',
			kappaText: '—',
			kappaWithheld: true,
			pabakText: '0.98'
		});
		expect(first!.fields[1]).toMatchObject({ kappaText: '0.74', kappaWithheld: false });
		expect(first!.jaccardText).toBe('0.72');
		expect(first!.alphaText).toBe('0.61');
		expect(first!.functions.map((row) => row.kappaText)).toEqual(['0.78', '—']);
	});

	it('states what all of them agree on over the occurrences they all read', () => {
		const summary = consensusSummary(corpus(three()));
		expect(summary).toMatchObject({
			models: ['Alder 1', 'Birch 2', 'Cedar 3'],
			overlap: 5600,
			unanimous: 2800,
			unanimousShare: 0.5
		});
		expect(summary!.fields[0]).toMatchObject({ noMajority: 100, unanimousShareText: '75.00%' });
	});

	it('gives no rate for a model asked twice about too few passages', () => {
		const [note] = retestNotes(corpus(three()));
		expect(note).toMatchObject({
			model: 'Birch 2',
			askedAgain: 63,
			carried: 5170,
			sufficient: false,
			fields: []
		});
	});

	it('names the two labels whose count depends on the model', () => {
		expect(isModelDependent('reports_without_position')).toBe(true);
		expect(isModelDependent('attributed_or_reported')).toBe(true);
		expect(isModelDependent('asserts')).toBe(false);
	});
});

describe('the contested passages', () => {
	const record = (id: string, extra: Partial<KwicLine> = {}): KwicLine => ({
		id,
		spv: 'S/PV.7000',
		date: '2014-06-11',
		country: 'Rwanda',
		iso3: 'RWA',
		group: 'E10',
		type: 'Mentioned',
		agenda: 'Protection of civilians',
		start: 0,
		end: 8,
		left: '',
		kw: 'genocide',
		right: '',
		sent: 'We warned that genocide could occur.',
		...extra
	});

	const coded = (
		id: string,
		contested: string[],
		alts: UsageOccurrence['alts'] = {},
		extra: Partial<UsageOccurrence> = {}
	): UsageOccurrence => ({
		id,
		occurrence_id: id,
		verdict: 'true_positive',
		quotation: 'not_quoted',
		concrete_case: 'yes',
		speaker_position: 'asserts',
		function: 'accusation_or_qualification',
		referent: 'rwanda_1994',
		proposed_referent: '',
		referent_source: 'passage',
		accused_actor: '',
		victim_group: '',
		victim_group_grouped: '',
		own_state_accused: 'no',
		salience: 'substantive',
		rationale: 'The speaker applies the word in their own voice.',
		evidence_quote: 'genocide',
		evidence_valid: true,
		contested,
		alts,
		...extra
	});

	const other = (overrides: Partial<UsageAlternative> = {}): UsageAlternative => ({
		verdict: 'true_positive',
		quotation: 'not_quoted',
		concrete_case: 'yes',
		speaker_position: 'asserts',
		function: 'accusation_or_qualification',
		referent: 'rwanda_1994',
		...overrides
	});

	const data = corpus({ ...three(), contested: { compared: 4, any: 2, fields: {} } });

	const hard = coded('SC07481-01-007#1', ['speaker_position', 'function', 'referent'], {
		'run-birch': other({
			speaker_position: 'rejects',
			function: 'accountability',
			referent: 'bosnia'
		}),
		'run-cedar': other({ speaker_position: 'rejects' })
	});
	const one = coded('SC07000-01-001#1', ['speaker_position'], {
		'run-cedar': other({ speaker_position: 'reports_without_position' })
	});
	const agreed = coded('SC07000-01-001#2', []);
	const unquotable = coded('SC04011-01-003#2', ['verdict'], {
		'run-birch': other({ verdict: 'false_positive' })
	});

	const files = [
		record('SC07000-01-001#1'),
		record('SC07000-01-001#2'),
		record('SC07481-01-007#1', {
			spv: 'S/PV.7481',
			date: '2015-07-08',
			country: 'France',
			group: 'P5',
			sent: 'The Council must call this genocide by its name.'
		})
	];

	it('refuses in words on a build with one model, whatever the rows carry', () => {
		const listing = contestedList(corpus(), [hard, one], files);
		expect(listing.refusal).toBe('no-comparison');
		expect(listing.rows).toEqual([]);
	});

	it('says so when the models gave the same labels', () => {
		const listing = contestedList(data, [agreed], files);
		expect(listing.refusal).toBe('no-contest');
		expect(listing.contested).toBe(0);
	});

	it('ranks by how much the models disagree, not by date', () => {
		const listing = contestedList(data, [one, agreed, hard], files);
		// Three fields apart in 2015 comes before one field apart in 2014: the
		// reader with an afternoon should meet the hardest passage first.
		expect(listing.rows.map((row) => [row.actor, row.contested.length])).toEqual([
			['France', 3],
			['Rwanda', 1]
		]);
		expect(listing.rows[0]!.contested.map((entry) => entry.field)).toEqual([
			'speaker_position',
			'function',
			'referent'
		]);
		expect(listing.rows[0]!.contested[0]).toMatchObject({
			shown: 'Asserts',
			readings: [
				{ model: 'Birch 2', value: 'Rejects' },
				{ model: 'Cedar 3', value: 'Rejects' }
			]
		});
		expect(listing.rows[0]!.reader.meeting).toBe('SC07481-01');
		expect(listing.rows[0]!.concordance.query).toBe('term=genocide&country=France&spv=S%2FPV.7481');
	});

	it('carries the non-default run id onto reader and concordance links', () => {
		const birchData = corpus({
			...three(),
			model: { ...model, run_id: BIRCH.run_id, label: BIRCH.label },
			contested: { compared: 4, any: 2, fields: {} }
		});
		const listing = contestedList(birchData, [one], files);
		expect(listing.rows[0]!.reader.query).toContain(`run=${BIRCH.run_id}`);
		expect(listing.rows[0]!.concordance.query).toContain(`run=${BIRCH.run_id}`);
	});

	it('drops a contested occurrence it cannot quote, and counts what it dropped', () => {
		const listing = contestedList(data, [one, unquotable], files);
		expect(listing.rows.map((row) => row.id)).toEqual(['SC07000-01-001#1']);
		expect(listing.contested).toBe(2);
		expect(listing.unquotable).toBe(1);
		expect(listing.compared).toBe(4);
		expect(listing.refusal).toBeNull();
	});

	it('caps the list and hands the interface what the cap cost', () => {
		const many = Array.from({ length: CONTESTED_CAP + 7 }, (_, index) =>
			coded(`SC07000-01-${String(index).padStart(3, '0')}#1`, ['speaker_position'], {
				'run-birch': other({ speaker_position: 'rejects' })
			})
		);
		const rows = many.map((occurrence) => record(occurrence.id));
		const listing = contestedList(data, many, rows);
		expect(listing.rows).toHaveLength(CONTESTED_CAP);
		// A cut that does not say it is a cut is the display decision the exports
		// refuse, and the objection holds on screen.
		expect(listing.hidden).toBe(7);
		expect(listing.contested).toBe(CONTESTED_CAP + 7);
	});

	it('exports one row for each model’s reading, the cap and the join included', () => {
		const rows = contestedExportRows(data, [one, agreed, hard, unquotable], files);
		const at = (name: string) => CONTESTED_COLUMNS.indexOf(name);
		expect(rows.every((row) => row.length === CONTESTED_COLUMNS.length)).toBe(true);
		// Chronological, with the unjoinable passage first because it has no date —
		// carried with nulls rather than filtered out, so the file holds the gap.
		// Within a passage the model on screen leads.
		expect(rows.map((row) => [row[at('id')], row[at('model')]])).toEqual([
			['SC04011-01-003#2', 'Alder 1'],
			['SC04011-01-003#2', 'Birch 2'],
			['SC07000-01-001#1', 'Alder 1'],
			['SC07000-01-001#1', 'Cedar 3'],
			['SC07481-01-007#1', 'Alder 1'],
			['SC07481-01-007#1', 'Birch 2'],
			['SC07481-01-007#1', 'Cedar 3']
		]);
		expect(rows[0]![at('date')]).toBeNull();
		expect(rows[0]![at('actor')]).toBeNull();
		// The artefact's own values, not the page's wording: a file is read by a
		// script, and `rejects` is what joins back to the run.
		const [shown, birch, cedar] = rows.slice(4);
		expect(shown![at('shown_on_page')]).toBe(true);
		expect(shown![at('differs_on')]).toBeNull();
		expect(birch![at('differs_on')]).toBe('speaker_position|function|referent');
		expect(birch![at('referent')]).toBe('bosnia');
		expect(cedar![at('differs_on')]).toBe('speaker_position');
	});
});

describe('the gold sample’s own state', () => {
	it('reports an untouched sample as untouched rather than as a measured zero', () => {
		const progress = goldProgress(corpus());
		expect(progress).toMatchObject({
			state: 'not_started',
			sampleSize: 200,
			coded: 0,
			coders: 0,
			hasAgreement: false,
			hasModelScores: false
		});
	});

	it('counts the furthest-along coder rather than adding the two together', () => {
		const progress = goldProgress(
			corpus({
				gold: {
					...gold,
					state: 'in_progress',
					coders: [
						{ coder: 'FM', rows: 58 },
						{ coder: 'JG', rows: 40 }
					],
					double_coded: 40,
					human_agreement: [
						{
							field: 'speaker_position',
							observed: 0.83,
							kappa: 0.71,
							kappa_withheld: false,
							minority_share: 0.4,
							pabak: 0.66,
							n: 40
						}
					]
				}
			})
		);
		// Both coders code every sampled occurrence, so summing their totals would
		// report 400 rows coded out of a 200-row sample.
		expect(progress.coded).toBe(58);
		expect(progress.coders).toBe(2);
		expect(progress.doubleCoded).toBe(40);
		expect(progress.hasAgreement).toBe(true);
		expect(progress.hasModelScores).toBe(false);
	});
});

describe('the status a model-derived file carries', () => {
	const partial = { ...model, occurrences_total: 7747, occurrences_annotated: 7694 };

	it('says partial, unvalidated and awaiting checking, with the run and its coverage', () => {
		expect(runStatus(corpus({ model: partial }))).toBe(
			'labels from a partial, unvalidated model run awaiting human checking ' +
				'(Alder 1, run run-alder: 7,694 of 7,747 occurrences annotated)'
		);
	});

	it('drops "partial" when the run reached every occurrence', () => {
		expect(runStatus(corpus())).toBe(
			'labels from an unvalidated model run awaiting human checking ' +
				'(Alder 1, run run-alder: all 6,092 occurrences annotated)'
		);
	});

	it('says the checking has started once it has', () => {
		expect(runStatus(corpus({ gold: { ...gold, state: 'in_progress' } }))).toContain(
			'an unvalidated model run with human checking in progress'
		);
	});

	it('keeps "partial" after the sample is coded, and says nothing of validation', () => {
		expect(runStatus(corpus({ model: partial, gold: { ...gold, state: 'complete' } }))).toBe(
			'labels from a partial model run (Alder 1, run run-alder: 7,694 of 7,747 occurrences annotated)'
		);
	});

	it('disappears once the run is complete and the sample coded', () => {
		expect(runStatus(corpus({ gold: { ...gold, state: 'complete' } }))).toBeNull();
	});
});

describe('what leaves in a file', () => {
	it('exports every cell the artefact holds, not the rows the figure drew', () => {
		const data = corpus();
		const rows = matrixExportRows(data);
		expect(rows).toHaveLength(data.matrix.length);
		expect(rows[0]).toHaveLength(MATRIX_COLUMNS.length);
		const bravo = rows.find((row) => row[0] === 'Bravo' && row[4] === 'rwanda_1994');
		// The withheld share travels as a null beside a `sufficient` column, so the
		// file carries the gate rather than having been filtered by it.
		expect(bravo?.[MATRIX_COLUMNS.indexOf('share_of_assigned')]).toBeNull();
		expect(bravo?.[MATRIX_COLUMNS.indexOf('sufficient')]).toBe(false);
		const alpha = rows.find((row) => row[0] === 'Alpha' && row[4] === 'rwanda_1994');
		expect(alpha?.[MATRIX_COLUMNS.indexOf('share_of_assigned')]).toBeCloseTo(4 / 6, 12);
		expect(alpha?.[MATRIX_COLUMNS.indexOf('position_asserts')]).toBe(3);
	});

	it('exports every first of every referent, not the one the picker was showing', () => {
		const rows = diffusionExportRows(corpus());
		expect(rows).toHaveLength(6);
		expect(rows[0]).toHaveLength(DIFFUSION_COLUMNS.length);
		expect(rows[0]![DIFFUSION_COLUMNS.indexOf('referent')]).toBe('convention');
		expect(rows[0]![DIFFUSION_COLUMNS.indexOf('referent_kind')]).toBe('meta');
		// An envelope the figure folds away is still an event the run recorded.
		const milestone = DIFFUSION_COLUMNS.indexOf('milestone');
		expect(rows.filter((row) => row[milestone] === 'mention')).toHaveLength(3);
		expect(
			diffusionExportRows(corpus({ diffusion: { milestones: [...MILESTONES], referents: [] } }))
		).toEqual([]);
	});

	it('exports every speaker’s position counts, and no share, interval or mark', () => {
		const rows = positionExportRows(corpus());
		expect(rows.map((row) => row[0])).toEqual(['Alpha', 'Bravo']);
		expect(rows[0]).toHaveLength(POSITION_COLUMNS.length);
		expect(rows[1]![POSITION_COLUMNS.indexOf('sufficient')]).toBe(false);
		expect(rows[0]![POSITION_COLUMNS.indexOf('position_rejects')]).toBe(2);
		// Counts only, until the `rejects` label has been checked by hand.
		for (const column of ['share_rejects', 'share_low', 'share_high', 'separated', 'q_value']) {
			expect(POSITION_COLUMNS).not.toContain(column);
		}
	});
});

describe('what other models do to the figures', () => {
	it('carries a contested count and share into every drawn cell', () => {
		const plan = matrixPlan(
			corpus({
				matrix: [
					cell('Alpha', 'rwanda_1994', 4, { asserts: 4 }, 1),
					cell('Alpha', 'bosnia', 2, { asserts: 2 }, 0)
				],
				...three()
			}),
			USAGE_DEFAULTS
		);
		const cells = plan.rows[0]!.cells;
		const rwanda = cells.find((entry) => entry.referent === 'rwanda_1994');
		const bosnia = cells.find((entry) => entry.referent === 'bosnia');
		expect(rwanda?.contested).toBe(1);
		expect(rwanda?.contestedShare).toBe(0.25);
		expect(bosnia?.contestedShare).toBe(0);
		// An empty cell has no share to state rather than a zero one.
		const empty = cells.find((entry) => entry.count === 0);
		expect(empty?.contestedShare ?? null).toBeNull();
	});

	const agreeing = (f1: Record<string, number | null>) =>
		corpus(
			three([
				pair(ALDER, BIRCH, {
					referents: [{ referent: 'rwanda_1994', left: 120, right: 118, both: 72, f1: f1.birch! }]
				}),
				pair(ALDER, CEDAR, {
					referents: [{ referent: 'rwanda_1994', left: 120, right: 121, both: 114, f1: f1.cedar! }]
				}),
				// The other two models' quarrel is not about the one on screen.
				pair(BIRCH, CEDAR, {
					referents: [{ referent: 'rwanda_1994', left: 118, right: 121, both: 10, f1: 0.1 }]
				})
			])
		);
	const chosen = { ...USAGE_DEFAULTS, referent: 'rwanda_1994' };

	it('withholds a chronology that any one other model would place differently', () => {
		const plan = diffusionPlan(agreeing({ birch: 0.61, cedar: 0.95 }), chosen);
		expect(plan.refusal).toBe('unstable-referent');
		// The lowest, not the best or the average.
		expect(plan.reliability).toBe(0.61);
		// The picker still offers every referent, so the reader can move on.
		expect(plan.options.length).toBeGreaterThan(0);
	});

	it('withholds one whose agreement could not be measured', () => {
		const plan = diffusionPlan(agreeing({ birch: null, cedar: 0.95 }), chosen);
		expect(plan.refusal).toBe('unstable-referent');
		expect(plan.reliability).toBeNull();
	});

	it('draws a chronology every other model agrees on well enough', () => {
		expect(diffusionPlan(agreeing({ birch: 0.9, cedar: 0.95 }), chosen).refusal).toBeNull();
	});

	it('draws every chronology where one model was published', () => {
		// The withholding is a statement about several readings. With one there is
		// nothing to withhold on.
		expect(diffusionPlan(corpus(), chosen).refusal).toBeNull();
	});

	it('marks the height of the curves at round numbers', () => {
		const plan = diffusionPlan(corpus(), chosen);
		expect(plan.levels.map((level) => level.value)).toEqual([0, 1, 2]);
		expect(plan.levels[0]!.y).toBeCloseTo(DIFFUSION_BOX.bottom, 6);
		expect(plan.levels.at(-1)!.y).toBeCloseTo(DIFFUSION_BOX.top, 6);
	});
});

describe('who rejects the word, in counts only', () => {
	const rows: UsagePositionRow[] = [
		{
			actor: 'Sudan',
			eligible: 21,
			speeches: 21,
			rejecting_speeches: 0,
			sufficient: true,
			positions: positions({ asserts: 12, rejects: 9 }),
			share_rejects: 0.429,
			share_low: 0.245,
			share_high: 0.635,
			separated: true
		},
		{
			actor: 'Kenya',
			eligible: 240,
			speeches: 240,
			rejecting_speeches: 0,
			sufficient: true,
			positions: positions({ asserts: 221, rejects: 19 }),
			share_rejects: 0.079,
			share_low: 0.051,
			share_high: 0.121,
			separated: false
		},
		{
			actor: 'China',
			eligible: 29,
			speeches: 29,
			rejecting_speeches: 0,
			sufficient: true,
			positions: positions({ asserts: 27, rejects: 2 }),
			share_rejects: 0.069,
			share_low: 0.019,
			share_high: 0.222,
			separated: false
		},
		{
			actor: 'Algeria',
			eligible: 25,
			speeches: 25,
			rejecting_speeches: 0,
			sufficient: true,
			positions: positions({ asserts: 23, rejects: 2 }),
			share_rejects: 0.08,
			share_low: 0.022,
			share_high: 0.25,
			separated: false
		}
	];

	it('counts a speech once however often it repeats the word', () => {
		const repeated = rows.map((row) => ({
			...row,
			// Sudan refused it in seven speeches; Kenya nineteen times in one.
			rejecting_speeches: { Sudan: 7, Kenya: 1, China: 2, Algeria: 1 }[row.actor]!
		}));
		const result = positionProfiles(
			corpus({ position_by_actor: repeated, minimum_occurrences: 20 })
		);
		expect(result.rows.map((row) => row.actor)).toEqual(['Sudan', 'China', 'Kenya', 'Algeria']);
	});

	it('settles a tie by the count of rejections and then by name, never by share or flag', () => {
		const result = positionProfiles(corpus({ position_by_actor: rows, minimum_occurrences: 20 }));
		// Sudan carries the pipeline's flag and the highest share, and still comes
		// second: the flag and the share are not read until `rejects` has been
		// checked by hand. Algeria and China tie on two, and the name decides.
		expect(result.rows.map((row) => row.actor)).toEqual(['Kenya', 'Sudan', 'Algeria', 'China']);
		expect(result.rows.map((row) => row.rejects)).toEqual([19, 9, 2, 2]);
	});

	it('carries no share, interval or mark for a figure to print', () => {
		const result = positionProfiles(corpus({ position_by_actor: rows, minimum_occurrences: 20 }));
		for (const row of result.rows) {
			expect(Object.keys(row).sort()).toEqual(
				[
					'actor',
					'eligible',
					'positions',
					'rejects',
					'bands',
					'speeches',
					'rejectingSpeeches',
					'total'
				].sort()
			);
		}
	});

	it('orders the speakers under the minimum by the same rule, apart from the rest', () => {
		const under = rows.map((row) => ({ ...row, sufficient: false }));
		const result = positionProfiles(corpus({ position_by_actor: under, minimum_occurrences: 20 }));
		expect(result.rows).toEqual([]);
		expect(result.withheld.map((row) => row.actor)).toEqual(['Kenya', 'Sudan', 'Algeria', 'China']);
	});
});

describe('column occurrence sorting', () => {
	it('ranks the entire population before the row cap, keeps zeros and breaks ties by name', () => {
		const data = corpus({
			actors: [
				...Array.from({ length: ROW_CAP }, (_, i) => actor(`Other ${i}`, { assigned: 100 })),
				actor('Zulu', { assigned: 2 }),
				actor('Alpha', { assigned: 2 })
			],
			matrix: [cell('Zulu', 'rwanda_1994', 2), cell('Alpha', 'rwanda_1994', 2)]
		});
		for (const unit of ['count', 'share'] as const) {
			const plan = matrixPlan(data, state({ sort: 'referent:rwanda_1994', unit }));
			expect(plan.rows.slice(0, 2).map((row) => row.actor.country_org)).toEqual(['Alpha', 'Zulu']);
			expect(plan.rows).toHaveLength(ROW_CAP);
		}
	});
	it('restores a valid column sort from the URL and rejects an unknown column', () => {
		const data = corpus();
		const selected = state({ sort: 'referent:rwanda_1994' });
		expect(readUsageState(usageParams(selected), data).sort).toBe(selected.sort);
		expect(readUsageState(new URLSearchParams('sort=referent:unknown'), data).sort).toBe(
			'assigned'
		);
	});
});

describe('the victim group a passage names', () => {
	const named = (victim_group: string, victim_group_grouped: string) =>
		({ victim_group, victim_group_grouped }) as UsageOccurrence;

	it('keeps the model’s label first and adds the group the table counts it under', () => {
		expect(victimGroup(named('the Tutsi in Rwanda', 'Tutsi'))).toBe(
			'the Tutsi in Rwanda — grouped as Tutsi'
		);
	});

	it('says nothing more where the group only repeats the label, or there is none', () => {
		expect(victimGroup(named('the Yazidis', 'Yazidis'))).toBe('the Yazidis');
		expect(victimGroup(named('an authentic civilization', ''))).toBe('an authentic civilization');
		expect(victimGroup(named('', ''))).toBe('');
	});
});
