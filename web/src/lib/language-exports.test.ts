/**
 * The Language page's downloads, built from the committed browser fixtures.
 *
 * As for the Chronology's: the whole artefact, each value under its own column,
 * and a record of what was on screen.
 */

import { describe, expect, it } from 'vitest';
import collocatesFile from '../../e2e/fixtures/data/lexical/collocates.json';
import slicedFile from '../../e2e/fixtures/data/lexical/collocates_sliced.json';
import framesFile from '../../e2e/fixtures/data/frames/frames.json';
import keynessFile from '../../e2e/fixtures/data/lexical/keyness.json';
import networkFile from '../../e2e/fixtures/data/lexical/network.json';
import type { ExportRequest } from './export';
import {
	collocateExport,
	frameExport,
	keynessExport,
	networkExport,
	profileExport,
	slicedExport,
	type ProfileView
} from './language-exports';
import type { Collocates, Keyness, Network, NodeFrames, SlicedCollocates } from './types';

const collocates = collocatesFile as unknown as Collocates;
const sliced = slicedFile as unknown as SlicedCollocates;
const frames = framesFile as unknown as NodeFrames;
const keyness = keynessFile as unknown as Keyness;
const network = networkFile as unknown as Network;

const whole = collocates.nodes.genocide!.widths['5']!;
const rwanda = sliced.by_country.Rwanda!;
const profile = (over: Partial<ProfileView> = {}): ProfileView => ({
	facet: 'whole',
	scope: 'the whole corpus',
	node: 'genocide',
	width: '5',
	limit: '40',
	floor: '0',
	block: whole,
	drawn: whole.collocates.slice(0, 2),
	...over
});

/** Every row, keyed by column. */
const keyed = (request: ExportRequest) =>
	request.rows.map((values) =>
		Object.fromEntries(request.columns.map((column, i) => [column, values[i]]))
	);

describe('every Language download', () => {
	const requests: [string, ExportRequest][] = [
		['frames/frames.json', frameExport(frames, { facet: 'period', member: '2011-2018' })],
		['lexical/collocates.json', collocateExport(collocates, { node: 'genocide', width: '5' })],
		['lexical/collocates.json', profileExport(collocates, sliced, profile())],
		['lexical/collocates_sliced.json', slicedExport(sliced, { kind: 'by_period', a: '', b: '' })],
		['lexical/keyness.json', keynessExport(keyness, { comparison: 'matched' })],
		['lexical/network.json', networkExport(network)]
	];

	it.each(requests)('names %s, and fills each of its columns once a row', (artifact, request) => {
		expect(request.provenance.artifact).toBe(artifact);
		expect(new Set(request.columns).size).toBe(request.columns.length);
		expect(request.rows.length).toBeGreaterThan(0);
		for (const values of request.rows) expect(values).toHaveLength(request.columns.length);
	});
});

it('writes the collocates of every term at every width', () => {
	const request = collocateExport(collocates, { node: 'ethnic_cleansing', width: '15' });
	expect(request.filters).toEqual(['node: ethnic cleansing', 'window: ±15']);
	// Three terms, three widths, twenty words each.
	expect(request.rows).toHaveLength(180);
	expect(keyed(request)[0]).toEqual({
		node: 'genocide',
		window: '5',
		word: 'humanity',
		target: 1126,
		reference: 6470,
		g2: 9484.884,
		log_ratio: 7.629,
		log_dice: 11.232,
		documents: 1015,
		meetings: 453,
		dp: 0.7721,
		node_occurrences: 7747,
		window_tokens: 76280
	});
});

describe('the profile of a term', () => {
	it('writes the whole population and marks the rows drawn', () => {
		const rows = keyed(profileExport(collocates, sliced, profile()));
		expect(rows).toHaveLength(whole.collocates.length);
		expect(rows.map((row) => row.drawn)).toEqual(rows.map((_, i) => i < 2));
	});

	it('names the sliced file and its own window when a slice is drawn', () => {
		const request = profileExport(
			collocates,
			sliced,
			profile({ facet: 'by_country', scope: 'Rwanda', block: rwanda, drawn: [] })
		);
		expect(request.provenance.artifact).toBe('lexical/collocates_sliced.json');
		expect(request.filters).toEqual([
			'drawn from: Rwanda',
			'node: genocide',
			'window: ±8',
			'limit: 40',
			'floor: 0'
		]);
		expect(request.rows).toHaveLength(rwanda.collocates.length);
	});

	it('writes no row for a population the artefact does not hold', () => {
		const request = profileExport(collocates, sliced, profile({ block: undefined, drawn: [] }));
		expect(request.rows).toEqual([]);
	});
});

it('writes every slice, and says which are under the minimum', () => {
	const thin = structuredClone(sliced);
	thin.by_country.Rwanda!.speeches = thin.minimum_speeches - 1;
	const request = slicedExport(thin, { kind: 'by_country', a: 'Rwanda', b: 'France' });
	expect(request.filters).toEqual(['facet: by_country', 'compared: Rwanda against France']);
	const rows = keyed(request);
	expect(new Set(rows.map((row) => row.facet))).toEqual(
		new Set(['by_period', 'by_speaker_group', 'by_country'])
	);
	for (const row of rows) expect(row.meets_minimum).toBe(row.member !== 'Rwanda');
});

it('writes both comparisons, whichever is read', () => {
	const request = keynessExport(keyness, { comparison: 'unmatched' });
	const readings = request.rows.map((values) => values[0]);
	expect(readings.filter((reading) => reading === 'matched')).toHaveLength(25);
	expect(readings.filter((reading) => reading === 'unmatched')).toHaveLength(25);
	expect(request.filters).toEqual([
		'comparison: unmatched',
		'matched on: year,agenda_item_manual,speaker_group',
		'seed: 20260807',
		'coverage: 95.37%'
	]);
	expect(keyed(request)[0]).toMatchObject({ word: 'genocide', lrc: 8.309, node: true });
});

it('writes the edges of every period, and a nested edge blank rather than zero', () => {
	const rows = keyed(networkExport(network));
	expect(new Set(rows.map((row) => row.period))).toEqual(
		new Set(['all', '2000-2009', '2010-2019', '2020-2024'])
	);
	expect(rows.filter((row) => row.suppressed_as_nested)).toEqual([
		{
			period: 'all',
			source: 'genocide',
			target: 'genocide_convention',
			speeches: null,
			pmi: null,
			npmi: null,
			suppressed_as_nested: true
		}
	]);
});

it('writes every frame of every slice after the whole corpus', () => {
	const request = frameExport(frames, { facet: 'speaker_group', member: 'E10' });
	expect(request.filters).toEqual(['facet: Speaker group', 'member: E10']);
	const rows = keyed(request);
	// Eighteen frames for the corpus and for each of six slices.
	expect(rows).toHaveLength(18 * 7);
	expect(rows[0]).toMatchObject({
		facet: 'whole corpus',
		member: '',
		member_occurrences: 7747,
		frame: 'legal_instrument',
		occurrences: 297,
		matched_before_precedence: 297,
		sufficient: true
	});
	expect(rows[18]).toMatchObject({ facet: 'period', matched_before_precedence: null });
});
