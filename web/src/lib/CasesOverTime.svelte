<script lang="ts">
	/**
	 * Cases over time: which situations the word is applied to, year by year,
	 * and how much of its use is applied to none.
	 *
	 * A renderer over `#lib/timeline`, which decides what is stacked and when a
	 * share is withheld. Two panels on one year axis, so a reader can line up a
	 * change in the cases with a change in the no-case share without a second
	 * scale on the same plot. A bar opens that case in that year in the
	 * concordance.
	 *
	 * Where other models are published, the tooltip and the table say how many of
	 * a count another model labelled differently. The bars do not: a mark on the stack would
	 * read as another model placing those occurrences in another case, and the
	 * count covers a difference in any label.
	 */
	import type { BarSeriesOption, EChartsOption, LineSeriesOption } from 'echarts';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import Chart from '#lib/Chart.svelte';
	import Figure from '#lib/Figure.svelte';
	import Icon from '#lib/Icon.svelte';
	import ScrollRegion from '#lib/ScrollRegion.svelte';
	import { provenanceOf } from '#lib/export.js';
	import type { ExportRequest } from '#lib/export.js';
	import { count, percent } from '#lib/format.js';
	import {
		axisX,
		axisY,
		categoricalData,
		colours,
		legend,
		textStyle,
		tooltip
	} from '#lib/theme.js';
	import {
		OTHER_CASES,
		TIMELINE_COLUMNS,
		timelineExportRows,
		timelineLink,
		timelinePlan
	} from '#lib/timeline.js';
	import { listOf, runFile } from '#lib/usage.js';
	import type { Usage } from '#lib/types.js';

	/** `run`: the page's choice of model, for the links; empty for the default. */
	let { data, status, run }: { data: Usage; status: string | null; run: string } = $props();

	const plan = $derived(timelinePlan(data));
	const others = $derived(
		listOf(
			data.runs.filter((entry) => entry.run_id !== data.model.run_id).map((entry) => entry.label)
		)
	);
	let chart = $state<Chart | null>(null);

	/** "4 differ", or nothing where the models agree or only one is published. */
	const differing = (contested: number[] | null, at: number): string => {
		const n = contested?.[at] ?? 0;
		return n ? `${count(n)} ${n === 1 ? 'differs' : 'differ'}` : '';
	};

	const option: EChartsOption = $derived.by(() => {
		const p = $colours;
		const fills = categoricalData(p);
		const labels = plan.years.map(String);
		return {
			textStyle,
			// No hatch: on this site a hatch means a withheld value (see the overview).
			aria: { enabled: true, decal: { show: false } },
			// The system's legend, pager in ink, with a square key for a bar.
			legend: {
				...legend(p),
				itemWidth: 10,
				itemHeight: 10,
				itemGap: 14,
				data: plan.series.map((s) => s.label)
			},
			grid: [
				{
					left: 2,
					right: 16,
					top: 44,
					height: '56%',
					outerBoundsMode: 'same',
					outerBoundsContain: 'axisLabel'
				},
				{
					left: 2,
					right: 16,
					top: '76%',
					bottom: 4,
					outerBoundsMode: 'same',
					outerBoundsContain: 'axisLabel'
				}
			],
			tooltip: {
				...tooltip(p),
				trigger: 'axis',
				axisPointer: { type: 'shadow' },
				// One box for the whole year, whichever panel is hovered: the named
				// cases, what the pooled remainder holds, and the no-case share with
				// the count it is a share of. Each count is followed by how many of it
				// another model labelled differently, and a last line says in what.
				formatter: (params: unknown) => {
					const [first] = params as { dataIndex: number }[];
					const at = first?.dataIndex ?? 0;
					const lines = plan.series
						.filter((s) => s.counts[at])
						.map((s) => {
							const differ = differing(s.contested, at);
							const held =
								s.id === OTHER_CASES
									? ` (${plan.pooled[at]!.map((o) => `${o.label} ${count(o.count)}`).join(', ')})`
									: '';
							return `${s.label}: ${count(s.counts[at]!)}${differ && `, ${differ}`}${held}`;
						});
					const key = plan.series.some((s) => differing(s.contested, at))
						? [
								'<em>differ: another model gave at least one different label, not always for the case</em>'
							]
						: [];
					const share = plan.noCaseShare[at];
					const noCase =
						share === null || share === undefined
							? `Applied to no case: ${count(plan.noCase[at] ?? 0)} of ${count(plan.eligible[at] ?? 0)} (share withheld)`
							: `Applied to no case: ${percent(share)} of ${count(plan.eligible[at] ?? 0)}`;
					return [`<strong>${plan.years[at]}</strong>`, ...lines, noCase, ...key].join('<br>');
				}
			},
			axisPointer: { link: [{ xAxisIndex: 'all' }] },
			xAxis: [
				{ ...axisX(p), type: 'category', data: labels, gridIndex: 0, axisLabel: { show: false } },
				{ ...axisX(p), type: 'category', data: labels, gridIndex: 1 }
			],
			yAxis: [
				{
					...axisY(p),
					type: 'value',
					gridIndex: 0,
					name: 'occurrences applied to a case',
					nameTextStyle: { color: p.inkFaint, fontSize: 11, align: 'left' }
				},
				{
					...axisY(p),
					type: 'value',
					gridIndex: 1,
					min: 0,
					max: 1,
					splitNumber: 2,
					name: 'share applied to no case',
					nameTextStyle: { color: p.inkFaint, fontSize: 11, align: 'left' },
					axisLabel: { ...axisY(p).axisLabel, formatter: (v: number) => `${(v * 100).toFixed(0)}%` }
				}
			],
			series: [
				...plan.series.map((s, at): BarSeriesOption => ({
					name: s.label,
					type: 'bar',
					stack: 'cases',
					xAxisIndex: 0,
					yAxisIndex: 0,
					data: s.counts,
					barMaxWidth: 14,
					itemStyle: { color: fills[at % fills.length], borderColor: p.paper, borderWidth: 0.75 },
					tooltip: { valueFormatter: (v) => count(v as number) }
				})),
				{
					name: 'Applied to no case',
					type: 'line',
					xAxisIndex: 1,
					yAxisIndex: 1,
					data: plan.noCaseShare,
					connectNulls: false,
					showSymbol: true,
					symbol: 'circle',
					symbolSize: (_val: unknown, params: { dataIndex: number }) => {
						const i = params.dataIndex;
						return plan.noCaseShare[i - 1] == null && plan.noCaseShare[i + 1] == null ? 5 : 0;
					},
					lineStyle: { color: p.ink, width: 1.5 },
					itemStyle: { color: p.ink },
					tooltip: { valueFormatter: (v) => (v == null ? '—' : percent(v as number)) }
				} satisfies LineSeriesOption
			]
		};
	});

	/** A case in a year, in the concordance; the pooled remainder has no single page. */
	const href = (id: string, year: number) => {
		const query = timelineLink(id, year, run);
		return query ? `${resolve('/concordance')}?${query}` : null;
	};

	function open(params: { seriesName?: string; name?: string }) {
		const series = plan.series.find((s) => s.label === params.seriesName);
		const year = Number(params.name);
		if (!series || !Number.isInteger(year)) return;
		const query = timelineLink(series.id, year, run);
		if (query) void goto(`${resolve('/concordance')}?${query}`);
	}

	const busiest = $derived.by(() => {
		let best = { year: 0, total: 0 };
		plan.years.forEach((year, at) => {
			const total = plan.series.reduce((sum, s) => sum + s.counts[at]!, 0);
			if (total > best.total) best = { year, total };
		});
		return best;
	});

	function table(): ExportRequest {
		return {
			title: 'Cases over time',
			columns: TIMELINE_COLUMNS,
			rows: timelineExportRows(data),
			provenance: provenanceOf(data.meta, runFile(data, 'usage')),
			status,
			filters: [
				`stacked: the ${plan.series.length - 1} leading cases and the rest pooled`,
				`share withheld below ${data.minimum_occurrences} occurrences in a year`
			],
			scope:
				'every year and every referent the run assigned, including the no-case categories ' +
				'the chart shows only as a share'
		};
	}
</script>

<Figure
	title="Cases over time"
	question="Which situations is the word applied to in each year, and how often to none?"
	source="15_usage.py → usage/usage.json"
	note="Bars count occurrences {data.model
		.label} applied to a case; the line below is a share of all of them."
	download={{
		name: ['unsc', 'usage', 'cases-over-time', data.model.run_id],
		table,
		chart: () => chart?.svg() ?? null
	}}
>
	{#snippet reading()}
		<p>
			Each bar stacks one year's occurrences by the case {data.model.label} assigned, leading cases in
			their own colours, the rest pooled. The line below is the share applied to no case: the Convention,
			a tribunal or office name, or a general formula. {#if plan.compared}The tooltip and table
				count occurrences another model labelled differently.{/if} Select a bar to read its passages.
		</p>
	{/snippet}
	{#snippet caveat()}
		<p>
			These are a model's labels, not yet checked against a human reading. Before 1992 a year holds
			few occurrences, so one wrong label moves it; the share is withheld below {count(
				data.minimum_occurrences
			)} occurrences. {#if plan.compared}A disagreement may concern any label, not only the case; it
				measures stability between models, not error.{/if}
		</p>
	{/snippet}
	{#snippet more()}
		{#if busiest.total}<p>
				The busiest year for cases is {busiest.year}, with {count(busiest.total)} occurrences.
			</p>{/if}
		<p>
			Historical referents such as the Holocaust are stacked with the cases, because a speaker
			applies the word to them as to a situation. A case the controlled list does not hold yet joins
			the pooled remainder.
		</p>
	{/snippet}

	{#if plan.refusal}
		<p class="refusal">{data.model.label} carries no dated occurrences to lay on a timeline.</p>
	{:else}
		<Chart
			bind:this={chart}
			{option}
			height="460px"
			description="Stacked bars of occurrences per year by case, and a line of the share applied to no case."
			onclick={open}
		/>
		<!-- The chart's drill-down answers a pointer only; the table gives every
		     bar to the keyboard and to a screen reader, each count a link to the
		     same concordance view a click on the bar opens. -->
		<details class="data-table">
			<summary><Icon icon={ChevronRight} />View the stacked counts as a table</summary>
			{#if plan.compared}
				<p class="table-note">
					<em>Differ</em> counts the occurrences to which another model ({others}) gave at least one
					different label, not always for the case. Nothing is added where no difference was
					recorded.
				</p>
			{/if}
			<ScrollRegion label="Cases over time table">
				<table>
					<thead>
						<tr>
							<th>Year</th>{#each plan.series as s (s.id)}<th class="num">{s.label}</th>{/each}<th
								class="num"
							>
								Applied to no case
							</th>
						</tr>
					</thead><tbody>
						{#each plan.years as year, at (year)}<tr>
								<td>{year}</td>{#each plan.series as s (s.id)}{const n = $derived(
										s.counts[at] ?? 0
									)}{const to = $derived(n ? href(s.id, year) : null)}{const differ = $derived(
										differing(s.contested, at)
									)}<td class="num">
										{#if to}<a href={to}>{count(n)}</a>{:else}{count(n)}{/if}
										{#if differ}<span class="differ">{differ}</span>{/if}
									</td>{/each}<td class="num">
									{plan.noCaseShare[at] == null
										? `withheld (${count(plan.noCase[at] ?? 0)} of ${count(plan.eligible[at] ?? 0)})`
										: percent(plan.noCaseShare[at]!)}
								</td>
							</tr>{/each}
					</tbody>
				</table>
			</ScrollRegion>
		</details>
	{/if}
</Figure>

<style>
	.refusal {
		font-family: var(--sans);
		font-size: var(--step--1);
		color: var(--ink-3);
		max-width: var(--measure-notes);
	}

	.table-note {
		margin: var(--sp-2) 0;
		font-size: var(--step--1);
		color: var(--ink-2);
		max-width: var(--measure-notes);
	}

	/* On its own line, so the counts above it still align on the right. */
	.differ {
		display: block;
		color: var(--ink-3);
		white-space: nowrap;
	}
</style>
