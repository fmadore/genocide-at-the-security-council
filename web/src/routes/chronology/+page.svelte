<script lang="ts">
	import ScrollRegion from '#lib/ScrollRegion.svelte';
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { browser } from '$app/env';
	import { page } from '$app/state';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import Chart from '#lib/Chart.svelte';
	import Contents from '#lib/Contents.svelte';
	import Decomposition from '#lib/Decomposition.svelte';
	import Figure from '#lib/Figure.svelte';
	import Heatmap from '#lib/Heatmap.svelte';
	import RateSplit from '#lib/RateSplit.svelte';
	import {
		availableSplits as partsSplitsOf,
		readPartsSplit,
		writePartsSplit
	} from '#lib/decomposition.js';
	import { RATE_EXPORT_COLUMNS, rateExportRows } from '#lib/ratesplit.js';
	import Icon from '#lib/Icon.svelte';
	import { figureId } from '#lib/figures.js';
	import PageMeta from '#lib/PageMeta.svelte';
	import {
		chronologyParams,
		readChronologyState,
		splitEvidenceQuery,
		type ChronologyChoices,
		type ChronologyUnit as Unit,
		bandBounds,
		bandedTerms,
		splitRate,
		percentDecimals,
		FALLBACK_MINIMUM,
		withheldPeriods,
		calendarRecovery,
		type CalendarRecovery,
		bandOwner,
		intervalBand,
		isIntervalBand,
		dashArray,
		termStrokes,
		TERM_STROKE_WIDTH,
		type TermStroke
	} from '#lib/chronology.js';
	import { evidenceTerm } from '#lib/concordance.js';
	import { provenanceOf } from '#lib/export.js';
	import { DEFAULT_SCOPE, SCOPE_IDS, reading, readScope, scopeOf, withScope } from '#lib/scope.js';
	import type { ExportRequest } from '#lib/export.js';
	import {
		CALENDAR_COLUMNS,
		GRID_COLUMNS,
		calendar,
		calendarRows,
		evidence,
		grid as monthGrid,
		gridRows,
		measures as monthlyMeasures,
		pooledEvidence,
		termsOf,
		units as monthlyUnits
	} from '#lib/heatmap.js';
	import type { CalendarRow, Cell, Unit as GridUnit } from '#lib/heatmap.js';
	import {
		count,
		decimal,
		escapeHtml,
		isoDate,
		measureLabel,
		monthLabel,
		percent
	} from '#lib/format.js';
	import { PAGE_METADATA } from '#lib/seo.js';
	import {
		AXIS_FOOT,
		REGISTER_ORDER,
		alignedGrid,
		axisX,
		axisY,
		categoricalNeutral,
		categoricalDataStrokes,
		colourScheme,
		colours,
		dataZoom,
		endLabel,
		grid,
		legend,
		neutral,
		registerColour,
		speakerGroupStroke,
		textStyle,
		tooltip,
		type Palette
	} from '#lib/theme.js';
	import type { BreakdownRow, CouncilEvent, Measure } from '#lib/types.js';
	import type { EChartsOption, LineSeriesOption } from 'echarts';
	import { urlState } from '#lib/url-state.svelte.js';
	import { tick } from 'svelte';
	import { SvelteMap } from 'svelte/reactivity';
	import type { PageData } from './$types';

	let { data }: { data: PageData } = $props();

	const UNITS: { id: Unit; label: string; note: string }[] = [
		{
			id: 'speech_rate',
			label: 'Share of speeches',
			note: 'speeches using the term ÷ speeches held'
		},
		{
			id: 'token_rate',
			label: 'Per 100,000 words',
			note: 'occurrences ÷ words spoken × 100,000'
		},
		{
			id: 'occurrences',
			label: 'Occurrences',
			note: 'count without adjustment for speech volume'
		},
		{ id: 'speeches', label: 'Speeches', note: 'count without adjustment for speech volume' }
	];

	let unit = $state<Unit>('speech_rate');
	let grain = $state<'year' | 'quarter'>('year');
	let selected = $state<string[]>([
		'genocide',
		'ethnic_cleansing',
		'crimes_against_humanity',
		'war_crimes'
	]);
	let showEvents = $state(true);
	/* Which kinds of reference date the rail shows. Presentational, like the
	   overlay toggle itself: not written into the URL. */
	const EVENT_KINDS = ['atrocity', 'conflict', 'council', 'institutional', 'legal', 'contested'];
	let eventKinds = $state<string[]>([...EVENT_KINDS]);
	const toggleKind = (kind: string) => {
		eventKinds = eventKinds.includes(kind)
			? eventKinds.filter((k) => k !== kind)
			: [...eventKinds, kind];
	};
	const kindStroke = (kind: string, p = $colours) =>
		categoricalNeutral(p)[EVENT_KINDS.indexOf(kind) % 6]!.color;
	let split = $state<string>('speaker_group');

	const source = $derived(grain === 'year' ? data.year : data.quarter);
	const periods = $derived(source.periods.map(String));
	/** Periods whose speeches are too few for a rate: counts only. */
	const withheld = $derived(withheldPeriods(source));
	const genocideFreeAtrocity = $derived(data.year.corpora?.genocide_free_atrocity ?? null);
	const genocideFreeAtrocitySpeeches = $derived(
		(genocideFreeAtrocity?.speeches ?? []).reduce((total, value) => total + value, 0)
	);

	/* --- The reading set the masthead selected -----------------------------
	   R9's scope, cut by year. It draws its own population rather than
	   re-basing the term series below it: those keep the corpus denominator,
	   and so does this — a share here is a share of the year's speeches, not of
	   the reading set the control chose. */
	/* `url.searchParams` is unreadable while a page is prerendered, by design:
	   a static file cannot depend on a query string. The answer there is the
	   default, which is the guarantee R9 makes anyway — a URL carrying no scope
	   renders what the site rendered before R9 — and hydration applies the rest. */
	const scope = $derived(browser ? readScope(page.url.searchParams) : DEFAULT_SCOPE);
	const chosenScope = $derived(scopeOf(data.scopeIndex, scope));
	const scopeYears = $derived(
		data.scopeIndex.years.map((year) => ({ year: year.year, ...reading(year, scope) }))
	);
	let scopeChart = $state<Chart | null>(null);

	const scopeOption: EChartsOption = $derived.by(() => {
		const p = $colours;
		return {
			textStyle,
			grid: grid(),
			tooltip: {
				trigger: 'axis',
				...tooltip(p),
				formatter: (params: unknown) => {
					const [first] = params as { dataIndex: number }[];
					const row = scopeYears[first!.dataIndex]!;
					return (
						`<strong>${row.year}</strong><br>${count(row.speeches)} of ` +
						`${count(row.held)} speeches — ${row.share === null ? '—' : percent(row.share)}`
					);
				}
			},
			xAxis: { type: 'category', data: scopeYears.map((row) => String(row.year)), ...axisX(p) },
			yAxis: {
				type: 'value',
				...axisY(p),
				axisLabel: { ...axisY(p).axisLabel, formatter: percent }
			},
			series: [
				{
					type: 'line',
					name: chosenScope.label,
					showSymbol: false,
					lineStyle: { width: 2, color: neutral(p) },
					itemStyle: { color: neutral(p) },
					endLabel: endLabel(neutral(p), chosenScope.label),
					data: scopeYears.map((row) => row.share)
				} satisfies LineSeriesOption
			]
		};
	});

	function scopeTable(): ExportRequest {
		return {
			title: 'The reading set, year by year',
			columns: ['year', 'speeches_held', ...SCOPE_IDS.map((id) => `speeches_${id}`)],
			rows: data.scopeIndex.years.map((year) => [
				year.year,
				year.held,
				...SCOPE_IDS.map((id) => year.scopes[id])
			]),
			provenance: provenanceOf(data.scopeIndex.meta, 'scopes.json'),
			filters: [`drawn: ${chosenScope.label}`],
			scope: 'all three reading sets for every year, whichever one the figure was drawing'
		};
	}

	/* Live chart handles, for the image half of the export. */
	let seriesFigure = $state<Chart | null>(null);
	let splitFigure = $state<Chart | null>(null);
	let gridFigure = $state<Heatmap | null>(null);

	/* --- The month resolution ---------------------------------------------
	   A third resolution rather than more of the same. Nearly every year holds
	   thousands of speeches and most months do not reach the minimum, so this is
	   the artefact where withholding is the rule — and the figure it feeds is
	   the one where a blank square would be read as a measurement. */
	let gridMeasure = $state('genocide');
	let gridUnit = $state<GridUnit>('speech_rate');

	const byMonth = $derived(data.month);
	const gridMeasures = $derived(Object.keys(monthlyMeasures(byMonth)));
	const gridUnits = $derived(monthlyUnits(monthlyMeasures(byMonth)[gridMeasure]));
	const heat = $derived(monthGrid({ data: byMonth, measure: gridMeasure, unit: gridUnit }));
	const column = $derived(calendar(byMonth, gridMeasure, heat.unit));

	/* `grid()` refuses a unit the measure cannot carry and says which one it
	   used; the select follows it, so the control never names a figure the grid
	   is not in. Same rule as the actor view's ranking. */
	$effect(() => {
		if (!gridUnits.includes(gridUnit)) gridUnit = heat.unit;
	});

	const showRate = (value: number | null) =>
		value === null ? '—' : heat.unit === 'speech_rate' ? percent(value) : decimal(value);

	const unitName = $derived(
		heat.unit === 'speech_rate' ? "share of the month's speeches" : 'per 100k words'
	);

	/** Every cell says which of the three things it is, rather than only a number. */
	const cellLabel = (cell: Cell) => {
		const where = monthLabel(cell.period);
		if (cell.state === 'beyond') return `${where}: outside the dates this record covers`;
		if (cell.state === 'unobserved') return `${where}: the Council held no speeches`;
		if (cell.state === 'withheld') {
			return (
				`${where}: ${count(cell.speeches)} of ${count(cell.held)} speeches — withheld, ` +
				`under the ${count(heat.minimum)}-speech minimum`
			);
		}
		return `${where}: ${showRate(cell.value)} — ${count(cell.speeches)} of ${count(cell.held)} speeches`;
	};

	/* --- Opening the evidence behind a square ------------------------------
	   This figure shipped linking each *year*, because the concordance filtered
	   by year and a square could not open itself. It can now, and the rule for
	   when it may is one line: the concordance is a file per term, so a measure
	   that resolves to several declines rather than offering one member's lines
	   as the square's evidence. 384 cells cannot each carry five links, and the
	   note under the table says which case a reader is in. */
	const gridTerms = $derived(termsOf(byMonth, gridMeasure));
	const linkable = $derived(gridTerms.length === 1);
	const cellLink = (cell: Cell) =>
		linkable ? (evidence(byMonth, gridMeasure, cell)[0] ?? null) : null;
	const rowLink = (row: CalendarRow) =>
		linkable ? (pooledEvidence(byMonth, gridMeasure, row)[0] ?? null) : null;

	/* --- When the calendar refuses ----------------------------------------
	   Each refusal offers the nearest figure that can be drawn rather than only
	   saying why this one cannot: `calendarRecovery` in `#lib/chronology`. */
	const recovery = $derived(
		calendarRecovery(heat.refusal, gridMeasure, gridMeasures, Object.keys(data.year.terms))
	);
	const WORD_LIST = figureId({ title: 'The word list over time' });

	async function recover(step: CalendarRecovery) {
		if (step.kind === 'measure') {
			gridMeasure = step.measure;
			return;
		}
		// The same measure in the same unit, by year, on the plate above. Focus
		// follows the reader there, so the keyboard does not stay on a button
		// that has just sent them elsewhere.
		grain = 'year';
		unit = heat.unit;
		if (step.measure && !selected.includes(step.measure)) selected = [...selected, step.measure];
		await tick();
		const plate = document.getElementById(WORD_LIST);
		plate?.scrollIntoView({ block: 'start' });
		plate?.querySelector<HTMLElement>('h2 a')?.focus({ preventScroll: true });
	}

	/** Every measure and every month, including the 53 that carry no rate. */
	function monthTable(): ExportRequest {
		return {
			title: "The vocabulary's calendar",
			columns: GRID_COLUMNS,
			rows: gridRows(byMonth),
			provenance: provenanceOf(byMonth.meta, 'series/monthly.json'),
			filters: [
				`drawn: ${measureLabel(gridMeasure)}`,
				`unit: ${unitName}`,
				`minimum: ${byMonth.minimum_speeches} speeches per month`
			],
			scope:
				`all ${byMonth.periods.length} months for every measure the artefact holds, ` +
				`including the ${heat.withheld} below the ${byMonth.minimum_speeches}-speech ` +
				`minimum whose rates are null`
		};
	}

	/** The pooled months, one row per agenda item so the confound travels too. */
	function calendarTable(): ExportRequest {
		return {
			title: 'The same twelve months, pooled',
			columns: CALENDAR_COLUMNS,
			rows: calendarRows(byMonth),
			provenance: provenanceOf(byMonth.meta, 'series/monthly.json'),
			filters: [
				`drawn: ${measureLabel(gridMeasure)}`,
				`unit: ${unitName}`,
				`control reading excludes: ${column.excludedYears.join(', ')}`
			],
			scope:
				'every calendar month for every measure, with the agenda items behind each ' +
				'one — a calendar table without them is the misleading half of this figure'
		};
	}

	/**
	 * The series download: every measure and all four units, long-form.
	 *
	 * Not the selected terms and not the chosen unit. A reader who picked one
	 * line out of thirty and downloaded it would have a file that agrees with
	 * their screen and with nothing else, and could not check the normalisation
	 * argument this figure exists to make without going back for the rest. The
	 * filter line records what was drawn; the file carries the artefact.
	 */
	function seriesTable(): ExportRequest {
		const rows: (string | number | null)[][] = [];
		for (const [name, measure] of Object.entries(allMeasures)) {
			periods.forEach((period, index) => {
				rows.push([
					period,
					name,
					measure.kind,
					measure.register ?? null,
					source.corpus.speeches[index]!,
					source.corpus.words[index]!,
					measure.speeches[index] ?? null,
					measure.speech_rate[index] ?? null,
					measure.speech_rate_low[index] ?? null,
					measure.speech_rate_high[index] ?? null,
					measure.speech_rate_cluster_low?.[index] ?? null,
					measure.speech_rate_cluster_high?.[index] ?? null,
					measure.occurrences?.[index] ?? null,
					measure.token_rate?.[index] ?? null
				]);
			});
		}
		return {
			title: 'The word list over time',
			columns: [
				'period',
				'measure',
				'kind',
				'register',
				'corpus_speeches',
				// Words, by this study's own tokenizer: what every per-100,000 figure divides by.
				'corpus_words',
				'speeches',
				'speech_rate',
				'speech_rate_wilson95_low',
				'speech_rate_wilson95_high',
				'speech_rate_meeting95_low',
				'speech_rate_meeting95_high',
				'occurrences',
				'token_rate_per_100k'
			],
			rows,
			provenance: provenanceOf(
				source.meta,
				grain === 'year' ? 'series/annual.json' : 'series/quarterly.json'
			),
			filters: [
				`drawn: ${selected.map(measureLabel).join(', ')}`,
				`unit: ${UNITS.find((u) => u.id === unit)?.label ?? unit}`,
				`grain: ${grain}`,
				`events overlay: ${showEvents ? 'on' : 'off'}`
			],
			scope: `every measure in the artefact at ${grain} grain, in all four units`
		};
	}

	/** The drawn two-rate split, for the plate's image downloads. */
	let rateSplit = $state<RateSplit | null>(null);

	/**
	 * The two-rate test the plate draws, every measure and unit, then the
	 * exploratory method's candidates; `#lib/ratesplit` builds the rows.
	 */
	function breaksTable(): ExportRequest {
		return {
			title: 'Testing for a change in the rate',
			columns: RATE_EXPORT_COLUMNS,
			rows: rateExportRows(data.breaks),
			provenance: provenanceOf(data.breaks.meta, 'series/change_points.json'),
			filters: [
				`threshold: ${percent(data.breaks.inference.per_test_alpha)} after ${data.breaks.inference.correction}`,
				`simulations: ${data.breaks.inference.trials}`,
				`null: ${data.breaks.inference.null}`,
				`minimum segment: ${data.breaks.parameters.min_size} periods`
			],
			scope:
				'method two_rate_test: the best split for every measure and unit, accepted or not, with ' +
				'rates as the artefact writes them (a share of speeches, or occurrences per word); ' +
				'method exploratory: every candidate of the second method'
		};
	}

	/** Every split the artefact holds, not the one on screen. */
	function splitsTable(): ExportRequest {
		const rows: (string | number | null)[][] = [];
		for (const [measure, splits] of Object.entries(data.splits.measures)) {
			for (const [splitName, block] of Object.entries(splits)) {
				for (const row of block.rows) {
					rows.push([
						measure,
						splitName,
						row.period,
						row.category,
						row.held,
						row.speeches,
						row.speech_rate,
						row.speech_rate_low,
						row.speech_rate_high,
						row.occurrences ?? null,
						row.token_rate ?? null
					]);
				}
			}
		}
		return {
			title: 'Who says it, and in what debate',
			columns: [
				'measure',
				'split',
				'period',
				'category',
				'held',
				'speeches',
				'speech_rate',
				'speech_rate_wilson95_low',
				'speech_rate_wilson95_high',
				'occurrences',
				'token_rate_per_100k'
			],
			rows,
			provenance: provenanceOf(data.splits.meta, 'series/breakdowns.json'),
			filters: [`split by: ${split}`, `unit: ${UNITS.find((u) => u.id === unit)?.label ?? unit}`],
			scope: 'every split and every measure the artefact holds'
		};
	}

	const allMeasures = $derived<Record<string, Measure & { kind: string }>>(
		Object.fromEntries(Object.entries(source.terms).map(([k, v]) => [k, { ...v, kind: 'term' }]))
	);

	/* The picker, grouped: one group per register, holding that register's terms.
	   The register itself used to be selectable here, and so did four named sets;
	   R7 removed both, because a line summed over a family of words moves without
	   telling the reader which word moved it. The grouping survives as the shelf
	   it always was — a way to find a term, and the colour the term is drawn in.
	   Each heading now selects its whole shelf as separate lines, which is the
	   honest version of what clicking `legal` used to do. */
	const chipGroups = $derived.by(() => {
		const groups: { heading: string; colour: string; names: string[] }[] = [];
		for (const register of REGISTER_ORDER) {
			const names = Object.keys(allMeasures).filter(
				(name) => allMeasures[name]!.register === register
			);
			if (names.length)
				groups.push({ heading: register, colour: registerColour(register, $colours), names });
		}
		return groups;
	});

	/* Whether a whole shelf is on the chart, and the control that puts it there.
	   Selecting a register draws its terms as one line each: the reader can see
	   which of them is moving, and can drop the ones they did not mean. */
	const allSelected = (names: string[]) => names.every((name) => selected.includes(name));
	function toggleGroup(names: string[]) {
		selected = allSelected(names)
			? selected.filter((name) => !names.includes(name))
			: [...selected, ...names.filter((name) => !selected.includes(name))];
	}

	const isRate = $derived(unit === 'speech_rate' || unit === 'token_rate');
	const unavailable = $derived(
		selected.filter(
			(name) => (unit === 'token_rate' || unit === 'occurrences') && !allMeasures[name]?.occurrences
		)
	);

	/**
	 * Selected, carried by the artefact, and drawable in the chosen unit.
	 *
	 * All three conditions, in one place, because the chart and the table used to
	 * apply different ones. The chart asked for all three; the table asked only
	 * whether the unit could show the term, and `unavailable` does not answer the
	 * prior question of whether the term is in the payload at all. This page opens
	 * on four named terms, so an artefact whose lexicon does not carry one of them
	 * reached `allMeasures[name][unit]` on an undefined measure and took the whole
	 * route down with a 500 — no figure, no apparatus, no table, nothing to say
	 * what had happened.
	 */
	const usable = $derived(
		selected.filter((name) => allMeasures[name] && !unavailable.includes(name))
	);

	/* One stroke per term, assigned over the whole measure list rather than over
	   the selection so a term is drawn the same way whatever else is on the
	   chart. A term with no register of its own is drawn in ink, not in the
	   accent: the accent belongs to what the reader can act on, never to a
	   series. */
	const strokes = $derived(
		termStrokes(Object.keys(allMeasures), (name) => allMeasures[name]?.register, $colours)
	);
	const strokeOf = (name: string, p = $colours): TermStroke =>
		strokes.get(name) ?? { color: p.ink, dash: 'solid', width: TERM_STROKE_WIDTH, mark: 'circle' };

	function toggle(name: string) {
		selected = selected.includes(name) ? selected.filter((n) => n !== name) : [...selected, name];
	}

	/* Events are annotations on the year axis. At quarterly grain they would be
	   a forest, so they are offered only where they are legible. */
	const eventMarks = $derived.by(() => {
		if (!showEvents || grain !== 'year') return [];
		const byYear = new SvelteMap<string, CouncilEvent[]>();
		for (const e of data.overlay.events) {
			if (!eventKinds.includes(e.kind)) continue;
			const key = String(e.year);
			byYear.set(key, [...(byYear.get(key) ?? []), e]);
		}
		return [...byYear.entries()];
	});

	const byYearLookup = $derived(new SvelteMap(eventMarks));

	/* Name each line where it ends rather than in a legend — up to the point
	   where the labels would sit on top of each other. Past that a legend is the
	   lesser evil, which is the one case `theme.ts` keeps it for.

	   Twelve, and the labels shift apart vertically rather than overlap. It was
	   eight, and the legal shelf alone is ten terms: the button that draws a
	   whole shelf as separate lines took away the end labels the moment it was
	   pressed, which is the one moment a reader most needs to know which line is
	   which (review of 19 September 2026). A shelf and the headline fit. */
	const LABELLABLE = 12;

	/* Each marker drawn at a size that reads as the same weight: a triangle or a
	   diamond at a circle's size looks smaller than it. */
	const MARK_SIZE = { circle: 5, triangle: 7, diamond: 7 } as const;

	/* How many measures the axis tooltip lists before it stops.
	
	   The tooltip is confined to its own figure (see `tooltip` in `theme.ts`),
	   and confinement can only move a box, not shrink one: all 28 terms at once
	   made a box 703px tall against a 420px figure, pinned to the top and
	   running 283px past the bottom. So the list is cut where the figure ends.
	
	   Eight is the count that survives the tallest tooltip the figure can be
	   asked for — 1994 with every term selected, which is a year heading, the
	   rows, the line that counts what was cut, then a rule, a heading and the
	   five reference dates that year carries, more than any other. Measured, that
	   box is 347px wide-screen and 367px with the figure at phone width, where a
	   long row wraps; eleven rows ran past the bottom of the figure in both. The
	   count was once `LABELLABLE` too; the end labels now hold to twelve, and
	   the tooltip stays at eight because its limit is the figure's height.
	
	   What is cut is the smallest values at that year, and the tooltip says how
	   many and below what. Cutting by value rather than by position means the
	   rows kept are the ones a reader is looking at the top of the plot for; the
	   order is only re-sorted when the cut applies, so the ordinary tooltip of
	   five or eight terms still reads down the legend's order. */
	const TOOLTIP_ROWS = 8;

	/* Reference-date ticks are series on the rail grid; the tooltip and the
	   legend must not list them as lines. */
	const EVENT_TICK = 'event:';
	const isEventTick = (name: string | undefined) => (name ?? '').startsWith(EVENT_TICK);
	const railShown = $derived(showEvents && grain === 'year' && eventKinds.length > 0);

	/* The legend `theme.ts` builds marks every series with a filled rectangle.
	   That was honest while a line's only code was its colour; it is not any
	   more. Three of the nine legal terms share each lightness step of the teal,
	   and a rectangle cannot show the dash that separates them — the reader gets
	   three identical swatches and has to fall back on reading the labels in
	   order. Dropping the forced icon lets a line series draw its own legend
	   mark, which is the line's own stroke, dash included. */
	const lineLegend = (p: Palette, names: string[]): EChartsOption['legend'] => {
		const base: Record<string, unknown> = {
			...legend(p),
			// The swatch is wider here than the 10px `theme.ts` reserves for a
			// rectangle. Ten pixels of a dashed line is one dash, which is a solid
			// swatch that happens to be short; twenty-four fits the pattern twice
			// and the three dashes are three different marks.
			itemWidth: 24,
			data: names
		};
		delete base.icon;
		return base as EChartsOption['legend'];
	};

	const main: EChartsOption = $derived.by(() => {
		const p = $colours;
		const named = usable.length <= LABELLABLE;
		// The band is drawn only for the share of speeches: it is the one unit
		// that is a proportion with a known denominator, so it is the one unit
		// with a Wilson interval to draw.
		const banded = unit === 'speech_rate';
		const rateDecimals = percentDecimals(
			Math.max(0, ...usable.flatMap((name) => allMeasures[name]!.speech_rate.map((v) => v ?? 0)))
		);
		return {
			textStyle,
			// When a legend is needed it lists the lines and not their bands.
			legend: named ? undefined : lineLegend(p, usable.map(measureLabel)),
			// Two grids: the plot, and under its axis a rail for the reference dates.
			// A tick on a rail is an annotation; the full-height rules this replaced
			// were a fence (review of 1 September 2026, §5.2), 35 of them over 32
			// years. The rail shares the x axis through the zoom and the plot's own
			// edges through `alignedGrid`, so a tick always sits under its year.
			grid: [
				{
					...alignedGrid(named),
					top: named ? 12 : 34,
					bottom: (railShown ? 52 : 30) + AXIS_FOOT
				},
				{ ...alignedGrid(named), height: 14, bottom: 28 }
			],
			axisPointer: { link: [{ xAxisIndex: 'all' }] },
			tooltip: {
				...tooltip(p),
				trigger: 'axis',
				// The reference dates are markLines, but a markLine's own tooltip never
				// fires while the chart tooltip is axis-triggered: hovering a rule gave
				// the year's values and nothing about the date the rule was there for.
				// So the axis tooltip carries them, and every year is hoverable rather
				// than a one-pixel line.
				formatter: (params) => {
					const rows = (Array.isArray(params) ? params : [params]) as {
						axisValue?: string;
						dataIndex?: number;
						marker?: string;
						seriesName?: string;
						value?: unknown;
					}[];
					const year = rows[0]?.axisValue ?? '';
					const show = (v: unknown) =>
						v == null
							? '—'
							: isRate && unit === 'speech_rate'
								? percent(v as number)
								: decimal(v as number);
					// The two halves of a band are series too; the reader gets the
					// interval as a range beside the line's value, not as two rows.
					const interval = (seriesName: string | undefined, index: number | undefined) => {
						if (!banded || index == null) return '';
						const internal = usable.find((n) => measureLabel(n) === bandOwner(seriesName ?? ''));
						const bounds = internal ? bandBounds(allMeasures[internal]!) : null;
						const low = bounds?.low[index] ?? null;
						const high = bounds?.high[index] ?? null;
						return low == null || high == null
							? ''
							: ` <span style="opacity:.65">${percent(low)}–${percent(high)}</span>`;
					};
					const listed = rows.filter(
						(r) => !isIntervalBand(r.seriesName) && !isEventTick(r.seriesName)
					);
					// A missing value sorts last: a term with no rate at this year is
					// the least worth the space when the list has to be cut.
					const size = (r: (typeof listed)[number]) =>
						typeof r.value === 'number' ? r.value : -Infinity;
					const ranked =
						listed.length > TOOLTIP_ROWS ? [...listed].sort((a, b) => size(b) - size(a)) : listed;
					const kept = ranked.slice(0, TOOLTIP_ROWS);
					const cut = ranked.slice(TOOLTIP_ROWS);
					const series = kept
						.map(
							(r) =>
								`${r.marker ?? ''}${escapeHtml(r.seriesName ?? '')} <b>${show(r.value)}</b>` +
								interval(r.seriesName, r.dataIndex)
						)
						.join('<br>');
					// Naming the threshold keeps the cut honest: the reader is told the
					// size of what is missing, not just that something is.
					const floor = kept.length ? size(kept[kept.length - 1]!) : -Infinity;
					const more = cut.length
						? `<br><span style="opacity:.7">${count(cut.length)} more` +
							`${Number.isFinite(floor) ? ` at or below ${show(floor)}` : ''}</span>`
						: '';
					const events = byYearLookup.get(year) ?? [];
					const dates = events.length
						? '<hr style="opacity:.2;margin:4px 0">' +
							`<span style="opacity:.7">Reference ${events.length === 1 ? 'date' : 'dates'}</span><br>` +
							events.map((e) => `<b>${isoDate(e.date)}</b> ${escapeHtml(e.label)}`).join('<br>')
						: '';
					return `<b>${escapeHtml(year)}</b><br>${series}${more}${dates}`;
				}
			},
			xAxis: [
				{ ...axisX(p), type: 'category', data: periods },
				{ type: 'category', gridIndex: 1, data: periods, show: false }
			],
			yAxis: [
				{
					...axisY(p),
					type: 'value',
					/* Spread, not replaced: an override that rewrote the whole
					   `axisLabel` to add a formatter also dropped the system's
					   quiet ink and its font family, so the numbers a reader
					   takes off this axis were set in faint ink in ECharts'
					   default face. Only the formatter belongs here. */
					axisLabel: {
						...axisY(p).axisLabel,
						// As many decimals as the largest drawn share needs: a term at
						// 0.2% of speeches used to get ticks reading 0.0%, 0.0%, 0.1%, 0.1%.
						formatter: (v: number) =>
							unit === 'speech_rate' ? `${(v * 100).toFixed(rateDecimals)}%` : count(v)
					}
				},
				{ type: 'value', gridIndex: 1, show: false, min: -1, max: 1 }
			],
			// The system's slider, not a hand-rolled one: this was the one figure
			// whose window was a blue wash with blue handles, where `theme.ts`
			// draws an ink wash and ink handles for every other zoom on the site.
			dataZoom: [
				{ type: 'inside', throttle: 50, xAxisIndex: [0, 1] },
				{ ...dataZoom(p), xAxisIndex: [0, 1] }
			],
			series: [
				// A band for every term while there are two at most, past that the
				// headline's alone (`bandedTerms`); the tooltip keeps every interval.
				// Stronger in dark, where a 14% wash of light ink on black vanished.
				...(banded
					? bandedTerms(usable).flatMap((name) =>
							intervalBand(
								measureLabel(name),
								strokeOf(name, p).color,
								bandBounds(allMeasures[name]!).low,
								bandBounds(allMeasures[name]!).high,
								$colourScheme === 'dark' ? 0.22 : 0.14
							)
						)
					: []),
				...usable.map((name): LineSeriesOption => {
					// Hue for the shelf, lightness step and dash for the term: within a
					// register no two lines share a stroke, and none of them is told
					// apart by colour alone.
					const stroke = strokeOf(name, p);
					return {
						name: measureLabel(name),
						type: 'line',
						data: allMeasures[name]![unit] ?? [],
						// The marker is the line's third code, after hue and dash. At a
						// quarter's grain ECharts thins the markers to the axis labels'
						// interval, so they still name the line without carpeting it.
						symbol: stroke.mark,
						symbolSize: MARK_SIZE[stroke.mark],
						lineStyle: { width: stroke.width, color: stroke.color, type: stroke.dash },
						itemStyle: { color: stroke.color },
						endLabel: named ? endLabel(stroke.color, measureLabel(name)) : undefined,
						labelLayout: named ? { moveOverlap: 'shiftY' } : undefined,
						emphasis: { focus: 'series' }
					};
				}),
				// The rail: one scatter series per kind, so a kind can be switched off
				// and told apart by weight of ink. Silent, like the rules were: what a
				// tick means is read off the axis tooltip, which lists the year's dates.
				...(railShown
					? EVENT_KINDS.filter((kind) => eventKinds.includes(kind)).map((kind) => ({
							name: `${EVENT_TICK}${kind}`,
							type: 'scatter' as const,
							xAxisIndex: 1,
							yAxisIndex: 1,
							symbol: 'rect',
							symbolSize: [3, 12],
							silent: true,
							data: data.overlay.events
								.filter((e) => e.kind === kind)
								.map((e) => [String(e.year), 0] as [string, number]),
							itemStyle: { color: kindStroke(kind, p) },
							z: 3
						}))
					: [])
			]
		};
	});

	/* One measure split by a categorical column — every line its own denominator.
	   There is no "no split": the unsplit series is the first plate, and an
	   empty plate asking the reader to choose showed nothing until they did. */
	const SPLITS = [
		{ id: 'speaker_group', label: 'Speaker group' },
		{ id: 'entity_type', label: 'Kind of speaker' },
		{ id: 'participanttype', label: 'Participant type' },
		{ id: 'agenda_item1', label: 'Region of agenda item' },
		{ id: 'agenda_item_manual', label: 'Agenda item' }
	];

	const seriesNames = (source: typeof data.year) => Object.keys(source.terms);
	const urlChoices: ChronologyChoices = $derived.by(() => ({
		series: { year: seriesNames(data.year), quarter: seriesNames(data.quarter) },
		calendar: Object.fromEntries(
			Object.entries(monthlyMeasures(data.month)).map(([name, measure]) => [
				name,
				monthlyUnits(measure)
			])
		),
		splits: SPLITS.map(({ id }) => id)
	}));

	/* "Agenda or usage?": which grouping splits the decade-to-decade change. */
	const partsSplits = $derived(partsSplitsOf(data.parts));
	let partsSplit = $state<string>('agenda_item_manual');

	urlState({
		read: (params) => {
			const state = readChronologyState(params, urlChoices);
			unit = state.unit;
			grain = state.grain;
			selected = state.series;
			gridMeasure = state.calendarMeasure;
			gridUnit = state.calendarUnit;
			split = state.split;
			partsSplit = readPartsSplit(params, partsSplits);
		},
		/* The scope is layout state and the page owns everything else in the
		   query, so it is merged back in here: a page that rebuilt its own URL
		   from its own controls would silently drop the reader's reading set on
		   the next keystroke. */
		write: () =>
			writePartsSplit(
				withScope(
					chronologyParams(
						{
							unit,
							grain,
							series: selected,
							calendarMeasure: gridMeasure,
							calendarUnit: gridUnit,
							split
						},
						urlChoices
					),
					scope
				),
				partsSplit,
				partsSplits
			)
	});

	const splitBlock = $derived(
		split === 'none' ? null : (data.splits.measures.genocide?.[split] ?? null)
	);

	/** Speeches a cell of the split needs before its share is drawn. */
	const splitMinimum = $derived(data.splits.minimum_speeches ?? FALLBACK_MINIMUM);

	const splitChart: EChartsOption | null = $derived.by(() => {
		const block = splitBlock;
		if (!block) return null;
		const p = $colours;
		// The speaker groups keep the colours the Actors page gives them.
		const strokes =
			split === 'speaker_group'
				? block.categories.map((group) => speakerGroupStroke(group, p))
				: categoricalDataStrokes(block.categories.length, p);
		const years = [...new Set(block.rows.map((r) => String(r.period)))].sort();
		const cell = (category: string, year: string) =>
			block.rows.find(
				(candidate) => String(candidate.period) === year && candidate.category === category
			) ?? null;
		/* The cell if its rate may be drawn. A group's year of one speech is a
		   count, not a rate: it stays in the tooltip and the table, and leaves
		   the line, the band and the axis. */
		const drawn = (category: string, year: string) => {
			const row = cell(category, year);
			return row && splitRate(row, splitMinimum) != null ? row : null;
		};
		return {
			textStyle,
			// Room above the plot for the legend row, so neither it nor its pager
			// on a phone is printed over the top tick label.
			grid: { ...grid(), top: 40 },
			legend: { ...legend(p), data: block.categories },
			tooltip: {
				...tooltip(p),
				trigger: 'axis',
				formatter: (params) => {
					const rows = (Array.isArray(params) ? params : [params]) as {
						axisValue?: string;
						marker?: string;
						seriesName?: string;
						value?: unknown;
					}[];
					const year = rows[0]?.axisValue ?? '';
					const lines = rows
						.filter((r) => !isIntervalBand(r.seriesName))
						.map((r) => {
							const row = cell(r.seriesName ?? '', year);
							const value = (r.value as { value?: number } | number | null | undefined) ?? null;
							const shown =
								value == null
									? '—'
									: percent(typeof value === 'number' ? value : (value.value ?? 0));
							const range = !row
								? ''
								: splitRate(row, splitMinimum) == null
									? ` <span style="opacity:.65">${count(row.speeches)} of ${count(row.held)} speeches · share withheld below ${count(splitMinimum)}</span>`
									: ` <span style="opacity:.65">${percent(row.speech_rate_low ?? 0)}–${percent(row.speech_rate_high ?? 0)} · ${count(row.held)} speeches</span>`;
							return `${r.marker ?? ''}${escapeHtml(r.seriesName ?? '')} <b>${shown}</b>${range}`;
						})
						.join('<br>');
					return `<b>${escapeHtml(year)}</b><br>${lines}`;
				}
			},
			xAxis: { ...axisX(p), type: 'category', data: years },
			yAxis: {
				...axisY(p),
				type: 'value',
				/* Scaled to the lines, not the bands: the band of a group with a
				   handful of speeches in a year reaches 80%, and an axis drawn to
				   hold it pressed every line into the bottom fifth. A band that
				   runs off the top is still read as a wide one. */
				max: Math.min(
					1,
					Math.ceil(Math.max(0, ...block.rows.map((r) => splitRate(r, splitMinimum) ?? 0)) * 20) /
						20
				),
				axisLabel: { ...axisY(p).axisLabel, formatter: (v: number) => `${(v * 100).toFixed(0)}%` }
			},
			series: [
				...block.categories.flatMap((category, i) =>
					intervalBand(
						category,
						strokes[i % strokes.length]!.color,
						years.map((y) => drawn(category, y)?.speech_rate_low ?? null),
						years.map((y) => drawn(category, y)?.speech_rate_high ?? null),
						/* Five or more bands overlap on most years; at the default
						   opacity they stack into one ground and hide the lines. */
						0.07
						/* Nor do the bands take the chart's accessibility hatching:
						   five hatched bands crossing each other read as one grey
						   texture, and a band codes no category the line does not. */
					).map((band) => ({
						...band,
						itemStyle: { color: strokes[i % strokes.length]!.color, decal: { symbol: 'none' } }
					}))
				),
				...block.categories.map((category, i): LineSeriesOption => ({
					name: category,
					type: 'line',
					data: years.map((y) => {
						const row = drawn(category, y);
						return row ? { value: row.speech_rate, held: row.held } : null;
					}),
					connectNulls: false,
					symbol: 'none',
					lineStyle: {
						width: 2,
						color: strokes[i % strokes.length]!.color,
						type: strokes[i % strokes.length]!.dash
					},
					itemStyle: { color: strokes[i % strokes.length]!.color },
					emphasis: { focus: 'series' }
				}))
			]
		};
	});

	function splitHref(row: BreakdownRow): string | null {
		/* Passage links use the same full word-family count. */
		const link = splitEvidenceQuery('genocide', split, row.category, row.period);
		return link ? `${resolve('/concordance')}?${link.query}` : null;
	}

	function drillSplit(params: { name?: string; seriesName?: string }) {
		if (!params.name || !params.seriesName) return;
		const link = splitEvidenceQuery('genocide', split, params.seriesName, params.name);
		if (link) void goto(`${resolve('/concordance')}?${link.query}`);
	}

	/* The figures on this page, for the contents list; the ids follow the titles. */
	/* "Agenda or usage?" is listed only where the payload carries the
	   decomposition, so the contents never names a plate the page cannot print. */
	const FIGURES = $derived([
		{ title: 'The reading set, year by year' },
		{ title: 'The word list over time' },
		{ title: 'Testing for a change in the rate' },
		...(partsSplits.length ? [{ title: 'Agenda or usage?' }] : []),
		{ title: "The vocabulary's calendar" },
		{ title: 'The same twelve months, pooled' },
		{ title: 'Who says it, and in what debate' }
	]);

	const genocideBreaks = $derived(data.breaks.series.genocide ?? {});
	const genocideInference = $derived(data.breaks.inference.series.genocide ?? {});

	/**
	 * The concordance behind one plotted value: one term, one year.
	 *
	 * The same destination `drillChronology` reaches from a click on the chart,
	 * built from the same two facts. It exists because the click was the only
	 * way to it: this plate's own table rendered its numbers as plain text while
	 * the grid, the pooled months and the split all carry links, so the page's
	 * flagship figure was the one whose evidence a keyboard could not reach.
	 *
	 * The year rather than the period, and `from` and `to` both set to it, for
	 * the reason `cellQuery` states: the concordance defaults to the whole
	 * corpus, and a quarter drills to the year it sits in exactly as a click
	 * does.
	 */
	function plottedHref(measure: string, period: string): string {
		const year = String(period).slice(0, 4);
		const term = evidenceTerm(measure, allMeasures[measure]);
		return `${resolve('/concordance')}?term=${term}&from=${year}&to=${year}`;
	}

	function drillChronology(params: { name?: string; seriesName?: string }) {
		if (!params.name || !params.seriesName) return;
		const internal = Object.keys(allMeasures).find(
			(name) => measureLabel(name) === params.seriesName
		);
		if (!internal) return;
		const year = params.name.slice(0, 4);
		/* Resolve each plotted term to its concordance. */
		const term = evidenceTerm(internal, allMeasures[internal]);
		void goto(`${resolve('/concordance')}?term=${term}&from=${year}&to=${year}`);
	}
</script>

<PageMeta meta={PAGE_METADATA['/chronology/']} />

<article>
	<header class="lede">
		<h1>Chronology</h1>
		<p class="standfirst">
			Compare term use across {periods.length}
			{grain === 'year' ? 'years' : 'quarters'}. Counts show how many mentions or speeches appear in
			the record. Rates account for the changing volume of speech: choose a share of speeches or
			occurrences per 100,000 words.
		</p>
	</header>

	<Contents figures={FIGURES} />

	<Figure
		fullscreen
		onfullscreenchange={() => scopeChart?.resize()}
		title="The reading set, year by year"
		question="How much of each year's record does the selected reading set hold?"
		source="09_export_speeches.py → scopes.json"
		note="The line is the reading set as a share of the speeches the Council held that year."
		download={{
			name: ['unsc', 'reading-set', scope],
			table: scopeTable,
			chart: () => scopeChart?.svg() ?? null
		}}
	>
		{#snippet reading()}
			<p>
				<strong>{chosenScope.label}</strong> holds {count(chosenScope.speeches)} speeches across
				{count(chosenScope.meetings)} meetings. Change it in the masthead; the line follows.
			</p>
		{/snippet}
		{#snippet caveat()}
			<p>
				The denominator is all speeches in each year. The reading-set selector changes this figure
				only; the term charts below use their own controls and retain their yearly denominators.
			</p>
		{/snippet}

		<Chart
			bind:this={scopeChart}
			option={scopeOption}
			height="260px"
			description="Line chart of the selected reading set as a share of each year's speeches."
		/>
		<details class="data-table">
			<summary><Icon icon={ChevronRight} />View the reading set as a table</summary>
			<table>
				<thead>
					<tr>
						<th>Year</th><th class="num">In the reading set</th><th class="num">
							Speeches held
						</th><th class="num">Share</th>
					</tr>
				</thead><tbody>
					{#each scopeYears as row (row.year)}<tr>
							<td>{row.year}</td><td class="num">{count(row.speeches)}</td><td class="num">
								{count(row.held)}
							</td><td class="num">{row.share === null ? '—' : percent(row.share)}</td>
						</tr>{/each}
				</tbody>
			</table>
		</details>
	</Figure>

	<Figure
		fullscreen
		onfullscreenchange={() => seriesFigure?.resize()}
		title="The word list over time"
		question="How often does each term appear over time, relative to the volume of speech?"
		source="04_series.py → series/annual.json, series/quarterly.json, series/events.json"
		download={{
			name: ['unsc', 'lexicon-over-time', grain],
			table: seriesTable,
			chart: () => seriesFigure?.svg() ?? null
		}}
	>
		{#snippet controls()}
			<label>
				Unit
				<select bind:value={unit}>
					{#each UNITS as u (u.id)}<option value={u.id}>{u.label}</option>{/each}
				</select>
			</label>
			<label>
				Time interval
				<select bind:value={grain}>
					<option value="year">Year</option>
					<option value="quarter">Quarter</option>
				</select>
			</label>
			<label class="check">
				<input type="checkbox" bind:checked={showEvents} disabled={grain !== 'year'} />
				Reference dates
			</label>
			{#if showEvents && grain === 'year'}
				<span class="kinds" role="group" aria-label="Kinds of reference date on the rail">
					{#each EVENT_KINDS as kind (kind)}
						<button
							type="button"
							class="chip small"
							class:on={eventKinds.includes(kind)}
							style:--chip={kindStroke(kind)}
							aria-pressed={eventKinds.includes(kind)}
							onclick={() => toggleKind(kind)}
						>
							{kind}
						</button>
					{/each}
				</span>
			{/if}
			<span class="unit-note">{UNITS.find((u) => u.id === unit)?.note}</span>
		{/snippet}

		{#snippet reading()}
			<p>
				Each line is a selected term or measure, in the unit shown above. Add or remove terms below
				the chart; drag the bar below the axis to zoom. Select a point to read that period's
				passages. With more than two terms drawn, only the headline term keeps its band; every
				interval stays in the tooltip.
			</p>
		{/snippet}
		{#snippet caveat()}
			<p>
				Raw counts depend on both term use and the volume of speech. Rates help compare periods, but
				do not adjust for changes in the agenda or speakers.
			</p>
		{/snippet}
		{#snippet more()}
			<p>
				{#if genocideFreeAtrocity}
					The pipeline names <strong>{count(genocideFreeAtrocitySpeeches)} speeches</strong> as
					<em>atrocity vocabulary without the word</em>: they use <em>ethnic cleansing</em>,
					<em>crimes against humanity</em> or <em>war crimes</em> and contain no
					<code>genocid*</code> match. A speech using two phrases enters once. It bounds a comparison;
					it does not treat the phrases as interchangeable.
				{:else}
					This release lacks the combined comparison set; the single-term series remain.
				{/if}
			</p>
			{#if source.record && source.record.last_date.slice(5, 7) !== '12' && (unit === 'speeches' || unit === 'occurrences')}
				<p>
					The record ends on {isoDate(source.record.last_date)}, so the last
					{grain === 'year' ? 'year' : 'quarter'} counts only part of the period.
				</p>
			{/if}
			{#if withheld && unit !== 'speeches' && unit !== 'occurrences'}
				<p>
					{count(withheld)}
					{grain === 'year'
						? withheld === 1
							? 'year'
							: 'years'
						: withheld === 1
							? 'quarter'
							: 'quarters'} held fewer than {count(source.minimum_speeches ?? FALLBACK_MINIMUM)} speeches,
					some none: their rates are withheld and the lines break; the table keeps their counts.
				</p>
			{/if}
			{#if unit === 'speech_rate'}
				<p>
					The faint <strong>band</strong> spans two 95% intervals, one treating speeches as independent,
					one resampling whole meetings, so it widens where a rate rests on a few debates and never closes
					on a period without the word. Overlapping bands are not a formal test.
				</p>
			{/if}
			{#if showEvents && grain === 'year'}
				<p>
					Rail ticks mark <a href="#reference-dates">reference dates</a> by kind; hover a year to read
					them.
				</p>
			{/if}
		{/snippet}

		<Chart
			bind:this={seriesFigure}
			option={main}
			height="420px"
			description="Line chart of the selected terms over time, in the chosen unit."
			onclick={drillChronology}
		/>

		<!-- The control that decides what the chart draws, directly under the
		     chart. It used to sit after the whole figure, below `Source` and the
		     download row, which put the apparatus between a reader and the one
		     thing they came to change — and made this figure's own reading note
		     ("pick terms from the list below the chart") a small lie about where
		     the list was. -->
		<section class="picker">
			<h3>Terms &mdash; select as many as you like</h3>
			<p class="hint">
				Select individual terms or click a family name to show all its terms as separate lines. A
				family, also called a <em>register</em>, is a grouping chosen for this study. Its terms are
				not added together.
			</p>
			{#each chipGroups as group (group.heading)}
				<div class="chip-group">
					<button
						type="button"
						class="group-label"
						class:on={allSelected(group.names)}
						style:--chip={group.colour}
						onclick={() => toggleGroup(group.names)}
						aria-pressed={allSelected(group.names)}
						title="Draw all {group.names.length} {group.heading} terms as separate lines"
					>
						{group.heading}
					</button>
					<div class="chips">
						{#each group.names as name (name)}
							{@const stroke = strokeOf(name)}
							<button
								class="chip term"
								class:on={selected.includes(name)}
								onclick={() => toggle(name)}
								aria-pressed={selected.includes(name)}
							>
								<svg class="glyph" viewBox="0 0 24 10" width="24" height="10" aria-hidden="true">
									<line
										x1="0"
										y1="5"
										x2="24"
										y2="5"
										stroke={stroke.color}
										stroke-width={stroke.width}
										stroke-dasharray={dashArray(stroke)}
									/>
									{#if stroke.mark === 'triangle'}
										<path d="M12 1.5 L15.75 8.5 L8.25 8.5 Z" fill={stroke.color} />
									{:else if stroke.mark === 'diamond'}
										<path d="M12 1 L16 5 L12 9 L8 5 Z" fill={stroke.color} />
									{:else}
										<circle cx="12" cy="5" r="2.75" fill={stroke.color} />
									{/if}
								</svg>
								{measureLabel(name)}
							</button>
						{/each}
					</div>
				</div>
			{/each}
			{#if unavailable.length}
				<p class="warn">
					{unavailable.map(measureLabel).join(', ')} cannot be shown in this unit, because {unavailable.length ===
					1
						? 'it carries'
						: 'they carry'} no occurrence count of {unavailable.length === 1 ? 'its' : 'their'} own. Switch
					to a share-based unit to see {unavailable.length === 1 ? 'it' : 'them'}.
				</p>
			{/if}
		</section>

		<details class="data-table">
			<summary><Icon icon={ChevronRight} />View the plotted values as a table</summary>
			<table>
				<thead>
					<tr>
						<th>Period</th>{#each usable as name (name)}<th class="num">
								{measureLabel(name)}
							</th>{/each}
					</tr>
				</thead>
				<tbody>
					{#each periods as period, index (period)}
						<tr>
							<td>{period}</td>{#each usable as name (name)}{@const plotted =
									allMeasures[name]![unit]?.[index] ?? null}{@const value =
									plotted == null
										? 'withheld'
										: unit === 'speech_rate'
											? percent(Number(plotted))
											: decimal(Number(plotted))}<td class="num">
									<a href={plottedHref(name, period)}>{value}</a>
								</td>{/each}
						</tr>
					{/each}
				</tbody>
			</table>
		</details>
	</Figure>

	<Figure
		title="Testing for a change in the rate"
		question="Is the genocide series better described by one steady rate, or by two?"
		source="04_series.py → series/change_points.json"
		download={{
			name: ['unsc', 'rate-change'],
			table: breaksTable,
			chart: () => rateSplit?.svg() ?? null
		}}
	>
		{#snippet reading()}
			<p>
				Each row compares the best split into two rates with a constant-rate model. {#if data.breaks.inference.null === 'meeting_block_permutation'}The
					first p-value accounts for speeches grouped within meetings; the second assumes
					independent speeches.{:else}The p-value assumes independent speeches.{/if} Smaller p-values
				indicate stronger evidence against a constant rate under those assumptions.
				<a href="{resolve('/methods')}#change-points">Test details</a>.
			</p>
		{/snippet}
		{#snippet caveat()}
			<p>
				Each side must contain at least {data.breaks.parameters.min_size} periods. A split is accepted
				below {percent(data.breaks.inference.per_test_alpha)} ({data.breaks.inference.correction}).
				This identifies a statistical contrast between periods, not its historical cause. An
				unaccepted split does not establish that usage was constant.
			</p>
		{/snippet}

		<RateSplit bind:this={rateSplit} breaks={data.breaks} annual={data.year} />

		<table>
			<thead>
				<tr>
					<th>Unit</th>
					<th>Partition</th>
					<th class="num">Earlier</th>
					<th class="num">Later</th>
					<th class="num">Ratio</th>
					<th class="num">p, meetings moved</th>
					<th class="num">p, speeches independent</th>
				</tr>
			</thead>
			<tbody>
				{#each Object.entries(genocideInference) as [name, result] (name)}
					{#if !result}
						<tr class="none">
							<td>{UNITS.find((u) => u.id === name)?.label ?? name}</td>
							<td colspan="6">no split improves on one steady rate</td>
						</tr>
					{:else}
						<tr class:none={!result.accepted}>
							<td>{UNITS.find((u) => u.id === name)?.label ?? name}</td>
							<td>
								{#if result.accepted}<strong>{result.label}</strong>{:else}{result.label}
									<span class="verdict">best split; not accepted</span>{/if}
							</td>
							<td class="num">
								{name === 'speech_rate' ? percent(result.before) : decimal(result.before * 100000)}
							</td>
							<td class="num">
								{name === 'speech_rate' ? percent(result.after) : decimal(result.after * 100000)}
							</td>
							<!-- The ratio is set in ink whichever way it points. A rise in
							     genocide vocabulary is not a good or a bad thing, and painting it
							     red-up / green-down asked the reader to hear a verdict the study
							     does not make; the sign is carried by the number itself. -->
							<td class="num">{result.ratio == null ? '—' : `${decimal(result.ratio)}×`}</td>
							<td class="num"><strong>{result.p_value.toFixed(4)}</strong></td>
							<td class="num">{result.p_value_independent.toFixed(4)}</td>
						</tr>
					{/if}
				{/each}
			</tbody>
		</table>
		<details class="data-table">
			<summary>
				<Icon icon={ChevronRight} />View the second, exploratory change-point method
			</summary>
			<p>{data.breaks.caveat}</p>
			<table>
				<thead>
					<tr><th>Unit</th><th>Candidate year</th><th class="num">Diagnostic p</th></tr>
				</thead>
				<tbody>
					{#each Object.entries(genocideBreaks) as [name, breaks] (name)}{#each breaks as item (item.index)}<tr>
								<td>{UNITS.find((unit) => unit.id === name)?.label ?? name}</td><td>
									{item.label}
								</td><td class="num">{item.p_value.toFixed(4)}</td>
							</tr>{/each}{/each}
				</tbody>
			</table>
		</details>
	</Figure>

	{#if data.parts && partsSplits.length}
		<Decomposition data={data.parts} annual={data.year} bind:split={partsSplit} />
	{/if}

	<Figure
		fullscreen
		title="The vocabulary's calendar"
		question="Month by month, are there times of year when the Council reaches for this vocabulary more than others?"
		source="04_series.py → series/monthly.json"
		note="Shading always carries a rate, never a count. Twice as strong is not twice the rate — read the key. A hatched square has no rate; it is not a zero."
		download={{
			name: ['unsc', 'month-grid', gridMeasure],
			table: monthTable,
			chart: () => gridFigure?.svg() ?? null
		}}
	>
		{#snippet controls()}
			<label>
				Measure
				<select bind:value={gridMeasure}>
					{#each gridMeasures as name (name)}<option value={name}>
							{measureLabel(name)}
						</option>{/each}
				</select>
			</label>
			<label>
				Unit
				<select bind:value={gridUnit}>
					{#each gridUnits as u (u)}
						<option value={u}>
							{u === 'speech_rate' ? 'Share of speeches' : 'Per 100,000 words'}
						</option>
					{/each}
				</select>
			</label>
			<span class="unit-note">{count(heat.drawn)} of {count(heat.cells.length)} months drawn</span>
		{/snippet}

		{#snippet reading()}
			<p>
				Each square is one month in one year. Stronger shading means a higher {gridUnit ===
				'speech_rate'
					? 'share of speeches'
					: 'number of occurrences per 100,000 words'}, up to {showRate(heat.high)}. The square-root
				scale makes lower rates visible; use the key for values. Hatched squares have fewer than {count(
					heat.minimum
				)} speeches and no published rate.
			</p>
		{/snippet}
		{#snippet caveat()}
			<p>
				The agenda varies by month, so recurring peaks may reflect scheduled debates or reporting
				cycles. {#if column.shared}The two highest pooled months share the leading agenda item <em>
						{column.shared}
					</em>.{/if} This association alone does not explain the pattern.
			</p>
		{/snippet}
		{#snippet more()}
			<p>
				Months with fewer than {count(heat.minimum)} speeches have no published rate. The threshold limits
				comparisons based on very small speech totals.
			</p>
			<p>
				The scale begins at zero and includes the highest rate. Its square-root transformation
				spreads out lower values so they remain visible. A square twice as strong does not mean
				twice the rate. The {count(heat.withheld)} months below the minimum retain their counts in the
				download.
			</p>
		{/snippet}

		{#if heat.refusal}
			<p class="empty">
				{#if heat.refusal === 'none-drawable'}
					No month reached {count(heat.minimum)} speeches. Counts are available in the download; monthly
					rates are withheld.
				{:else}
					This measure is not in the data.
				{/if}
				{#if recovery}
					<button type="button" onclick={() => recover(recovery)}>
						{#if recovery.kind === 'measure'}
							Show {measureLabel(recovery.measure)} instead
						{:else if recovery.measure}
							Show {measureLabel(recovery.measure)} by year
						{:else}
							Show the word list by year
						{/if}
					</button>
				{/if}
			</p>
		{:else}
			<Heatmap
				bind:this={gridFigure}
				plan={heat}
				label={cellLabel}
				unit={unitName}
				format={showRate}
				description="Year by month grid of {measureLabel(gridMeasure)}, {byMonth.years[0]}–{byMonth
					.years[byMonth.years.length - 1]}, as a {unitName}."
			/>
			<details class="data-table">
				<summary><Icon icon={ChevronRight} />View the grid as a table</summary>
				<p class="hint">
					A dash marks a month with no published rate. {#if linkable}Links open that month's
						matching passages, including months below the rate threshold.
					{:else}Select an individual term above to open matching passages.{/if}
				</p>
				<table>
					<thead>
						<tr>
							<th>Year</th>
							{#each heat.months as month (month)}
								<th class="num">
									{monthLabel(`2000-${String(month).padStart(2, '0')}`).slice(0, 3)}
								</th>
							{/each}
						</tr>
					</thead>
					<tbody>
						{#each heat.years as year (year)}
							<tr>
								<!-- No longer a link: the year was what this table could offer when a
								     square could not open itself, and offering both would leave a
								     reader one click from the wider answer for no reason. -->
								<td>{year}</td>
								{#each heat.months as month (month)}
									{@const cell = heat.cells.find((c) => c.year === year && c.month === month)}
									{@const link = cell ? cellLink(cell) : null}
									<td class="num" title={cell ? cellLabel(cell) : ''}>
										{#if cell && link}
											<a href="{resolve('/concordance')}?{link.query}">
												{cell.state === 'drawn' ? showRate(cell.value) : '—'}
											</a>
										{:else}
											{cell && cell.state === 'drawn' ? showRate(cell.value) : '—'}
										{/if}
									</td>
								{/each}
							</tr>
						{/each}
					</tbody>
				</table>
			</details>
		{/if}
	</Figure>

	<Figure
		fullscreen
		title="The same twelve months, pooled"
		question="Which calendar months have the highest rates when all years are combined?"
		source="04_series.py → series/monthly.json"
		note="These rows are measured against a different total from any square in the grid above, so the two figures do not share a scale."
		download={{ name: ['unsc', 'month-of-year', gridMeasure], table: calendarTable }}
	>
		{#snippet reading()}
			<p>
				Each row combines the same calendar month across {byMonth.years.length} years. Rates use the combined
				counts and denominators. <strong>Without</strong> excludes {column.excludedYears.join(
					' and '
				)} to show how much those peak years affect the pattern. {#if linkable}Select a month to
					read its passages across all years.{:else}Select an individual term above to enable
					passage links.{/if}
			</p>
		{/snippet}
		{#snippet caveat()}
			<p>
				Pooling can hide differences between years. The agenda column shows the leading topic among
				speeches using the term, as a share of those speeches. Repeated peaks may reflect scheduled
				debates; the chart does not test their cause.
			</p>
		{/snippet}

		{#if column.refusal}
			<p class="empty">This measure has no pooled-month figures.</p>
		{:else}
			<table class="calendar">
				<thead>
					<tr>
						<th>Month</th>
						<th class="num">Speeches</th>
						<th class="num">Using the term</th>
						<th class="num">Rate</th>
						<th class="num">Without {column.excludedYears.join('/')}</th>
						<th>Largest agenda item behind them</th>
					</tr>
				</thead>
				<tbody>
					{#each column.rows as row (row.month)}
						{@const link = rowLink(row)}
						<tr style:--w="{(row.weight * 100).toFixed(1)}%">
							<!-- Every year's June, which is what this row pools — so the link
							     carries the month and no year bound at all. -->
							<th scope="row">
								{#if link}<a href="{resolve('/concordance')}?{link.query}">
										{row.name}
									</a>{:else}{row.name}{/if}
							</th>
							<td class="num">{count(row.held)}</td>
							<td class="num">{count(row.speeches)}</td>
							<td class="num rate">
								<span class="rate-cell">
									<span class="rate-bar" aria-hidden="true"></span><span>
										{showRate(row.value)}
									</span>
								</span>
							</td>
							<td class="num soft">{showRate(row.without)}</td>
							<td class="item">
								{#if row.agenda.length}
									{row.agenda[0]!.item}
									<span class="soft">
										{count(row.agenda[0]!.speeches)} · {percent(row.agenda[0]!.share)}
									</span>
								{:else}
									—
								{/if}
							</td>
						</tr>
					{/each}
				</tbody>
			</table>
		{/if}
	</Figure>

	<Figure
		fullscreen
		onfullscreenchange={() => splitFigure?.resize()}
		title="Who says it, and in what debate"
		question="Is the rise or fall concentrated in one kind of speaker, or one part of the agenda?"
		source="04_series.py → series/breakdowns.json"
		download={{
			name: ['unsc', 'breakdowns', split],
			table: splitsTable,
			chart: () => splitFigure?.svg() ?? null
		}}
	>
		{#snippet controls()}
			<label>
				Split by
				<select bind:value={split}>
					{#each SPLITS as s (s.id)}<option value={s.id}>{s.label}</option>{/each}
				</select>
			</label>
		{/snippet}
		{#snippet reading()}
			<p>
				Each line is one category measured against itself &mdash; its speeches using
				<code>genocid*</code>, divided by all its speeches &mdash; inside its 95% Wilson band. A
				category that spoke rarely is not pushed down for it.
				{#if split === 'participanttype'}Participant type is the role recorded in the source corpus;
					each point links to the concordance for that role and year.{/if}
			</p>
		{/snippet}
		{#snippet caveat()}
			<p>
				A share is drawn only where the category held at least {count(splitMinimum)} speeches in the year;
				below that the line breaks, and the table and tooltip keep the counts. One speech out of one is
				not a rate of 100%. Bands assume independent speeches and omit uncertainty from text errors.
			</p>
		{/snippet}
		{#snippet more()}
			<p>
				An em dash in the evidence column means the concordance does not carry that split, not that
				the category has no speeches; speaker group, participant type and agenda item carry exact
				links.
			</p>
		{/snippet}

		{#if splitChart}
			<Chart
				bind:this={splitFigure}
				option={splitChart}
				height="380px"
				description="Share of speeches using genocide per year, one line per category of the chosen split."
				onclick={drillSplit}
			/>
			<details class="data-table">
				<summary><Icon icon={ChevronRight} />View denominators and evidence</summary>
				<table>
					<thead>
						<tr>
							<th>Period</th><th>Category</th><th class="num">Speeches held</th><th class="num">
								Using genocide
							</th><th class="num">Share</th><th>Evidence</th>
						</tr>
					</thead>
					<tbody>
						{#each splitBlock?.rows ?? [] as row (row.period + row.category)}
							{@const href = splitHref(row)}
							<tr>
								<td>{row.period}</td><td>{row.category}</td><td class="num">
									{count(row.held)}
								</td><td class="num">{count(row.speeches)}</td><td class="num">
									{splitRate(row, splitMinimum) == null
										? 'withheld'
										: percent(splitRate(row, splitMinimum) ?? 0)}
								</td><td>
									{#if href}<a {href}>Read lines</a>{:else}—{/if}
								</td>
							</tr>
						{/each}
					</tbody>
				</table>
			</details>
		{:else}
			<p class="empty">Choose a split above to break the series apart.</p>
		{/if}
	</Figure>

	<section class="events" id="reference-dates">
		<h2>Reference dates</h2>
		<p class="hint">
			{data.overlay.events.length} dates, selected by hand, used to mark the chart above. Each links to
			the official record used to verify its date and description. They are there for context; a date
			falling near a change in the chart is not evidence that it produced the change.
		</p>
		<ScrollRegion label="Reference dates table">
			<table>
				<thead>
					<tr><th>Date</th><th>Event</th><th>Kind</th><th>Source</th></tr>
				</thead>
				<tbody>
					{#each data.overlay.events as e (e.date + e.label)}
						<tr>
							<td class="date">{isoDate(e.date)}</td>
							<td>
								{e.label}
								{#if e.note}<span class="note">— {e.note}</span>{/if}
							</td>
							<td><span class="kind" style:--chip={kindStroke(e.kind)}>{e.kind}</span></td>
							<td><a href={e.source_url}>{e.source}</a></td>
						</tr>
					{/each}
				</tbody>
			</table>
		</ScrollRegion>
	</section>
</article>

<style>
	.lede {
		max-width: var(--measure);
		margin-bottom: var(--sp-6);
	}

	.standfirst {
		font-size: var(--step-1);
		line-height: 1.5;
		color: var(--ink-2);
	}

	/* A control's name is apparatus voice, the same as `.label` in `app.css`:
	   sentence case, medium weight, ink. It was grey and light, which read as
	   the caption of the select rather than as the name of the thing. */
	label {
		font-family: var(--sans);
		font-size: var(--step--1);
		font-weight: 600;
		color: var(--ink);
		display: inline-flex;
		align-items: center;
		gap: var(--sp-2);
	}

	label.check {
		gap: var(--sp-2);
	}

	/* The global rule in `app.css` sets every control to a 2.5rem box with an
	   ink hairline and a drawn chevron; a checkbox is the one input that must
	   not inherit that height, or it stands 40px tall beside its own words. */
	label.check input {
		width: 1rem;
		height: 1rem;
		min-height: 0;
		padding: 0;
		margin: 0;
		accent-color: var(--ink);
	}

	select {
		max-width: 16rem;
	}

	/* Reads on after the controls rather than being flung to the right edge.
	   `margin-left: auto` put up to 1,000px between this and the control whose
	   state it reports, and when the bar wrapped it stranded the note alone on a
	   second line, still hard right — furthest from everything it describes. */
	.unit-note {
		font-family: var(--sans);
		font-size: var(--step--1);
		font-variant-numeric: tabular-nums lining-nums;
		color: var(--ink-2);
	}

	/* A part of the figure now rather than a section after it, so it is set
	   like apparatus that belongs to the chart above: a small label, and space
	   that reads as "still the same figure". */
	.picker {
		margin: var(--sp-4) 0 var(--sp-5);
	}

	/* The apparatus voice of `app.css`: sentence case at 600, in ink. The
	   tracked small capitals it replaces carried the hierarchy in the letterfit
	   instead of in the weight, which is the one thing this programme does not
	   do. */
	.picker h3 {
		font-family: var(--sans);
		font-size: var(--step--1);
		font-weight: 600;
		letter-spacing: 0;
		color: var(--ink);
		margin: 0 0 var(--sp-2);
	}

	.picker .hint {
		margin-block: 0 var(--sp-3);
	}

	.hint {
		font-family: var(--sans);
		font-size: var(--step--1);
		color: var(--ink-2);
		max-width: var(--measure-notes);
	}

	.chips {
		display: flex;
		flex-wrap: wrap;
		gap: var(--sp-2);
	}

	/* A term chip is a control that names a series. It is drawn as a control —
	   an ink hairline, sentence case, the height of every other target — and it
	   carries the series' colour the way the provenance strip and the overview's
	   key carry theirs: as a small square swatch before the words, never as an
	   edge of the control itself.

	   The swatch is drawn with the series' own stroke, dash included, because on
	   the chart the colour and the dash together are what name the line: a
	   legend showing solid teal for a line drawn dotted disagrees with its
	   figure. Chips that set no dash — the reference-date kinds — fall back to
	   solid. */
	.chip {
		display: inline-flex;
		align-items: center;
		gap: var(--sp-2);
		border: var(--hair) solid var(--ink);
		background: var(--paper);
		color: var(--ink);
		padding: 0 var(--sp-3);
		min-height: 2rem;
		font-family: var(--sans);
		font-size: var(--step--1);
		font-weight: 500;
		text-transform: none;
		letter-spacing: 0;
		cursor: pointer;
		line-height: 1.4;
	}

	/* Filled, with the dash carried by a border of the same colour: a solid term
	   reads as a full square, a dashed or dotted one as the same square with its
	   edge broken. Filled rather than hollow so the stroke's weight of ink still
	   reads once the chip is pressed and the ground goes black — a ring alone
	   left the six reference-date kinds as six identical outlines. */
	.chip::before {
		content: '';
		width: 0.625rem;
		height: 0.625rem;
		flex: none;
		background: var(--chip, var(--ink));
		background-clip: content-box;
		border: 2px var(--chip-dash, solid) var(--chip, var(--ink));
	}

	.chip:hover {
		background: var(--paper-sunk);
	}

	/* A term chip's key is a sample of its line — hue, dash and marker — drawn
	   as the chart draws it, so the swatch square gives way to it. On a pressed
	   chip the sample keeps a ground of paper, as the square kept a paper
	   outline, or an ink line would vanish into the ink fill. */
	.chip.term::before {
		content: none;
	}

	.glyph {
		flex: none;
		display: block;
	}

	.chip.term.on .glyph {
		background: var(--paper);
		outline: var(--hair) solid var(--paper);
	}

	.chip.on {
		background: var(--ink);
		border-color: var(--ink);
		color: var(--paper);
	}

	/* The fill would otherwise swallow a swatch drawn in ink — the stroke every
	   term without a register of its own is given. A hairline of paper around
	   the square keeps the key readable in both states. */
	.chip.on::before {
		outline: var(--hair) solid var(--paper);
	}

	/* The swatch is deliberately left to flatten with everything else. A reader
	   in a forced-colour mode asked the system for two colours, and a key that
	   kept six by opting out would be answering a question they did not ask —
	   and would then disagree with a figure that had flattened anyway. Nothing
	   is lost that the design did not already carry twice: the swatch's border
	   keeps its dash, which is the same dash the line is drawn in, and the
	   figure's own table carries every number the colours encode. Only the
	   chosen chip needs restating, because its fill is the state. */
	@media (forced-colors: active) {
		.chip.on {
			background: Highlight;
			color: HighlightText;
		}
	}

	/* A refusal, not an alarm: the rail is an ink hairline, and the register
	   ramp stays where it belongs, inside the figures. The negative margin it
	   used to carry pulled it up over the chip rows above it. */
	.warn {
		margin: var(--sp-4) 0 0;
		padding: 0 0 0 var(--sp-3);
		border-left: var(--hair) solid var(--ink);
		font-family: var(--sans);
		font-size: var(--step--1);
		color: var(--ink-2);
		max-width: var(--measure-notes);
	}

	.empty {
		color: var(--ink-3);
		font-size: var(--step--1);
		padding: var(--sp-6) 0;
		text-align: center;
	}

	/* The way out of a refusal: the global button, on a line of its own under
	   the sentence that says why there is nothing to draw. */
	.empty button {
		display: block;
		margin: var(--sp-3) auto 0;
	}

	/* The bar *is* the table. Length is drawn in the row's own background, so the
	   figure and the numbers are one element and there is no second rendering to
	   drift from the first — the same decision the per-speaker keyness view made.

	   The sunk ground closed by a one-pixel ink edge, not a register hue: the bar
	   is a quantity, and `--reg-accountability` is an analytical claim about what
	   a speech was doing. Lending it to a length said the pooled months were an
	   accountability measure, which is not what the row counts. The ink edge is
	   also the only version of this bar whose end can be read exactly; a tint
	   across half the row read as a selected row rather than as a length. */
	.calendar tbody tr {
		/* The zebra stripe `app.css` puts on every other row is switched off: the
		   bar is drawn in the sunk stock, so a stripe behind it would hide the
		   bar on every other row. */
		background-color: transparent;
	}

	/* The bar lives in the cell whose number it draws. It used to run under the
	   whole row, six columns of month, counts, rate, the rate without the peak
	   years and an agenda item, and nothing said which of them it measured
	   (review of 19 September 2026). Behind the rate it needs no key: its
	   length is that rate against the highest month's.

	   The bar has its own track beside the number rather than under it: drawn
	   behind the digits, its ink end struck through them and "1.80%" read
	   ".80%" (review of 10 November 2026). */
	.calendar td.rate {
		min-width: 10rem;
	}

	.rate-cell {
		display: flex;
		align-items: center;
		gap: var(--sp-2);
	}

	.rate-bar {
		flex: 1 1 auto;
		min-width: var(--sp-8);
		height: var(--sp-3);
		background-image: linear-gradient(
			to right,
			var(--paper-sunk) 0 calc(var(--w, 0%) - 1px),
			var(--ink) calc(var(--w, 0%) - 1px) var(--w, 0%),
			transparent var(--w, 0%)
		);
	}

	.calendar tbody th {
		font-weight: 600;
		white-space: nowrap;
		text-transform: none;
		letter-spacing: 0;
		font-size: var(--step--1);
		color: var(--ink);
	}

	.calendar .item {
		font-size: var(--step--2);
	}

	.calendar .soft {
		color: var(--ink-3);
	}

	.calendar .item .soft {
		font-family: var(--sans);
		font-variant-numeric: tabular-nums lining-nums;
		margin-inline-start: var(--sp-2);
	}

	.verdict {
		display: block;
		font-family: var(--sans);
		font-size: var(--step--2);
		color: var(--ink-3);
	}

	tr.none td {
		color: var(--ink-3);
		font-style: italic;
	}

	/* The last section of the page is opened the way a plate is: a heavy rule
	   and a title at the plates' size. It is the table the review called the
	   most convincing object here, and it was arriving as an afterthought under
	   a thin margin. */
	.events {
		margin-top: var(--sp-8);
		padding-top: var(--sp-3);
		border-top: var(--heavy) solid var(--ink);
	}

	.events h2 {
		font-size: var(--step-3);
	}

	/* Set in the grotesk's tabular figures rather than the typewriter face: the
	   mono on this site is the citation's — a meeting symbol, a script, a file
	   path — and a calendar date is none of those. The column still aligns. */
	.date {
		white-space: nowrap;
		font-variant-numeric: tabular-nums lining-nums;
	}

	.note {
		color: var(--ink-3);
	}

	/* Four columns left the event about 90px on a phone, and 59 rows ran to
	   11,000px. Each row stacks instead: its date and kind on one line, then the
	   event and its source at the full width. The column names go out of sight
	   and stay for a screen reader. */
	@media (max-width: 40rem) {
		.events table,
		.events tbody {
			display: block;
		}

		.events thead {
			position: absolute;
			width: 1px;
			height: 1px;
			overflow: hidden;
			clip-path: inset(50%);
		}

		.events tbody tr {
			display: grid;
			grid-template-columns: 1fr auto;
			gap: var(--sp-1) var(--sp-3);
			padding: var(--sp-2) 0;
			border-bottom: var(--hair) solid var(--rule);
		}

		.events td {
			grid-column: 1 / -1;
			padding: 0;
			border: 0;
		}

		.events .date {
			grid-column: 1;
			font-weight: 600;
		}

		.events td:has(.kind) {
			grid-area: 1 / 2;
		}
	}

	/* The kind, keyed by the same square the chips carry, so the rail's filter
	   and this column read as one legend. */
	.kind {
		display: inline-flex;
		align-items: center;
		gap: var(--sp-2);
		font-family: var(--sans);
		font-size: var(--step--1);
		font-weight: 500;
		letter-spacing: 0;
		text-transform: none;
		color: var(--ink);
	}

	.kind::before {
		content: '';
		width: 0.625rem;
		height: 0.625rem;
		flex: none;
		background: var(--chip, var(--ink));
	}

	.kinds {
		display: inline-flex;
		flex-wrap: wrap;
		gap: var(--sp-2);
	}

	/* Smaller words, the same target: the six kind chips were 22px tall and
	   below the floor for a hit area. Only the type shrinks. */
	.chip.small {
		font-size: var(--step--2);
		padding: 0 var(--sp-2);
	}

	.chip-group {
		margin-bottom: var(--sp-3);
	}

	/* A control, not a caption: it draws the whole shelf as separate lines, so
	   it is built like every other control on the site — the segmented idiom of
	   `app.css`, an ink hairline filled with ink when it is on. The register hue
	   is its swatch, never its text colour: a shelf's name in teal on white is a
	   data colour doing an interaction's job, and it failed contrast besides. */
	.group-label {
		display: inline-flex;
		align-items: center;
		gap: var(--sp-2);
		margin-bottom: var(--sp-2);
		padding: 0 var(--sp-3);
		min-height: 2rem;
		border: var(--hair) solid var(--ink);
		background: var(--paper);
		font-family: var(--sans);
		font-size: var(--step--1);
		font-weight: 600;
		letter-spacing: 0;
		text-transform: none;
		color: var(--ink);
		cursor: pointer;
	}

	.group-label::before {
		content: '';
		width: 0.625rem;
		height: 0.625rem;
		flex: none;
		background: var(--chip, var(--ink));
	}

	.group-label:hover {
		background: var(--paper-sunk);
	}

	.group-label.on {
		background: var(--ink);
		border-color: var(--ink);
		color: var(--paper);
	}

	.group-label.on::before {
		outline: var(--hair) solid var(--paper);
	}
</style>
