/** The files the usage figures hand out: every row the artefact holds, not the drawing. */

import type { Usage } from '../types';
import { byDateThenId } from './diffusion';
import { POSITIONS } from './labels';

/**
 * The matrix as a file, in long form and at full width.
 *
 * One row per filled cell of the whole artefact, not per cell of the drawing:
 * the row cap and the ordering are display decisions the reader did not make,
 * and `export.ts` exists so that a download is never "whatever happened to be
 * visible". The speaker's three denominators travel with every row so that a
 * share can be recomputed — and so that its withholding is visible as a column
 * rather than as an absence.
 */
export const MATRIX_COLUMNS = [
	'country_org',
	'iso3',
	'group',
	'entity_type',
	'referent',
	'referent_label',
	'referent_kind',
	'count',
	'share_of_assigned',
	'occurrences',
	'eligible',
	'assigned',
	'sufficient',
	...POSITIONS.map((speaker_position) => `position_${speaker_position}`)
];

export function matrixExportRows(data: Usage): (string | number | boolean | null)[][] {
	const actors = new Map(data.actors.map((actor) => [actor.country_org, actor]));
	const referents = new Map(data.referents.map((referent) => [referent.id, referent]));
	return data.matrix.map((cell) => {
		const actor = actors.get(cell.actor);
		const referent = referents.get(cell.referent);
		const assigned = actor?.assigned ?? 0;
		return [
			cell.actor,
			actor?.iso3 ?? null,
			actor?.group ?? null,
			actor?.entity_type ?? null,
			cell.referent,
			referent?.label ?? null,
			referent?.kind ?? null,
			cell.count,
			// Null rather than a number wherever the interface withholds it, so
			// the file carries the gate instead of having been filtered by it.
			actor?.sufficient && assigned > 0 ? cell.count / assigned : null,
			actor?.occurrences ?? null,
			actor?.eligible ?? null,
			assigned,
			actor?.sufficient ?? null,
			...POSITIONS.map((speaker_position) => cell.positions[speaker_position] ?? 0)
		];
	});
}

/**
 * Every first, for every referent, in one long table.
 *
 * Not the referent on screen and not the curves that were drawn: the picker is a
 * display decision the reader did not make, and a milestone folded into another
 * for being identical to it is still an event the run recorded. The same rule
 * `matrixExportRows` follows — a download is never whatever happened to be
 * visible.
 */
export const DIFFUSION_COLUMNS = [
	'referent',
	'referent_label',
	'referent_kind',
	'date',
	'actor',
	'milestone',
	'speaker_position',
	'id'
];

export function diffusionExportRows(data: Usage): (string | number | boolean | null)[][] {
	const referents = new Map(data.referents.map((referent) => [referent.id, referent]));
	return data.diffusion.referents.flatMap((entry) => {
		const referent = referents.get(entry.id);
		return [...entry.events]
			.sort(byDateThenId)
			.map((event) => [
				entry.id,
				referent?.label ?? null,
				referent?.kind ?? null,
				event.date,
				event.actor,
				event.milestone,
				event.speaker_position,
				event.id
			]);
	});
}

export const POSITION_COLUMNS = [
	'country_org',
	'iso3',
	'group',
	'speeches',
	'rejecting_speeches',
	'eligible',
	'sufficient',
	...POSITIONS.map((speaker_position) => `position_${speaker_position}`)
];

/**
 * Every speaker's position counts, the ones under the minimum included.
 *
 * Counts only, as the figure is: the payload's rejection share, its interval
 * and its test result stay out of the file until `rejects` has passed the human
 * check. `sufficient` stays in, because it is what decides whether a row has a
 * band, and a file should say why a delegation it lists was not drawn.
 */
export function positionExportRows(data: Usage): (string | number | boolean | null)[][] {
	const actors = new Map(data.actors.map((actor) => [actor.country_org, actor]));
	return data.position_by_actor.map((row) => {
		const actor = actors.get(row.actor);
		return [
			row.actor,
			actor?.iso3 ?? null,
			actor?.group ?? null,
			row.speeches,
			row.rejecting_speeches,
			row.eligible,
			row.sufficient,
			...POSITIONS.map((speaker_position) => row.positions[speaker_position] ?? 0)
		];
	});
}
