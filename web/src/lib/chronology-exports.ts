/**
 * The files the Chronology's figures are downloaded as.
 *
 * Each function takes the artefact and what the figure was showing, and returns
 * the whole table: a figure's choices go into the file's own record and never
 * decide its rows. They were built inside the route, where no test could reach
 * them (repository review of 21 December 2026, D5). *Agenda or usage?* builds
 * its own in `decomposition.ts`.
 */

import { provenanceOf } from './export';
import type { ExportRequest } from './export';
import { measureLabel, percent } from './format';
import { CALENDAR_COLUMNS, GRID_COLUMNS, calendarRows, gridRows } from './heatmap';
import { RATE_EXPORT_COLUMNS, rateExportRows } from './ratesplit';
import { SCOPE_IDS } from './scope';
import type {
	AnnualSeries,
	Breakdowns,
	ChangePoints,
	MonthlySeries,
	PeriodSeries,
	ScopeIndex
} from './types';

export function readingSetExport(index: ScopeIndex, drawn: string): ExportRequest {
	return {
		title: 'The reading set, year by year',
		columns: ['year', 'speeches_held', ...SCOPE_IDS.map((id) => `speeches_${id}`)],
		rows: index.years.map((year) => [
			year.year,
			year.held,
			...SCOPE_IDS.map((id) => year.scopes[id])
		]),
		provenance: provenanceOf(index.meta, 'scopes.json'),
		filters: [`drawn: ${drawn}`],
		scope: 'all three reading sets for every year, whichever one the figure was drawing'
	};
}

/**
 * The series download: every measure and every unit, long-form.
 *
 * Not the selected terms and not the chosen unit. A reader who picked one
 * line out of thirty and downloaded it would have a file that agrees with
 * their screen and with nothing else, and could not check the normalisation
 * argument this figure exists to make without going back for the rest. The
 * filter line records what was drawn; the file carries the artefact.
 */
export function seriesExport(
	series: PeriodSeries & Partial<Pick<AnnualSeries, 'substantive'>>,
	view: { grain: 'year' | 'quarter'; selected: readonly string[]; unit: string; events: boolean }
): ExportRequest {
	const rows: (string | number | null)[][] = [];
	const substantive = series.substantive;
	for (const [name, measure] of Object.entries(series.terms)) {
		const without = substantive?.terms[name];
		series.periods.map(String).forEach((period, index) => {
			rows.push([
				period,
				name,
				'term',
				measure.register ?? null,
				series.corpus.speeches[index]!,
				series.corpus.words[index]!,
				measure.speeches[index] ?? null,
				measure.speech_rate[index] ?? null,
				measure.speech_rate_low[index] ?? null,
				measure.speech_rate_high[index] ?? null,
				measure.speech_rate_cluster_low?.[index] ?? null,
				measure.speech_rate_cluster_high?.[index] ?? null,
				measure.occurrences?.[index] ?? null,
				measure.token_rate?.[index] ?? null,
				substantive?.speeches[index] ?? null,
				without?.speeches[index] ?? null,
				without?.speech_rate[index] ?? null,
				without?.speech_rate_low[index] ?? null,
				without?.speech_rate_high[index] ?? null,
				without?.speech_rate_cluster_low?.[index] ?? null,
				without?.speech_rate_cluster_high?.[index] ?? null
			]);
		});
	}
	return {
		title: 'The word list over time',
		columns: [
			'period',
			'measure',
			'kind',
			'register',
			'corpus_speeches',
			// Words, by this study's own tokenizer: what every per-100,000 figure divides by.
			'corpus_words',
			'speeches',
			'speech_rate',
			'speech_rate_wilson95_low',
			'speech_rate_wilson95_high',
			'speech_rate_meeting95_low',
			'speech_rate_meeting95_high',
			'occurrences',
			'token_rate_per_100k',
			// The same share without the presidency's procedural turns; by year only.
			'substantive_corpus_speeches',
			'substantive_speeches',
			'substantive_rate',
			'substantive_rate_wilson95_low',
			'substantive_rate_wilson95_high',
			'substantive_rate_meeting95_low',
			'substantive_rate_meeting95_high'
		],
		rows,
		provenance: provenanceOf(
			series.meta,
			view.grain === 'year' ? 'series/annual.json' : 'series/quarterly.json'
		),
		filters: [
			`drawn: ${view.selected.map(measureLabel).join(', ')}`,
			`unit: ${view.unit}`,
			`grain: ${view.grain}`,
			`events overlay: ${view.events ? 'on' : 'off'}`
		],
		scope: `every measure in the artefact at ${view.grain} grain, in every unit`
	};
}

/**
 * The two-rate test the plate draws, every measure and unit, then the
 * exploratory method's candidates; `#lib/ratesplit` builds the rows.
 */
export function breaksExport(breaks: ChangePoints): ExportRequest {
	return {
		title: 'Testing for a change in the rate',
		columns: RATE_EXPORT_COLUMNS,
		rows: rateExportRows(breaks),
		provenance: provenanceOf(breaks.meta, 'series/change_points.json'),
		filters: [
			`threshold: ${percent(breaks.inference.per_test_alpha)} after ${breaks.inference.correction}`,
			`simulations: ${breaks.inference.trials}`,
			`null: ${breaks.inference.null}`,
			`minimum segment: ${breaks.parameters.min_size} periods`
		],
		scope:
			'method two_rate_test: the best split for every measure and unit, accepted or not, with ' +
			'rates as the artefact writes them (a share of speeches, or occurrences per word); ' +
			'method exploratory: every candidate of the second method'
	};
}

/** Every split the artefact holds, not the one on screen. */
export function splitsExport(
	splits: Breakdowns,
	view: { split: string; unit: string }
): ExportRequest {
	const rows: (string | number | null)[][] = [];
	for (const [measure, bySplit] of Object.entries(splits.measures)) {
		for (const [splitName, block] of Object.entries(bySplit)) {
			for (const row of block.rows) {
				rows.push([
					measure,
					splitName,
					row.period,
					row.category,
					row.held,
					row.speeches,
					row.speech_rate,
					row.speech_rate_low,
					row.speech_rate_high,
					row.occurrences ?? null,
					row.token_rate ?? null
				]);
			}
		}
	}
	return {
		title: 'Who says it, and in what debate',
		columns: [
			'measure',
			'split',
			'period',
			'category',
			'held',
			'speeches',
			'speech_rate',
			'speech_rate_wilson95_low',
			'speech_rate_wilson95_high',
			'occurrences',
			'token_rate_per_100k'
		],
		rows,
		provenance: provenanceOf(splits.meta, 'series/breakdowns.json'),
		filters: [`split by: ${view.split}`, `unit: ${view.unit}`],
		scope: 'every split and every measure the artefact holds'
	};
}

/** Every measure and every month, including those that carry no rate. */
export function monthExport(
	monthly: MonthlySeries,
	view: { measure: string; unit: string; withheld: number }
): ExportRequest {
	return {
		title: "The vocabulary's calendar",
		columns: GRID_COLUMNS,
		rows: gridRows(monthly),
		provenance: provenanceOf(monthly.meta, 'series/monthly.json'),
		filters: [
			`drawn: ${measureLabel(view.measure)}`,
			`unit: ${view.unit}`,
			`minimum: ${monthly.minimum_speeches} speeches per month`
		],
		scope:
			`all ${monthly.periods.length} months for every measure the artefact holds, ` +
			`including the ${view.withheld} below the ${monthly.minimum_speeches}-speech ` +
			`minimum whose rates are null`
	};
}

/** The pooled months, one row per agenda item so the confound travels too. */
export function calendarExport(
	monthly: MonthlySeries,
	view: { measure: string; unit: string; excludedYears: readonly number[] }
): ExportRequest {
	return {
		title: 'The same twelve months, pooled',
		columns: CALENDAR_COLUMNS,
		rows: calendarRows(monthly),
		provenance: provenanceOf(monthly.meta, 'series/monthly.json'),
		filters: [
			`drawn: ${measureLabel(view.measure)}`,
			`unit: ${view.unit}`,
			`control reading excludes: ${view.excludedYears.join(', ')}`
		],
		scope:
			'every calendar month for every measure, with the agenda items behind each ' +
			'one — a calendar table without them is the misleading half of this figure'
	};
}
