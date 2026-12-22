/** Who rejects the word: one speaker's positions, and what may be drawn of them. */

import type { Position, PositionCounts, Usage } from '../types';
import { emptyPositions, sumPositions } from './labels';

/**
 * How the seven positions are drawn, heaviest ink first.
 *
 * Every bar starts with its rejections at the same left edge, so the rows can
 * be compared on the one band the figure is about. `not_applicable` and
 * `no_position` share a band: both say the word was applied to no case, and two
 * empty bands side by side read as one. The table keeps them apart.
 */
export const POSITION_BANDS: readonly {
	id: string;
	label: string;
	positions: readonly Position[];
}[] = [
	{ id: 'rejects', label: 'Rejects', positions: ['rejects'] },
	{
		id: 'reports-without-position',
		label: 'Reports without a position',
		positions: ['reports_without_position']
	},
	{ id: 'conditional', label: 'Conditional', positions: ['conditional'] },
	{ id: 'asserts', label: 'Asserts', positions: ['asserts'] },
	{ id: 'unclear', label: 'Unclear', positions: ['unclear'] },
	{
		id: 'no-position',
		label: 'No position to take',
		positions: ['no_position', 'not_applicable']
	}
];

export interface PositionBand {
	id: string;
	label: string;
	count: number;
}

export interface PositionProfile {
	actor: string;
	eligible: number;
	positions: PositionCounts;
	/** The bands with anything in them, in drawing order. Their counts sum to `total`. */
	bands: PositionBand[];
	total: number;
	/** Occurrences labelled `rejects`. */
	rejects: number;
	/** Speeches holding the eligible occurrences, and those with at least one rejection. */
	speeches: number;
	rejectingSpeeches: number;
}

export interface PositionProfilesResult {
	/** Speakers at or over the minimum, each with its band. */
	rows: PositionProfile[];
	/**
	 * Speakers under the minimum: counts only, and no band.
	 *
	 * A count is a fact at every denominator; a band is a set of shares, and two
	 * occurrences out of two is not "100% of this delegation's uses".
	 */
	withheld: Omit<PositionProfile, 'bands'>[];
	minimum: number;
}

const bandsOf = (positions: PositionCounts): PositionBand[] =>
	POSITION_BANDS.map(({ id, label, positions: parts }) => ({
		id,
		label,
		count: parts.reduce((total, part) => total + (positions[part] ?? 0), 0)
	})).filter((band) => band.count > 0);

/** Most rejecting speeches first, then occurrences; the name settles every tie. */
const byRejections = (
	a: Omit<PositionProfile, 'bands'>,
	b: Omit<PositionProfile, 'bands'>
): number =>
	b.rejectingSpeeches - a.rejectingSpeeches ||
	b.rejects - a.rejects ||
	a.actor.localeCompare(b.actor);

/**
 * Who rejects the word — plain counts, until the label has been checked.
 *
 * **Counts only (FM, 9 October 2026).** No share of rejections and no mark for
 * an unusual delegation until `rejects` passes the human check in
 * `docs/EVALUATION_PLAN.md`, section 9. The payload carries the shares,
 * intervals and test results; nothing here reads them.
 *
 * **Ordered by speeches (22 December 2026).** One speech that repeats the word
 * eleven times is one refusal, and ordered by occurrences it outranked eleven
 * delegations' separate ones (review of 21 December 2026, B3).
 *
 * The minimum still governs the band, which is a set of shares. A speaker
 * under it keeps its counts, loses its band, and is listed apart.
 */
export function positionProfiles(data: Usage): PositionProfilesResult {
	const rows: PositionProfile[] = [];
	const withheld: PositionProfilesResult['withheld'] = [];

	for (const row of data.position_by_actor) {
		const positions = { ...emptyPositions(), ...row.positions };
		const counts = {
			actor: row.actor,
			eligible: row.eligible,
			total: sumPositions(positions),
			positions,
			rejects: positions.rejects ?? 0,
			speeches: row.speeches,
			rejectingSpeeches: row.rejecting_speeches
		};
		if (row.sufficient) rows.push({ ...counts, bands: bandsOf(positions) });
		else withheld.push(counts);
	}

	rows.sort(byRejections);
	withheld.sort(byRejections);
	return { rows, withheld, minimum: data.minimum_occurrences };
}
