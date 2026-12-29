<script lang="ts">
	/**
	 * How far the published models agree: all of them at once, then each pair.
	 *
	 * The three limits come before the numbers, because each of them is a reason
	 * a high number says less than it seems to (review of 21 December 2026, B4).
	 */
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import Icon from '#lib/Icon.svelte';
	import ScrollRegion from '#lib/ScrollRegion.svelte';
	import { count, percent } from '#lib/format.js';
	import type { Usage } from '#lib/types.js';
	import { consensusSummary, listOf, pairAgreements, retestNotes } from '#lib/usage.js';
	import FieldTable from './FieldTable.svelte';

	let { data }: { data: Usage } = $props();

	const consensus = $derived(consensusSummary(data));
	const pairs = $derived(pairAgreements(data));
	const retests = $derived(retestNotes(data));
	const hosted = $derived(data.runs.filter((run) => run.hosted).map((run) => run.label));
	const own = $derived(data.runs.filter((run) => !run.hosted).map((run) => run.label));
	/** The function `other`, whose agreement is the lowest of any label. */
	const residual = $derived(
		pairs.flatMap((pair) =>
			pair.functions
				.filter((row) => row.label === 'other')
				.map((row) => ({ pair: `${pair.left} and ${pair.right}`, kappa: row.kappaText }))
		)
	);
	const never = $derived(
		data.runs
			.filter((run) => !data.agreement.retest.some((row) => row.run_id === run.run_id))
			.map((run) => run.label)
	);
</script>

{#if pairs.length}
	<section class="part side-head" id="model-agreement" aria-labelledby="agreement-heading">
		<div>
			<h2 id="agreement-heading">How the models compare</h2>
			<p class="quiet">
				Agreement shows how stable a label is when another model reads the same passage. It does not
				show that the label is right. Three limits apply to every number here.
			</p>
			<ul class="limits">
				<li>The models read the same instructions, so they can share a mistake those cause.</li>
				{#if hosted.length}
					<li>
						{listOf(hosted)} ran through a hosted service with no fixed version, so that run cannot be
						repeated exactly.
						{#if own.length}{listOf(own)} ran on fixed weights.{/if}
					</li>
				{/if}
				{#if residual.length}
					<li>
						The function <em>other</em> is not a usable category. Its kappa is {listOf(
							residual.map((row) => `${row.kappa} (${row.pair})`)
						)}.
					</li>
				{/if}
			</ul>
		</div>
		<div>
			{#if consensus && consensus.models.length > 2}
				<h3 class="first">All {consensus.models.length} models</h3>
				<p class="quiet">
					Over the {count(consensus.overlap)} mentions that {listOf(consensus.models)} all labelled, they
					agree on every field for {count(consensus.unanimous)} ({percent(
						consensus.unanimousShare
					)}). They give exactly the same set of functions for {count(consensus.functionUnanimous)}
					({consensus.functionShareText}).
				</p>
				<ScrollRegion label="Agreement of all models by field">
					<table class="plain">
						<caption class="sr-only">Agreement of all models by field</caption>
						<thead>
							<tr>
								<th scope="col">Field</th>
								<th scope="col" class="num">All agree</th>
								<th scope="col" class="num">Share</th>
								<th scope="col" class="num">Most agree</th>
								<th scope="col" class="num">No majority</th>
								<th scope="col" class="num">Fleiss's κ</th>
							</tr>
						</thead>
						<tbody>
							{#each consensus.fields as row (row.field)}
								<tr>
									<th scope="row">{row.label}</th>
									<td class="num">{count(row.unanimous)}</td>
									<td class="num">{row.unanimousShareText}</td>
									<td class="num">{count(row.majority)}</td>
									<td class="num">{count(row.noMajority)}</td>
									<td class="num">{row.fleissKappaText}</td>
								</tr>
							{/each}
						</tbody>
					</table>
				</ScrollRegion>
			{/if}

			{#each pairs as pair (pair.id)}
				<h3>{pair.left} and {pair.right}</h3>
				<p class="quiet">
					They differ on at least one field for {count(pair.contestedAny)} of {count(pair.overlap)} mentions
					{#if pair.contestedShare !== null}({percent(pair.contestedShare)}){/if}.
				</p>
				<FieldTable fields={pair.fields} label="Agreement between {pair.left} and {pair.right}" />
				<details class="data-table">
					<summary>
						<Icon icon={ChevronRight} />Rhetorical functions, {pair.left} and {pair.right}
					</summary>
					<p class="quiet">
						A passage can have several functions. The two sets overlap by {pair.jaccardText} on average
						(Jaccard similarity; 1 means identical), and Krippendorff's α, which corrects for chance,
						is {pair.alphaText}. The sets differ for {count(pair.functionContested)} mentions.
					</p>
					<ScrollRegion label="Agreement per function, {pair.left} and {pair.right}">
						<table class="plain">
							<thead>
								<tr>
									<th scope="col">Function</th>
									<th scope="col" class="num">{pair.left}</th>
									<th scope="col" class="num">{pair.right}</th>
									<th scope="col" class="num">Agreement</th>
									<th scope="col" class="num">Kappa</th>
								</tr>
							</thead>
							<tbody>
								{#each pair.functions as row (row.label)}
									<tr>
										<th scope="row">{row.label}</th>
										<td class="num">{count(row.left)}</td>
										<td class="num">{count(row.right)}</td>
										<td class="num">{row.observedText}</td>
										<td class="num">{row.kappaText}</td>
									</tr>
								{/each}
							</tbody>
						</table>
					</ScrollRegion>
				</details>
			{/each}

			<h3>Reading these tables</h3>
			<p class="quiet">
				Agreement is the share of identical labels. Kappa corrects it for the agreement each model's
				label counts would give by chance, and is left out where one label covers more than 99% of a
				model's answers. PABAK corrects as if every label were equally likely. Fleiss's κ extends
				chance-adjusted agreement across three or more models together.
			</p>

			<h3>The same model, asked twice</h3>
			{#each retests as retest (retest.model)}
				{#if retest.sufficient}
					<p class="quiet">
						{retest.model} was asked again about {count(retest.askedAgain)} mentions and gave identical
						labels for {count(retest.identical)}.
					</p>
					<FieldTable fields={retest.fields} label="Agreement of {retest.model} with itself" />
				{:else}
					<p class="quiet">
						{retest.model} was asked again about only {count(retest.askedAgain)} mentions, below the {count(
							retest.minimum
						)} needed for a rate. The other {count(retest.carried)} shared labels were copied from the
						earlier run.
					</p>
				{/if}
			{/each}
			{#if never.length}
				<p class="quiet">{listOf(never)} {never.length === 1 ? 'was' : 'were'} asked once.</p>
			{/if}
			{#if !retests.some((retest) => retest.sufficient)}
				<p class="quiet">
					So it is not known how much of the difference between models is one model varying from
					itself.
				</p>
			{/if}
		</div>
	</section>
{/if}

<style>
	.limits {
		max-width: var(--measure-notes);
		margin: var(--sp-3) 0 0;
		padding-left: var(--sp-4);
		font-family: var(--sans);
		font-size: var(--step--1);
		color: var(--ink-2);
	}

	.limits li + li {
		margin-top: var(--sp-2);
	}

	.first {
		margin-top: 0;
	}
</style>
