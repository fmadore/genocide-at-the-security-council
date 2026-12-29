<script lang="ts">
	/**
	 * Step 22 Actors plates:
	 * 1. Inside the United Nations seat (disaggregating `United Nations` by source `role`)
	 * 2. Deliberation vs. decision: meeting outcomes and the rotating Presidency
	 */
	import Figure from '#lib/Figure.svelte';
	import ScrollRegion from '#lib/ScrollRegion.svelte';
	import { provenanceOf } from '#lib/export.js';
	import type { ExportRequest } from '#lib/export.js';
	import { count, decimal, percent, shortCountry, termLabel } from '#lib/format.js';
	import type { Institutional } from '#lib/types.js';

	let { data }: { data: Institutional } = $props();

	let contextView = $state<'outcomes' | 'presidency'>('outcomes');

	const un = $derived(data.un_roles);
	const maxUnRate = $derived(
		Math.max(0.05, ...un.branches.map((b) => b.speech_rate_high ?? b.speech_rate ?? 0))
	);
	const maxOutcomeRate = $derived(
		Math.max(0.05, ...data.outcomes.map((o) => o.speech_rate_high ?? o.speech_rate ?? 0))
	);
	const topPresidencies = $derived(data.presidency.slice(0, 25));

	function unExport(): ExportRequest {
		return {
			title: 'Inside the United Nations seat',
			columns: [
				'branch',
				'label',
				'speeches',
				'meetings',
				'words',
				'genocide_speeches',
				'genocide_occurrences',
				'sufficient',
				'speech_rate',
				'speech_rate_clustered_wilson95_low',
				'speech_rate_clustered_wilson95_high',
				'token_rate_per_100k',
				'top_roles'
			],
			rows: un.branches.map((b) => [
				b.branch,
				b.label,
				b.speeches,
				b.meetings,
				b.words,
				b.genocide_speeches,
				b.genocide_occurrences,
				b.sufficient,
				b.speech_rate,
				b.speech_rate_low,
				b.speech_rate_high,
				b.token_rate,
				b.top_roles.map((r) => `${r.role} (${r.speeches})`).join('; ')
			]),
			provenance: provenanceOf(data.meta, 'institutional/institutional.json'),
			filters: [
				'substantive turns only (presidency procedural turns excluded)',
				`minimum speeches: ${un.minimum_speeches}`
			],
			scope: 'all substantive United Nations speeches disaggregated by source role'
		};
	}

	function contextExport(): ExportRequest {
		if (contextView === 'presidency') {
			return {
				title: 'Rotating Presidency agenda-setting',
				columns: [
					'country_org',
					'years_presided',
					'presided_meetings',
					'presided_speeches',
					'presided_genocide',
					'presided_rate',
					'presided_rate_clustered_wilson95_low',
					'presided_rate_clustered_wilson95_high',
					'same_year_other_speeches',
					'same_year_other_rate',
					'rate_ratio'
				],
				rows: data.presidency.map((p) => [
					p.country_org,
					p.years_presided,
					p.presided_meetings,
					p.presided_speeches,
					p.presided_genocide,
					p.presided_rate,
					p.presided_rate_low,
					p.presided_rate_high,
					p.same_year_other_speeches,
					p.same_year_other_rate,
					p.rate_ratio
				]),
				provenance: provenanceOf(data.meta, 'institutional/institutional.json'),
				filters: ['substantive turns only', 'compared against other meetings in the same years'],
				scope: 'all Council presidencies meeting the 50-speech threshold'
			};
		}
		return {
			title: 'Deliberation vs. decision: meeting outcomes',
			columns: [
				'outcome',
				'label',
				'meetings',
				'speeches',
				'words',
				'genocide_speeches',
				'genocide_occurrences',
				'sufficient',
				'speech_rate',
				'speech_rate_clustered_wilson95_low',
				'speech_rate_clustered_wilson95_high',
				'token_rate_per_100k',
				'top_frames'
			],
			rows: data.outcomes.map((o) => [
				o.outcome,
				o.label,
				o.meetings,
				o.speeches,
				o.words,
				o.genocide_speeches,
				o.genocide_occurrences,
				o.sufficient,
				o.speech_rate,
				o.speech_rate_low,
				o.speech_rate_high,
				o.token_rate,
				o.top_frames.map((f) => `${f.frame} (${(f.share * 100).toFixed(1)}%)`).join('; ')
			]),
			provenance: provenanceOf(data.meta, 'institutional/institutional.json'),
			filters: ['substantive turns only'],
			scope: 'all substantive speeches grouped by Security Council meeting outcome'
		};
	}
</script>

<Figure
	title="Inside the United Nations seat"
	question="Which UN offices invoke genocide when briefing the Security Council?"
	source="22_institutional.py → institutional/institutional.json"
	note="Substantive speeches under the composite United Nations affiliation ({count(
		un.total_speeches
	)} speeches across {count(un.total_meetings)} meetings), grouped by source role."
	download={{ name: ['unsc', 'un-roles'], table: unExport }}
>
	{#snippet reading()}
		<p>
			The composite <em>United Nations</em> affiliation pools very different institutional voices. Judicial
			and tribunal briefers and genocide-prevention offices invoke the word far more often than peacekeeping
			missions or political envoys. Bars show meeting-clustered 95% Wilson intervals.
		</p>
	{/snippet}
	{#snippet caveat()}
		<p>
			Role categories map text rules onto the source <code>role</code> field, which is occasionally
			blank or abbreviated. Shares are withheld below {count(un.minimum_speeches)} substantive speeches.
		</p>
	{/snippet}

	<ScrollRegion label="United Nations institutional branches">
		<table class="plain inst-table">
			<thead>
				<tr>
					<th scope="col">Institutional branch</th>
					<th scope="col" class="num">Speeches</th>
					<th scope="col" class="num">Using genocide</th>
					<th scope="col" class="num">Share (95% CI)</th>
					<th scope="col" class="bar-col">Rate</th>
					<th scope="col">Leading roles</th>
				</tr>
			</thead>
			<tbody>
				{#each un.branches as row (row.branch)}
					<tr>
						<th scope="row">{row.label}</th>
						<td class="num">{count(row.speeches)}</td>
						<td class="num">{count(row.genocide_speeches)}</td>
						<td class="num">
							{#if row.speech_rate == null}
								withheld
							{:else}
								<strong>{percent(row.speech_rate)}</strong>
								{#if row.speech_rate_low != null && row.speech_rate_high != null}
									<span class="sub-n">
										({percent(row.speech_rate_low)}&ndash;{percent(row.speech_rate_high)})
									</span>
								{/if}
							{/if}
						</td>
						<td class="bar-col">
							{#if row.speech_rate != null}
								<span class="track" aria-hidden="true">
									<span
										class="fill"
										style:width="{Math.min(100, (row.speech_rate / maxUnRate) * 100)}%"
									></span>
									{#if row.speech_rate_low != null && row.speech_rate_high != null}
										<span
											class="ci"
											style:left="{Math.min(100, (row.speech_rate_low / maxUnRate) * 100)}%"
											style:width="{Math.max(
												0,
												((Math.min(row.speech_rate_high, maxUnRate) - row.speech_rate_low) /
													maxUnRate) *
													100
											)}%"
										></span>
									{/if}
								</span>
							{/if}
						</td>
						<td class="roles">
							{row.top_roles.map((r) => `${r.role} (${count(r.speeches)})`).join(' · ') || '—'}
						</td>
					</tr>
				{/each}
			</tbody>
		</table>
	</ScrollRegion>
</Figure>

<Figure
	title="Deliberation vs. decision: outcomes and the Presidency"
	question="Does genocide appear more often in deliberative debates than in binding decisions, and does the Presidency shift it?"
	source="22_institutional.py → institutional/institutional.json"
	note="Substantive speeches only (procedural turns excluded). Intervals are meeting-clustered 95% Wilson bounds."
	download={{ name: ['unsc', 'institutional', contextView], table: contextExport }}
>
	{#snippet controls()}
		<div class="segmented" role="group" aria-label="Institutional context view">
			<button
				type="button"
				aria-pressed={contextView === 'outcomes'}
				onclick={() => (contextView = 'outcomes')}
			>
				Meeting outcomes
			</button>
			<button
				type="button"
				aria-pressed={contextView === 'presidency'}
				onclick={() => (contextView = 'presidency')}
			>
				Rotating Presidency
			</button>
		</div>
	{/snippet}

	{#snippet reading()}
		<p>
			{#if contextView === 'outcomes'}
				Compares genocide speech shares across Council meeting outcomes — adopted resolutions,
				presidential statements, vetoed drafts, communiqués, and open debates — alongside the
				leading grammatical frames in each sitting type.
			{:else}
				Compares genocide speech shares during meetings presided over by each member against all
				other substantive meetings held in the same calendar years, highlighting agenda-setting
				months.
			{/if}
		</p>
	{/snippet}
	{#snippet caveat()}
		<p>
			{#if contextView === 'outcomes'}
				Resolution-adopting meetings are often brief voting explanations, whereas open debates host
				extended statements; outcome differences reflect institutional format as well as politics.
			{:else}
				High ratios can reflect major crises coinciding with a one-month presidency rather than
				deliberate agenda-setting; read alongside the presided meeting count.
			{/if}
		</p>
	{/snippet}

	{#if contextView === 'outcomes'}
		<ScrollRegion label="Genocide prevalence by meeting outcome">
			<table class="plain inst-table">
				<thead>
					<tr>
						<th scope="col">Meeting outcome</th>
						<th scope="col" class="num">Meetings</th>
						<th scope="col" class="num">Speeches</th>
						<th scope="col" class="num">Share (95% CI)</th>
						<th scope="col" class="bar-col">Rate</th>
						<th scope="col">Leading frames</th>
					</tr>
				</thead>
				<tbody>
					{#each data.outcomes as row (row.outcome)}
						<tr>
							<th scope="row">{row.label}</th>
							<td class="num">{count(row.meetings)}</td>
							<td class="num">{count(row.speeches)}</td>
							<td class="num">
								{#if row.speech_rate == null}
									withheld
								{:else}
									<strong>{percent(row.speech_rate)}</strong>
									{#if row.speech_rate_low != null && row.speech_rate_high != null}
										<span class="sub-n">
											({percent(row.speech_rate_low)}&ndash;{percent(row.speech_rate_high)})
										</span>
									{/if}
								{/if}
							</td>
							<td class="bar-col">
								{#if row.speech_rate != null}
									<span class="track" aria-hidden="true">
										<span
											class="fill"
											style:width="{Math.min(100, (row.speech_rate / maxOutcomeRate) * 100)}%"
										></span>
										{#if row.speech_rate_low != null && row.speech_rate_high != null}
											<span
												class="ci"
												style:left="{Math.min(100, (row.speech_rate_low / maxOutcomeRate) * 100)}%"
												style:width="{Math.max(
													0,
													((Math.min(row.speech_rate_high, maxOutcomeRate) - row.speech_rate_low) /
														maxOutcomeRate) *
														100
												)}%"
											></span>
										{/if}
									</span>
								{/if}
							</td>
							<td class="roles">
								{row.top_frames
									.slice(0, 3)
									.map((f) => `${termLabel(f.frame)} (${percent(f.share)})`)
									.join(' · ') || '—'}
							</td>
						</tr>
					{/each}
				</tbody>
			</table>
		</ScrollRegion>
	{:else}
		<ScrollRegion label="Rotating Presidency rate ratios" tall>
			<table class="plain inst-table">
				<thead>
					<tr>
						<th scope="col">Presidency</th>
						<th scope="col" class="num">Meetings</th>
						<th scope="col" class="num">Speeches</th>
						<th scope="col" class="num">Presided rate (95% CI)</th>
						<th scope="col" class="num">Same-year other</th>
						<th scope="col" class="num">Ratio</th>
					</tr>
				</thead>
				<tbody>
					{#each topPresidencies as row (row.country_org)}
						<tr>
							<th scope="row">{shortCountry(row.country_org)}</th>
							<td class="num">{count(row.presided_meetings)}</td>
							<td class="num">{count(row.presided_speeches)}</td>
							<td class="num">
								{#if row.presided_rate == null}
									withheld
								{:else}
									<strong>{percent(row.presided_rate)}</strong>
									{#if row.presided_rate_low != null && row.presided_rate_high != null}
										<span class="sub-n">
											({percent(row.presided_rate_low)}&ndash;{percent(row.presided_rate_high)})
										</span>
									{/if}
								{/if}
							</td>
							<td class="num">
								{row.same_year_other_rate == null ? '—' : percent(row.same_year_other_rate)}
							</td>
							<td class="num">
								{row.rate_ratio == null ? '—' : `${decimal(row.rate_ratio)}×`}
							</td>
						</tr>
					{/each}
				</tbody>
			</table>
		</ScrollRegion>
		<p class="disclosure">
			Showing the top {topPresidencies.length} of {count(data.presidency.length)} Council presidencies
			meeting the 50-speech floor; all rows are in the CSV download.
		</p>
	{/if}
</Figure>

<style>
	.inst-table {
		width: 100%;
		min-width: 52rem;
		border-collapse: collapse;
		font-family: var(--sans);
		font-size: var(--step--1);
	}

	.inst-table tbody th {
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

	.roles {
		font-size: var(--step--2);
		color: var(--ink-2);
		white-space: normal;
		min-width: 18rem;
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

	.disclosure {
		margin: var(--sp-3) 0 0;
		font-family: var(--sans);
		font-size: var(--step--1);
		color: var(--ink-3);
		max-width: var(--measure-notes);
	}
</style>
