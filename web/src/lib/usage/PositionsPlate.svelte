<script lang="ts">
	/** Plate: who rejects the word, as counts and one band per delegation. */
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import { resolve } from '$app/paths';
	import Figure from '#lib/Figure.svelte';
	import Icon from '#lib/Icon.svelte';
	import ScrollRegion from '#lib/ScrollRegion.svelte';
	import { provenanceOf } from '#lib/export.js';
	import type { ExportRequest } from '#lib/export.js';
	import { count, shortCountry } from '#lib/format.js';
	import { REPOSITORY } from '#lib/seo.js';
	import type { PositionCounts, Usage } from '#lib/types.js';
	import {
		POSITIONS,
		POSITION_BANDS,
		POSITION_COLUMNS,
		isModelDependent,
		positionExportRows,
		positionLabel,
		positionProfiles,
		runFile
	} from '#lib/usage.js';

	let { data, status }: { data: Usage; status: string | null } = $props();

	const profiles = $derived(positionProfiles(data));

	/** Counts without their shares, as the figure is until the label is checked. */
	const describePositions = (positions: PositionCounts) =>
		POSITIONS.filter((position) => positions[position] > 0)
			.map((position) => `${positionLabel(position).toLowerCase()} ${count(positions[position])}`)
			.join(', ');

	function positionTable(): ExportRequest {
		return {
			title: 'Who rejects the word',
			columns: POSITION_COLUMNS,
			rows: positionExportRows(data),
			provenance: provenanceOf(data.meta, runFile(data, 'usage')),
			status,
			filters: [
				`ordered by: speeches with an occurrence labelled rejects, then occurrences, then name`,
				`minimum for a band: ${data.minimum_occurrences} eligible occurrences`,
				`counts only: no rejection share, interval or mark until human coding has checked the rejects label`,
				`labels: ${data.model.id}, run ${data.model.run_id}`
			],
			scope:
				`every speaker the run produced position counts for, including the ` +
				`${count(profiles.withheld.length)} under the minimum, whose sufficient column is false`
		};
	}
</script>

<Figure
	title="Who rejects the word"
	question="When a delegation says genocide, is it making the claim or refusing it?"
	source="15_usage.py → usage/usage.json"
	note="Bar segments show shares of each delegation's eligible mentions, not of the whole corpus."
	download={{
		name: ['unsc', 'usage', 'speaker_position', data.model.run_id],
		table: positionTable
	}}
>
	{#snippet reading()}
		<p>
			Each row is an affiliation with at least {count(profiles.minimum)} eligible mentions; the band shows
			how the model labelled them. Rows are ordered by the number of speeches with a mention labelled
			<em>rejects</em>, then by mentions, so one speech repeating the word counts once.
		</p>
	{/snippet}
	{#snippet caveat()}
		<p>
			A count grows with how often a delegation spoke, and labels can misread negation or reported
			speech. No delegation is marked as unusual until human coding measures how often the
			<em>rejects</em> label is right. {count(profiles.withheld.length)}
			{profiles.withheld.length === 1 ? 'affiliation' : 'affiliations'} under {count(
				profiles.minimum
			)} eligible mentions {profiles.withheld.length === 1 ? 'appears' : 'appear'} only in the full table.
		</p>
	{/snippet}
	{#snippet more()}
		<p>
			<em>Asserts</em> applies genocide to a case; <em>rejects</em> disputes that characterisation.
			<em>Reports without a position</em>
			attributes a claim without adopting it. <em>Conditional</em> makes its application conditional.
			Other categories cover abstract uses, uncertainty or inapplicable cases. Each eligible mention receives
			one position label. These labels classify individual passages rather than fixed state policies.
		</p>
		<p>
			Until the label has been checked, the figure shows counts only: no share of rejections, no
			interval and no mark for an unusual delegation. These return only if <em>rejects</em> meets
			the standard in the project's
			<a href="{REPOSITORY}/blob/main/docs/EVALUATION_PLAN.md">evaluation plan</a>. See
			<a href="{resolve('/methods')}#model-labels">classification and validation methods</a>.
		</p>
	{/snippet}

	<div class="key">
		{#each POSITION_BANDS as band (band.id)}
			<span class="swatch">
				<i style:background="var(--position-{band.id})"
				></i>{band.label}{#if band.positions.some(isModelDependent)}<abbr
						title="The models draw this line in different places: reporting a claim against asserting it."
					>
						&nbsp;&dagger;
					</abbr>{/if}
			</span>
		{/each}
	</div>
	<p class="quiet">
		The models often disagree on the category marked with a dagger: whether a passage reports a
		claim or asserts it.
	</p>

	{#if profiles.rows.length === 0}
		<p class="refusal">
			No affiliation reached {count(profiles.minimum)} eligible mentions. Counts remain available below;
			there are too few mentions to display shares.
		</p>
	{:else}
		<ScrollRegion label="Position profile table" tall>
			<table class="plain positions">
				<caption class="sr-only">
					Delegations with at least {count(profiles.minimum)} eligible mentions, ordered by how many of
					their speeches hold a mention labelled as rejecting the characterisation
				</caption>
				<thead>
					<tr>
						<th scope="col">Delegation</th>
						<th scope="col" class="num">Eligible mentions</th>
						<th scope="col" class="num">Speeches with a rejection</th>
						<th scope="col" class="num">Mentions rejecting</th>
						<th scope="col" class="profile">Positions</th>
					</tr>
				</thead>
				<tbody>
					{#each profiles.rows as row (row.actor)}
						<tr>
							<!-- Counts without their shares: a denominator of 0 leaves them out,
							     as the figure itself does until the label has been checked. -->
							<th scope="row" title={describePositions(row.positions)}>
								<a
									class="actor-link"
									href="{resolve('/concordance')}?term=genocide&country={encodeURIComponent(
										row.actor
									)}"
								>
									{shortCountry(row.actor)}
								</a>
							</th>
							<td class="num">{count(row.eligible)}</td>
							<td class="num">{count(row.rejectingSpeeches)}</td>
							<td class="num">{count(row.rejects)}</td>
							<!-- The bar sits in a cell of its own, never under the whole row:
							     the name and the counts stay on plain ground. -->
							<td class="profile">
								<span class="bar" aria-hidden="true">
									{#each row.bands as band (band.id)}
										<i
											style:flex-grow={band.count}
											style:background="var(--position-{band.id})"
											title="{band.label}: {count(band.count)}"
										></i>
									{/each}
								</span>
								<span class="sr-only">{describePositions(row.positions)}</span>
							</td>
						</tr>
					{/each}
				</tbody>
			</table>
		</ScrollRegion>
	{/if}

	<details class="data-table">
		<summary>
			<Icon icon={ChevronRight} />All position counts, withheld delegations included
		</summary>
		<ScrollRegion label="All position counts" tall>
			<table class="plain counts">
				<thead>
					<tr>
						<th scope="col">Delegation</th>
						<th scope="col" class="num">Eligible</th>
						{#each POSITIONS as speaker_position (speaker_position)}
							<th scope="col" class="num">{positionLabel(speaker_position)}</th>
						{/each}
					</tr>
				</thead>
				<tbody>
					{#each profiles.rows as row (row.actor)}
						<tr>
							<th scope="row">{shortCountry(row.actor)}</th>
							<td class="num">{count(row.eligible)}</td>
							{#each POSITIONS as speaker_position (speaker_position)}
								<td class="num">{count(row.positions[speaker_position] ?? 0)}</td>
							{/each}
						</tr>
					{/each}
				</tbody>
				<!-- Apart, under a heading of their own, rather than marked by a
				     fainter ink alone: colour is never the only code here. -->
				{#if profiles.withheld.length}
					<tbody>
						<tr>
							<th scope="rowgroup" colspan={POSITIONS.length + 2}>
								Fewer than {count(profiles.minimum)} eligible mentions, so no band in the figure
							</th>
						</tr>
						{#each profiles.withheld as row (row.actor)}
							<tr class="withheld">
								<th scope="row">{shortCountry(row.actor)}</th>
								<td class="num">{count(row.eligible)}</td>
								{#each POSITIONS as speaker_position (speaker_position)}
									<td class="num">{count(row.positions[speaker_position] ?? 0)}</td>
								{/each}
							</tr>
						{/each}
					</tbody>
				{/if}
			</table>
		</ScrollRegion>
	</details>
</Figure>

<style>
	/* Weights of ink, not hues: a position is not a register. One ramp from paper
	   to ink, opaque so a striped row cannot show through, with rejection at full
	   ink because it is the band the figure is about. The names are the ids of
	   `POSITION_BANDS`: one that matches nothing would empty the whole bar. */
	.key,
	.positions {
		--position-rejects: var(--ink);
		--position-reports-without-position: color-mix(in oklab, var(--ink) 68%, var(--paper));
		--position-conditional: color-mix(in oklab, var(--ink) 48%, var(--paper));
		--position-asserts: color-mix(in oklab, var(--ink) 28%, var(--paper));
		--position-unclear: color-mix(in oklab, var(--ink) 15%, var(--paper));
		--position-no-position: var(--paper);
	}

	.actor-link {
		color: inherit;
		text-decoration: none;
	}

	.actor-link:hover {
		color: var(--blue);
		text-decoration: underline;
	}

	.key {
		display: flex;
		flex-wrap: wrap;
		gap: var(--sp-2) var(--sp-4);
		margin-bottom: var(--sp-3);
		font-family: var(--sans);
		font-size: var(--step--2);
		color: var(--ink-2);
	}

	.swatch {
		display: inline-flex;
		align-items: center;
		gap: var(--sp-1);
	}

	.swatch i {
		width: 0.625rem;
		height: 0.625rem;
		border: var(--hair) solid var(--ink);
		display: inline-block;
	}

	/* A delegation's name wraps rather than widening its column: the corpus
	   holds a tribunal whose affiliation runs to 229 characters, and kept on one
	   line it pushed the counts out of the table. */
	.positions tbody th,
	.counts tbody th {
		white-space: normal;
		overflow-wrap: anywhere;
		min-width: 7rem;
		max-width: 20rem;
	}

	/* The profile, in the cell of its own the site's tables give a magnitude
	   bar: one hairline rectangle divided by paper rules, each band as wide as
	   its share of the row's eligible mentions. */
	.positions th.profile,
	.positions td.profile {
		width: 55%;
		min-width: 6rem;
	}

	.positions td.profile {
		vertical-align: middle;
	}

	.bar {
		display: flex;
		height: 0.75rem;
		background: var(--paper);
		border: var(--hair) solid var(--ink);
	}

	.bar i {
		flex-basis: 0;
		min-width: 1px;
	}

	.bar i + i {
		border-inline-start: var(--hair) solid var(--paper);
	}

	/* Four columns and a bar do not fit a phone; the bar goes under the counts
	   it draws, across the whole row. */
	@media (max-width: 40rem) {
		.positions thead .profile {
			display: none;
		}

		.positions tbody tr {
			display: grid;
			grid-template-columns: minmax(0, 1fr) repeat(3, 4.5rem);
		}

		.positions thead tr {
			display: grid;
			grid-template-columns: minmax(0, 1fr) repeat(3, 4.5rem);
			align-items: end;
		}

		.positions td.profile {
			grid-column: 1 / -1;
			width: auto;
		}
	}
</style>
