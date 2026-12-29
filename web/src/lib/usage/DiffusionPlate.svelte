<script lang="ts">
	/**
	 * Plate: when each delegation first said it, first asserted it, first refused
	 * it, for one case at a time. The case is the page's one referent, so a column
	 * heading of the matrix and this figure's picker are the same control.
	 */
	import { resolve } from '$app/paths';
	import DiffusionChart from '#lib/DiffusionChart.svelte';
	import Figure from '#lib/Figure.svelte';
	import ScrollRegion from '#lib/ScrollRegion.svelte';
	import { provenanceOf } from '#lib/export.js';
	import type { ExportRequest } from '#lib/export.js';
	import { count, decimal, isoDate, percent, shortCountry } from '#lib/format.js';
	import type { KwicLine, Usage } from '#lib/types.js';
	import {
		DIFFUSION_COLUMNS,
		DIFFUSION_RELIABILITY,
		diffusionChronology,
		diffusionExportRows,
		diffusionPlan,
		runFile,
		runParam
	} from '#lib/usage.js';
	import type { DiffusionPoint, DiffusionSeries, DiffusionZoom, UsageState } from '#lib/usage.js';

	interface Props {
		data: Usage;
		status: string | null;
		state: UsageState;
		/** Whatever concordance lines are in hand: they only add a link to each row. */
		lines: readonly KwicLine[];
		onreferent: (referent: string) => void;
	}

	let { data, status, state: view, lines, onreferent }: Props = $props();

	let zoom = $state<DiffusionZoom>('case');
	const diffusion = $derived(diffusionPlan(data, view, zoom));
	const chronology = $derived(diffusionChronology(diffusion, lines, runParam(data)));

	const stepLabel = (point: DiffusionPoint, series: DiffusionSeries) =>
		`${shortCountry(point.actor)}, ${isoDate(point.date)}: ${series.label.toLowerCase()}. ` +
		`${count(point.value)} of ${count(series.total)} delegations by then. ` +
		`Position: ${point.positionLabel.toLowerCase()}.`;

	const diffusionDescription = $derived(
		`Cumulative delegations for ${diffusion.label}, ${isoDate(diffusion.span.from)} to ` +
			`${isoDate(diffusion.span.to)}: ` +
			diffusion.drawn
				.map((series) => `${series.label.toLowerCase()}, ${count(series.total)}`)
				.join('; ') +
			'. Every step is listed in the chronology below the figure.'
	);

	function diffusionTable(): ExportRequest {
		const events = data.diffusion.referents.reduce(
			(total, entry) => total + entry.events.length,
			0
		);
		return {
			title: 'When each delegation first said it',
			columns: DIFFUSION_COLUMNS,
			rows: diffusionExportRows(data),
			provenance: provenanceOf(data.meta, runFile(data, 'usage')),
			status,
			filters: [
				`on screen: ${diffusion.label}`,
				`milestones: first placed use, first assertion, first refusal of the word`,
				`labels: ${data.model.id}, run ${data.model.run_id}`
			],
			scope:
				`every first the run recorded — ${count(events)} events over ` +
				`${count(data.diffusion.referents.length)} referents, not the one referent the ` +
				`figure is showing and not only the curves it drew`
		};
	}
</script>

{#snippet referentPicker()}
	<label>
		Case or concept
		<select value={diffusion.referent} onchange={(event) => onreferent(event.currentTarget.value)}>
			{#each diffusion.options as option (option.id)}
				<option value={option.id}>
					{option.label} &mdash; {option.events
						? `${count(option.delegations)} ${option.delegations === 1 ? 'delegation' : 'delegations'}`
						: 'nothing recorded'}
				</option>
			{/each}
		</select>
	</label>
	<div class="axis-control">
		<span class="label" id="diffusion-axis">Time axis</span>
		<div class="segmented" role="group" aria-labelledby="diffusion-axis">
			<button type="button" aria-pressed={zoom === 'case'} onclick={() => (zoom = 'case')}>
				From first mention
			</button>
			<button type="button" aria-pressed={zoom === 'record'} onclick={() => (zoom = 'record')}>
				Full record
			</button>
		</div>
	</div>
{/snippet}

<Figure
	title="When each delegation first said it"
	question="When did each delegation first place the word on this genocide, first assert it, and first refuse it?"
	source="15_usage.py → usage/usage.json"
	note="Height is a count of delegations, not of occurrences: each is counted once, on the day it first crossed that line."
	controls={diffusion.options.length ? referentPicker : undefined}
	download={{
		name: ['unsc', 'usage', 'diffusion', data.model.run_id],
		table: diffusionTable
	}}
>
	{#snippet reading()}
		<p>
			The solid red curve counts affiliations with an assertion recorded by that date; the dashed
			curve counts those with a rejection. The faint line, where different, counts any mention of
			the case. Each affiliation enters each curve once, at its first recorded occurrence. The table
			lists those first mentions.
		</p>
	{/snippet}
	{#snippet caveat()}
		<p>
			These are first occurrences within this corpus, as classified by the model. An absent
			affiliation may not have spoken about the case. The curves do not track subsequent changes of
			position or establish when a state adopted a policy. Model disagreement can make a case
			unavailable.
		</p>
	{/snippet}
	{#snippet more()}
		<p>
			Switch the time axis between this case's own span and the full record; the vertical scale
			adjusts to each case's counts. Changing membership and speaking opportunities can affect the
			curves. An affiliation can appear in both assertion and rejection curves, and stays counted
			after its first mention.
		</p>
		<p>
			Where several models are published, a case is drawn only if this model and every other place
			it on the same occurrences well enough: an F1 of at least 0.8 with each. Below that, the first
			recorded date depends too much on which model was asked. F1 measures agreement between models,
			not accuracy.
		</p>
	{/snippet}

	{#if diffusion.refusal === 'no-diffusion'}
		<p class="refusal">
			No first mentions are available in this data release. Use the matrix and quotations above to
			inspect any available classifications.
		</p>
	{:else if diffusion.refusal === 'no-events'}
		<p class="refusal">
			The chronology carries no first this figure can draw for
			<strong>{diffusion.label}</strong>. Pick another referent above.
		</p>
	{:else if diffusion.refusal === 'unstable-referent'}
		<p class="refusal">
			<strong>First-mention dates are withheld for {diffusion.label}.</strong>
			{#if diffusion.reliability === null || diffusion.reliability === undefined}
				The models place it too rarely to measure how well they agree on it.
			{:else}
				The lowest agreement with another model is an F1 of {decimal(diffusion.reliability)}, below
				the required {decimal(DIFFUSION_RELIABILITY)}.
			{/if}
			Different assignments can change the earliest date. Counts remain available in the matrix. Select
			another case to view its chronology.
		</p>
	{:else}
		<DiffusionChart plan={diffusion} label={stepLabel} description={diffusionDescription} />

		<p class="disclosure">
			{data.model.label} assigns mentions of {diffusion.label} to {count(diffusion.totals.mention)} affiliations.
			Of these, {count(diffusion.totals.asserts)} have an assertion and {count(
				diffusion.totals.rejects
			)} a rejection. An affiliation can appear in both curves if different passages receive those labels.
			{#if diffusion.exposed}
				{count(diffusion.exposed)} affiliations spoke in at least one meeting where {diffusion.label}
				was named ({percent(diffusion.totals.mention / diffusion.exposed)} placed the word on it); read
				the curves against that number, not against every state.
			{/if}
		</p>

		<ScrollRegion label="Chronology of firsts" tall>
			<table class="plain chronology">
				<caption class="sr-only">
					Every first the curves are made of, for {diffusion.label}, oldest first
				</caption>
				<thead>
					<tr>
						<th scope="col">Date</th>
						<th scope="col">Delegation</th>
						<th scope="col">Milestone</th>
						<th scope="col">Position</th>
						<th scope="col" class="num">Cumulative count</th>
						<th scope="col">Occurrence</th>
					</tr>
				</thead>
				<tbody>
					{#each chronology as row (`${row.milestone}:${row.id}`)}
						<tr>
							<td class="when">{isoDate(row.date)}</td>
							<th scope="row">{shortCountry(row.actor)}</th>
							<td>
								<span class="milestone" data-milestone={row.milestone}>{row.milestoneLabel}</span>
							</td>
							<td>
								<span class="position-label" data-position={row.speaker_position}>
									{row.positionLabel}
								</span>
							</td>
							<td class="num">{count(row.ordinal)}</td>
							<td class="where">
								<a
									href="{resolve('/reader/[meeting]', { meeting: row.reader.meeting })}?{row.reader
										.query}"
								>
									<code>{row.id}</code>
								</a>
								{#if row.concordance}
									<a href="{resolve('/concordance')}?{row.concordance.query}">concordance</a>
								{/if}
							</td>
						</tr>
					{/each}
				</tbody>
			</table>
		</ScrollRegion>
	{/if}
</Figure>

<style>
	/* Wide enough for its own content and no wider: the identifiers are long, and
	   a table squeezed into the column would set every label three words to a
	   line. The scroll region around it is where that width goes. */
	.chronology {
		width: auto;
		min-width: 100%;
	}

	.chronology th,
	.chronology td {
		padding: var(--sp-1) var(--sp-3) var(--sp-1) 0;
		vertical-align: baseline;
		border-bottom: var(--hair) solid var(--rule);
	}

	/* Set quietly: a position shouted on every row of a hundred is noise. */
	.chronology .position-label {
		font-size: var(--step--2);
		font-weight: 400;
		color: var(--ink-2);
		white-space: nowrap;
	}

	.when {
		font-family: var(--sans);
		font-size: var(--step--2);
		font-variant-numeric: tabular-nums lining-nums;
		color: var(--ink-2);
		white-space: nowrap;
	}

	/* The same gesture the speaker_position carries: a rule under the word in the colour
	   its curve is drawn in, so the table and the figure name the same thing the
	   same way. Ink carries the reading; the hue carries the category. */
	.milestone {
		font-family: var(--sans);
		font-size: var(--step--2);
		color: var(--ink-2);
		white-space: nowrap;
		padding-bottom: 0.15em;
		box-shadow: inset 0 -2px 0 var(--rule-strong);
	}

	.milestone[data-milestone='asserts'] {
		box-shadow: inset 0 -2px 0 var(--state-bad);
	}

	.axis-control {
		display: inline-flex;
		align-items: center;
		gap: var(--sp-2);
	}

	.axis-control .label {
		display: inline;
	}

	.milestone[data-milestone='rejects'] {
		box-shadow: inset 0 -2px 0 var(--ink);
	}

	.milestone[data-milestone='mention'] {
		box-shadow: inset 0 -2px 0 var(--ink-3);
	}

	/* Inline rather than a flex row: a table cell that becomes a flex container
	   leaves the table's own layout, and the column stops lining up with its
	   heading. */
	.where {
		font-family: var(--sans);
		font-size: var(--step--2);
	}

	.where a + a {
		margin-left: var(--sp-3);
	}

	/* The identifier is a citation and is never broken across lines: a table that
	   wrapped it would set every row four lines tall to save a column the scroll
	   region is there to give it. */
	.where code {
		font-family: var(--mono);
		font-size: var(--step--2);
		white-space: nowrap;
	}
</style>
