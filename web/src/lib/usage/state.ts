/** The analytical state the usage page's address carries. */

import type { ReadonlyURLSearchParams } from '$app/state';
import type { Usage } from '../types';
import { orderReferents } from './referents';
import { readRun } from './runs';

/** Occurrences, or those occurrences as a share of the row speaker's own total. */
export type UsageUnit = 'count' | 'share';

/** How the rows of the matrix are ordered. All three come from the artefact. */
export type UsageSort = 'assigned' | 'occurrences' | 'name' | `referent:${string}`;

export interface UsageState {
	/**
	 * The run whose labels are on screen, or `''` for the default one.
	 *
	 * The default is written as nothing rather than by its id, so an address
	 * copied without a model keeps opening on whichever run is the default then.
	 */
	run: string;
	/**
	 * The selected referent and speaker, or `''` for none.
	 *
	 * Empty strings rather than `undefined`, which is the concordance's idiom
	 * for the same thing: a filter that is not in force is a value that is not
	 * set, and one representation for that keeps `readUsageState` total.
	 */
	referent: string;
	actor: string;
	unit: UsageUnit;
	sort: UsageSort;
	/**
	 * The delegation the columns are ordered by, highest count first, or `''`
	 * for the default order by weight.
	 *
	 * Apart from `actor`, though a row heading sets both: clicking a cell selects
	 * its delegation too, and a column order tied to the selection would move the
	 * cell out from under the pointer that had just clicked it.
	 */
	columns: string;
	/**
	 * Narrow the drill-down to the occurrences another model read differently.
	 *
	 * A filter on the quotations and on nothing else: every figure stays drawn
	 * from the one run on screen.
	 */
	contested: boolean;
}

export const USAGE_DEFAULTS: UsageState = {
	run: '',
	referent: '',
	actor: '',
	// Counts first, and on purpose: they are facts about the record and are
	// published for every speaker, where a share is withheld under the minimum.
	unit: 'count',
	sort: 'assigned',
	columns: '',
	contested: false
};

const SORTS = new Set<UsageSort>(['assigned', 'occurrences', 'name']);

/**
 * Parse and normalize the usage controls from a copied URL.
 *
 * A selection that names a speaker or a referent this artefact does not carry
 * is dropped rather than kept: it would open a drill-down that can never fill,
 * and the reader would have no way to tell a stale link from an empty cell.
 */
export function readUsageState(params: ReadonlyURLSearchParams, data: Usage): UsageState {
	const askedActor = params.get('actor');
	const askedReferent = params.get('referent');
	const askedSort = params.get('sort') as UsageSort | null;
	const askedColumns = params.get('columns');
	return {
		run: readRun(params, data.runs),
		actor:
			askedActor && data.actors.some((actor) => actor.country_org === askedActor)
				? askedActor
				: USAGE_DEFAULTS.actor,
		referent:
			askedReferent && data.referents.some((referent) => referent.id === askedReferent)
				? askedReferent
				: USAGE_DEFAULTS.referent,
		unit: params.get('unit') === 'share' ? 'share' : USAGE_DEFAULTS.unit,
		sort:
			askedSort &&
			(SORTS.has(askedSort) ||
				(askedSort.startsWith('referent:') &&
					orderReferents(data.referents).some((r) => r.id === askedSort.slice(9))))
				? askedSort
				: USAGE_DEFAULTS.sort,
		columns:
			askedColumns && data.actors.some((actor) => actor.country_org === askedColumns)
				? askedColumns
				: USAGE_DEFAULTS.columns,
		// Dropped where one model was published: its control is not on the page,
		// so the filter would empty a list with nothing on screen saying why.
		contested: params.get('contested') === '1' && data.agreement.state === 'computed'
	};
}

/** Serialize only what differs from the documented defaults. */
export function usageParams(state: UsageState): URLSearchParams {
	const params = new URLSearchParams();
	if (state.run !== USAGE_DEFAULTS.run) params.set('run', state.run);
	if (state.actor !== USAGE_DEFAULTS.actor) params.set('actor', state.actor);
	if (state.referent !== USAGE_DEFAULTS.referent) params.set('referent', state.referent);
	if (state.unit !== USAGE_DEFAULTS.unit) params.set('unit', state.unit);
	if (state.sort !== USAGE_DEFAULTS.sort) params.set('sort', state.sort);
	if (state.columns !== USAGE_DEFAULTS.columns) params.set('columns', state.columns);
	if (state.contested !== USAGE_DEFAULTS.contested) params.set('contested', '1');
	return params;
}

/**
 * Apply a selection, or release it when it is the one already in force.
 *
 * Toggling rather than only narrowing is what makes the matrix a control and
 * not a one-way street: the cell that opened a drill-down is the cell that
 * closes it, and a reader never has to hunt for the way back out. The same rule
 * `facetClick` follows in `concordance.ts`, and for the same reason.
 *
 * A heading passes an empty string for the axis it does not name, so selecting
 * a delegation on its own and selecting one cell are the same operation.
 */
export function selectUsage(state: UsageState, actor: string, referent: string): UsageState {
	const already = state.actor === actor && state.referent === referent;
	return already ? { ...state, actor: '', referent: '' } : { ...state, actor, referent };
}
