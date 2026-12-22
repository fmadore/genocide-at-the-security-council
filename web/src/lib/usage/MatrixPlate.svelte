<script lang="ts">
	/** Plate: which genocide each delegation means, over the matrix it is drawn as. */
	import Figure from '#lib/Figure.svelte';
	import UsageMatrix from '#lib/UsageMatrix.svelte';
	import { provenanceOf } from '#lib/export.js';
	import type { ExportRequest } from '#lib/export.js';
	import { count, percent, shortCountry, termLabel } from '#lib/format.js';
	import type { PositionCounts, Usage, UsageActor, UsageReferent } from '#lib/types.js';
	import {
		MATRIX_COLUMNS,
		POSITIONS,
		goldProgress,
		matrixExportRows,
		matrixPlan,
		positionLabel,
		referentNames,
		runFile
	} from '#lib/usage.js';
	import type { MatrixCell, UsageSort, UsageState, UsageUnit } from '#lib/usage.js';

	interface Props {
		data: Usage;
		status: string | null;
		state: UsageState;
		unit: UsageUnit;
		sort: UsageSort;
		columns: string;
		/** Both empty releases the selection. */
		onpick: (actor: string, referent: string) => void;
	}

	let {
		data,
		status,
		state: view,
		unit = $bindable(),
		sort = $bindable(),
		columns = $bindable(),
		onpick
	}: Props = $props();

	const plan = $derived(matrixPlan(data, view));
	const gold = $derived(goldProgress(data));
	const selected = $derived(Boolean(view.actor || view.referent));
	const names = $derived(referentNames(data.referents));
	const referentLabel = (id: string) => names.get(id) ?? termLabel(id);

	/* A cell is 2.6rem wide, so a share is rounded to the nearest point there and
	   stated exactly in the cell's own title. A cell exists only where there is
	   an occurrence, so a share that rounds to nothing is written as under one. */
	const cellFigure = (value: number) =>
		unit === 'share'
			? value > 0 && value < 0.005
				? '<1%'
				: `${Math.round(value * 100)}%`
			: count(value);

	const describePositions = (positions: PositionCounts, total: number) =>
		POSITIONS.filter((position) => positions[position] > 0)
			.map(
				(position) =>
					`${positionLabel(position).toLowerCase()} ${count(positions[position])} ` +
					`(${percent(positions[position] / total)})`
			)
			.join(', ');

	function cellLabel(cell: MatrixCell, speaker: UsageActor, subject: UsageReferent): string {
		const who = shortCountry(speaker.country_org);
		if (cell.count === 0) return `${who} × ${subject.label}: no occurrence placed here.`;
		const share =
			cell.share === null
				? `share withheld — fewer than ${count(data.minimum_occurrences)} eligible occurrences`
				: `${percent(cell.share)} of its ${count(speaker.assigned)} placed occurrences`;
		const disputed =
			data.agreement.state === 'computed' && cell.contestedShare !== null
				? ` ${count(cell.contested)} of them read differently by another model (${percent(cell.contestedShare)}).`
				: '';
		return (
			`${who} × ${subject.label}: ${count(cell.count)} ` +
			`${cell.count === 1 ? 'occurrence' : 'occurrences'}, ${share}. ` +
			`${describePositions(cell.positions, cell.count)}.${disputed}`
		);
	}

	const SORT_LABELS: Partial<Record<UsageSort, string>> = {
		assigned: 'occurrences placed on a referent',
		occurrences: 'occurrences of the word',
		name: 'name'
	};

	function matrixTable(): ExportRequest {
		return {
			title: 'Which genocide each delegation means',
			columns: MATRIX_COLUMNS,
			rows: matrixExportRows(data),
			provenance: provenanceOf(data.meta, runFile(data, 'usage')),
			status,
			filters: [
				`unit: ${unit === 'share' ? "share of the delegation's placed occurrences" : 'occurrences'}`,
				`rows: ${plan.rows.length} of ${plan.disclosure.speakers} speakers with anything placed, ordered by ${SORT_LABELS[sort] ?? `${referentLabel(sort.slice(9))} occurrences, highest first`}`,
				`columns: ${columns ? `${columns}'s occurrences, highest first` : 'occurrences placed, highest first'}`,
				`minimum for a share: ${data.minimum_occurrences} eligible occurrences`,
				`labels: ${data.model.id}, run ${data.model.run_id}, prompt v${data.model.prompt_version} sha256:${data.model.prompt_sha256}`
			],
			scope:
				`every filled cell the artefact holds — ${count(data.matrix.length)} pairings over ` +
				`${count(data.actors.length)} speakers and ${count(data.referents.length)} referents, ` +
				`including the ${count(plan.disclosure.hiddenRows)} rows the figure's cap left out and the ` +
				`speakers whose shares are withheld, whose share column is null beside a sufficient flag`
		};
	}
</script>

<Figure
	fullscreen
	title="Which genocide each delegation means"
	question="Which genocide is each delegation talking about when it says the word?"
	source="15_usage.py → usage/usage.json"
	note="Cells count individual mentions or their share, according to the selected unit. Repeated mentions within one speech count separately."
	download={{
		name: ['unsc', 'usage', 'matrix', unit, data.model.run_id],
		table: matrixTable
	}}
>
	{#snippet controls()}
		<div class="control">
			<span class="label" id="usage-unit">Unit</span>
			<div class="segmented" role="group" aria-labelledby="usage-unit">
				<button
					type="button"
					title="Mentions assigned to this case or concept by the model. Counts are shown even below the threshold for shares."
					aria-pressed={unit === 'count'}
					onclick={() => (unit = 'count')}
				>
					Occurrences
				</button>
				<button
					type="button"
					title="The same cell as a share of that delegation's own placed occurrences. Withheld below the minimum."
					aria-pressed={unit === 'share'}
					onclick={() => (unit = 'share')}
				>
					Share of its own
				</button>
			</div>
		</div>
		<span class="unit-note">
			{unit === 'count'
				? 'occurrences placed on a referent, published for every delegation'
				: "a share of the delegation's own placed occurrences, withheld below the minimum"}
		</span>
		<label>
			Ordered by
			<select bind:value={sort}>
				{#if sort.startsWith('referent:')}
					<option value={sort}>{referentLabel(sort.slice(9))}: highest count first</option>
				{/if}
				<option value="assigned">Occurrences placed</option>
				<option value="occurrences">Occurrences of the word</option>
				<option value="name">Name</option>
			</select>
		</label>
		<label>
			Column order
			<select bind:value={columns}>
				{#if columns}
					<option value={columns}>{shortCountry(columns)}: highest count first</option>
				{/if}
				<option value="">Occurrences placed</option>
			</select>
		</label>
		{#if selected}
			<button type="button" class="ghost" onclick={() => onpick('', '')}>
				Clear the selection
			</button>
		{/if}
	{/snippet}

	{#snippet reading()}
		<p>
			Rows are affiliations; columns are cases or concepts. A stronger shade means more assigned
			mentions or a larger share, depending on the unit. Column labels sort rows by highest count,
			and row labels sort columns the same way; cells open passages. The final columns cover general
			or legal discussion. Shares are withheld below {count(data.minimum_occurrences)} eligible occurrences.
		</p>
	{/snippet}
	{#snippet caveat()}
		<p>
			The model assigns the cases and concepts. A case label identifies what the passage concerns,
			not whether genocide occurred or the speaker endorsed the claim. Review status: {count(
				gold.coded
			)} of {count(gold.sampleSize)} sampled entries have human coding. Check the quotations before interpreting
			a pattern.
		</p>
	{/snippet}
	{#snippet more()}
		<p>
			<strong>Eligible</strong> mentions pass the model's validity decision and quotation check.
			<strong>Assigned</strong>
			mentions also receive a case or concept label. Here, {count(plan.disclosure.ineligible)} mentions
			are ineligible and {count(plan.disclosure.unassigned)} eligible mentions remain unassigned. Shares
			divide by an affiliation's assigned mentions; eligibility determines whether its total meets the
			display threshold.
		</p>
		<p>
			The list includes contested characterisations raised in Council debates. <em>
				Other known referent
			</em> covers a case outside the named list. Counts below the minimum remain visible, but may rest
			on very few passages.
		</p>
	{/snippet}

	{#if plan.refusal}
		<p class="refusal">
			{data.model.label} placed no occurrence on any referent, so there is nothing here that could be
			drawn.
		</p>
	{:else}
		<UsageMatrix
			{plan}
			label={cellLabel}
			format={cellFigure}
			name={(speaker) => shortCountry(speaker.country_org)}
			unit={unit === 'share' ? "share of the delegation's own" : 'occurrences'}
			description="Delegations down the side, referents across the top; each cell holds the occurrences that delegation placed on that referent."
			onselect={(nextActor, nextReferent) => {
				if (!nextActor && nextReferent) sort = `referent:${nextReferent}`;
				if (nextActor && !nextReferent) columns = nextActor;
				onpick(nextActor, nextReferent);
			}}
		/>

		<p class="disclosure">
			Showing {count(plan.rows.length)} of {count(plan.disclosure.speakers)} affiliations with assigned
			mentions. {#if plan.disclosure.hiddenRows}The download includes {count(
					plan.disclosure.hiddenRows
				)} additional affiliations with {count(plan.disclosure.hiddenOccurrences)} mentions.{/if}
			{#if plan.disclosure.hiddenSufficient}{count(plan.disclosure.hiddenSufficient)} omitted affiliations
				meet the share threshold; the display also has a row limit.{/if}
			{#if plan.disclosure.silent}{count(plan.disclosure.silent)} further affiliations have no assigned
				mentions.{/if}
			{#if plan.disclosure.emptyColumns}{count(plan.disclosure.emptyColumns)}
				{plan.disclosure.emptyColumns === 1 ? 'column has' : 'columns have'} no assigned mentions among
				the displayed rows.{/if}
		</p>
	{/if}
</Figure>

<style>
	.control {
		display: inline-flex;
		align-items: center;
		gap: var(--sp-2);
	}

	.control .label {
		display: inline;
	}
</style>
