<script lang="ts">
	/**
	 * Whose reading this page is, before any figure.
	 *
	 * The status, one sentence on how far the models agree, and the switch
	 * between them. The statistics behind that sentence are after the plates:
	 * they used to stand here, and the first figure began 3,400 pixels down
	 * (review of 21 December 2026, C4).
	 */
	import { count, percent } from '#lib/format.js';
	import type { Usage } from '#lib/types.js';
	import { consensusSummary, goldProgress, listOf } from '#lib/usage.js';
	import ModelSwitch from './ModelSwitch.svelte';

	interface Props {
		data: Usage;
		run: string;
		onpick: (run: string) => void;
		loading: boolean;
		failure: string | null;
		onretry: () => void;
		/** A run the address asked for that is not published, or `''`. */
		unknown: string;
	}

	let { data, run, onpick, loading, failure, onretry, unknown }: Props = $props();

	const model = $derived(data.model);
	const gold = $derived(goldProgress(data));
	const consensus = $derived(consensusSummary(data));
	const names = $derived(data.runs.map((entry) => entry.label));
	const missing = $derived(model.occurrences_total - model.occurrences_annotated);
	const asked = $derived(
		data.runs.find((entry) => (run ? entry.run_id === run : entry.default))?.label ?? ''
	);
</script>

<section class="status" aria-labelledby="status-heading">
	<h2 class="label marked" id="status-heading">Experimental: labels written by language models</h2>
	<p class="prose-block">
		{#if names.length > 1}
			{listOf(names)} read the same mentions with the same instructions. None of them is the reference.
		{:else}
			{names[0]} read the mentions.
		{/if}
		{#if gold.state === 'not_started'}
			<strong>No person has checked the labels yet</strong>, so use them to find passages, not as
			findings.
		{:else if gold.state === 'in_progress'}
			<strong>Human checking has started</strong>: {count(gold.coded)} of {count(gold.sampleSize)} sampled
			mentions are coded.
		{:else}
			A human-coded sample shows <a href="#human-reference">how accurate each model is</a>.
		{/if}
		{#if consensus}
			The models give identical labels on every field for {count(consensus.unanimous)} of {count(
				consensus.overlap
			)} mentions ({percent(consensus.unanimousShare)}). See
			<a href="#model-agreement">how they compare</a> and
			<a href="#the-contested-passages">the passages they read differently</a>.
		{/if}
	</p>
	<p class="prose-block">
		A <em>referent</em> is the case or concept a mention concerns; the <em>speaker position</em> is how
		the passage presents the claim. Word counts elsewhere on this site do not depend on these labels.
	</p>

	<ModelSwitch runs={data.runs} {run} {onpick} />
	<p class="showing" aria-live="polite">
		{#if loading}
			Loading the labels of {asked}…
		{:else if failure}
			<span class="error">The labels of {asked} could not be loaded: {failure}</span>
			<button type="button" class="ghost" onclick={onretry}>Try again</button>
		{:else}
			Every figure and download on this page shows <strong>{model.label}</strong>
			(<code>{model.run_id}</code>).
			{#if model.hosted}
				It was run through its maker's service, so the run cannot be repeated exactly.
			{/if}
			<a href="#run-details">How this run was made</a>
		{/if}
	</p>
	{#if unknown}
		<p class="quiet">
			The address asks for the run <code>{unknown}</code>, which is not published here.
		</p>
	{/if}
	{#if model.occurrences_annotated > 0 && missing > 0}
		<p class="quiet">
			{count(missing)} of {count(model.occurrences_total)} mentions have no label from {model.label},
			so no figure here counts them.
		</p>
	{/if}
</section>

<style>
	.status {
		margin: 0 0 var(--sp-6);
		padding-top: var(--sp-3);
		border-top: var(--heavy) solid var(--ink);
	}

	h2.label {
		font-family: var(--sans);
		font-size: var(--step--1);
		margin: 0 0 var(--sp-2);
	}

	.showing {
		max-width: var(--measure-notes);
		margin: var(--sp-2) 0 0;
		font-family: var(--sans);
		font-size: var(--step--1);
		color: var(--ink-2);
	}

	.showing strong {
		color: var(--ink);
	}

	code {
		font-family: var(--mono);
		font-size: var(--step--2);
		overflow-wrap: anywhere;
	}
</style>
