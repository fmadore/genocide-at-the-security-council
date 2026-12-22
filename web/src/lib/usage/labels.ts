/** The controlled vocabulary of the usage layer, and how it is written on screen. */

import { termLabel } from '../format';
import type { Position, PositionCounts, UsageReferent } from '../types';

/**
 * The one lexicon term this layer annotates.
 *
 * `genocide` alone is the population annotated by this layer, and a link out
 * of this view has to name the term it is showing
 * rather than inherit whatever the concordance last had.
 */
export const USAGE_TERM = 'genocide';

/**
 * The seven positions, in the codebook's own order.
 *
 * Fixed rather than read off a payload, because it is the order the stacked bar
 * draws in: two delegations are comparable only if the same band is in the same
 * place in both, and an order derived from each row's own counts would move it.
 */
export const POSITIONS: readonly Position[] = [
	'asserts',
	'reports_without_position',
	'rejects',
	'conditional',
	'no_position',
	'unclear',
	'not_applicable'
];

const POSITION_LABELS: Record<Position, string> = {
	asserts: 'Asserts',
	reports_without_position: 'Reports without a position',
	rejects: 'Rejects',
	conditional: 'Conditional',
	no_position: 'No position (not a case)',
	unclear: 'Unclear',
	not_applicable: 'Not applicable'
};

/**
 * What `concrete_case` is called on screen.
 *
 * Annotation schema 3 splits the abstract-or-concrete decision out of the
 * position field, and a run coded against schema 2 answers it by derivation
 * from its own referent — so `unclear` here is a real reading and not a gap.
 */
const CASE_LABELS: Record<string, string> = {
	yes: 'A named case',
	no: 'No case (legal or abstract)',
	unclear: 'Unclear',
	not_applicable: 'Not applicable'
};

/** What a `concrete_case` value is called on screen. */
export const caseLabel = (value: string): string => CASE_LABELS[value] ?? termLabel(value);

/** What a speaker_position is called on screen. An unknown value degrades to readable words. */
export const positionLabel = (speaker_position: string): string =>
	POSITION_LABELS[speaker_position as Position] ?? termLabel(speaker_position);

/** Every speaker_position at zero. An absent key and a measured zero must not be confused. */
export const emptyPositions = (): PositionCounts =>
	Object.fromEntries(POSITIONS.map((speaker_position) => [speaker_position, 0])) as PositionCounts;

export const sumPositions = (positions: PositionCounts): number =>
	POSITIONS.reduce((total, speaker_position) => total + (positions[speaker_position] ?? 0), 0);

/** A name for each referent identifier, from the artefact's own controlled list. */
export const referentNames = (
	referents: readonly UsageReferent[] = []
): ReadonlyMap<string, string> =>
	new Map(referents.map((referent) => [referent.id, referent.label]));

/** A statistic that could not be computed is an em dash, never a zero. */
export const orDash = (value: number | null, write: (value: number) => string) =>
	value === null || !Number.isFinite(value) ? '—' : write(value);
