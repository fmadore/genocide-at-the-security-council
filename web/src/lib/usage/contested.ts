/**
 * Where the models part.
 *
 * Every published model was given the same instructions and the same
 * occurrences. A *contested* occurrence is one another model read differently
 * from the one on screen: not an error found, but a passage worth reading.
 * Agreement measures how stable a label is across models, never whether it is
 * right, since they can all misread a passage in the same way.
 */

import { COMPARED_FIELDS } from '../data';
import { termLabel } from '../format';
import type { KwicLine, Usage, UsageAlternative, UsageOccurrence } from '../types';
import { positionLabel, referentNames } from './labels';
import { concordanceLink, readerLink } from './links';
import type { EvidenceLink, ReaderLink } from './links';
import { modelNames, runParam } from './runs';

/** One other model's reading of a field, in the words the page uses for it. */
export interface OtherReading {
	runId: string;
	model: string;
	value: string;
}

/** One field the models read differently, with every reading written out. */
export interface ContestedField {
	field: string;
	/** As the agreement tables name a field: `termLabel`, lower case. */
	label: string;
	/** What the model on screen read. */
	shown: string;
	/** What each model that differs on this field read. Never empty. */
	readings: OtherReading[];
}

const compared = (row: UsageOccurrence | UsageAlternative): Record<string, string> => ({
	verdict: row.verdict,
	quotation: row.quotation,
	concrete_case: row.concrete_case,
	speaker_position: row.speaker_position,
	function: row.function,
	referent: row.referent
});

/**
 * How one compared field's value is written on screen.
 *
 * Not `termLabel` for all of them: a position has a name the rest of the page
 * uses, a referent has one only the artefact's own list carries, and `function`
 * is several labels pipe-joined. Written in one place so that a disagreement
 * reads in the same words as the label it disagrees with.
 */
function readingOf(field: string, value: string, referents: ReadonlyMap<string, string>): string {
	if (!value) return '—';
	if (field === 'speaker_position') return positionLabel(value);
	if (field === 'referent') return referents.get(value) ?? termLabel(value);
	if (field === 'function') return value.split('|').filter(Boolean).map(termLabel).join(', ');
	return termLabel(value);
}

/** Two values of a field, compared as 15 compares them: `function` is a set. */
function sameLabel(field: string, left: string, right: string): boolean {
	if (field !== 'function') return left === right;
	const labels = (value: string) => value.split('|').filter(Boolean).sort().join('|');
	return labels(left) === labels(right);
}

/** Compared fields on which one reading differs from another, in `COMPARED_FIELDS` order. */
const differsOn = (mine: Record<string, string>, theirs: Record<string, string>): string[] =>
	COMPARED_FIELDS.filter((field) => !sameLabel(field, mine[field]!, theirs[field]!));

/**
 * The fields one occurrence is contested on, with every reading.
 *
 * Ordered by `COMPARED_FIELDS` rather than by the artefact's array, so that two
 * occurrences contested on the same fields list them in the same order.
 */
export function contestedFields(
	occurrence: UsageOccurrence,
	referents: ReadonlyMap<string, string>,
	models: ReadonlyMap<string, string>
): ContestedField[] {
	if (!occurrence.contested.length) return [];
	const mine = compared(occurrence);
	const others = Object.entries(occurrence.alts).map(([runId, alt]) => {
		const theirs = compared(alt);
		return { runId, theirs, differs: new Set(differsOn(mine, theirs)) };
	});
	return COMPARED_FIELDS.filter((field) => others.some((other) => other.differs.has(field))).map(
		(field) => ({
			field,
			label: termLabel(field),
			shown: readingOf(field, mine[field]!, referents),
			readings: others
				.filter((other) => other.differs.has(field))
				.map(({ runId, theirs }) => ({
					runId,
					model: models.get(runId) ?? runId,
					value: readingOf(field, theirs[field]!, referents)
				}))
		})
	);
}

/**
 * How many contested occurrences the reading list draws.
 *
 * Fifty passages is already an afternoon, and the tail is thousands. What the
 * cap left out is counted, and the CSV beside the figure carries every one.
 */
export const CONTESTED_CAP = 50;

export interface ContestedRow {
	/** The KWIC line identifier, which is this project's locator for a use. */
	id: string;
	date: string;
	/** The concordance line's speaker. Nothing here re-derives who said what. */
	actor: string;
	/** The sentence holding the occurrence, so the reader can judge it inline. */
	sentence: string;
	/** True when a root gate (verdict or concrete_case) disagrees alongside other fields. */
	cascades: boolean;
	/** The fields read differently, ordered as they are everywhere. */
	contested: ContestedField[];
	reader: ReaderLink;
	concordance: EvidenceLink;
}

/** What the reading list has to say out loud about everything it is not showing. */
export interface ContestedListing {
	rows: ContestedRow[];
	/** Contested occurrences, before the join and before the cap. */
	contested: number;
	/** Rows with a sentence that the cap left out. They are in the CSV. */
	hidden: number;
	/** Contested occurrences whose line is not in the concordance file for the term. */
	unquotable: number;
	/** Occurrences this model and another both labelled. */
	compared: number;
	/** Why there is no list: one model alone, or no difference found. */
	refusal: 'no-comparison' | 'no-contest' | null;
}

/**
 * Every occurrence another model read differently, most contested first.
 *
 * An occurrence the models split on three fields is a harder passage than one
 * they split on one, and the reader with an afternoon should meet it first.
 * Date and then identifier settle every tie, so the list is citable. A row
 * that cannot be read back to a sentence is dropped, and counted.
 */
export function contestedList(
	data: Usage,
	occurrences: readonly UsageOccurrence[],
	lines: readonly KwicLine[] = []
): ContestedListing {
	const listing: ContestedListing = {
		rows: [],
		contested: 0,
		hidden: 0,
		unquotable: 0,
		compared: data.contested.compared,
		refusal: 'no-comparison'
	};
	if (data.agreement.state !== 'computed') return listing;

	const referents = referentNames(data.referents);
	const models = modelNames(data.runs);
	const run = runParam(data);
	const byId = new Map(lines.map((line) => [line.id, line]));
	const rows: ContestedRow[] = [];
	for (const occurrence of occurrences) {
		const contested = contestedFields(occurrence, referents, models);
		if (!contested.length) continue;
		listing.contested += 1;
		const line = byId.get(occurrence.id);
		if (!line) {
			listing.unquotable += 1;
			continue;
		}
		rows.push({
			id: line.id,
			date: line.date,
			actor: line.country,
			sentence: line.sent,
			cascades:
				contested.length > 1 &&
				contested.some((f) => f.field === 'verdict' || f.field === 'concrete_case'),
			contested,
			reader: readerLink(line.id, run),
			concordance: concordanceLink(line, run)
		});
	}
	rows.sort(
		(a, b) =>
			b.contested.length - a.contested.length ||
			a.date.localeCompare(b.date) ||
			a.id.localeCompare(b.id)
	);
	return {
		...listing,
		rows: rows.slice(0, CONTESTED_CAP),
		hidden: Math.max(0, rows.length - CONTESTED_CAP),
		refusal: listing.contested ? null : 'no-contest'
	};
}

export const CONTESTED_COLUMNS = [
	'id',
	'occurrence_id',
	'date',
	'actor',
	'spv',
	'run_id',
	'model',
	'shown_on_page',
	'differs_on',
	...COMPARED_FIELDS
];

/**
 * Every contested occurrence, one row per model's reading of it.
 *
 * The model on screen comes first, then each model that differs from it, so
 * the file reads the same way for two models as for five. A model without a
 * row either agreed on every field or did not label the passage. The labels
 * are the artefact's own values, not the page's wording, because `rejects` is
 * what joins back to the run. An occurrence with no concordance line keeps its
 * rows, with a null date, speaker and record symbol.
 */
export function contestedExportRows(
	data: Usage,
	occurrences: readonly UsageOccurrence[],
	lines: readonly KwicLine[] = []
): (string | number | boolean | null)[][] {
	const models = modelNames(data.runs);
	const byId = new Map(lines.map((line) => [line.id, line]));
	const own = data.model.run_id;
	return occurrences
		.filter((occurrence) => occurrence.contested.length > 0)
		.map((occurrence) => ({ occurrence, line: byId.get(occurrence.id) }))
		.sort(
			(a, b) =>
				(a.line?.date ?? '').localeCompare(b.line?.date ?? '') ||
				a.occurrence.id.localeCompare(b.occurrence.id)
		)
		.flatMap(({ occurrence, line }) => {
			const mine = compared(occurrence);
			const row = (runId: string, labels: Record<string, string>) => [
				occurrence.id,
				occurrence.occurrence_id,
				line?.date ?? null,
				line?.country ?? null,
				line?.spv ?? null,
				runId,
				models.get(runId) ?? runId,
				runId === own,
				differsOn(mine, labels).join('|') || null,
				...COMPARED_FIELDS.map((field) => labels[field] ?? null)
			];
			return [
				row(own, mine),
				...Object.entries(occurrence.alts).map(([runId, alt]) => row(runId, compared(alt)))
			];
		});
}
