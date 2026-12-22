/** The controlled referent list, as one run used it. */

import type { Usage, UsageReferent } from '../types';

/** A referent that names no case: the meta ones, and the uncontrolled `other`. */
export const notACase = (referent: UsageReferent) =>
	referent.kind === 'meta' || referent.kind === 'reserved';

/**
 * The column order: by weight, with everything that is not a case moved last.
 *
 * **A case the run never used keeps its column.** The list was drawn up first
 * and the model then declined to use it, so an empty column is a finding about
 * these delegations rather than a gap, and the disclosure line counts it.
 * Dropping it would make the figure's own vocabulary depend on its results.
 *
 * **An abstention code is not a referent and gets no column.** `unclear` and
 * `not_applicable` are how the codebook lets a coder decline; an occurrence
 * carrying either is by definition not *assigned*, so those columns cannot ever
 * fill. Kept, they would be two permanently empty columns that the sentence
 * above would then describe wrongly — as cases nobody invoked. The third
 * reserved value, `other`, does carry occurrences and does keep a column: it is
 * a real referent that has not been given an identifier yet.
 *
 * **A retired referent keeps its column only while it has counts.** The list is
 * versioned so that a run made before a category was withdrawn stays readable,
 * and on such a run the column is full and belongs here. On a run made after the
 * withdrawal it is empty, and the sentence above would describe it wrongly: it
 * is not a case these delegations declined to invoke, it is a category the
 * instrument was never offered.
 */
export function orderReferents(referents: readonly UsageReferent[]): UsageReferent[] {
	const ranked = [...referents]
		.filter((referent) => referent.occurrences > 0 || referent.kind !== 'reserved')
		.filter((referent) => referent.occurrences > 0 || !referent.retired)
		.sort((a, b) => b.occurrences - a.occurrences || a.label.localeCompare(b.label));
	return [...ranked.filter((r) => !notACase(r)), ...ranked.filter(notACase)];
}

/** The controlled list's version the run was coded against, or 1 where it cannot be read. */
export const instrumentVersion = (data: Usage): number =>
	Number.parseInt(data.model.referents_version, 10) || 1;

/**
 * Exactly the identifiers offered to this run, reconstructed from the list's
 * `since` and `retired_in` bounds rather than silently showing today's
 * vocabulary.
 */
export function instrumentReferents(data: Usage): UsageReferent[] {
	const version = instrumentVersion(data);
	return data.referents.filter(
		(entry) => entry.since <= version && (entry.retired_in === null || entry.retired_in > version)
	);
}

/**
 * The occurrences now counted under an identifier the run was offered.
 *
 * A retired identifier hands its counts to what superseded it, so its own
 * count is the successor's, followed to the end of the chain. A chain that
 * loops or names an identifier the list does not carry stops where it breaks.
 */
export function instrumentOccurrences(data: Usage, entry: UsageReferent): number {
	let current = entry;
	const seen = [entry.id];
	while (current.superseded_by && !seen.includes(current.superseded_by)) {
		seen.push(current.superseded_by);
		const successor = data.referents.find((row) => row.id === current.superseded_by);
		if (!successor) break;
		current = successor;
	}
	return current.occurrences;
}
