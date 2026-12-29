/**
 * The published models against each other, as the page states it.
 *
 * Every figure here is over the occurrences the models compared both labelled.
 * Agreement measures how stable a label is across models and never whether it
 * is right: they were given the same instructions and can share a mistake.
 */

import { decimal, percent, termLabel } from '../format';
import type { Usage, UsageComparisonField } from '../types';
import { orDash } from './labels';
import { modelNames } from './runs';

/** One field's agreement between two models, ready to be printed. */
export interface FieldAgreement {
	field: string;
	label: string;
	n: number;
	observedText: string;
	kappaText: string;
	/** True where kappa was suppressed rather than undefined. Different findings. */
	kappaWithheld: boolean;
	pabakText: string;
	contested: number;
}

const fieldRow = (row: UsageComparisonField): FieldAgreement => ({
	field: row.field,
	label: termLabel(row.field),
	n: row.n,
	observedText: orDash(row.observed, percent),
	kappaText: orDash(row.kappa, decimal),
	kappaWithheld: row.kappa_withheld,
	pabakText: orDash(row.pabak, decimal),
	contested: row.contested
});

export interface PairAgreement {
	/** Stable across reorderings, for a keyed list and an anchor. */
	id: string;
	left: string;
	right: string;
	overlap: number;
	fields: FieldAgreement[];
	jaccardText: string;
	alphaText: string;
	functionContested: number;
	functions: {
		label: string;
		left: number;
		right: number;
		observedText: string;
		kappaText: string;
	}[];
	contestedAny: number;
	contestedShare: number | null;
}

/** Every pair of published models, those with the model on screen first. */
export function pairAgreements(data: Usage): PairAgreement[] {
	const names = modelNames(data.runs);
	const own = data.model.run_id;
	const hasOwn = (pair: { left_run_id: string; right_run_id: string }) =>
		pair.left_run_id === own || pair.right_run_id === own;
	return [...data.agreement.pairs]
		.sort((a, b) => Number(hasOwn(b)) - Number(hasOwn(a)))
		.map((pair) => {
			// The model on screen is named first, and its counts printed first. The
			// statistics are symmetric, so only the two count columns change sides.
			const turned = pair.right_run_id === own;
			const [left, right] = turned
				? [pair.right_run_id, pair.left_run_id]
				: [pair.left_run_id, pair.right_run_id];
			return {
				id: `${pair.left_run_id}:${pair.right_run_id}`,
				left: names.get(left) ?? left,
				right: names.get(right) ?? right,
				overlap: pair.overlap,
				fields: pair.fields.map(fieldRow),
				jaccardText: orDash(pair.function_jaccard, decimal),
				alphaText: orDash(pair.function_alpha_masi, decimal),
				functionContested: pair.function_contested,
				functions: pair.function_labels.map((row) => ({
					label: termLabel(row.label),
					left: turned ? row.right : row.left,
					right: turned ? row.left : row.right,
					observedText: orDash(row.observed, percent),
					kappaText: orDash(row.kappa, decimal)
				})),
				contestedAny: pair.contested_any,
				contestedShare: pair.overlap > 0 ? pair.contested_any / pair.overlap : null
			};
		});
}

export interface ConsensusSummary {
	models: string[];
	overlap: number;
	unanimous: number;
	unanimousShare: number;
	contested: number;
	fields: {
		field: string;
		label: string;
		n: number;
		unanimous: number;
		majority: number;
		noMajority: number;
		unanimousShareText: string;
		fleissKappaText: string;
	}[];
	functionUnanimous: number;
	functionShareText: string;
}

/** All the published models at once, or null with fewer than two of them. */
export function consensusSummary(data: Usage): ConsensusSummary | null {
	const block = data.agreement.consensus;
	if (block.state !== 'computed' || block.overlap <= 0) return null;
	const names = modelNames(data.runs);
	return {
		models: block.run_ids.map((id) => names.get(id) ?? id),
		overlap: block.overlap,
		unanimous: block.unanimous_all,
		unanimousShare: block.unanimous_all / block.overlap,
		contested: block.contested_any,
		fields: block.fields.map((row) => ({
			field: row.field,
			label: termLabel(row.field),
			n: row.n,
			unanimous: row.unanimous,
			majority: row.majority,
			noMajority: row.no_majority,
			unanimousShareText: percent(row.unanimous_share),
			fleissKappaText: orDash(row.fleiss_kappa ?? null, decimal)
		})),
		functionUnanimous: block.function_unanimous,
		functionShareText: orDash(block.function_unanimous_share, percent)
	};
}

export interface RetestNote {
	model: string;
	/** Passages really put to the model twice, and those it labelled the same way. */
	askedAgain: number;
	identical: number;
	/** Rows copied from an earlier run, which measure nothing. */
	carried: number;
	minimum: number;
	sufficient: boolean;
	fields: FieldAgreement[];
}

/** What is known of each model asked the same question twice. */
export function retestNotes(data: Usage): RetestNote[] {
	const names = modelNames(data.runs);
	return data.agreement.retest.map((row) => ({
		model: names.get(row.run_id) ?? row.run_id,
		askedAgain: row.asked_again,
		identical: row.identical,
		carried: row.carried,
		minimum: row.minimum,
		sufficient: row.sufficient,
		fields: row.fields.map(fieldRow)
	}));
}

/**
 * Labels whose boundary depends on the model as much as on the passage.
 *
 * The review of 1 September 2026 (§4.6) names two: reporting a claim against
 * asserting it, and the quotation label the same boundary drives. A count of
 * either says how one model drew a line the codebook has not.
 */
const MODEL_DEPENDENT: ReadonlySet<string> = new Set([
	'reports_without_position',
	'attributed_or_reported'
]);

export const isModelDependent = (label: string): boolean => MODEL_DEPENDENT.has(label);
