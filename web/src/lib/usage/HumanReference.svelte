<script lang="ts">
	/** What people have coded, and how every published model does against it. */
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import Icon from '#lib/Icon.svelte';
	import ScrollRegion from '#lib/ScrollRegion.svelte';
	import { count, decimal, percent, termLabel } from '#lib/format.js';
	import type { Usage } from '#lib/types.js';
	import { goldProgress, modelNames, orDash, positionLabel } from '#lib/usage.js';

	let { data }: { data: Usage } = $props();

	const gold = $derived(goldProgress(data));
	const names = $derived(modelNames(data.runs));
	const scored = $derived(
		data.gold.model_scores
			.filter((score) => score.fields.length > 0)
			.map((score) => ({ ...score, model: names.get(score.run_id) ?? score.run_id }))
	);
</script>

<section class="part side-head" id="human-reference" aria-labelledby="human-heading">
	<h2 id="human-heading">Comparison with human coding</h2>
	<div>
		{#if !gold.hasAgreement && !gold.hasModelScores}
			<p class="quiet">
				{count(gold.coded)} of {count(gold.sampleSize)} sampled entries are coded, so there is nothing
				to compare yet. The sample covers {count(gold.uniqueOccurrences)} distinct mentions, and two readers
				are to code each one independently. Until then, no model's accuracy is known.
			</p>
		{:else}
			<p class="quiet">
				{count(gold.coded)} of {count(gold.sampleSize)} sampled entries have a human label,
				{count(gold.doubleCoded)} of them from both coders, with {count(gold.adjudicated)} adjudicated.
			</p>
			{#if gold.hasAgreement}
				<h3>Between the two coders</h3>
				<ScrollRegion label="Agreement between coders">
					<table class="plain">
						<thead>
							<tr>
								<th scope="col">Field</th>
								<th scope="col" class="num">Double-coded</th>
								<th scope="col" class="num">Agreement</th>
								<th scope="col" class="num">Kappa</th>
								<th scope="col" class="num">PABAK</th>
							</tr>
						</thead>
						<tbody>
							{#each data.gold.human_agreement as row (row.field)}
								<tr>
									<th scope="row">{termLabel(row.field)}</th>
									<td class="num">{count(row.n)}</td>
									<td class="num">{orDash(row.observed, percent)}</td>
									<td class="num">{orDash(row.kappa, decimal)}</td>
									<td class="num">{orDash(row.pabak, decimal)}</td>
								</tr>
							{/each}
						</tbody>
					</table>
				</ScrollRegion>
				<p class="quiet">
					A dash means kappa is unavailable, or left out because one category covers more than 99%
					of a coder's labels.
				</p>
			{/if}
			{#if scored.length}
				<p class="quiet">
					Every model is scored against the same human labels. <strong>Left out</strong> is the share
					of double-coded entries the two coders did not settle for that field, so the rest may be the
					easier passages. Macro F1 weighs equally the categories with at least twenty human examples;
					weighted F1 gives common categories more weight.
				</p>
			{/if}
			{#each scored as score (score.run_id)}
				<h3>{score.model} against the human labels</h3>
				<ScrollRegion label="{score.model} against the human labels">
					<table class="plain">
						<thead>
							<tr>
								<th scope="col">Field</th>
								<th scope="col" class="num">Entries</th>
								<th scope="col" class="num">Agreed</th>
								<th scope="col" class="num">Macro F1</th>
								<th scope="col" class="num">Weighted F1</th>
								<th scope="col" class="num">Left out</th>
								<th scope="col" class="num">Unclear</th>
							</tr>
						</thead>
						<tbody>
							{#each score.fields as row (row.field)}
								<tr>
									<th scope="row">{termLabel(row.field)}</th>
									<td class="num">{count(row.n)}</td>
									<td class="num">{percent(row.accuracy)}</td>
									<td class="num">{orDash(row.macro_f1, decimal)}</td>
									<td class="num">{orDash(row.weighted_f1, decimal)}</td>
									<td class="num">{orDash(row.excluded_share, percent)}</td>
									<td class="num">{percent(row.abstention_rate)}</td>
								</tr>
							{/each}
						</tbody>
					</table>
				</ScrollRegion>
				<details class="data-table">
					<summary><Icon icon={ChevronRight} />Scores for each category, {score.model}</summary>
					<ScrollRegion label="Scores for each category, {score.model}" tall>
						<table class="plain">
							<thead>
								<tr>
									<th scope="col">Field</th>
									<th scope="col">Category</th>
									<th scope="col" class="num">Human examples</th>
									<th scope="col" class="num">Given by the model</th>
									<th scope="col" class="num">Correct</th>
									<th scope="col" class="num">Precision</th>
									<th scope="col" class="num">Recall</th>
									<th scope="col" class="num">F1</th>
								</tr>
							</thead>
							<tbody>
								{#each score.fields as field (field.field)}
									{#each field.classes as row (row.label)}
										<tr class={{ withheld: !row.measurable }}>
											<th scope="row">{termLabel(field.field)}</th>
											<td>{positionLabel(row.label)}</td>
											<td class="num">{count(row.support)}</td>
											<td class="num">{count(row.predicted)}</td>
											<td class="num">{count(row.correct)}</td>
											<td class="num">{orDash(row.precision, decimal)}</td>
											<td class="num">{orDash(row.recall, decimal)}</td>
											<td class="num">{orDash(row.f1, decimal)}</td>
										</tr>
									{/each}
								{/each}
							</tbody>
						</table>
					</ScrollRegion>
				</details>
			{/each}
		{/if}
	</div>
</section>
