<script lang="ts">
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import Chart from '#lib/Chart.svelte';
	import Contents from '#lib/Contents.svelte';
	import Figure from '#lib/Figure.svelte';
	import Icon from '#lib/Icon.svelte';
	import PageMeta from '#lib/PageMeta.svelte';
	import SmallMultiples from '#lib/SmallMultiples.svelte';
	import UnitField from '#lib/UnitField.svelte';
	import { provenanceOf } from '#lib/export.js';
	import type { ExportRequest } from '#lib/export.js';
	import { count, decimal, isoDate, measureLabel, percent, rateCell } from '#lib/format.js';
	import { headlineMeasure } from '#lib/headline.js';
	import {
		densest as densestYear,
		finalYear,
		loudest as loudestYear,
		overviewTotals,
		decadeShare
	} from '#lib/overview.js';
	import { PAGE_METADATA, STRUCTURED_DATA_JSON } from '#lib/seo.js';
	import { axisX, axisY, colours, grid, textStyle, tooltip } from '#lib/theme.js';
	import type { Measure } from '#lib/types.js';
	import type { EChartsOption } from 'echarts';
	import type { PageData } from './$types';

	let { data }: { data: PageData } = $props();

	/* Live chart handles, for the image half of the export. */
	let contrastFigure = $state<Chart | null>(null);
	let vocabularyFigure = $state<SmallMultiples | null>(null);
	/** Which population the Overview Plate 1 share line divides by. */
	let contrastPopulation = $state<'all' | 'substantive'>('all');

	/**
	 * Both overview figures read the same annual artefact, so both export it
	 * whole: every term, in all four units, plus the substantive-turn rates.
	 */
	function annualTable(title: string, filters: string[]): ExportRequest {
		const rows: (string | number | null)[][] = [];
		for (const [name, measure] of Object.entries(data.series.terms) as [string, Measure][]) {
			const sub = data.series.substantive?.terms[name];
			data.series.periods.forEach((period, index) => {
				rows.push([
					String(period),
					name,
					measure.register ?? null,
					data.series.corpus.speeches[index]!,
					data.series.corpus.words[index]!,
					measure.speeches[index] ?? null,
					measure.speech_rate[index] ?? null,
					data.series.substantive?.speeches[index] ?? null,
					sub?.speeches[index] ?? null,
					sub?.speech_rate[index] ?? null,
					measure.occurrences?.[index] ?? null,
					measure.token_rate?.[index] ?? null
				]);
			});
		}
		return {
			title,
			columns: [
				'year',
				'measure',
				'register',
				'corpus_speeches',
				// Words, by this study's own tokenizer: what every per-100,000 figure divides by.
				'corpus_words',
				'speeches',
				'speech_rate',
				'substantive_corpus_speeches',
				'substantive_speeches',
				'substantive_speech_rate',
				'occurrences',
				'token_rate_per_100k'
			],
			rows,
			provenance: provenanceOf(data.series.meta, 'series/annual.json'),
			filters,
			scope: 'every term in the annual artefact, in all four units plus substantive-turn shares'
		};
	}

	const years = $derived(data.series.periods as number[]);
	const corpus = $derived(data.series.corpus);
	/* Keep the overview consistent with the chronology, actors and concordance. */
	const headline = $derived(headlineMeasure(Object.keys(data.series.terms)) ?? 'genocide');
	const genocide = $derived(data.series.terms[headline]!);
	/** The last whole year, and the part-year after it where the record stops mid-year. */
	const final = $derived(finalYear(data.series));

	const sum = (values: number[]) => values.reduce((a, b) => a + b, 0);

	/* The headline figures, and the two years the page names: `#lib/overview`. */
	const totals = $derived(overviewTotals(data.series, genocide));

	/* The two titles, written once: the figures carry them and so does the
	   contents, and a slug derived from two copies of a string is a deep link
	   waiting to break. An en dash rather than `&ndash;`, because these are
	   values now and not markup. */
	const period = $derived(`${years[0]}–${years[years.length - 1]}`);
	const FIGURES = $derived([
		{ title: `Occurrences and share of speeches, ${period}` },
		{ title: `The vocabulary, word by word, ${period}` }
	]);

	const densest = $derived(densestYear(years, genocide));
	const loudest = $derived(loudestYear(years, genocide));
	const index1994 = $derived(years.indexOf(1994));

	/* The two decades the trend is read between, each with and without the
	   presidency's procedural turns. */
	const nineties = $derived(decadeShare(data.series, headline, 1990));
	const twenties = $derived(decadeShare(data.series, headline, 2020));

	const rateInference = $derived(data.breaks.inference.series[headline]?.speech_rate ?? null);

	/* The central figure: the same phenomenon counted two ways, on one pair of
	   axes, so the disagreement between them is the thing you see first.

	   Both series are drawn in ink and labelled where they end. The accent is
	   for what a reader can act on, so it never enters the plot; the two series
	   are told apart by mark and by weight, which survives greyscale and print
	   in a way a two-colour key does not. */
	const activeShareRates = $derived(
		contrastPopulation === 'substantive' && data.series.substantive?.terms[headline]
			? data.series.substantive.terms[headline]!.speech_rate
			: genocide.speech_rate
	);

	const contrast: EChartsOption = $derived.by(() => {
		const p = $colours;
		const partial = final.partial;
		const rates = activeShareRates;
		const mainRates =
			partial !== null ? rates.map((v, idx) => (idx === partial ? null : v)) : rates;
		const partialRates =
			partial !== null && partial > 0
				? rates.map((v, idx) =>
						idx === partial - 1
							? { value: v, symbol: 'none' }
							: idx === partial
								? {
										value: v,
										symbol: 'emptyCircle',
										symbolSize: 6,
										itemStyle: { color: p.paper, borderColor: p.ink, borderWidth: 2 }
									}
								: null
					)
				: null;
		const shareAxisName =
			contrastPopulation === 'substantive'
				? 'share of non-procedural speeches that year'
				: 'share of all speeches held that year';
		return {
			textStyle,
			aria: { enabled: true, decal: { show: false } },
			grid: grid(false),
			tooltip: {
				...tooltip(p),
				trigger: 'axis',
				axisPointer: { type: 'shadow' },
				formatter: (params: unknown) => {
					const items = (Array.isArray(params) ? params : [params]) as { dataIndex?: number }[];
					const idx = items[0]?.dataIndex ?? 0;
					const yr = years[idx];
					const occ = genocide.occurrences?.[idx] ?? 0;
					const rate = rates[idx];
					const tag = idx === partial ? ' (partial year)' : '';
					const shareLabel =
						contrastPopulation === 'substantive'
							? 'Share of non-procedural speeches'
							: 'Share of speeches';
					return (
						`<strong>${yr}${tag}</strong><br>` +
						`Occurrences: <strong>${count(occ)}</strong><br>` +
						`${shareLabel}: <strong>${rate == null ? 'withheld' : percent(rate)}</strong>`
					);
				}
			},
			xAxis: { ...axisX(p), type: 'category', data: years },
			yAxis: [
				{
					...axisY(p),
					type: 'value',
					name: 'occurrences',
					nameTextStyle: { color: p.inkFaint, fontSize: 11, align: 'left' }
				},
				{
					...axisY(p),
					type: 'value',
					name: shareAxisName,
					nameTextStyle: { color: p.inkFaint, fontSize: 11, align: 'right' },
					splitLine: { show: false },
					axisLabel: { ...axisY(p).axisLabel, formatter: (v: number) => `${(v * 100).toFixed(0)}%` }
				}
			],
			series: [
				{
					name: 'Occurrences',
					type: 'bar',
					data: (genocide.occurrences ?? []).map((value, index) =>
						index === partial
							? {
									value,
									itemStyle: {
										color: 'transparent',
										borderColor: p.inkSoft,
										borderWidth: 1,
										borderType: 'dashed' as const
									}
								}
							: value
					),
					itemStyle: { color: p.inkSoft },
					barMaxWidth: 22,
					markLine: undefined
				},
				{
					name: 'Share of speeches',
					type: 'line',
					yAxisIndex: 1,
					data: mainRates,
					smooth: false,
					symbol: 'circle',
					symbolSize: 5,
					lineStyle: { color: p.ink, width: 2 },
					itemStyle: { color: p.ink }
				},
				...(partialRates
					? [
							{
								name: 'Partial year share',
								type: 'line' as const,
								yAxisIndex: 1,
								data: partialRates,
								smooth: false,
								lineStyle: { color: p.ink, width: 2, type: 'dashed' as const },
								itemStyle: { color: p.ink }
							}
						]
					: [])
			]
		};
	});

	/* The six words this study is a contrast between, one row each.

	   This figure was *Register share* until R7: six lines, one per family of
	   vocabulary, each counting a speech that used any word of the family. A
	   reader watching the legal line move could not tell which of six words had
	   moved it, and the families were a grouping this project invented and then
	   published as though it were a property of the record. What is drawn now is
	   words — a single term to a row, and nothing added together anywhere.

	   Six of twenty-eight is still a choice, and it is this one: the word, the
	   three treaty phrases the Council reaches for beside it, and the two that
	   name mass violence without qualifying it at all. Whether *genocide*
	   displaces *massacre* is the study's question rather than a side issue. The
	   chronology holds every term and composes any set of them, and the caveat
	   under this figure says so.

	   Colour is the register the word sits on, which is what a register is for
	   since R7 — a shelf, not a sum. The three legal phrases therefore share a
	   hue, and that is the shelf saying so. The colours are CSS custom properties
	   rather than resolved literals: this figure is markup, not a canvas, so it
	   follows the theme without redrawing. */
	const SHOWN_TERMS = [
		'ethnic_cleansing',
		'crimes_against_humanity',
		'war_crimes',
		'massacre',
		'mass_killing'
	];

	const termRows = $derived.by(() => {
		const held = corpus.speeches.reduce((a, b) => a + b, 0);
		// The headline first, then the rest in the declared order. A term absent
		// from an archived artefact is skipped rather than drawn as a flat zero.
		return [headline, ...SHOWN_TERMS]
			.filter((name) => name in data.series.terms)
			.map((name) => {
				const series = data.series.terms[name]!;
				const bearing = series.speeches.reduce((a, b) => a + b, 0);
				const register = series.register ?? 'core';
				return {
					name: measureLabel(name),
					values: series.speech_rate,
					colour: `var(--reg-${register})`,
					register,
					summary: percent(held ? bearing / held : 0)
				};
			});
	});

	/** The names actually drawn, for the download's filter line. */
	const drawn = $derived(termRows.map((row) => row.name));

	/**
	 * Which year columns carry a reference date, and what those dates were.
	 * A year can carry several, so they are gathered rather than the last one
	 * silently winning.
	 */
	const eventTicks = $derived.by(() => {
		// A plain record, not a Map: this is an accumulator built and consumed
		// inside one derivation, so it never needs to be reactive.
		const byIndex: Record<number, string[]> = {};
		for (const event of data.overlay.events) {
			const index = years.indexOf(event.year);
			if (index < 0) continue;
			(byIndex[index] ??= []).push(`${isoDate(event.date)} — ${event.label}`);
		}
		return Object.entries(byIndex)
			.map(([index, labels]) => ({ index: Number(index), title: labels.join('\n') }))
			.sort((a, b) => a.index - b.index);
	});

	/* Read in place of the drawing, and it names the base too: an accessible
	   description that stops at "the share of speeches" leaves the reader who
	   cannot see the axis with exactly the ambiguity the axis was rewritten to
	   remove. */
	const contrastDescription = $derived(
		`Bar and line chart, ${period}. Bars count occurrences of the word by year; the line is ` +
			`the share of all speeches held that year that used it, highest in ${densest}. ` +
			`Across the corpus that is ${count(totals.bearing)} of ${count(totals.speeches)} speeches, ` +
			`${percent(totals.bearing / totals.speeches)}.`
	);

	/* The corpus counted in units of a thousand speeches: 168 squares, of
	   which the speeches that mention the word fill four. A share a reader can
	   count is the programme's way of setting a headline number. */
	const UNIT = 1000;
	const fieldDescription = $derived(
		`${count(totals.speeches)} speeches drawn as ${Math.round(totals.speeches / UNIT)} squares of ` +
			`${count(UNIT)} each; the ${Math.round(totals.bearing / UNIT)} filled squares are the ` +
			`${count(totals.bearing)} speeches that mention genocide, ${percent(
				totals.bearing / totals.speeches
			)} of all speeches.`
	);

	function drillYear(params: { name?: string }) {
		if (!params.name) return;
		void goto(`${resolve('/concordance')}?term=genocide&from=${params.name}&to=${params.name}`);
	}
</script>

<PageMeta meta={PAGE_METADATA['/']} structuredData={STRUCTURED_DATA_JSON} />

<article>
	<header class="lede grid">
		<h1><mark>Genocide</mark> in Security Council debates</h1>
		<p class="standfirst">
			Between {years[0]} and {years[years.length - 1]}, the UN Security Council records contain {count(
				totals.speeches
			)} speeches from {count(totals.meetings)} meetings. Of these, {count(totals.bearing)} ({percent(
				totals.bearing / totals.speeches
			)}) mention <mark>genocide</mark> or related forms, such as <em>genocidal</em>. Explore when
			the word appears, who uses it and what the surrounding passages say.
		</p>
	</header>

	<!-- The headline numbers, counted. The field draws the whole corpus in
	     units and fills the speeches that carry the word; the four numbers are
	     set beneath it in one weight of type, each with its base. -->
	<section class="tally" aria-label="The corpus in numbers">
		<UnitField
			total={totals.speeches}
			part={totals.bearing}
			unit={UNIT}
			description={fieldDescription}
		/>
		<p class="key">
			<span class="swatch ink" aria-hidden="true"></span>
			One square is {count(UNIT)} speeches; a filled square, speeches that mention the word.
		</p>
		<dl class="figures grid">
			<div>
				<dt class="label">Speeches in the corpus</dt>
				<dd>{count(totals.speeches)}</dd>
				<p>
					across {count(totals.meetings)} meeting records, {decimal(totals.words / 1e6)} million words
				</p>
			</div>
			<div>
				<dt class="label">Speeches using {measureLabel(headline)}</dt>
				<dd>{count(totals.bearing)}</dd>
				<p>
					{percent(totals.bearing / totals.speeches)}<a
						class="note-ref"
						href="#english-record"
						aria-describedby="english-record"
					>
						†
					</a>
					of all speeches. Forms such as
					<em>genocide</em>
					and <em>genocidal</em> count together.
				</p>
			</div>
			<div>
				<dt class="label">Occurrences of the word</dt>
				<dd>{count(totals.occurrences)}</dd>
				<p>{decimal(totals.occurrences / totals.bearing)} per speech that uses it</p>
			</div>
			<div>
				<dt class="label">Peak year by share</dt>
				<dd>{densest}</dd>
				<p>the largest proportion of speeches; {loudest} had the most occurrences</p>
			</div>
		</dl>
	</section>

	<Contents figures={FIGURES} />

	<section class="finding side-head">
		<h2 id="counts-and-speech-volume">Counts and speech volume</h2>
		<div>
			<p>
				The records contain {count(Math.max(...(genocide.occurrences ?? [])))} occurrences in {loudest},
				compared with {count(genocide.occurrences?.[index1994] ?? 0)} in 1994. Annual speech numbers also
				changed: {years[final.complete]}, the last year the record covers whole, has {decimal(
					corpus.speeches[final.complete]! / corpus.speeches[0]!
				)} times the first year's total. {#if final.partial !== null && final.ends}The record ends
					on {isoDate(final.ends)}, so {years[final.partial]} is a part-year: its counts are drawn as
					an outline and are not comparable with a full year's; its share of speeches is.{/if}
				Compare counts with the share of speeches using the term to distinguish repeated mentions from
				wider use across speeches.
			</p>
			{#if nineties && twenties}
				<p>
					Whether the word is more common than in the 1990s depends on which speeches are counted.
					Over all speeches its share went from {percent(nineties.all)} to {percent(twenties.all)} in
					the 2020s. Without the presidency's procedural turns, which fell from {percent(
						nineties.procedural
					)} to
					{percent(twenties.procedural)} of the record, it went from {percent(nineties.substantive)} to
					{percent(twenties.substantive)}. The second pair is the better comparison between decades.
					<a href="{resolve('/chronology')}?unit=substantive_rate">See it by year</a>, or
					<a href="{resolve('/methods')}#procedural-turns">read why</a>.
				</p>
			{/if}
		</div>
	</section>

	<Figure
		fullscreen
		onfullscreenchange={() => contrastFigure?.resize()}
		title={FIGURES[0]!.title}
		question="Did the Council come to talk about genocide more, or only to talk more?"
		source="04_series.py → series/annual.json"
		download={{
			name:
				contrastPopulation === 'substantive'
					? ['unsc', 'occurrences-and-share', 'substantive']
					: ['unsc', 'occurrences-and-share'],
			table: () =>
				annualTable('Occurrences and share of speeches', [
					`drawn: ${headline} — occurrences and ${contrastPopulation === 'substantive' ? 'substantive ' : ''}share of speeches`
				]),
			chart: () => contrastFigure?.svg() ?? null
		}}
	>
		{#snippet controls()}
			{#if data.series.substantive?.terms[headline]}
				<div class="segmented" role="group" aria-label="Speeches counted in the share">
					<button
						type="button"
						aria-pressed={contrastPopulation === 'all'}
						onclick={() => (contrastPopulation = 'all')}
					>
						All turns
					</button>
					<button
						type="button"
						aria-pressed={contrastPopulation === 'substantive'}
						onclick={() => (contrastPopulation = 'substantive')}
					>
						Without procedural turns
					</button>
				</div>
			{/if}
		{/snippet}
		{#snippet reading()}
			<p>
				Bars count occurrences (left axis); the line shows the percentage of {contrastPopulation ===
				'substantive'
					? 'non-procedural'
					: 'all'} speeches using the term (right axis). Select a year to read matching passages.
			</p>
		{/snippet}
		{#snippet caveat()}
			<p>
				A speech counts once in the share, however often it repeats the word.
				{#if nineties && twenties}Procedural turns by the presidency make up less of the record than
					they did, which changes the trend: see
					<a href="#counts-and-speech-volume">the two shares</a>.{/if}
			</p>
		{/snippet}
		<Chart
			bind:this={contrastFigure}
			option={contrast}
			height="400px"
			description={contrastDescription}
			onclick={drillYear}
		/>
		<details class="data-table">
			<summary><Icon icon={ChevronRight} />View annual values as a table</summary>
			<table>
				<thead>
					<tr>
						<th>Year</th><th class="num">Occurrences</th><th class="num">
							{contrastPopulation === 'substantive'
								? 'Share of non-procedural speeches'
								: 'Share of speeches'}
						</th>
					</tr>
				</thead><tbody>
					{#each years as year, index (year)}<tr>
							<td>
								<a href={`${resolve('/concordance')}?term=genocide&from=${year}&to=${year}`}>
									{year}
								</a>
							</td><td class="num">{count(genocide.occurrences?.[index] ?? 0)}</td><td class="num">
								{rateCell(activeShareRates[index])}
							</td>
						</tr>{/each}
				</tbody>
			</table>
		</details>
	</Figure>

	<section class="finding side-head">
		<h2>Testing for a change</h2>
		<p>
			{#if rateInference?.accepted}The test for <em>{measureLabel(headline)}</em> identifies {rateInference.label}
				as the best-supported split; the later share is {decimal(rateInference.ratio ?? 0)} times the
				earlier share.{:else}The test for <em>{measureLabel(headline)}</em> does not support a split into
				two rates.{/if} This comparison summarises two periods. It neither dates a historical turning
			point nor explains why usage changed.
			<a href="{resolve('/methods')}#change-points">How the test works</a>.
		</p>
	</section>

	<Figure
		fullscreen
		title={FIGURES[1]!.title}
		question="How does use of genocide compare with related terms over time?"
		source="04_series.py → series/annual.json"
		note="Each row is scaled to its own maximum · the number at the right is the share of all {count(
			totals.speeches
		)} speeches in the period"
		download={{
			name: ['unsc', 'vocabulary-word-by-word'],
			table: () => annualTable('The vocabulary, word by word', [`drawn: ${drawn.join(', ')}`]),
			chart: () => vocabularyFigure?.svg() ?? null
		}}
	>
		{#snippet reading()}
			<p>
				Each row shows the share of that year's speeches containing one term. Colour groups related
				terms. The percentage on the right summarises the whole period. Follow the shape within a
				row to locate rises and falls, then explore the corresponding years in Chronology.
			</p>
		{/snippet}
		{#snippet caveat()}
			<p>
				<strong>Terms are shown separately</strong>, and these {termRows.length} rows are a selection
				from {Object.keys(data.series.terms).length} terms: choose your own on
				<a href={resolve('/chronology')}>Chronology</a>.
				<strong>Each row uses its own vertical scale</strong>, so compare trends within a row rather
				than heights across rows; read overall levels on the right.
			</p>
		{/snippet}
		<SmallMultiples
			bind:this={vocabularyFigure}
			rows={termRows}
			periods={years}
			events={eventTicks}
			eventsLabel={`${data.overlay.events.length} reference dates in ${eventTicks.length} ${eventTicks.length === 1 ? 'year' : 'years'}`}
			description="One row per word, each the share of all speeches held that year that use it, scaled to its own maximum."
		/>
		<details class="data-table">
			<summary><Icon icon={ChevronRight} />View the drawn shares as a table</summary>
			<table>
				<thead>
					<tr>
						<th>Year</th>{#each termRows as row (row.name)}<th class="num">{row.name}</th>{/each}
					</tr><tr class="register">
						<th>Register</th>{#each termRows as row (row.name)}<th class="num">
								{row.register}
							</th>{/each}
					</tr>
				</thead><tbody>
					{#each years as year, index (year)}<tr>
							<td>{year}</td>{#each termRows as row (row.name)}<td class="num">
									{rateCell(row.values[index])}
								</td>{/each}
						</tr>{/each}
				</tbody>
			</table>
		</details>
	</Figure>

	<!-- A route, not a menu. The standfirst asks when the word appears, who
	     uses it and what the passages say; each step answers one of those, in
	     that order. The masthead already lists every section, and repeating all
	     seven here made the foot of the page a second navigation bar (design
	     audit of 19 September 2026, "a menu, not a route"). -->
	<section class="onward">
		<h2>Test a claim against the record</h2>
		<ol class="onward-list">
			<li>
				<a href={resolve('/chronology')}>
					<strong>Chronology</strong>
					<span>
						When the word was used. Set it beside related terms and {data.overlay.events.length}
						{data.overlay.events.length === 1 ? 'reference date' : 'reference dates'}, year by year
						or month by month.
					</span>
				</a>
			</li>
			<li>
				<a href={resolve('/actors')}>
					<strong>Actors</strong>
					<span>
						Who used it, measured against each speaker's own speeches, with Council membership.
					</span>
				</a>
			</li>
			<li>
				<a href={resolve('/concordance')}>
					<strong>Concordance</strong>
					<span>
						What was said. All {count(sum(data.series.terms.genocide!.occurrences ?? []))} matches for
						<code>genocid*</code>, each with its sentence and the meeting symbol to cite.
					</span>
				</a>
			</li>
		</ol>
	</section>
</article>

<style>
	/* The title on the grid: eight columns of twelve, the standfirst under it
	   at the prose measure. */
	.lede {
		margin-bottom: var(--sp-4);
	}

	.lede h1 {
		grid-column: 1 / span 12;
		margin-bottom: var(--sp-2);
	}

	@media (min-width: 64rem) {
		.lede h1 {
			grid-column: 1 / span 9;
		}
	}

	.lede h1 mark {
		padding: 0 0.1em;
	}

	.standfirst {
		grid-column: 1 / span 12;
		max-width: var(--measure);
		font-size: var(--step-1);
		line-height: 1.5;
		color: var(--ink-2);
	}

	.standfirst em {
		color: var(--ink);
		font-style: italic;
	}

	/* The counted corpus: the field, its key, then the four numbers set in one
	   weight between two rules. No tile, no panel, no radius. */
	/* The stack from the field to Plate 1 is kept tight so the plate's rule
	   crosses a 900px fold: the first viewport promises the plate. */
	.tally {
		margin: 0 0 var(--sp-5);
		padding-top: var(--sp-3);
		border-top: var(--heavy) solid var(--ink);
	}

	.key {
		display: flex;
		align-items: center;
		gap: var(--sp-2);
		margin: var(--sp-2) 0 0;
		font-size: var(--step--1);
		color: var(--ink-3);
	}

	.swatch {
		width: 0.625rem;
		height: 0.625rem;
		flex: none;
		border: var(--hair) solid var(--ink);
	}

	.swatch.ink {
		background: var(--ink);
	}

	/* The key has to agree with the field it keys, and the field fills its
	   counted squares in the reader's own text colour under forced colours. */
	@media (forced-colors: active) {
		.swatch.ink {
			background: CanvasText;
		}
	}

	.figures {
		row-gap: var(--sp-4);
		margin: var(--sp-4) 0 0;
		padding-top: var(--sp-3);
		border-top: var(--hair) solid var(--ink);
	}

	.figures > div {
		grid-column: span 12;
	}

	@media (min-width: 40rem) {
		.figures > div {
			grid-column: span 6;
		}
	}

	@media (min-width: 64rem) {
		.figures > div {
			grid-column: span 3;
		}
	}

	.figures dt {
		color: var(--ink-3);
		font-weight: 500;
	}

	.figures dd {
		margin: var(--sp-1) 0 var(--sp-1);
		font-family: var(--sans);
		font-size: var(--step-5);
		font-weight: 700;
		letter-spacing: -0.02em;
		font-variant-numeric: tabular-nums lining-nums;
		line-height: 1;
	}

	.figures p {
		margin: 0;
		font-size: var(--step--1);
		color: var(--ink-3);
	}

	.finding {
		margin: 0 0 var(--sp-4);
	}

	.finding h2 {
		margin-bottom: 0.25em;
	}

	.finding p {
		max-width: var(--measure);
	}

	.onward {
		margin-top: var(--sp-8);
	}

	.onward h2 {
		font-size: var(--step-3);
	}

	/* The route: separated by rules and space, never by boxes. An ordered list,
	   because the order is the standfirst's; no printed numbers, because the
	   three questions it answers already say which comes first. */
	.onward-list {
		list-style: none;
		margin: 0;
		padding: 0;
		border-top: var(--hair) solid var(--ink);
	}

	.onward-list li {
		border-bottom: var(--hair) solid var(--rule);
	}

	.onward-list a {
		display: grid;
		grid-template-columns: 11rem minmax(0, 1fr);
		gap: var(--sp-4);
		align-items: baseline;
		padding: var(--sp-3) 0;
		text-decoration: none;
		color: inherit;
	}

	.onward-list strong {
		font-family: var(--sans);
		font-size: var(--step-1);
		font-weight: 700;
		color: var(--ink);
	}

	.onward-list span {
		font-family: var(--sans);
		font-size: var(--step--1);
		line-height: 1.5;
		color: var(--ink-2);
	}

	.onward-list a:hover strong {
		color: var(--blue);
		text-decoration: underline;
		text-decoration-thickness: 2px;
		text-underline-offset: 0.15em;
	}

	@media (max-width: 44rem) {
		.onward-list a {
			grid-template-columns: minmax(0, 1fr);
		}
	}

	/* The marker that sends the share to the footer's note on the English
	   record, which qualifies every count on the site but sat 3,400px below
	   the first of them (review of 19 September 2026). */
	.note-ref {
		font-size: var(--step--2);
		vertical-align: super;
		line-height: 0;
		padding-inline: 0.1em;
		text-decoration: none;
	}

	/* The register under each term's name: the key to the colours, in a table
	   a reader can copy. Quiet, because it qualifies the header above it. */
	.data-table .register th {
		font-weight: 400;
		color: var(--ink-3);
	}

	/* `.data-table` itself is in `app.css`: three routes open a table this way. */
</style>
