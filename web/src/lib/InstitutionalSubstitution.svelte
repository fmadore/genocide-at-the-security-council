<script lang="ts">
	/**
	 * Step 22 Language plate: lexical substitution within genocide-bearing
	 * meetings and compositional shift across atrocity terms by decade.
	 */
	import Figure from '#lib/Figure.svelte';
	import ScrollRegion from '#lib/ScrollRegion.svelte';
	import { provenanceOf } from '#lib/export.js';
	import type { ExportRequest } from '#lib/export.js';
	import { count, percent, termLabel } from '#lib/format.js';
	import type { Institutional } from '#lib/types.js';

	let { data }: { data: Institutional } = $props();

	let view = $state<'group' | 'decade_sub' | 'composition'>('group');

	const sub = $derived(data.substitution);
	const overall = $derived(sub.within_meeting.overall);
	const groupRows = $derived(
		[...sub.within_meeting.by_speaker_group].sort(
			(a, b) => (b.substitute_rate ?? -1) - (a.substitute_rate ?? -1)
		)
	);
	const decadeSubRows = $derived(sub.within_meeting.by_decade);
	const compositionRows = $derived(sub.by_decade);

	const maxSubRate = $derived(
		Math.max(
			0.05,
			...groupRows.map((r) => r.substitute_rate_high ?? r.substitute_rate ?? 0),
			...decadeSubRows.map((r) => r.substitute_rate_high ?? r.substitute_rate ?? 0)
		)
	);

	function exportTable(): ExportRequest {
		const rows: (string | number | boolean | null)[][] = [
			[
				'within_meeting_overall',
				overall.scope,
				overall.meetings,
				overall.non_genocide_speeches,
				overall.substitute_speeches,
				overall.substitute_rate,
				overall.substitute_rate_low,
				overall.substitute_rate_high,
				...sub.alternatives.map((t) => overall.by_term[t]?.speeches ?? 0)
			],
			...groupRows.map((r) => [
				'within_meeting_speaker_group',
				r.speaker_group,
				r.meetings,
				r.non_genocide_speeches,
				r.substitute_speeches,
				r.substitute_rate,
				r.substitute_rate_low,
				r.substitute_rate_high,
				...sub.alternatives.map((t) => r.by_term[t]?.speeches ?? 0)
			]),
			...decadeSubRows.map((r) => [
				'within_meeting_decade',
				`${r.decade}s`,
				r.meetings,
				r.non_genocide_speeches,
				r.substitute_speeches,
				r.substitute_rate,
				r.substitute_rate_low,
				r.substitute_rate_high,
				...sub.alternatives.map((t) => r.by_term[t]?.speeches ?? 0)
			])
		];
		return {
			title: 'Saying atrocity without saying genocide',
			columns: [
				'breakdown',
				'slice',
				'meetings',
				'non_genocide_speeches',
				'substitute_speeches',
				'substitute_rate',
				'substitute_rate_clustered_wilson95_low',
				'substitute_rate_clustered_wilson95_high',
				...sub.alternatives.map((t) => `${t}_speeches`)
			],
			rows,
			provenance: provenanceOf(data.meta, 'institutional/institutional.json'),
			filters: [
				`view: ${view}`,
				`minimum speeches: ${sub.minimum_speeches}`,
				`genocide meetings: ${sub.genocide_meetings}`
			],
			scope:
				'substantive non-genocide speeches inside genocide-bearing meetings, across all speaker groups and decades'
		};
	}
</script>

<Figure
	title="Saying atrocity without saying genocide"
	question="When others say genocide in a sitting, which speakers reach for other atrocity terms instead?"
	source="22_institutional.py → institutional/institutional.json"
	note="Substantive speeches only (presidency procedural turns excluded). Intervals are meeting-clustered 95% Wilson bounds."
	download={{
		name: ['unsc', 'lexical-substitution', view],
		table: exportTable
	}}
>
	{#snippet controls()}
		<div class="segmented" role="group" aria-label="Substitution breakdown">
			<button type="button" aria-pressed={view === 'group'} onclick={() => (view = 'group')}>
				Within meetings: speaker group
			</button>
			<button
				type="button"
				aria-pressed={view === 'decade_sub'}
				onclick={() => (view = 'decade_sub')}
			>
				Within meetings: decade
			</button>
			<button
				type="button"
				aria-pressed={view === 'composition'}
				onclick={() => (view = 'composition')}
			>
				Decade atrocity mix
			</button>
		</div>
		<span class="unit-note">
			{count(sub.genocide_meetings)} meetings where someone used <em>genocide</em>
		</span>
	{/snippet}

	{#snippet reading()}
		<p>
			{#if view === 'composition'}
				Each row divides substantive speeches containing at least one of the five core atrocity
				terms by decade, showing which terms appear in each era. Shares sum above 100% because one
				speech can use several terms.
			{:else}
				Among substantive speeches that omit <em>genocide</em> inside a meeting where another
				speaker used it, {overall.substitute_rate == null ? '—' : percent(overall.substitute_rate)} invoke
				<em>crimes against humanity</em>, <em>war crimes</em>, <em>ethnic cleansing</em>, or
				<em>massacre</em>.
			{/if}
		</p>
	{/snippet}

	{#snippet caveat()}
		<p>
			Using another atrocity term in the same meeting does not prove deliberate avoidance of
			<em>genocide</em>; delegations may address different agenda aspects or follow UN translation
			habits. Shares are withheld below {count(sub.minimum_speeches)} speeches.
		</p>
	{/snippet}

	{#if view === 'composition'}
		<ScrollRegion label="Decade atrocity term shares">
			<table class="plain sub-table">
				<thead>
					<tr>
						<th scope="col">Decade</th>
						<th scope="col" class="num">Atrocity speeches</th>
						{#each sub.terms as term (term)}
							<th scope="col" class="num">{termLabel(term)}</th>
						{/each}
					</tr>
				</thead>
				<tbody>
					{#each compositionRows as row (row.decade)}
						<tr>
							<th scope="row">{row.decade}s</th>
							<td class="num">{count(row.atrocity_speeches)}</td>
							{#each sub.terms as term (term)}
								<td class="num">
									{row.shares[term] == null ? 'withheld' : percent(row.shares[term]!)}
									<span class="sub-n">({count(row.counts[term] ?? 0)})</span>
								</td>
							{/each}
						</tr>
					{/each}
				</tbody>
			</table>
		</ScrollRegion>
	{:else}
		{const activeRows = $derived(
			view === 'group'
				? groupRows.map((r) => ({ ...r, key: r.speaker_group, label: r.speaker_group }))
				: decadeSubRows.map((r) => ({ ...r, key: String(r.decade), label: `${r.decade}s` }))
		)}
		<ScrollRegion label="Within-meeting lexical substitution">
			<table class="plain sub-table">
				<thead>
					<tr>
						<th scope="col">{view === 'group' ? 'Speaker group' : 'Decade'}</th>
						<th scope="col" class="num">Non-genocide speeches</th>
						<th scope="col" class="num">Using substitute</th>
						<th scope="col" class="num">Share (95% CI)</th>
						<th scope="col" class="bar-col">Rate</th>
						{#each sub.alternatives as term (term)}
							<th scope="col" class="num">{termLabel(term)}</th>
						{/each}
					</tr>
				</thead>
				<tbody>
					{#each activeRows as row (row.key)}
						<tr>
							<th scope="row">{row.label}</th>
							<td class="num">{count(row.non_genocide_speeches)}</td>
							<td class="num">{count(row.substitute_speeches)}</td>
							<td class="num">
								{#if row.substitute_rate == null}
									withheld
								{:else}
									<strong>{percent(row.substitute_rate)}</strong>
									{#if row.substitute_rate_low != null && row.substitute_rate_high != null}
										<span class="sub-n">
											({percent(row.substitute_rate_low)}&ndash;{percent(row.substitute_rate_high)})
										</span>
									{/if}
								{/if}
							</td>
							<td class="bar-col">
								{#if row.substitute_rate != null}
									<span class="track" aria-hidden="true">
										<span
											class="fill"
											style:width="{Math.min(100, (row.substitute_rate / maxSubRate) * 100)}%"
										></span>
										{#if row.substitute_rate_low != null && row.substitute_rate_high != null}
											<span
												class="ci"
												style:left="{Math.min(100, (row.substitute_rate_low / maxSubRate) * 100)}%"
												style:width="{Math.max(
													0,
													((Math.min(row.substitute_rate_high, maxSubRate) -
														row.substitute_rate_low) /
														maxSubRate) *
														100
												)}%"
											></span>
										{/if}
									</span>
								{/if}
							</td>
							{#each sub.alternatives as term (term)}
								<td class="num">
									{row.by_term[term]?.rate == null ? '—' : percent(row.by_term[term]!.rate!)}
								</td>
							{/each}
						</tr>
					{/each}
				</tbody>
			</table>
		</ScrollRegion>
	{/if}
</Figure>

<style>
	.sub-table {
		width: 100%;
		min-width: 46rem;
		border-collapse: collapse;
		font-family: var(--sans);
		font-size: var(--step--1);
	}

	.sub-table tbody th {
		font-weight: 500;
		text-align: left;
		white-space: nowrap;
	}

	.sub-n {
		font-size: var(--step--2);
		color: var(--ink-3);
		margin-left: 0.25rem;
		font-variant-numeric: tabular-nums;
	}

	.bar-col {
		min-width: 7rem;
		width: 16%;
	}

	.track {
		position: relative;
		display: block;
		height: 0.65rem;
		background: var(--paper-sunk);
		border: var(--hair) solid var(--rule);
	}

	.fill {
		position: absolute;
		inset: 0 auto 0 0;
		background: color-mix(in oklab, var(--ink) 28%, var(--paper));
		border-inline-end: 2px solid var(--ink);
	}

	.ci {
		position: absolute;
		top: 50%;
		height: 2px;
		margin-top: -1px;
		background: var(--ink);
	}

	.unit-note {
		font-family: var(--sans);
		font-size: var(--step--1);
		color: var(--ink-3);
	}
</style>
