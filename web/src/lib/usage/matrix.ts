/** Which genocide each delegation means: the matrix, and the keys that move in it. */

import { tone } from '../theme';
import type { PositionCounts, Usage, UsageActor, UsageMatrixCell, UsageReferent } from '../types';
import { emptyPositions } from './labels';
import { notACase, orderReferents } from './referents';
import type { UsageSort, UsageState, UsageUnit } from './state';

/**
 * How many rows the matrix draws before it starts leaving speakers out.
 *
 * 197 of the 198 speakers in the run have something placed, and the tail is
 * long and thin: the seventieth delegation has 19 placed occurrences and the
 * hundredth has 12, so past that point a row is a handful of ones and the table
 * is a scroll rather than a comparison. Seventy is where the artefact's own
 * minimum falls — 68 delegations clear it — so the cut lands just below the
 * last delegation whose share is publishable at all rather than in the middle
 * of the comparison.
 *
 * That coincidence is not enforced here and must not be assumed: the minimum is
 * counted on eligible occurrences and the ordering is by placed ones, so a
 * later run could put a sufficient speaker below the line.
 * `MatrixDisclosure.hiddenSufficient` counts exactly that case so the interface
 * can say it happened instead of the figure quietly dropping a publishable row.
 */
export const ROW_CAP = 70;

export type CellState = 'drawn' | 'withheld-share' | 'empty';

export interface MatrixCell {
	actor: string;
	referent: string;
	count: number;
	/** Of the row speaker's assigned occurrences. Null wherever it is withheld. */
	share: number | null;
	/** How many of this cell's occurrences any other model read differently. */
	contested: number;
	contestedShare: number | null;
	positions: PositionCounts;
	/** 0–1 against the largest drawn cell. A length may use this. */
	weight: number;
	/** Where it sits on the colour ramp, which is not `weight`. Never a length. */
	tone: number;
	state: CellState;
	selected: boolean;
}

export interface MatrixRow {
	actor: UsageActor;
	cells: MatrixCell[];
	selected: boolean;
}

export interface MatrixColumn {
	referent: UsageReferent;
	/**
	 * Not a named case, and therefore grouped after the ones that are.
	 *
	 * Two kinds land here: the `meta` referents — the Convention, the legal
	 * definition, an institution's title, a warning about no case in particular
	 * — and `other`, which the codebook defines as a referent a coder could
	 * identify but the controlled list does not yet carry. None of them is a
	 * genocide, and ranked among Rwanda and Srebrenica by count each would read
	 * as one more of them.
	 */
	grouped: boolean;
	/** Occurrences in this column among the rows actually drawn. */
	drawn: number;
	selected: boolean;
}

/** What the figure has to say out loud about everything it is not showing. */
export interface MatrixDisclosure {
	/** Speakers with at least one assigned occurrence, before the cap. */
	speakers: number;
	/** Rows the cap left out, and the assigned occurrences they hold. */
	hiddenRows: number;
	hiddenOccurrences: number;
	/**
	 * Hidden rows whose share the artefact publishes. Normally zero.
	 *
	 * The cap is a flat number and sufficiency is counted on a different
	 * denominator, so the two can in principle disagree. If they ever do, the
	 * figure has cut a delegation it could have drawn a share for, and this is
	 * what lets the interface say so rather than let it pass.
	 */
	hiddenSufficient: number;
	/** Speakers the model placed nothing for. They have no row at all. */
	silent: number;
	/** Drawn rows whose shares are withheld for being under the minimum. */
	withheldRows: number;
	/** Eligible occurrences the model would not place on any referent. */
	unassigned: number;
	/** Occurrences that never became eligible: not a real use, or unquotable. */
	ineligible: number;
	/** Referents a column exists for that no drawn row uses. The columns are kept. */
	emptyColumns: number;
	/** Occurrences inside the cells actually drawn. */
	drawn: number;
}

export interface MatrixPlan {
	rows: MatrixRow[];
	columns: MatrixColumn[];
	/** Index of the first column that is not a named case, or -1 when every one is. */
	groupedFrom: number;
	unit: UsageUnit;
	sort: UsageSort;
	/** The delegation the columns are ordered by, or `''` for the default order. */
	columnSort: string;
	/** The top of the ramp, in the unit in force. The bottom is zero. */
	high: number;
	/** True when counts span a wide dynamic range and cell tone uses log1p scaling. */
	logScale: boolean;
	minimum: number;
	cap: number;
	disclosure: MatrixDisclosure;
	/** Why there is nothing to draw, when there is nothing to draw. */
	refusal: 'no-assignments' | null;
}

/**
 * The sparse matrix, indexed for lookup: speaker, then referent.
 *
 * Nested rather than keyed on the two joined into one string. A composite key
 * needs a separator that can occur in neither half, and both halves here are
 * corpus data — a delegation’s name and a referent identifier — so that
 * guarantee would be an assumption rather than a fact, and what it protects
 * against is two cells silently becoming one.
 */
function index(matrix: readonly UsageMatrixCell[]): Map<string, Map<string, UsageMatrixCell>> {
	const byActor = new Map<string, Map<string, UsageMatrixCell>>();
	for (const cell of matrix) {
		const own = byActor.get(cell.actor) ?? new Map<string, UsageMatrixCell>();
		own.set(cell.referent, cell);
		byActor.set(cell.actor, own);
	}
	return byActor;
}

function compareActors(sort: UsageSort) {
	return (a: UsageActor, b: UsageActor) => {
		// The name breaks every tie, so the order is total: a table that reorders
		// itself between renders is a table a reader cannot cite. `actors.ts`
		// states the same rule for the same reason.
		if (sort === 'name') return a.country_org.localeCompare(b.country_org);
		const left = sort === 'occurrences' ? a.occurrences : a.assigned;
		const right = sort === 'occurrences' ? b.occurrences : b.assigned;
		return right - left || a.country_org.localeCompare(b.country_org);
	};
}

/**
 * Where the rule before the columns that are not cases goes, or -1 for none:
 * ordered by one delegation, a meta column can come before the cases and there
 * is no single place left to draw it.
 */
function groupedFrom(columns: readonly MatrixColumn[]): number {
	const first = columns.findIndex((column) => column.grouped);
	return first >= 0 && columns.slice(first).every((column) => column.grouped) ? first : -1;
}

/**
 * Which speaker said the word about which genocide, and how much of that is a
 * number the interface may print.
 */
export function matrixPlan(data: Usage, state: UsageState): MatrixPlan {
	const { unit, sort } = state;
	const cells = index(data.matrix);

	const placed = data.actors.filter((actor) => actor.assigned > 0);
	const sortedReferent = sort.startsWith('referent:') ? sort.slice(9) : '';
	const ordered = [...placed].sort(
		sortedReferent
			? (a, b) =>
					(cells.get(b.country_org)?.get(sortedReferent)?.count ?? 0) -
						(cells.get(a.country_org)?.get(sortedReferent)?.count ?? 0) ||
					a.country_org.localeCompare(b.country_org)
			: compareActors(sort)
	);
	const shown = ordered.slice(0, ROW_CAP);
	const hidden = ordered.slice(ROW_CAP);

	// Ordered by one delegation's counts, the default order breaks the ties, so
	// its empty columns keep their usual places after the ones it filled.
	const byActor = cells.get(state.columns);
	const referents = orderReferents(data.referents);
	if (state.columns) {
		const weight = (referent: UsageReferent) => byActor?.get(referent.id)?.count ?? 0;
		referents.sort((a, b) => weight(b) - weight(a));
	}
	const columns: MatrixColumn[] = referents.map((referent) => ({
		referent,
		grouped: notACase(referent),
		drawn: 0,
		selected: referent.id === state.referent
	}));

	const rows: MatrixRow[] = shown.map((actor) => {
		const own = cells.get(actor.country_org);
		return {
			actor,
			selected: actor.country_org === state.actor,
			cells: columns.map((column) => {
				const found = own?.get(column.referent.id);
				const count = found?.count ?? 0;
				const contested = found?.contested ?? 0;
				// Withheld on the artefact's own flag rather than on a comparison
				// recomputed here: 15 derived the threshold and applied it, and a
				// second implementation could only ever drift from the first.
				const share = actor.sufficient && actor.assigned > 0 ? count / actor.assigned : null;
				const cellState: CellState =
					count === 0 ? 'empty' : unit === 'share' && share === null ? 'withheld-share' : 'drawn';
				column.drawn += count;
				return {
					actor: actor.country_org,
					referent: column.referent.id,
					count,
					share,
					contested,
					contestedShare: count > 0 ? contested / count : null,
					positions: found?.positions ?? emptyPositions(),
					weight: 0,
					tone: 0,
					state: cellState,
					selected: actor.country_org === state.actor && column.referent.id === state.referent
				};
			})
		};
	});

	// The ramp runs from zero to the largest cell that may actually be drawn, so
	// a hatched cell can never set the top of a scale it is not on.
	const value = (cell: MatrixCell) => (unit === 'share' ? (cell.share ?? 0) : cell.count);
	let high = 0;
	for (const row of rows) {
		for (const cell of row.cells) {
			if (cell.state === 'drawn') high = Math.max(high, value(cell));
		}
	}
	const logScale = unit === 'count' && high > 20;
	const logHigh = logScale ? Math.log1p(high) : 0;
	for (const row of rows) {
		for (const cell of row.cells) {
			if (cell.state !== 'drawn' || high <= 0) continue;
			const v = value(cell);
			cell.weight = v / high;
			cell.tone = logScale ? Math.log1p(v) / logHigh : tone(cell.weight);
		}
	}

	const disclosure: MatrixDisclosure = {
		speakers: placed.length,
		hiddenRows: hidden.length,
		hiddenOccurrences: hidden.reduce((total, actor) => total + actor.assigned, 0),
		hiddenSufficient: hidden.filter((actor) => actor.sufficient).length,
		silent: data.actors.length - placed.length,
		withheldRows: shown.filter((actor) => !actor.sufficient).length,
		unassigned: data.actors.reduce((total, actor) => total + (actor.eligible - actor.assigned), 0),
		ineligible: data.actors.reduce(
			(total, actor) => total + (actor.occurrences - actor.eligible),
			0
		),
		emptyColumns: columns.filter((column) => column.drawn === 0).length,
		drawn: columns.reduce((total, column) => total + column.drawn, 0)
	};

	return {
		rows,
		columns,
		groupedFrom: groupedFrom(columns),
		unit,
		sort,
		columnSort: state.columns,
		high,
		logScale,
		minimum: data.minimum_occurrences,
		cap: ROW_CAP,
		disclosure,
		refusal: rows.length ? null : 'no-assignments'
	};
}

/* -------------------------------------------------------------------------- *
 * Keyboard navigation across the matrix
 *
 * `Heatmap.svelte` refused a tab stop per cell on the grounds that a keyboard
 * reader given 384 of them has to pass through a year to leave, and left the
 * table under the figure as the navigable thing. Here the table *is* the
 * figure, so the same objection is answered the other way: every cell is a real
 * button, exactly one of them is in the tab order at a time, and the arrow keys
 * move between them. The whole matrix is one tab stop.
 *
 * The coordinate space includes the headings, because they are controls too: a
 * row heading selects a speaker on its own and a column heading selects a
 * referent on its own. Row -1 is the heading row, column -1 the heading column,
 * and (-1, -1) is the empty corner, which is not focusable — a move that would
 * land there does not move at all.
 * -------------------------------------------------------------------------- */

export interface Focus {
	row: number;
	column: number;
}

/** The keys the matrix intercepts. Everything else belongs to the browser. */
export const NAVIGATION_KEYS = new Set([
	'ArrowUp',
	'ArrowDown',
	'ArrowLeft',
	'ArrowRight',
	'Home',
	'End'
]);

const clamp = (value: number, low: number, high: number) => Math.min(Math.max(value, low), high);

/** Where a key press moves the focus, given what the plan actually drew. */
export function stepFocus(plan: MatrixPlan, at: Focus, pressed: string): Focus {
	const lastRow = plan.rows.length - 1;
	const lastColumn = plan.columns.length - 1;
	const moved = { ...at };
	if (pressed === 'ArrowUp') moved.row -= 1;
	else if (pressed === 'ArrowDown') moved.row += 1;
	else if (pressed === 'ArrowLeft') moved.column -= 1;
	else if (pressed === 'ArrowRight') moved.column += 1;
	else if (pressed === 'Home') moved.column = -1;
	else if (pressed === 'End') moved.column = lastColumn;
	else return at;

	moved.row = clamp(moved.row, -1, lastRow);
	moved.column = clamp(moved.column, -1, lastColumn);
	// The corner carries nothing, so it is never focused. Refusing the move is
	// the predictable behaviour: the reader stays where they can see themselves.
	if (moved.row < 0 && moved.column < 0) return at;
	return moved;
}
