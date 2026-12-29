<script lang="ts">
	/**
	 * A count grid for the victim figures: rows down the side, columns across,
	 * each cell shaded on the paper-to-ink ramp the usage matrix uses.
	 *
	 * A table rather than a chart, as the matrix is: the numbers are the figure,
	 * a screen reader reads it as the table it is, and every cell keeps its count
	 * in print. `#lib/victims` decides the rows, the columns and the cap; this
	 * component only draws them. The rows that name no particular people sit
	 * under a rule, so they are never read as one more people in the ranking.
	 */
	import ScrollRegion from '#lib/ScrollRegion.svelte';
	import { count } from '#lib/format.js';
	import { tone } from '#lib/theme.js';
	import type { GridPlan } from '#lib/victims.js';

	interface Props {
		plan: GridPlan;
		/** Names the rows, for the corner and a screen reader. */
		rowName: string;
		/** Names the ramp, e.g. "occurrences". */
		unit: string;
		/** Announced in place of the table. */
		description: string;
		/** Column headings stand on end when there are many and they are long. */
		upright?: boolean;
		/** Optional link builder for non-zero cells (e.g. drill-down to Concordance). */
		cellHref?: (rowKey: string, columnKey: string) => string | null;
	}

	let { plan, rowName, unit, description, upright = false, cellHref }: Props = $props();

	const fill = (value: number) =>
		plan.high > 0 && value > 0 ? `${(tone(value / plan.high) * 42).toFixed(1)}%` : '0%';
	const stops = Array.from({ length: 8 }, (_, index) => (index + 0.5) / 8);
</script>

<div class="key">
	<span class="label">{unit}</span>
	<span class="ramp">
		<span class="zero">0</span>
		{#each stops as stop (stop)}
			<i style:--fill={`${(tone(stop) * 42).toFixed(1)}%`}></i>
		{/each}
		<span class="top">{plan.high > 0 ? count(plan.high) : ''}</span>
	</span>
</div>

<ScrollRegion label={description} tall>
	<table class={{ upright }}>
		<caption class="sr-only">{description}</caption>
		<thead>
			<tr>
				<th class="corner" scope="col">{rowName}</th>
				{#each plan.columns as column (column.key)}
					<th scope="col" title={column.label}><span>{column.label}</span></th>
				{/each}
				<th scope="col" class="total">All</th>
			</tr>
		</thead>
		<tbody>
			{#each plan.rows as row, r (row.key)}
				<tr class={{ rule: r === plan.ruleAt }}>
					<th scope="row" class={{ loose: row.unspecified }}>{row.label}</th>
					{#each row.cells as value, c (plan.columns[c]!.key)}
						{const href = $derived(
							value > 0 && cellHref ? cellHref(row.key, plan.columns[c]!.key) : null
						)}
						<td
							class={{ drawn: value > 0 }}
							style:--fill={fill(value)}
							title={value > 0
								? `${row.label}, ${plan.columns[c]!.label}: ${count(value)} ${unit}`
								: undefined}
						>
							{#if href}
								<a class="cell-link" {href}>{count(value)}</a>
							{:else if value > 0}
								{count(value)}
							{/if}
						</td>
					{/each}
					<td class="total">{count(row.total)}</td>
				</tr>
			{/each}
		</tbody>
	</table>
</ScrollRegion>

<style>
	.key {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--sp-2) var(--sp-4);
		margin-bottom: var(--sp-2);
		font-family: var(--sans);
		font-size: var(--step--2);
		color: var(--ink-2);
	}

	.ramp {
		display: inline-flex;
		align-items: center;
		gap: var(--sp-1);
	}

	.ramp i {
		width: 1rem;
		height: 0.55rem;
		display: inline-block;
		border: var(--hair) solid var(--rule);
		background: color-mix(in oklab, var(--ink) var(--fill), var(--paper));
	}

	.zero,
	.top {
		font-variant-numeric: tabular-nums lining-nums;
		color: var(--ink-3);
	}

	/* The full width of the plate, as every figure on the site takes it: the
	   count columns share what the row names leave. */
	table {
		width: 100%;
		border-collapse: collapse;
		font-family: var(--sans);
		font-size: var(--step--2);
		font-variant-numeric: tabular-nums lining-nums;
	}

	/* No stripe: the site's zebra row would add its own grey under the shading. */
	tbody tr:nth-child(even) {
		background: none;
	}

	th,
	td {
		padding: 0;
		font-weight: 400;
	}

	thead th {
		position: sticky;
		top: 0;
		z-index: 1;
		background: var(--paper);
		padding: 0 0 var(--sp-1);
		vertical-align: bottom;
		color: var(--ink-2);
		text-align: center;
	}

	/* Long column names stand on end, read bottom to top, as the matrix's do. */
	table.upright thead th:not(.corner, .total) span {
		display: inline-block;
		writing-mode: vertical-rl;
		transform: rotate(180deg);
		max-height: 13rem;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
		text-align: left;
	}

	.corner {
		left: 0;
		z-index: 2;
		text-align: left;
		color: var(--ink-3);
	}

	tbody th {
		position: sticky;
		left: 0;
		z-index: 1;
		min-width: 12rem;
		max-width: 16rem;
		padding: 0 var(--sp-2) 0 0;
		background: var(--paper);
		text-align: left;
		color: var(--ink);
	}

	/* The groups that name no particular people: the same row, in quieter ink. */
	tbody th.loose {
		color: var(--ink-3);
		font-style: italic;
	}

	tr.rule > * {
		border-top: var(--hair) solid var(--ink);
		padding-top: var(--sp-1);
	}

	td {
		min-width: 2.8rem;
		height: 1.5rem;
		border: var(--hair) solid var(--rule);
		text-align: center;
		color: var(--ink);
	}

	td.drawn {
		background: color-mix(in oklab, var(--ink) var(--fill), var(--paper));
	}

	.cell-link {
		display: block;
		color: inherit;
		text-decoration: none;
		line-height: 1.5rem;
	}

	.cell-link:hover {
		color: var(--blue);
		text-decoration: underline;
	}

	td.total,
	th.total {
		position: sticky;
		right: 0;
		z-index: 1;
		background: var(--paper);
		border: none;
		border-left: var(--hair) solid var(--rule);
		padding: 0 var(--sp-1) 0 var(--sp-2);
		text-align: right;
		color: var(--ink-3);
	}

	thead th.total {
		z-index: 2;
	}

	.sr-only {
		position: absolute;
		width: 1px;
		height: 1px;
		overflow: hidden;
		clip-path: inset(50%);
		white-space: nowrap;
	}
</style>
