<script lang="ts">
	/**
	 * Plate: the passages the models read differently, as a list to read.
	 *
	 * A list rather than a table. As a table its readings sat in columns of their
	 * own, off the side of a phone with no sign of them and cut off at 1440 pixels
	 * where two models differed (review of 21 December 2026, C5).
	 */
	import { resolve } from '$app/paths';
	import Figure from '#lib/Figure.svelte';
	import { provenanceOf } from '#lib/export.js';
	import type { ExportRequest } from '#lib/export.js';
	import { count, isoDate, shortCountry } from '#lib/format.js';
	import { onReached } from '#lib/reached.js';
	import type { KwicLine, Usage, UsageOccurrence } from '#lib/types.js';
	import {
		CONTESTED_COLUMNS,
		USAGE_TERM,
		contestedExportRows,
		contestedList,
		listOf,
		runFile
	} from '#lib/usage.js';
	import Readings from './Readings.svelte';

	interface Props {
		data: Usage;
		status: string | null;
		occurrences: readonly UsageOccurrence[] | null;
		lines: readonly KwicLine[];
		failure: string | null;
		onretry: () => void;
		/** Called once, when a reader comes near: the list needs two large files. */
		onnear: () => void;
	}

	let { data, status, occurrences, lines, failure, onretry, onnear }: Props = $props();

	let mark = $state<HTMLElement | null>(null);
	$effect(() => (mark ? onReached(mark, 800, onnear) : undefined));

	/** Ten at a time, and ten again whenever the model changes. */
	let shown = $derived.by(() => {
		void data;
		return 10;
	});

	const listing = $derived(contestedList(data, occurrences ?? [], lines));
	const others = $derived(
		listOf(data.runs.filter((run) => run.run_id !== data.model.run_id).map((run) => run.label))
	);

	function table(): ExportRequest {
		return {
			title: 'The contested passages',
			columns: CONTESTED_COLUMNS,
			rows: contestedExportRows(data, occurrences ?? [], lines),
			provenance: provenanceOf(data.meta, runFile(data, 'occurrences')),
			status,
			filters: [
				`shown on the page: ${data.model.label}, run ${data.model.run_id}`,
				`compared with: ${others}`,
				`compared over: ${data.contested.compared} occurrences`,
				`agreement between models shows how stable a label is, never whether it is right`
			],
			scope:
				`every occurrence another model read differently from ${data.model.label} — ` +
				`${count(data.contested.any)} of ${count(data.contested.compared)} — with one row for ` +
				`${data.model.label} and one for each model that differs; a model with no row agreed on ` +
				`every field or did not label the occurrence. Dates and delegations are null for the ` +
				`${count(listing.unquotable)} occurrences the concordance file has no line for`
		};
	}
</script>

<Figure
	title="The contested passages"
	question="Which passages did the models read differently, and how?"
	source="15_usage.py → usage/occurrences.json"
	note="One entry per mention, however many fields the models differ on."
	download={{ name: ['unsc', 'usage', 'contested', data.model.run_id], table }}
>
	{#snippet reading()}
		<p>
			Each entry is a mention that {others} read differently from {data.model.label}. For each
			disputed field, the reading of {data.model.label} comes first; the others are underlined, with the
			models that gave them. Mentions with more disputed fields come first. The identifier opens the speech.
		</p>
	{/snippet}
	{#snippet caveat()}
		<p>
			A disagreement marks a passage that can be read in more than one way. It does not show which
			model is wrong, and the models can agree on the same mistake. Only human coding can settle a
			reading.
		</p>
	{/snippet}

	<!-- Where the figure starts: reaching it fetches the two files it reads. -->
	<span bind:this={mark}></span>
	{#if failure}
		<p class="error">{failure}</p>
		<button type="button" class="ghost" onclick={onretry}>Try again</button>
	{:else if !occurrences}
		<p class="quiet">Loading the labels and the concordance for {USAGE_TERM}…</p>
	{:else if listing.refusal}
		<p class="refusal">
			The models gave the same labels to every one of the {count(listing.compared)} mentions compared.
			That shows the labels are stable, not that they are right.
		</p>
	{:else}
		<ol>
			{#each listing.rows.slice(0, shown) as row (row.id)}
				<li>
					<p class="where">
						<span class="who">{shortCountry(row.actor)}</span>
						<span>{isoDate(row.date)}</span>
						<a
							href="{resolve('/reader/[meeting]', { meeting: row.reader.meeting })}?{row.reader
								.query}"
						>
							<code>{row.id}</code>
						</a>
						<a href="{resolve('/concordance')}?{row.concordance.query}">concordance</a>
					</p>
					<div class="detail">
						{#if row.sentence}
							<blockquote class="snippet">{row.sentence}</blockquote>
						{/if}
						<Readings fields={row.contested} shown={data.model.label} />
						{#if row.cascades}
							<p class="cascade-note">
								The models disagree on whether this is a genuine use or refers to a specific case,
								which also affects their later labels.
							</p>
						{/if}
					</div>
				</li>
			{/each}
		</ol>
		{#if listing.rows.length > shown}
			<button type="button" class="ghost" onclick={() => (shown += 10)}> Show 10 more </button>
		{/if}
		<p class="disclosure">
			{count(Math.min(shown, listing.rows.length))} of {count(listing.contested)} contested mentions are
			shown, out of
			{count(listing.compared)} compared.
			{#if listing.hidden}
				This list stops at {count(listing.rows.length)}; the download has them all.
			{/if}
			{#if listing.unquotable}
				{count(listing.unquotable)}
				{listing.unquotable === 1 ? 'has' : 'have'} no line in the concordance, so
				{listing.unquotable === 1 ? 'it is' : 'they are'} in the download alone.
			{/if}
		</p>
	{/if}
</Figure>

<style>
	ol {
		list-style: none;
		margin: 0;
		padding: 0;
	}

	li {
		display: grid;
		gap: var(--sp-2) var(--sp-5);
		padding: var(--sp-3) 0;
		border-top: var(--hair) solid var(--rule);
	}

	@media (min-width: 48rem) {
		li {
			grid-template-columns: 14rem minmax(0, 1fr);
		}
	}

	.where {
		display: flex;
		flex-wrap: wrap;
		align-content: start;
		gap: 0 var(--sp-3);
		margin: 0;
		font-family: var(--sans);
		font-size: var(--step--1);
		font-variant-numeric: tabular-nums lining-nums;
		color: var(--ink-2);
	}

	.who {
		flex-basis: 100%;
		font-weight: 600;
		color: var(--ink);
	}

	code {
		font-family: var(--mono);
		font-size: var(--step--2);
	}

	.detail {
		min-width: 0;
	}

	.snippet {
		margin: 0 0 var(--sp-2);
		padding-left: var(--sp-3);
		border-left: 2px solid var(--rule-strong);
		font-family: var(--sans);
		font-size: var(--step--1);
		line-height: 1.5;
		color: var(--ink-2);
		max-width: var(--measure);
	}

	.cascade-note {
		margin: var(--sp-2) 0 0;
		font-family: var(--sans);
		font-size: var(--step--2);
		color: var(--ink-3);
	}
</style>
