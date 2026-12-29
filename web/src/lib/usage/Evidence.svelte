<script lang="ts">
	/** The passages behind the selected cell, row or column, under the figure that sent the reader here. */
	import ArrowRight from '@lucide/svelte/icons/arrow-right';
	import { resolve } from '$app/paths';
	import Icon from '#lib/Icon.svelte';
	import { count, isoDate, shortCountry, termLabel } from '#lib/format.js';
	import { segments } from '#lib/highlight.js';
	import type { KwicLine, Usage, UsageOccurrence } from '#lib/types.js';
	import { USAGE_TERM, drillDown, referentNames } from '#lib/usage.js';
	import Readings from './Readings.svelte';

	interface Props {
		data: Usage;
		actor: string;
		referent: string;
		/** Only the passages another model read differently. */
		contested: boolean;
		occurrences: readonly UsageOccurrence[] | null;
		lines: readonly KwicLine[];
		failure: string | null;
		onretry: () => void;
	}

	let {
		data,
		actor,
		referent,
		contested = $bindable(),
		occurrences,
		lines,
		failure,
		onretry
	}: Props = $props();

	/** A new selection starts again at twenty; "Show more" widens it. */
	let shown = $derived.by(() => {
		void [actor, referent, contested, data];
		return 20;
	});

	const names = $derived(referentNames(data.referents));
	const referentLabel = (id: string) => names.get(id) ?? termLabel(id);
	const selected = $derived(Boolean(actor || referent));
	const all = $derived(drillDown(data, occurrences ?? [], lines, actor, referent));
	const disputed = $derived(all.rows.filter((row) => row.contested.length > 0));
	const evidence = $derived(contested ? disputed : all.rows);
</script>

<section class="part" aria-labelledby="evidence-heading">
	<h2 id="evidence-heading">
		{#if actor && referent}
			{shortCountry(actor)} on {referentLabel(referent)}
		{:else if actor}
			{shortCountry(actor)}
		{:else if referent}
			{referentLabel(referent)}
		{:else}
			The occurrences behind a cell
		{/if}
	</h2>

	{#if !selected}
		<p class="quiet">
			Select a cell, delegation or case above. The occurrences behind it are listed here, each with
			its sentence and a link to the speech.
		</p>
	{:else if failure}
		<p class="error">{failure}</p>
		<button type="button" class="ghost" onclick={onretry}>Try again</button>
	{:else if !occurrences}
		<p class="quiet">Loading the labels and the concordance for {USAGE_TERM}…</p>
	{:else}
		{#if data.agreement.state === 'computed'}
			<p class="filter">
				<label>
					<input type="checkbox" bind:checked={contested} />
					Model disagreements only ({count(disputed.length)} of {count(all.rows.length)})
				</label>
				<span class="quiet">
					Passages another model read differently from {data.model.label}. A disagreement marks a
					passage to review; it does not say which reading is right.
				</span>
			</p>
		{/if}
		{#if evidence.length === 0 && contested}
			<p class="quiet">
				The models agree on every occurrence listed here. Clear the filter above to read all {count(
					all.rows.length
				)} of them.
			</p>
		{:else if evidence.length === 0}
			<p class="quiet">No counted occurrence carries that pairing.</p>
		{:else}
			<p class="quiet">
				{count(evidence.length)}
				{evidence.length === 1 ? 'occurrence' : 'occurrences'}{#if contested}, of {count(
						all.rows.length
					)} behind this pairing{/if}, oldest first. The labels come from {data.model.label}; the
				sentence is quoted verbatim from the record.
				{#if all.uncounted}
					{count(all.uncounted)} more {all.uncounted === 1 ? 'is' : 'are'} left out here and in the counts:
					the model did not assign {all.uncounted === 1 ? 'it' : 'them'} to a case, or its quotation was
					not found in the speech.
				{/if}
			</p>
			<ol class="quotations">
				{#each evidence.slice(0, shown) as row (row.id)}
					<li>
						<p class="line">
							<span class="symbol">{row.spv}</span>
							<span class="who">{shortCountry(row.country)}</span>
							<span class="when">{isoDate(row.date)}</span>
						</p>
						<blockquote>
							{#each segments(row.sentence, row.keyword) as part, i (i)}{#if part.hit}<mark>
										{part.text}
									</mark>{:else}{part.text}{/if}{/each}
						</blockquote>
						<div class="analysis">
							<p class="labels">
								<span class="position-label" data-position={row.speaker_position}>
									{row.positionLabel}
								</span>
								{#if row.caseLabel}<span class="fn">{row.caseLabel}</span>{/if}
								{#each row.functions as name (name)}<span class="fn">{termLabel(name)}</span>{/each}
								{#if !referent}<span class="fn">{referentLabel(row.referent)}</span>{/if}
							</p>
							{#if row.contested.length}
								<div class="disputed">
									<span class="label marked">The models read this differently</span>
									<Readings fields={row.contested} shown={data.model.label} />
								</div>
							{/if}
							{#if row.schemaFields.length}
								<dl class="schema-fields">
									{#each row.schemaFields as field (field.label)}
										<!-- The rationale is a sentence or two where the others are a word:
								     it runs under its label, across both columns. -->
										<dt class={{ prose: field.label === 'Rationale' }}>{field.label}</dt>
										<dd class={{ prose: field.label === 'Rationale' }}>{field.value}</dd>
									{/each}
								</dl>
							{/if}
							{#if row.quoteDiffers}
								<p class="span">
									<span class="label">Quotation used by the model</span>
									&ldquo;{row.evidenceQuote}&rdquo;
								</p>
							{/if}
						</div>
						<p class="actions">
							<a
								class="button"
								href="{resolve('/reader/[meeting]', { meeting: row.reader.meeting })}?{row.reader
									.query}"
							>
								Read the whole speech<Icon icon={ArrowRight} />
							</a>
							<a href="{resolve('/concordance')}?{row.concordance.query}">See in concordance</a>
							<code class="id">{row.id}</code>
						</p>
					</li>
				{/each}
			</ol>
			{#if shown < evidence.length}
				<button type="button" class="ghost more" onclick={() => (shown += 40)}>
					Show {count(Math.min(40, evidence.length - shown))} more
				</button>
			{/if}
		{/if}
	{/if}
</section>

<style>
	.quotations {
		list-style: none;
		margin: var(--sp-4) 0 0;
		padding: 0;
	}

	.quotations li {
		padding: var(--sp-4) 0;
		border-top: var(--hair) solid var(--rule);
	}

	/* The quotation and the model's reading of it, side by side: the record on
	   the left with the way into it, the analysis on the right. The source order
	   is the reading order, and it is what a narrow window stacks. */
	@media (min-width: 64rem) {
		.quotations li {
			display: grid;
			grid-template-columns: minmax(0, 7fr) minmax(0, 5fr);
			grid-template-rows: auto auto 1fr;
			column-gap: var(--sp-7);
			align-items: start;
		}

		.quotations .line {
			grid-column: 1 / -1;
		}

		.quotations .analysis {
			grid-column: 2;
			grid-row: 2 / span 2;
		}
	}

	.line {
		display: flex;
		flex-wrap: wrap;
		gap: var(--sp-1) var(--sp-3);
		margin: 0 0 var(--sp-2);
		font-family: var(--sans);
		font-size: var(--step--1);
		color: var(--ink-3);
	}

	.line .who {
		color: var(--ink-2);
	}

	/* One hairline of ink on the leading edge: the quotation is the record
	   speaking, and the rule is the only thing that says so. */
	blockquote {
		margin: 0 0 var(--sp-3);
		padding-left: var(--sp-3);
		border-left: var(--hair) solid var(--ink);
		font-family: var(--sans);
		font-size: var(--step-0);
		line-height: 1.55;
	}

	.labels {
		display: flex;
		flex-wrap: wrap;
		align-items: baseline;
		gap: var(--sp-2) var(--sp-3);
		margin: 0 0 var(--sp-2);
		font-family: var(--sans);
		font-size: var(--step--2);
	}

	.fn {
		color: var(--ink-3);
	}

	.disputed {
		margin: 0 0 var(--sp-3);
		padding-top: var(--sp-2);
		border-top: var(--hair) solid var(--rule);
	}

	.disputed .label {
		margin-bottom: var(--sp-2);
	}

	.filter {
		display: flex;
		flex-wrap: wrap;
		align-items: baseline;
		gap: var(--sp-1) var(--sp-3);
		margin: 0 0 var(--sp-4);
		font-family: var(--sans);
		font-size: var(--step--1);
	}

	.filter label {
		display: inline-flex;
		align-items: center;
		gap: var(--sp-2);
		color: var(--ink);
		cursor: pointer;
	}

	.filter .quiet {
		flex-basis: 100%;
		max-width: none;
		margin: 0;
	}
	.schema-fields {
		display: grid;
		grid-template-columns: auto 1fr;
		gap: var(--sp-1) var(--sp-2);
		margin: 0 0 var(--sp-3);
		font-family: var(--sans);
		font-size: var(--step--1);
		color: var(--ink-2);
	}

	.schema-fields dt {
		color: var(--ink-3);
	}

	.schema-fields dd {
		margin: 0;
	}

	.schema-fields .prose {
		grid-column: 1 / -1;
	}

	.span {
		margin: 0 0 var(--sp-3);
		font-family: var(--sans);
		font-size: var(--step--1);
		color: var(--ink-2);
	}

	.span .label {
		display: block;
		margin-bottom: var(--sp-1);
	}

	.actions {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--sp-4);
		margin: 0;
		font-family: var(--sans);
		font-size: var(--step--1);
	}

	/* A link that acts as a control, so it is built as one: an ink hairline at
	   the chip height, and never an accent border. */
	.button {
		display: inline-flex;
		align-items: center;
		gap: 0.4em;
		min-height: 2rem;
		padding: 0 var(--sp-3);
		border: var(--hair) solid var(--ink);
		color: var(--ink);
		text-decoration: none;
	}

	.button:hover {
		background: var(--paper-sunk);
		color: var(--ink);
	}

	.id {
		font-family: var(--mono);
		font-size: var(--step--2);
		color: var(--ink-3);
	}

	.more {
		display: flex;
		margin: var(--sp-4) auto 0;
		padding: 0 var(--sp-5);
	}
</style>
