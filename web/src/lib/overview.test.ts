import { describe, expect, it } from 'vitest';
import { decadeShare, densest, loudest, overviewTotals } from './overview';
import type { AnnualSeries, Measure } from './types';

const measure = (over: Partial<Measure> = {}): Measure =>
	({
		speeches: [1, 4, 3],
		speech_rate: [0.1, 0.2, 0.1],
		speech_rate_low: [0, 0, 0],
		speech_rate_high: [1, 1, 1],
		occurrences: [1, 6, 8],
		...over
	}) as Measure;

const series = (speakers?: number): AnnualSeries =>
	({
		meta: { script: '04_series.py', generated: 'fixture', ...(speakers ? { speakers } : {}) },
		freq: 'year',
		periods: [1992, 1994, 2023],
		corpus: { speeches: [10, 20, 30], words: [1000, 2200, 3600], meetings: [2, 3, 4] },
		terms: {}
	}) as unknown as AnnualSeries;

describe('the headline figures', () => {
	it('sums the corpus and the headline measure over every period', () => {
		expect(overviewTotals(series(2), measure())).toEqual({
			speeches: 60,
			words: 6800,
			meetings: 9,
			bearing: 8,
			occurrences: 15,
			speakers: 2
		});
	});

	it('counts no occurrences and no speakers where the artefact carries none', () => {
		const totals = overviewTotals(series(), measure({ occurrences: undefined }));
		expect(totals.occurrences).toBe(0);
		expect(totals.speakers).toBe(0);
	});
});

describe('the two years the page names', () => {
	const years = [1992, 1994, 2023];

	it('names the year with the highest share and the year with the most occurrences', () => {
		// They differ in the fixture, which is the point the page makes.
		expect(densest(years, measure())).toBe(1994);
		expect(loudest(years, measure())).toBe(2023);
	});

	it('takes the first year on a tie', () => {
		expect(densest(years, measure({ speech_rate: [0.3, 0.3, 0.1] }))).toBe(1992);
		expect(loudest(years, measure({ occurrences: [2, 9, 9] }))).toBe(1994);
	});

	it('names no year for a measure with no occurrence count', () => {
		expect(loudest(years, measure({ occurrences: undefined }))).toBeUndefined();
	});
});

describe('a decade’s share, with and without the procedural turns', () => {
	const held = {
		...series(),
		corpus: { ...series().corpus, speeches: [100, 100, 100] },
		terms: { genocide: measure({ speeches: [2, 6, 5] }) },
		substantive: {
			speeches: [40, 60, 90],
			terms: { genocide: { speeches: [2, 6, 5] } }
		}
	} as unknown as AnnualSeries;

	it('pools the decade: speeches over speeches, not a mean of yearly shares', () => {
		expect(decadeShare(held, 'genocide', 1990)).toEqual({
			all: 8 / 200,
			substantive: 8 / 100,
			procedural: 0.5
		});
	});

	it('shows the two shares moving in opposite directions', () => {
		const [then, now] = [1990, 2020].map((decade) => decadeShare(held, 'genocide', decade)!);
		expect(now!.all).toBeGreaterThan(then!.all);
		expect(now!.substantive).toBeLessThan(then!.substantive);
	});

	it('gives nothing for a decade the record does not hold', () => {
		expect(decadeShare(held, 'genocide', 1950)).toBeNull();
	});
});

describe('finalYear', () => {
	const series = (periods: number[], last_date?: string) =>
		({ periods, record: last_date ? { first_date: '1946-01-17', last_date } : undefined }) as never;

	it('takes the year before a part-year as the last whole one', async () => {
		const { finalYear } = await import('./overview');
		expect(finalYear(series([2024, 2025, 2026], '2026-06-23'))).toEqual({
			complete: 1,
			partial: 2,
			ends: '2026-06-23'
		});
	});

	it('treats a record that runs into December as a whole year', async () => {
		const { finalYear } = await import('./overview');
		expect(finalYear(series([2022, 2023], '2023-12-21')).partial).toBeNull();
	});

	it('has nothing to test on a payload that does not say where the record ends', async () => {
		const { finalYear } = await import('./overview');
		expect(finalYear(series([2022, 2023]))).toEqual({ complete: 1, partial: null, ends: null });
	});
});
