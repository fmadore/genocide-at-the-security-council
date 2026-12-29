/**
 * The files the Language page's figures are downloaded as.
 *
 * Each function takes the artefact and what the figure was showing, and returns
 * the whole table: a figure's choices go into the file's own record and never
 * decide its rows. They were built inside the route, where no test could reach
 * them (repository review of 21 December 2026, D5).
 */

import { provenanceOf } from './export';
import type { ExportRequest } from './export';
import { percent, termLabel } from './format';
import type { KeynessView, ProfileFacet, SliceKind } from './language';
import { facetLabel } from './nodeframes';
import type {
	CollocateBlock,
	Collocates,
	Keyness,
	Network,
	NodeFrames,
	SlicedCollocates,
	Word
} from './types';

/** The choices the profile plate was drawn from. */
export interface ProfileView {
	facet: ProfileFacet;
	/** The population in words, as the plate names it. */
	scope: string;
	node: string;
	width: string;
	limit: string;
	floor: string;
	/** The population's collocates, and the rows of them the plate draws. */
	block: CollocateBlock | undefined;
	drawn: readonly Word[];
}

/** Every node at every window, not the one pair on screen. */
export function collocateExport(
	collocates: Collocates,
	view: { node: string; width: string }
): ExportRequest {
	const rows: (string | number | boolean | null)[][] = [];
	for (const [name, node] of Object.entries(collocates.nodes)) {
		for (const [span, block] of Object.entries(node.widths)) {
			for (const word of block.collocates) {
				rows.push([
					name,
					span,
					word.word,
					word.target,
					word.reference,
					word.g2,
					word.log_ratio,
					word.log_dice ?? null,
					word.documents,
					word.meetings,
					word.dp,
					block.occurrences,
					block.window_tokens
				]);
			}
		}
	}
	return {
		title: 'The words that sit near a term',
		columns: [
			'node',
			'window',
			'word',
			'target',
			'reference',
			'g2',
			'log_ratio',
			'log_dice',
			'documents',
			'meetings',
			'dp',
			'node_occurrences',
			'window_tokens'
		],
		rows,
		provenance: provenanceOf(collocates.meta, 'lexical/collocates.json'),
		filters: [`node: ${termLabel(view.node)}`, `window: ±${view.width}`],
		scope: 'every node term at every window width the artefact holds'
	};
}

/**
 * The profile plate's own population: every collocate the artefact holds for
 * the slice on screen, with `drawn` marking the rows the cloud shows. It reads
 * from whichever artefact the plate draws from, so the file, its title and its
 * filters match the figure rather than the plate above it.
 */
export function profileExport(
	collocates: Collocates,
	sliced: SlicedCollocates,
	view: ProfileView
): ExportRequest {
	const drawn = new Set(view.drawn.map((word) => word.word));
	const rows: (string | number | boolean | null)[][] = (view.block?.collocates ?? []).map(
		(word) => [
			word.word,
			word.target,
			word.reference,
			word.g2,
			word.log_ratio,
			word.log_dice ?? null,
			word.documents,
			word.meetings,
			word.dp,
			drawn.has(word.word)
		]
	);
	const whole = view.facet === 'whole';
	return {
		title: 'The profile of a term',
		columns: [
			'word',
			'target',
			'reference',
			'g2',
			'log_ratio',
			'log_dice',
			'documents',
			'meetings',
			'dp',
			'drawn'
		],
		rows,
		provenance: whole
			? provenanceOf(collocates.meta, 'lexical/collocates.json')
			: provenanceOf(sliced.meta, 'lexical/collocates_sliced.json'),
		filters: [
			`drawn from: ${view.scope}`,
			`node: ${termLabel(view.node)}`,
			`window: ±${whole ? view.width : sliced.width}`,
			`limit: ${view.limit}`,
			`floor: ${view.floor}`
		],
		scope: `every collocate the artefact holds for ${view.scope}; drawn marks the rows the figure shows`
	};
}

/** Every slice of every facet, with the speeches behind each so the minimum is checkable. */
export function slicedExport(
	sliced: SlicedCollocates,
	view: { kind: SliceKind; a: string; b: string }
): ExportRequest {
	const rows: (string | number | boolean | null)[][] = [];
	const facets = ['by_period', 'by_speaker_group', 'by_country'] as const;
	for (const facet of facets) {
		for (const [member, block] of Object.entries(sliced[facet])) {
			for (const word of block.collocates) {
				rows.push([
					facet,
					member,
					block.speeches ?? null,
					word.word,
					word.target,
					word.reference,
					word.g2,
					word.log_ratio,
					word.log_dice ?? null,
					word.documents,
					word.meetings,
					word.dp,
					block.occurrences,
					block.window_tokens,
					(block.speeches ?? 0) >= sliced.minimum_speeches
				]);
			}
		}
	}
	return {
		title: 'The same word in two mouths',
		columns: [
			'facet',
			'member',
			'speeches',
			'word',
			'target',
			'reference',
			'g2',
			'log_ratio',
			'log_dice',
			'documents',
			'meetings',
			'dp',
			'occurrences',
			'window_tokens',
			'meets_minimum'
		],
		rows,
		provenance: provenanceOf(sliced.meta, 'lexical/collocates_sliced.json'),
		filters: [`facet: ${view.kind}`, `compared: ${view.a} against ${view.b}`],
		scope:
			`every member of every facet, including those under the ` +
			`${sliced.minimum_speeches}-speech minimum that the figure refuses to draw`
	};
}

/** All keyness readings — matched, dispersed, and unmatched — in one download. */
export function keynessExport(keyness: Keyness, view: { comparison: KeynessView }): ExportRequest {
	const rows: (string | number | boolean | null)[][] = [];
	const readings: [string, typeof keyness.keywords | undefined][] = [
		['matched', keyness.keywords],
		['dispersed', keyness.keywords_dispersed],
		['unmatched', keyness.keywords_unmatched]
	];
	for (const [reading, words] of readings) {
		for (const word of words ?? []) {
			rows.push([
				reading,
				word.word,
				word.target,
				word.reference,
				word.g2,
				word.lrc ?? null,
				word.log_ratio,
				word.node ?? null,
				word.documents,
				word.meetings,
				word.dp
			]);
		}
	}
	return {
		title: 'Compared with a like-for-like speech',
		columns: [
			'reading',
			'word',
			'target',
			'reference',
			'g2',
			'lrc',
			'log_ratio',
			'node',
			'documents',
			'meetings',
			'dp'
		],
		rows,
		provenance: provenanceOf(keyness.meta, 'lexical/keyness.json'),
		filters: [
			`comparison: ${view.comparison}`,
			`matched on: ${keyness.matched_on}`,
			`seed: ${keyness.seed}`,
			`coverage: ${percent(keyness.coverage)}`
		],
		scope:
			'all published comparisons: like-for-like token keyness, speech-level dispersed keyness, and whole corpus'
	};
}

/** Whole-corpus and per-period edges, plus the edges the lexicon nests. */
export function networkExport(network: Network): ExportRequest {
	const rows: (string | number | boolean | null)[][] = [];
	for (const edge of network.edges) {
		rows.push(['all', edge.source, edge.target, edge.speeches, edge.pmi, edge.npmi, false]);
	}
	for (const [key, block] of Object.entries(network.by_period)) {
		for (const edge of block.edges) {
			rows.push([key, edge.source, edge.target, edge.speeches, edge.pmi, edge.npmi, false]);
		}
	}
	// A suppressed edge is published as endpoints only — the artefact drops its
	// statistics rather than shipping a number nothing may draw. Blank, not zero.
	for (const edge of network.suppressed_nested_edges ?? []) {
		rows.push(['all', edge.source, edge.target, null, null, null, true]);
	}
	return {
		title: 'Which terms travel together',
		columns: ['period', 'source', 'target', 'speeches', 'pmi', 'npmi', 'suppressed_as_nested'],
		rows,
		provenance: provenanceOf(network.meta, 'lexical/network.json'),
		filters: [`minimum: ${network.min_speeches} speeches`],
		scope:
			'whole-corpus and per-period edges, plus the nested edges the figure suppresses, ' +
			'flagged rather than omitted'
	};
}

/** Every frame in every slice of every facet, with the counts behind each. */
export function frameExport(
	frames: NodeFrames,
	view: { facet: string; member: string }
): ExportRequest {
	const rows: (string | number | boolean | null)[][] = [];
	for (const row of frames.totals.frames) {
		rows.push([
			'whole corpus',
			'',
			frames.occurrences,
			row.frame,
			row.occurrences,
			row.share,
			row.share_low,
			row.share_high,
			row.matched ?? null,
			true
		]);
	}
	for (const [facet, slices] of Object.entries(frames.slices)) {
		for (const slice of slices) {
			for (const row of slice.frames) {
				rows.push([
					facet,
					slice.member,
					slice.occurrences,
					row.frame,
					row.occurrences,
					row.share,
					row.share_low,
					row.share_high,
					null,
					slice.sufficient
				]);
			}
		}
	}
	return {
		title: 'What the word is doing',
		columns: [
			'facet',
			'member',
			'member_occurrences',
			'frame',
			'occurrences',
			'share',
			'share_low',
			'share_high',
			'matched_before_precedence',
			'sufficient'
		],
		rows,
		provenance: provenanceOf(frames.meta, 'frames/frames.json'),
		filters: [`facet: ${facetLabel(view.facet)}`, `member: ${view.member}`],
		scope: 'every frame in every slice of every facet, the withheld ones included'
	};
}
