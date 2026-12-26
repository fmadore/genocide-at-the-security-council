/** The passages behind a cell, a row or a column of the matrix. */

import { termLabel } from '../format';
import type { KwicLine, Usage, UsageOccurrence } from '../types';
import { contestedFields } from './contested';
import type { ContestedField } from './contested';
import { caseLabel, positionLabel, referentNames } from './labels';
import { concordanceLink, readerLink } from './links';
import type { EvidenceLink, ReaderLink } from './links';
import { modelNames, runParam } from './runs';

const flatten = (value: string) => value.replace(/\s+/g, ' ').trim().toLowerCase();

export interface EvidenceRow {
	/** The KWIC line identifier, which is this project's locator for a use. */
	id: string;
	/** The annotation's own key, stable across runs of the model. */
	occurrenceId: string;
	date: string;
	spv: string;
	country: string;
	agenda: string;
	sentence: string;
	keyword: string;
	speaker_position: string;
	positionLabel: string;
	/** How the run answered `concrete_case`, or the empty string on a run without it. */
	caseLabel: string;
	/** The rhetorical functions, split out of the pipe-joined field. */
	functions: string[];
	referent: string;
	/**
	 * Annotation schema 3's fields, in reading order, and only the ones this run
	 * actually answered.
	 *
	 * A run coded against schema 2 answered none of them and gets an empty list,
	 * which is what the view is meant to show: not a row of blanks that reads as
	 * "no accused actor", but no row at all. `lib.llm.resolve_row` translates what
	 * schema 2 measured and refuses to guess what it did not.
	 */
	schemaFields: { label: string; value: string }[];
	evidenceQuote: string;
	/** True when the model's span says something the sentence on screen does not. */
	quoteDiffers: boolean;
	/** The fields another model read differently, with every reading. */
	contested: ContestedField[];
	reader: ReaderLink;
	concordance: EvidenceLink;
}

/**
 * The model's victim group as it wrote it, and the group the checked table
 * counts it under where that says something the label does not.
 *
 * The label stays first and whole: the group is a reading of it, made by
 * `annotations/lexicon/victim_groups.csv`, and a reader is owed both.
 */
export function victimGroup(occurrence: UsageOccurrence): string {
	const label = occurrence.victim_group;
	const grouped = occurrence.victim_group_grouped;
	if (!label || !grouped) return label;
	const same = flatten(label).replace(/^the /, '') === flatten(grouped);
	return same ? label : `${label} — grouped as ${grouped}`;
}

/**
 * The schema-3 fields this occurrence actually carries, in reading order.
 *
 * An empty string is "not answered" and never "nothing to report", so it is
 * left out rather than printed as a blank.
 */
export function schemaThreeFields(occurrence: UsageOccurrence): { label: string; value: string }[] {
	const declared: [string, string | undefined][] = [
		['Referent read from', occurrence.referent_source],
		['Accused', occurrence.accused_actor],
		['Victim group', victimGroup(occurrence)],
		['Speaker’s own State accused', occurrence.own_state_accused],
		['Salience', occurrence.salience],
		['Rationale', occurrence.rationale]
	];
	return declared
		.filter(([, value]) => Boolean(value && value.trim()))
		.map(([label, value]) => ({ label, value: termLabel(String(value)) }));
}

/** Referent codes that place an occurrence on nothing. `lib/usage.py`, `UNASSIGNED`. */
const UNPLACED = new Set(['unclear', 'not_applicable']);

/**
 * Whether the matrix counts an occurrence: the rule `assigned_mask` applies in
 * `lib/usage.py`. A real use of the word, with a quotation found in the speech,
 * placed on a case or concept.
 */
const isCounted = (occurrence: UsageOccurrence): boolean =>
	occurrence.verdict === 'true_positive' &&
	occurrence.evidence_valid &&
	!UNPLACED.has(occurrence.referent);

export interface Evidence {
	/** The passages the selected count is made of, oldest first. */
	rows: EvidenceRow[];
	/** Occurrences of the selection that no count includes, so the list leaves them out too. */
	uncounted: number;
}

/**
 * The passages behind one selection, joined to what can be quoted.
 *
 * The join is on the KWIC line identifier, the only one this artefact offers:
 * the sentence, the date, the delegation and the record symbol all come from
 * `kwic/genocide.json`. An annotation with no line there is dropped rather than
 * shown with blanks, because a label here has to read back to a sentence.
 *
 * The list holds what the cell counted and nothing else. It used to include the
 * occurrences whose quotation could not be verified, which the counts leave
 * out, so a cell of 246 opened 247 passages (review of 21 December 2026, D4).
 */
export function drillDown(
	data: Pick<Usage, 'runs' | 'referents'> & Partial<Pick<Usage, 'model'>>,
	occurrences: readonly UsageOccurrence[],
	lines: readonly KwicLine[],
	actor = '',
	referent = ''
): Evidence {
	if (!actor && !referent) return { rows: [], uncounted: 0 };
	const byId = new Map(lines.map((line) => [line.id, line]));
	const names = referentNames(data.referents);
	const models = modelNames(data.runs);
	const run = runParam(data);
	const rows: EvidenceRow[] = [];
	let uncounted = 0;

	for (const occurrence of occurrences) {
		if (referent && occurrence.referent !== referent) continue;
		const line = byId.get(occurrence.id);
		if (!line || (actor && line.country !== actor)) continue;
		if (!isCounted(occurrence)) {
			uncounted += 1;
			continue;
		}
		const quote = occurrence.evidence_quote;
		rows.push({
			id: line.id,
			occurrenceId: occurrence.occurrence_id,
			date: line.date,
			spv: line.spv,
			country: line.country,
			agenda: line.agenda,
			sentence: line.sent,
			keyword: line.kw,
			speaker_position: occurrence.speaker_position,
			positionLabel: positionLabel(occurrence.speaker_position),
			caseLabel: occurrence.concrete_case ? caseLabel(occurrence.concrete_case) : '',
			functions: occurrence.function.split('|').filter(Boolean),
			referent: occurrence.referent,
			schemaFields: schemaThreeFields(occurrence),
			evidenceQuote: quote,
			quoteDiffers: Boolean(quote.trim()) && flatten(quote) !== flatten(line.sent),
			contested: contestedFields(occurrence, names, models),
			reader: readerLink(line.id, run),
			concordance: concordanceLink(line, run)
		});
	}
	// Date first, identifier last: ties are the normal case, and a list that
	// reorders itself between renders is a list a reader cannot cite.
	rows.sort((a, b) => a.date.localeCompare(b.date) || a.id.localeCompare(b.id));
	return { rows, uncounted };
}
