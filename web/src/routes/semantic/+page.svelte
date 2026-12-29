<script lang="ts">
	import { onMount, tick } from 'svelte';
	import { SvelteMap } from 'svelte/reactivity';
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
	import { replaceState } from '$app/navigation';
	import type { EChartsOption } from 'echarts';
	import Chart from '#lib/Chart.svelte';
	import Figure from '#lib/Figure.svelte';
	import SearchSelect from '#lib/SearchSelect.svelte';
	import PageMeta from '#lib/PageMeta.svelte';
	import { PAGE_METADATA } from '#lib/seo.js';
	import { dataUrl, unreachable } from '#lib/data.js';
	import { shortCountry } from '#lib/format.js';
	import { Resource } from '#lib/resource.svelte.js';
	import {
		validateMap,
		validateNeighbours,
		semanticExport,
		type SemanticMap,
		type Point
	} from '#lib/semantic.js';
	import { categoricalData, colours, neutral, tooltip } from '#lib/theme.js';
	/* The map, or null for a release that does not carry it: a 404, or the
	   pipeline's own placeholder while the map is still being made. */
	const semanticMap = new Resource<SemanticMap | null>({ loading: true });
	const map = $derived(semanticMap.value ?? undefined);
	const NOT_AVAILABLE =
		'The speech similarity data are not available in this release. You can still search passages in the Concordance.';
	const status = $derived(
		semanticMap.loading
			? 'Loading the semantic map…'
			: (semanticMap.failure ?? (semanticMap.value === null ? NOT_AVAILABLE : ''))
	);
	const neighbours = new Resource<[string, number][]>();
	const related = $derived(neighbours.value ?? []);
	const neighbourStatus = $derived(
		neighbours.loading ? 'Loading related speeches…' : (neighbours.failure ?? '')
	);
	let query = $state('');
	const params = $derived(new URLSearchParams(query));
	const colour = $derived(
		params.get('colour') === 'agenda'
			? 'agenda'
			: params.get('colour') === 'year'
				? 'year'
				: 'country'
	);
	const country = $derived(params.get('country') ?? '');
	const agenda = $derived(params.get('agenda') ?? '');
	const year = $derived(params.get('year') ?? '');
	const all = $derived(params.get('corpus') === 'all');
	const selected = $derived(params.get('speech') ?? '');
	/* The years the control offers, read once per map rather than on every render. */
	const years = $derived([...new Set(map?.points.map((p) => p[3]) ?? [])].sort());
	const positions = $derived(new Map(map?.points.map((p, i) => [p[0], i]) ?? []));
	const rows = $derived(
		map?.points.filter(
			(p) =>
				(all || p[6]) &&
				(!country || map!.countries[p[4]] === country) &&
				(!agenda || map!.agendas[p[5]] === agenda) &&
				(!year || String(p[3]) === year)
		) ?? []
	);
	const offset = $derived(
		Math.min(
			Math.max(0, Math.floor(Number(params.get('p')) || 0)),
			Math.max(0, Math.ceil(rows.length / 20) - 1)
		)
	);
	const visible = $derived(rows.slice(offset * 20, offset * 20 + 20));
	const selectedPoint = $derived(map?.points[positions.get(selected) ?? -1]);
	const selectionVisible = $derived(rows.some((p) => p[0] === selected));
	/**
	 * The window the map is drawn in: the bounding box of the speeches the corpus
	 * control selects, with a 3% margin.
	 *
	 * Measured over the corpus set rather than over every embedded speech, which
	 * is what it used to be. The default view draws the speeches that
	 * mention genocide while the axes spanned all 167,642, so the cloud sat in
	 * the middle 58% of the plate with empty paper either side. Measured over the
	 * corpus set instead, it fills the plate — and the box stays fixed under the
	 * affiliation, agenda and year filters, exactly as the colour meanings do, so
	 * hiding points still moves nothing.
	 */
	const bounds = $derived.by(() => {
		const box: [number, number, number, number] = [Infinity, -Infinity, Infinity, -Infinity];
		for (const p of map?.points ?? []) {
			if (!all && !p[6]) continue;
			box[0] = Math.min(box[0], p[1]);
			box[1] = Math.max(box[1], p[1]);
			box[2] = Math.min(box[2], p[2]);
			box[3] = Math.max(box[3], p[2]);
		}
		if (!box.every(Number.isFinite)) return [0, 1, 0, 1];
		const margin = (span: number) => span * 0.03 || 1;
		const x = margin(box[1] - box[0]);
		const y = margin(box[3] - box[2]);
		return [box[0] - x, box[1] + x, box[2] - y, box[3] + y];
	});
	/**
	 * Affiliations, agenda categories and decades are not registers, so they do
	 * not take the register hues; `categoricalData` builds their fills a step off
	 * those hues and reads them from the theme, so the map follows the toggle.
	 */
	const fills = $derived(categoricalData($colours));
	const other = $derived(neutral($colours));
	function category(p: Point) {
		return colour === 'year'
			? String(Math.floor(p[3] / 10) * 10) + 's'
			: colour === 'agenda'
				? map!.agendas[p[5]]!
				: shortCountry(map!.countries[p[4]]!);
	}
	const categories = $derived.by(() => {
		const counts = new SvelteMap<string, number>();
		// Keep colour meanings fixed when affiliation, agenda and year filters change.
		for (const point of map?.points ?? []) {
			if (!all && !point[6]) continue;
			const key = category(point);
			counts.set(key, (counts.get(key) ?? 0) + 1);
		}
		return [...counts]
			.sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
			.slice(0, 8)
			.map(([key]) => key);
	});
	const groups = $derived.by(() => {
		const grouped: Point[][] = Array.from({ length: categories.length + 1 }, () => []);
		for (const p of rows) {
			const index = categories.indexOf(category(p));
			grouped[index < 0 ? categories.length : index]!.push(p);
		}
		return [...categories, 'Other']
			.map((name, index) => ({
				name,
				rows: grouped[index]!,
				color: index === categories.length ? other : fills[index]
			}))
			.filter((group) => group.rows.length);
	});
	const scatter = $derived(
		groups.map((group) => ({
			type: 'scatter' as const,
			name: group.name,
			symbolSize: 5,
			progressive: 5000,
			itemStyle: { color: group.color, opacity: 0.65 },
			data: group.rows.map((p) => [p[1], p[2], p[0], p[3], p[4], p[5]])
		}))
	);
	/* Read once on mount: a coarse primary pointer is a finger. */
	let touch = $state(false);
	/** Symmetric 2D zoom factor (1 = full view, >1 = zoomed in equally on X and Y). */
	let zoomLevel = $state(1);
	const viewBounds = $derived.by(() => {
		const [x0, x1, y0, y1] = bounds;
		const cx = (x0! + x1!) / 2;
		const cy = (y0! + y1!) / 2;
		const halfX = (x1! - x0!) / (2 * zoomLevel);
		const halfY = (y1! - y0!) / (2 * zoomLevel);
		return [cx - halfX, cx + halfX, cy - halfY, cy + halfY];
	});
	const escapeHtml = (s: string) =>
		s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
	const option: EChartsOption = $derived({
		animation: false,
		color: fills,
		tooltip: {
			...tooltip($colours),
			trigger: 'item',
			formatter: (params: unknown) => {
				const item = params as { value?: unknown[] };
				const v = item.value;
				if (!Array.isArray(v) || typeof v[2] !== 'string' || !map) return '';
				const who = shortCountry(map.countries[Number(v[4])] ?? '');
				const yr = v[3];
				const ag = map.agendas[Number(v[5])] ?? '';
				return `<strong>${escapeHtml(who)} · ${yr}</strong><br>${escapeHtml(ag)}<br><code>${escapeHtml(v[2])}</code>`;
			}
		},
		grid: { left: 6, right: 6, top: 6, bottom: 6 },
		xAxis: { type: 'value', show: false, min: viewBounds[0], max: viewBounds[1] },
		yAxis: { type: 'value', show: false, min: viewBounds[2], max: viewBounds[3] },
		/* The map must not take the page's own scrolling. On a touch screen the
		   plot takes no gestures at all, so a swipe over it scrolls the page and
		   the symmetric zoom buttons above scale X and Y together without
		   stretching UMAP geometry. On a desk a drag pans, and the wheel
		   reaches the plot only with Ctrl held: see `wheel` in Chart.svelte. */
		dataZoom: touch
			? []
			: [
					{ type: 'inside' as const, xAxisIndex: 0 },
					{ type: 'inside' as const, yAxisIndex: 0 }
				],
		series: [
			...scatter,
			{
				type: 'scatter',
				name: 'Selected speech',
				symbol: 'diamond',
				symbolSize: 15,
				z: 10,
				itemStyle: { color: $colours.ink, borderColor: $colours.paper, borderWidth: 2 },
				data:
					selectedPoint && selectionVisible
						? [
								[
									selectedPoint[1],
									selectedPoint[2],
									selectedPoint[0],
									selectedPoint[3],
									selectedPoint[4],
									selectedPoint[5]
								]
							]
						: []
			}
		]
	});
	function update(key: string, value: string) {
		const url = new URL(window.location.href);
		if (value) url.searchParams.set(key, value);
		else url.searchParams.delete(key);
		if (key !== 'p' && key !== 'speech') url.searchParams.delete('p');
		void replaceState(url, page.state);
		query = url.search;
	}
	/* Choosing a speech, from the table or the map, takes focus to the speech
	   itself: it is drawn above the table on a phone and in the plate above the
	   map, so without this the result arrived where the reader was not, and a
	   screen reader heard nothing. */
	let heading = $state<HTMLHeadingElement | null>(null);
	async function choose(id: string) {
		update('speech', id);
		await tick();
		heading?.focus();
	}
	/* The table scrolls in its own box on a wide screen, so a new page or a new
	   filter starts it again at the top rather than where the last page was left. */
	let tableBox = $state<HTMLDivElement | null>(null);
	$effect(() => {
		void [offset, rows];
		if (tableBox) tableBox.scrollTop = 0;
	});
	function href(id: string) {
		return `${resolve('/reader/[meeting]', { meeting: id.split('-').slice(0, 2).join('-') })}?speech=${encodeURIComponent(id)}`;
	}
	onMount(() => {
		touch = window.matchMedia('(pointer: coarse)').matches;
		const restore = () => {
			query = window.location.search;
		};
		restore();
		window.addEventListener('popstate', restore);
		void semanticMap.load((signal) =>
			fetch(dataUrl('semantic/map.json'), { signal })
				.then(async (response) => {
					if (response.status === 404) return null;
					if (!response.ok) throw new Error('Could not load the semantic map. Reload to retry.');
					const data = await response.json();
					if (data.status === 'pending') return null;
					return validateMap(data);
				})
				.catch((error: unknown) => {
					// A rejected fetch carries the browser's "Failed to fetch"; the
					// statuses above carry sentences of their own and are kept.
					throw error instanceof TypeError ? new Error(unreachable('semantic/map.json')) : error;
				})
		);
		return () => {
			semanticMap.abort();
			window.removeEventListener('popstate', restore);
		};
	});
	$effect(() => {
		const speech = selected;
		const position = positions.get(speech);
		if (position === undefined) {
			neighbours.reset();
			return;
		}
		const shard = `semantic/neighbours/${position % 256}.json`;
		void neighbours.load(
			(signal) =>
				fetch(dataUrl(shard), { signal })
					.then(async (response) => {
						if (!response.ok)
							throw new Error('Related speeches could not be loaded. Reload the page to retry.');
						return validateNeighbours(await response.json(), speech, positions);
					})
					.catch((error: unknown) => {
						throw error instanceof TypeError ? new Error(unreachable(shard)) : error;
					}),
			{ clear: true }
		);
		return () => neighbours.abort();
	});
</script>

<PageMeta meta={PAGE_METADATA['/semantic/']} />
<article>
	<h1>Similar speeches</h1>
	<p class="standfirst">
		Find speeches with similar wording or subject matter. A language model represents each speech as
		a list of numbers, called a <strong>semantic embedding</strong>, so speeches can be compared
		even when they use different words. Select a speech to read it alongside related speeches.
	</p>
	<!-- The speech leads and the map follows: the related-speech list is read
	     from the original embeddings, while the flat map, by its own check
	     below, loses most of each speech's close neighbours. FM's decision of
	     20 October 2026, after the design review of that day. -->
	<Figure
		title="Related speeches"
		question="Which speeches does the model identify as similar?"
		source="06_embed.py + 21_semantic_map.py → semantic/neighbours/*.json"
	>
		{#snippet reading()}
			<p>
				These results search all speeches, including those outside your filters. The similarity
				score (cosine) ranges from −1 to 1; higher values mean more similar embeddings. It is not a
				percentage of shared meaning.
			</p>
		{/snippet}
		{#snippet caveat()}
			<p>
				Similarity can reflect shared topics or diplomatic formulas; it does not establish agreement
				or influence.
			</p>
		{/snippet}
		<!-- Always in the document, with only its words changing, so a screen
		     reader is listening before the status arrives. Empty, it takes no room. -->
		<p role="status" class={{ quiet: !status }}>{status}</p>
		{#if map}
			<div class="filters">
				<label>
					Speeches <select
						value={all ? 'all' : ''}
						onchange={(e) => update('corpus', e.currentTarget.value)}
					>
						<option value="">Mentioning genocide</option><option value="all">Full corpus</option>
					</select>
				</label>
				<SearchSelect
					label="Affiliation"
					options={map.countries.map((s) => ({ value: s, label: shortCountry(s) }))}
					value={country}
					onchange={(v) => update('country', v)}
				/>
				<SearchSelect
					label="Meeting agenda"
					options={map.agendas.map((s) => ({ value: s, label: s }))}
					value={agenda}
					onchange={(v) => update('agenda', v)}
				/>
				<label>
					Year <select value={year} onchange={(e) => update('year', e.currentTarget.value)}>
						<option value="">All years</option>{#each years as y (y)}<option value={String(y)}>
								{y}
							</option>{/each}
					</select>
				</label>
			</div>
			<!-- The chosen speech first, the list it is chosen from beside it: from
			     64rem the two stand side by side, the speech sets the height and the
			     table scrolls inside it, so twenty tall rows no longer leave a screen
			     of empty paper under the speech before the map. On a phone the speech
			     comes first and the table runs at its full length. -->
			<div class="pair">
				<div class="speech">
					{#if selectedPoint}
						<aside aria-label="Selected speech">
							<h3 bind:this={heading} tabindex="-1">
								{shortCountry(map.countries[selectedPoint[4]]!)} · {selectedPoint[3]}
							</h3>
							{#if !selectionVisible}<p>This selection is outside the current filters.</p>{/if}
							<p>
								{map.agendas[selectedPoint[5]]} ·
								<a href={href(selected)}>Read speech {selected}</a>
							</p>
							<p role="status" class={{ quiet: !neighbourStatus }}>{neighbourStatus}</p>
							<ol aria-label="Related speeches in the full corpus">
								{#each related as [id, score] (id)}{const p = $derived(
										map.points[positions.get(id)!]!
									)}
									<li>
										<a href={href(id)}>{shortCountry(map.countries[p[4]]!)} · {p[3]} · {id}</a> ·
										similarity {score.toFixed(3)}
									</li>{/each}
							</ol>
						</aside>
					{:else}
						<div class="prompt">
							<p>
								Choose a speech from the table or the map to see the speeches most similar to it.
							</p>
							{#if rows.length}
								<p class="starter-label">Or start with one from the current view:</p>
								<ul class="starters">
									{#each rows.slice(0, 3) as p (p[0])}
										<li>
											<button type="button" class="starter" onclick={() => void choose(p[0])}>
												{shortCountry(map.countries[p[4]]!)} · {p[3]} ({p[0]})
											</button>
										</li>
									{/each}
								</ul>
							{/if}
						</div>
					{/if}
				</div>
				<div class="finder">
					<!-- svelte-ignore a11y_no_noninteractive_tabindex (A keyboard-focusable scroll region is intentional.) -->
					<div
						class="table-wrap"
						role="region"
						aria-label="Plotted speeches"
						tabindex="0"
						bind:this={tableBox}
					>
						<table>
							<caption>
								Plotted speeches · page {offset + 1} of {Math.max(1, Math.ceil(rows.length / 20))}
							</caption><thead>
								<tr><th>Speech</th><th>Affiliation</th><th>Year</th><th>Agenda</th></tr>
							</thead><tbody>
								{#each visible as p (p[0])}<tr>
										<td>
											<button onclick={() => void choose(p[0])} aria-pressed={selected === p[0]}>
												{p[0]}
											</button>
										</td><td>{shortCountry(map.countries[p[4]]!)}</td><td>{p[3]}</td><td>
											{map.agendas[p[5]]}
										</td>
									</tr>{/each}
							</tbody>
						</table>
					</div>
					<nav aria-label="Speech table pages">
						<button disabled={offset === 0} onclick={() => update('p', String(offset - 1))}>
							Previous
						</button><button
							disabled={(offset + 1) * 20 >= rows.length}
							onclick={() => update('p', String(offset + 1))}
						>
							Next
						</button>
					</nav>
				</div>
			</div>
		{/if}
	</Figure>
	{#if map}
		<Figure
			title="Semantic map"
			question="How do the speeches spread out when their comparisons are flattened onto a map?"
			source="06_embed.py + 21_semantic_map.py → semantic/map.json"
			download={{
				name: ['semantic-map'],
				table: () =>
					semanticExport(map!, rows, [
						`corpus: ${all ? 'all' : 'mentions genocide'}`,
						`affiliation: ${country || 'all'}`,
						`agenda: ${agenda || 'all'}`,
						`year: ${year || 'all'}`,
						`colour: ${colour}`
					])
			}}
		>
			{#snippet reading()}
				<p>
					Each point is a speech. Nearby points suggest similar wording or subject matter. Colour
					shows affiliation, agenda category or decade. Filters hide points without moving the
					others. Select a point or a speech identifier in the table to see related speeches.
				</p>
			{/snippet}
			{#snippet caveat()}
				<p>
					Fitting the comparisons onto a flat map distorts distances. The related-speech list uses
					the original embeddings. <a href="{resolve('/methods')}#embeddings">
						How the map is made
					</a>.
				</p>
			{/snippet}
			{#snippet controls()}
				<label>
					Colour by <select
						value={colour}
						onchange={(e) => update('colour', e.currentTarget.value)}
					>
						<option value="country">Affiliation</option><option value="agenda">
							Meeting agenda
						</option><option value="year">Decade</option>
					</select>
				</label>
				<div class="zoom-controls" role="group" aria-label="Map zoom">
					<button
						type="button"
						onclick={() => (zoomLevel = Math.min(8, Number((zoomLevel * 1.5).toFixed(2))))}
						disabled={zoomLevel >= 8}
					>
						Zoom in
					</button>
					<button
						type="button"
						onclick={() => (zoomLevel = Math.max(1, Number((zoomLevel / 1.5).toFixed(2))))}
						disabled={zoomLevel <= 1}
					>
						Zoom out
					</button>
					{#if zoomLevel > 1}
						<button type="button" onclick={() => (zoomLevel = 1)}>Reset view</button>
					{/if}
				</div>
			{/snippet}
			<p aria-live="polite">
				{rows.length.toLocaleString()} speeches shown. Colours stay fixed when affiliation, agenda or
				year filters change; groups outside the eight largest share grey. A selected speech appears as
				a diamond.
			</p>
			<ul class="legend">
				{#each groups as group (group.name)}<li>
						<span style:background={group.color}></span>{group.name} ({group.rows.length.toLocaleString()})
					</li>{/each}
			</ul>
			<!-- The plate is proportioned from the viewport rather than pinned to a
			     fixed 640px box. The projection is nearly square — the drawn cloud
			     measures 27.5 by 28.7 units — and a short wide box stretched it
			     two and a half times across, which flatters horizontal distance on a
			     figure whose whole claim is that near means similar. It cannot be
			     made square and fill the width and stay inside a screen at once, so
			     the box tracks the width and the caveat keeps saying that the flat
			     map distorts distances. -->
			{#if rows.length}<div>
					<Chart
						{option}
						renderer="canvas"
						preserveZoom
						height="clamp(320px, 62vw, 74vh)"
						description="Interactive semantic speech map; the table of speeches above provides keyboard access to every plotted speech."
						onclick={(event) => {
							const value = event.value;
							if (Array.isArray(value) && typeof value[2] === 'string') void choose(value[2]);
						}}
					/>
				</div>{:else}<p>
					No speeches match these filters. Clear a filter or choose All years.
				</p>{/if}
			<p class="diagnostic">
				{#if map.meta.evaluation.local && map.meta.evaluation.local.neighbours_lost_share !== null}
					For {map.meta.evaluation.local.queries.toLocaleString()} speeches, each one's
					{map.meta.evaluation.local.k} closest speeches were found among all
					{map.meta.evaluation.local.points.toLocaleString()}: the flat map does not keep {(
						100 * map.meta.evaluation.local.neighbours_lost_share
					).toFixed(1)}% of them beside it.
				{/if}
				In a coarser test on a sample of {map.meta.evaluation.points.toLocaleString()} speeches, the flat
				map lost {(100 * map.meta.evaluation.neighbours_lost_share).toFixed(1)}% of each speech's {map
					.meta.evaluation.k ?? 25} nearest neighbours within that sample. Neighbours within a sample
				this small are far apart in the full map, so this figure describes the map's broad layout, not
				which points sit side by side. Separately, the fast similarity search recovered {(
					100 * map.meta.evaluation.ann_recall_at_10
				).toFixed(1)}% of the ten closest speeches found by an exact search. These checks assess the
				calculations, not the quality of the model's interpretation. Model: {map.meta.model_repo}.
			</p>
		</Figure>
	{/if}
</article>

<style>
	.standfirst {
		max-width: var(--measure);
		font-size: var(--step-1);
	}
	.filters {
		display: flex;
		flex-wrap: wrap;
		align-items: end;
		gap: var(--sp-3);
	}
	label {
		display: grid;
		gap: var(--sp-1);
	}
	.legend {
		display: flex;
		flex-wrap: wrap;
		gap: var(--sp-2) var(--sp-3);
		padding: 0;
		list-style: none;
		font-size: var(--step--1);
	}
	.legend li {
		display: flex;
		align-items: center;
		gap: 0.4rem;
	}
	.legend span {
		width: 0.65rem;
		height: 0.65rem;
		border-radius: 50%;
		flex: 0 0 auto;
	}
	/* An empty status region, out of the flow so it adds no line and no gap. */
	.quiet {
		position: absolute;
		margin: 0;
	}
	.diagnostic {
		color: var(--ink-2);
		font-size: var(--step--1);
	}
	.pair {
		display: grid;
		gap: var(--sp-5);
		margin-top: var(--sp-4);
	}
	/* The finder is taken out of the flow, so the row is as tall as the speech
	   (or the floor below, before one is chosen) and the table scrolls within
	   it rather than setting the height itself. */
	@media (min-width: 64rem) {
		.pair {
			grid-template-columns: minmax(0, 5fr) minmax(0, 7fr);
			grid-template-rows: minmax(26rem, auto);
		}
		.finder {
			position: relative;
		}
		.finder > * {
			position: absolute;
			inset-inline: 0;
		}
		.table-wrap {
			top: 0;
			bottom: calc(2.75rem + var(--sp-3));
			overflow-y: auto;
			padding-bottom: var(--sp-3);
			border-bottom: 1px solid var(--rule);
		}
		.finder nav {
			bottom: 0;
			margin: 0;
		}
		thead th {
			position: sticky;
			top: 0;
			z-index: 1;
			background: var(--paper);
			box-shadow: inset 0 -1px 0 var(--rule);
		}
	}
	aside {
		border-block: 1px solid var(--rule);
		padding-block: var(--sp-3);
	}
	/* Focus is moved here by script, not by the reader, so only a keyboard
	   arrival draws the ring. */
	aside h3:focus:not(:focus-visible) {
		outline: none;
	}
	.prompt {
		color: var(--ink-2);
		max-width: var(--measure);
	}
	.prompt p {
		margin: 0 0 var(--sp-2);
	}
	.starter-label {
		font-family: var(--sans);
		font-size: var(--step--1);
		color: var(--ink-3);
	}
	.starters {
		list-style: none;
		margin: 0;
		padding: 0;
		display: flex;
		flex-direction: column;
		align-items: flex-start;
		gap: var(--sp-2);
	}
	.starter {
		background: var(--paper);
		border: var(--hair) solid var(--rule-strong);
		padding: 0.35rem var(--sp-2);
		font-family: var(--sans);
		font-size: var(--step--1);
		color: var(--ink);
		cursor: pointer;
		text-align: left;
	}
	.starter:hover {
		border-color: var(--blue);
		color: var(--blue);
	}
	.zoom-controls {
		display: inline-flex;
		align-items: center;
		gap: var(--sp-2);
	}
	.zoom-controls button {
		background: var(--paper);
		border: var(--hair) solid var(--rule-strong);
		padding: 0 var(--sp-2);
		min-height: 2rem;
		font-family: var(--sans);
		font-size: var(--step--1);
		color: var(--ink);
		cursor: pointer;
	}
	.zoom-controls button:hover:not(:disabled) {
		border-color: var(--blue);
		color: var(--blue);
	}
	.zoom-controls button:disabled {
		opacity: 0.45;
		cursor: default;
	}
	.table-wrap {
		overflow-x: auto;
	}
	table {
		width: 100%;
		min-width: 38rem;
		text-align: left;
	}
	th,
	td {
		padding: 0.5rem;
		vertical-align: top;
	}
	nav {
		display: flex;
		gap: var(--sp-3);
		margin-top: var(--sp-3);
	}
</style>
