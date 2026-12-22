/**
 * The Chronology's downloads, built from the committed browser fixtures.
 *
 * What a file must do is carry the whole artefact, put each value under its own
 * column, and say what was on screen, so those are what is asserted: a column
 * added to the list and not to the rows shifts every number after it.
 */

import { describe, expect, it } from 'vitest';
import annual from '../../e2e/fixtures/data/series/annual.json';
import breakdowns from '../../e2e/fixtures/data/series/breakdowns.json';
import changePoints from '../../e2e/fixtures/data/series/change_points.json';
import monthly from '../../e2e/fixtures/data/series/monthly.json';
import scopes from '../../e2e/fixtures/data/scopes.json';
import {
	breaksExport,
	calendarExport,
	monthExport,
	readingSetExport,
	seriesExport,
	splitsExport
} from './chronology-exports';
import type { ExportRequest } from './export';
import type { AnnualSeries, Breakdowns, ChangePoints, MonthlySeries, ScopeIndex } from './types';

const series = annual as unknown as AnnualSeries;
const splits = breakdowns as unknown as Breakdowns;
const months = monthly as unknown as MonthlySeries;

const view = { grain: 'year' as const, selected: ['genocide'], unit: 'Occurrences', events: false };
const shown = { measure: 'war_crimes', unit: 'per 100k words' };

/** The first row that holds these values, keyed by column. */
function row(request: ExportRequest, where: Record<string, unknown>) {
	const keyed = request.rows.map((values) =>
		Object.fromEntries(request.columns.map((column, i) => [column, values[i]]))
	);
	return keyed.find((entry) => Object.entries(where).every(([k, v]) => entry[k] === v));
}

describe('every Chronology download', () => {
	const requests: [string, ExportRequest][] = [
		['scopes.json', readingSetExport(scopes as unknown as ScopeIndex, 'The word')],
		['series/annual.json', seriesExport(series, view)],
		['series/change_points.json', breaksExport(changePoints as unknown as ChangePoints)],
		['series/breakdowns.json', splitsExport(splits, { split: 'x', unit: 'y' })],
		['series/monthly.json', monthExport(months, { ...shown, withheld: 11 })],
		['series/monthly.json', calendarExport(months, { ...shown, excludedYears: [1994] })]
	];

	it.each(requests)('names %s, and fills each of its columns once a row', (artifact, request) => {
		expect(request.provenance.artifact).toBe(artifact);
		expect(new Set(request.columns).size).toBe(request.columns.length);
		expect(request.rows.length).toBeGreaterThan(0);
		for (const values of request.rows) expect(values).toHaveLength(request.columns.length);
	});
});

it('writes all three reading sets, whichever is drawn', () => {
	const request = readingSetExport(scopes as unknown as ScopeIndex, 'The vocabulary');
	expect(request.filters).toEqual(['drawn: The vocabulary']);
	expect(row(request, { year: 2014 })).toEqual({
		year: 2014,
		speeches_held: 500,
		speeches_word: 80,
		speeches_vocabulary: 140,
		speeches_debate: 250
	});
});

describe('the word list', () => {
	it('writes every measure in every unit, and only names the selection', () => {
		const request = seriesExport(series, { ...view, selected: ['war_crimes'] });
		expect(request.rows).toHaveLength(series.periods.length * Object.keys(series.terms).length);
		expect(request.filters).toEqual([
			'drawn: war crimes',
			'unit: Occurrences',
			'grain: year',
			'events overlay: off'
		]);
		expect(row(request, { period: '1994' })).toEqual({
			period: '1994',
			measure: 'genocide',
			kind: 'term',
			register: 'core',
			corpus_speeches: 20,
			corpus_words: 2200,
			speeches: 4,
			speech_rate: 0.2,
			speech_rate_wilson95_low: 0.0807,
			speech_rate_wilson95_high: 0.4162,
			speech_rate_meeting95_low: 0.05,
			speech_rate_meeting95_high: 0.45,
			occurrences: 6,
			token_rate_per_100k: 272.7272727273,
			substantive_corpus_speeches: 16,
			substantive_speeches: 4,
			substantive_rate: 0.25,
			substantive_rate_wilson95_low: 0.102,
			substantive_rate_wilson95_high: 0.495,
			substantive_rate_meeting95_low: 0.06,
			substantive_rate_meeting95_high: 0.5
		});
	});

	it('names the quarterly file at a quarter’s grain', () => {
		// A quarter's file has no count without the procedural turns: its columns
		// stay, and stay empty.
		const request = seriesExport(
			{ ...series, substantive: undefined },
			{ ...view, grain: 'quarter' }
		);
		expect(request.provenance.artifact).toBe('series/quarterly.json');
		expect(request.scope).toBe('every measure in the artefact at quarter grain, in every unit');
		expect(row(request, { period: '1994' })).toMatchObject({
			substantive_corpus_speeches: null,
			substantive_rate: null
		});
	});
});

it('writes every split of every measure, whichever is drawn', () => {
	const request = splitsExport(splits, { split: 'speaker_group', unit: 'Share of speeches' });
	expect(request.filters).toEqual(['split by: speaker_group', 'unit: Share of speeches']);
	expect(new Set(request.rows.map((values) => values[1]))).toEqual(
		new Set(Object.keys(splits.measures.genocide!))
	);
	expect(row(request, { split: 'speaker_group', period: 1992, category: 'P5' })).toEqual({
		measure: 'genocide',
		split: 'speaker_group',
		period: 1992,
		category: 'P5',
		held: 20,
		speeches: 2,
		speech_rate: 0.1,
		speech_rate_wilson95_low: 0.07,
		speech_rate_wilson95_high: 0.15,
		occurrences: 4,
		token_rate_per_100k: 166.67
	});
});

it('states the rate test’s threshold beside its splits', () => {
	const request = breaksExport(changePoints as unknown as ChangePoints);
	expect(request.filters).toEqual([
		'threshold: 2.50% after Bonferroni',
		'simulations: 10',
		'null: meeting_block_permutation',
		'minimum segment: 1 periods'
	]);
});

// The rows themselves are `heatmap.ts`'s and are tested there.
it('states what the two calendars were showing and what they withhold', () => {
	const grid = monthExport(months, { ...shown, withheld: 11 });
	expect(grid.filters).toEqual([
		'drawn: war crimes',
		'unit: per 100k words',
		'minimum: 6 speeches per month'
	]);
	expect(grid.scope).toContain('all 36 months');
	expect(grid.scope).toContain('including the 11 below the 6-speech minimum');
	const pooled = calendarExport(months, { ...shown, excludedYears: [1994, 1995] });
	expect(pooled.filters).toContain('control reading excludes: 1994, 1995');
});
