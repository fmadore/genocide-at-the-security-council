<script lang="ts">
	import { resolve } from '$app/paths';
	import { dataUrl } from '#lib/data.js';
	import { browser } from '$app/env';
	import { page } from '$app/state';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import Contents from '#lib/Contents.svelte';
	import CountryMap from '#lib/CountryMap.svelte';
	import Figure from '#lib/Figure.svelte';
	import Icon from '#lib/Icon.svelte';
	import InstitutionalActors from '#lib/InstitutionalActors.svelte';
	import PageMeta from '#lib/PageMeta.svelte';
	import SpeakerKeyness from '#lib/SpeakerKeyness.svelte';
	import Silence from '#lib/Silence.svelte';
	import Standing from '#lib/Standing.svelte';
	import {
		actorParams,
		ambiguous,
		carries,
		occurrences,
		orderings,
		plan,
		points,
		readActorState
	} from '#lib/actors.js';
	import type { MapPoint, Ordering } from '#lib/actors.js';
	import { stripAt, stripEnd, stripScale } from '#lib/silence.js';
	import type { CountryMeasureRow } from '#lib/types.js';
	import { provenanceOf } from '#lib/export.js';
	import type { ExportRequest } from '#lib/export.js';
	import { count, decimal, entityType, measureLabel, percent, shortCountry } from '#lib/format.js';
	import {
		DEFAULT_SCOPE,
		SCOPE_IDS,
		rankedDelegations,
		readScope,
		scopeOf,
		withScope
	} from '#lib/scope.js';
	import { PAGE_METADATA } from '#lib/seo.js';
	import type { PageData } from './$types';
	import { urlState } from '#lib/url-state.svelte.js';
	import { speakerKeyness } from '#lib/data.js';
	import { Resource } from '#lib/resource.svelte.js';
	import { figureId } from '#lib/figures.js';
	import type { SpeakerKeyness as SpeakerKeynessFile } from '#lib/types.js';

	let { data }: { data: PageData } = $props();

	/* The last plate's artefact, fetched after the page is drawn rather than in
	   `+page.ts`, so its 2.3 MB stay out of the HTML. Once, on mount. */
	const keyness = new Resource<SpeakerKeynessFile>({ loading: true });
	/** The plate's title, as `SpeakerKeyness.svelte` sets it on its figure. */
	const KEYNESS_TITLE = 'What a delegation says that the room does not';
	$effect(() => {
		void keyness.load(() => speakerKeyness());
	});
	let turns = $state<'all' | 'substantive'>('all');
	const artefact = $derived(
		turns === 'substantive' && data.countries.substantive
			? {
					...data.countries,
					periods: data.countries.substantive.periods,
					standing: data.countries.substantive.standing,
					measures: data.countries.substantive.measures
				}
			: data.countries
	);

	let measure = $state('genocide');
	let period = $state('all');
	let order = $state<Ordering>('speech_rate');
	let selected = $state<string | null>(null);
	let countryMap = $state<CountryMap | null>(null);

	const measures = $derived(Object.keys(artefact.measures));
	const shared = $derived(ambiguous(artefact));
	const result = $derived(plan({ data: artefact, measure, period, order }));
	const pageSize = 20;
	let rankingPage = $state(1);
	let speakerSearch = $state('');
	const matchingRows = $derived(
		result.rows.filter((entry) =>
			shortCountry(entry.speaker.country_org)
				.toLocaleLowerCase()
				.includes(speakerSearch.trim().toLocaleLowerCase())
		)
	);
	const pageCount = $derived(Math.max(1, Math.ceil(matchingRows.length / pageSize)));
	const visibleRows = $derived(
		matchingRows.slice((rankingPage - 1) * pageSize, rankingPage * pageSize)
	);
	$effect(() => {
		void [measure, period, order, speakerSearch];
		rankingPage = 1;
	});
	$effect(() => {
		if (!selected) return;
		const index = matchingRows.findIndex((entry) => entry.speaker.country_org === selected);
		if (index >= 0) rankingPage = Math.floor(index / pageSize) + 1;
	});

	/* The ranking page is clamped once the state the address carries has
	   reached the table, because how many pages there are depends on it. */
	let requestedPage = 1;
	urlState({
		read: (params) => {
			const state = readActorState(params, artefact);
			measure = state.measure;
			period = state.period;
			order = state.order;
			speakerSearch = params.get('q') ?? '';
			requestedPage = Number(params.get('page') ?? 1);
		},
		settle: () => {
			rankingPage = Number.isSafeInteger(requestedPage)
				? Math.max(1, Math.min(pageCount, requestedPage))
				: 1;
		},
		write: () => {
			/* The scope is layout state and the page owns everything else in the
			   query, so it is merged back in here: a page that rebuilt its own URL
			   from its own controls would silently drop the reader's reading set on
			   the next keystroke. */
			const params = withScope(actorParams({ measure, period, order }, artefact), scope);
			if (speakerSearch) params.set('q', speakerSearch);
			if (rankingPage > 1) params.set('page', String(rankingPage));
			return params;
		}
	});

	$effect(() => {
		void [measure, period];
		selected = null;
	});

	/* What this measure has a number for. Every measure carries an occurrence
	   count since lexicon v5 removed the unions, but the gate stays: `11` may
	   withhold a figure rather than compute a wrong one, and a withheld figure
	   read through `?? 0` is published as `0.00 per 100,000 words`. Everything
	   below that would print one is gated on this instead. */
	const has = $derived(carries(artefact.measures[measure]));
	const rankings = $derived(orderings(artefact.measures[measure]));

	/* `plan()` refuses an ordering the measure cannot support and says which one
	   it used; the select follows it, so the control never names a figure the
	   table is not in. */
	$effect(() => {
		if (!rankings.includes(order)) order = result.order;
	});

	/* The dots locate; the table measures. Nothing about a marker follows the
	   ranked figure any more, so there is no scale to compute here. */
	const drawn = $derived(points(result.rows, shared));

	const chosen = $derived(
		drawn.find((p) => p.speakers.some((entry) => entry.speaker.country_org === selected)) ?? null
	);

	/* Every ranked speaker opens its detail card and concordance/usage links,
	   even when it has no map position (UN Secretariat, Palestine, unmapped
	   historical states). */
	const picked = $derived.by(() => {
		if (chosen) return chosen.speakers;
		if (!selected) return null;
		const row = result.rows.find((entry) => entry.speaker.country_org === selected);
		return row ? [row] : null;
	});

	/* Speakers the map cannot show at all: the UN Secretariat is among the
	   largest in the corpus and belongs on no globe. Stated rather than left for
	   a reader to notice that a table row has no marker. */
	const unmapped = $derived(result.rows.filter((entry) => !entry.speaker.mappable));

	const collisions = $derived(
		Object.entries(artefact.iso3_collisions).filter(([, holders]) => holders.length > 1)
	);

	/**
	 * The download: every speaker in the period, not the 133 that are drawn.
	 *
	 * The withheld rows go in with their nulls intact and a `sufficient` column
	 * beside them, so the file carries the minimum-sample gate rather than having
	 * been quietly filtered by it. A reader who wants only the drawable rows can
	 * filter on that column; a reader given only those rows cannot recover the
	 * 468 that were left out, or know that they were.
	 */
	function table(): ExportRequest {
		const speakers = new Map(artefact.countries.map((s) => [s.country_org, s]));
		const rows = artefact.measures[measure]!.rows.filter((row) => row.period === period).map(
			(row) => {
				const speaker = speakers.get(row.country_org);
				return [
					row.country_org,
					speaker?.entity_type ?? null,
					speaker?.iso3 ?? null,
					speaker?.un_regional_group ?? null,
					row.held,
					row.words,
					row.speeches,
					row.speech_rate,
					row.speech_rate_low,
					row.speech_rate_high,
					// Two columns a withholding measure has no figure for. Dropped
					// rather than written empty: a blank column reads as data that
					// went missing, and this one was never computed.
					...(has.occurrences ? [row.occurrences, row.token_rate] : []),
					row.sufficient,
					speaker?.mappable ?? null
				];
			}
		);
		return {
			title: `Speakers by rate — ${measureLabel(measure)}, ${result.period?.label ?? period}`,
			columns: [
				'country_org',
				'entity_type',
				'iso3',
				'un_regional_group',
				'speeches_held',
				'words',
				'term_bearing_speeches',
				'speech_rate',
				'speech_rate_clustered_wilson95_low',
				'speech_rate_clustered_wilson95_high',
				...(has.occurrences ? ['occurrences', `token_rate_per_${artefact.rate_per_tokens}`] : []),
				'sufficient',
				'mappable'
			],
			rows,
			provenance: provenanceOf(artefact.meta, 'countries/countries.json'),
			filters: [
				`measure: ${measureLabel(measure)}`,
				`period: ${result.period?.label ?? period}`,
				`turns: ${turns === 'substantive' ? 'without procedural turns' : 'all turns'}`,
				`ranked by: ${label(result.order)}`,
				`minimum: ${artefact.minimum_speeches} speeches`,
				...(has.occurrences
					? []
					: [
							`occurrences and token rate: withheld — ${measureLabel(measure)} is published ` +
								`without an occurrence count`
						])
			],
			scope:
				`all ${rows.length} speakers in this period, including the ${result.under.length} ` +
				`below the ${artefact.minimum_speeches}-speech minimum whose rates are null`
		};
	}

	/**
	 * What the hover box says over a speaker.
	 *
	 * Named rather than written inline because both views ask for it: a circle
	 * hands over its point, and a filled country hands over the one drawable
	 * speaker at that ISO3. Two copies of this would be two hover boxes free to
	 * disagree about the same delegation.
	 */
	function describeSpeaker(point: MapPoint) {
		const { speaker, row } = point.speakers[0]!;
		return {
			heading: shortCountry(speaker.country_org),
			lines: [
				`${percent(row.speech_rate ?? 0)} of ${count(row.held)} speeches`,
				...(row.speech_rate_low != null && row.speech_rate_high != null
					? [`95% interval ${percent(row.speech_rate_low)}–${percent(row.speech_rate_high)}`]
					: []),
				// Both of these are figures a withholding measure does not have.
				...(has.occurrences
					? [
							`${decimal(row.token_rate ?? 0)} per ${count(artefact.rate_per_tokens)} words`,
							`${count(row.occurrences ?? 0)} occurrences · ${speaker.un_regional_group ?? entityType(speaker.entity_type)}`
						]
					: [`${speaker.un_regional_group ?? entityType(speaker.entity_type)}`]),
				...(point.speakers.length > 1
					? [`${point.speakers.length} speakers share this point`]
					: []),
				...(point.shared ? [`${speaker.iso3} is held by more than one speaker`] : [])
			]
		};
	}

	/* --- The reading set the masthead selected -----------------------------
	   Who is in it, measured against their own record. The rate below is the
	   share of a delegation's *own* speeches, so the reading set changes the
	   numerator and never the base — which is what lets the debate scope ask
	   who sat in those meetings without inflating anybody's rate. */
	/* `url.searchParams` is unreadable while a page is prerendered, by design:
	   a static file cannot depend on a query string. The answer there is the
	   default, which is the guarantee R9 makes anyway — a URL carrying no scope
	   renders what the site rendered before R9 — and hydration applies the rest. */
	const scope = $derived(browser ? readScope(page.url.searchParams) : DEFAULT_SCOPE);
	const chosenScope = $derived(scopeOf(data.scopeIndex, scope));
	const RANKED = 20;
	const inScope = $derived(
		rankedDelegations(data.scopeIndex, scope, artefact.minimum_speeches, RANKED)
	);

	function scopeTable(): ExportRequest {
		return {
			title: 'The reading set, by delegation',
			columns: ['country_org', 'speeches_held', ...SCOPE_IDS.map((id) => `speeches_${id}`)],
			rows: data.scopeIndex.delegations.map((row) => [
				row.country_org,
				row.held,
				...SCOPE_IDS.map((id) => row.scopes[id])
			]),
			provenance: provenanceOf(data.scopeIndex.meta, 'scopes.json'),
			filters: [`drawn: ${chosenScope.label}`, `ranked: top ${RANKED}`],
			scope:
				`every speaker the three reading sets hold, including the ` +
				`${count(artefact.minimum_speeches)}-speech minimum's withheld rows, which the figure does not rank`
		};
	}

	/* The whisker column has one scale for every ranked row, so the rows can be
	   compared. It ends at a printed figure near the 90th-percentile upper bound
	   rather than at the widest one, which squeezed most intervals into ten
	   pixels; a row reaching past the end carries an arrowhead (`#lib/silence`). */
	const whiskerScale = $derived(
		// The floor is the largest rate: this table opens on its highest rates,
		// and every tick must stay on the strip; only upper bounds may overflow.
		stripScale(
			result.rows.map((entry) => entry.row.speech_rate_high),
			Math.max(0, ...result.rows.map((entry) => entry.row.speech_rate ?? 0))
		)
	);
	const whisker = (row: CountryMeasureRow) => {
		if (row.speech_rate == null || row.speech_rate_low == null || row.speech_rate_high == null) {
			return null;
		}
		const at = (value: number) => stripAt(value, whiskerScale.end);
		return {
			low: at(row.speech_rate_low),
			high: at(row.speech_rate_high),
			point: at(row.speech_rate),
			past: row.speech_rate_high > whiskerScale.end
		};
	};

	/** What a ranking is called. `title` capitalises it for a control; prose keeps it low. */
	const label = (o: Ordering, title = false) => {
		const text =
			o === 'speech_rate'
				? 'share of its speeches'
				: o === 'token_rate'
					? `per ${count(artefact.rate_per_tokens)} words`
					: o === 'speeches'
						? 'speeches using the term'
						: 'speeches delivered';
		return title ? text.charAt(0).toUpperCase() + text.slice(1) : text;
	};
</script>

<PageMeta meta={PAGE_METADATA['/actors/']} />

<article>
	<header class="lede">
		<h1>Who said it</h1>
		<p class="standfirst">
			Compare how often delegations and organisations use the vocabulary relative to their own
			speech totals. Of {count(artefact.countries.length)} speaker affiliations in the data, {count(
				result.rows.length
			)} meet the minimum for displaying a rate in the selected period. Here, a speaker means an affiliation,
			not an individual person.
		</p>
	</header>

	<Contents
		figures={[
			{ title: 'The reading set, by delegation', short: 'Reading set' },
			{ title: 'Speakers by rate' },
			{ title: 'Who held a seat when they spoke', short: 'Council seat' },
			{ title: 'Who stays silent when others say it', short: 'Silence' },
			{ title: 'Inside the United Nations seat', short: 'UN branches' },
			{
				title: 'Deliberation vs. decision: outcomes and the Presidency',
				short: 'Outcomes & Presidency'
			},
			{ title: KEYNESS_TITLE, short: 'Delegation keyness' }
		]}
	/>

	<Figure
		title="The reading set, by delegation"
		question="Inside the selected reading set, who spoke, and how much of their own record is it?"
		source="09_export_speeches.py → scopes.json"
		note="Shares divide by each delegation's total speeches in the corpus, rather than the reading set."
		download={{ name: ['unsc', 'reading-set', 'delegations', scope], table: scopeTable }}
	>
		{#snippet reading()}
			<p>
				<strong>{chosenScope.label}</strong> contains {count(chosenScope.speeches)} speeches from {count(
					chosenScope.meetings
				)} meetings. Rows show up to {RANKED} affiliations ranked by the share of their own speeches included
				in that set. Change the reading set at the top of the page.
			</p>
		{/snippet}
		{#snippet caveat()}
			<p>
				The debate set includes every speech in a meeting where someone used <em>genocid*</em>. An
				affiliation's inclusion therefore does not mean it used the term itself. Shares divide by
				each affiliation's total speeches.
			</p>
		{/snippet}
		{#snippet more()}
			<p>
				<a href={dataUrl('actor_year/actor_year.csv')} download>
					Download annual speaker counts and rates
				</a>. Each affiliation's yearly rate divides by its own yearly speech total. Rates below 125
				speeches are withheld; the CSV keeps the counts and labels its 95% intervals.
			</p>
			<p>
				The period ranking requires at least {count(artefact.minimum_speeches)} speeches per affiliation.
				Counts remain available when a rate is withheld.
			</p>
		{/snippet}

		<section class="table-wrap">
			<h3 class="sr-only">The reading set, by delegation</h3>
			<div class="scroll">
				<table>
					<caption class="sr-only">
						Delegations ranked by the share of their own speeches that {chosenScope.label.toLowerCase()}
						holds
					</caption>
					<thead>
						<tr>
							<th scope="col">Speaker</th>
							<th scope="col" class="num">Speeches</th>
							<th scope="col" class="num">In the set</th>
							<th scope="col" class="num">Share</th>
						</tr>
					</thead>
					<tbody>
						{#each inScope as row (row.country_org)}
							<tr>
								<th scope="row">{shortCountry(row.country_org)}</th>
								<td class="num">{count(row.held)}</td>
								<td class="num">{count(row.speeches)}</td>
								<td class="num">{row.share === null ? '—' : percent(row.share)}</td>
							</tr>
						{/each}
					</tbody>
				</table>
			</div>
		</section>
	</Figure>

	<Figure
		fullscreen
		onfullscreenchange={() => countryMap?.resize()}
		title="Speakers by rate"
		question="Which delegations used the vocabulary most, as a share of their own speeches?"
		source="11_countries.py → countries/countries.json"
		note="Every dot is the same size: the map locates a delegation, the table carries its rate."
		download={{ name: ['unsc', measure, period, 'speakers'], table }}
	>
		{#snippet controls()}
			{#if measures.length > 1}<label>
					Measure
					<select bind:value={measure}>
						{#each measures as name (name)}<option value={name}>{measureLabel(name)}</option>{/each}
					</select>
				</label>{/if}
			<label>
				Period
				<select bind:value={period}>
					{#each artefact.periods as p (p.key)}<option value={p.key}>{p.label}</option>{/each}
				</select>
			</label>
			<label>
				Ranked by
				<select bind:value={order}>
					{#each rankings as ranking (ranking)}
						<option value={ranking}>{label(ranking, true)}</option>
					{/each}
				</select>
			</label>
			{#if data.countries.substantive}
				<div class="segmented" role="group" aria-label="Speeches counted">
					<button type="button" aria-pressed={turns === 'all'} onclick={() => (turns = 'all')}>
						All turns
					</button>
					<button
						type="button"
						aria-pressed={turns === 'substantive'}
						onclick={() => (turns = 'substantive')}
					>
						Without procedural turns
					</button>
				</div>
			{/if}
		{/snippet}

		{#snippet reading()}
			<p>
				Rows follow the selected ranking. Each 95% interval allows for speeches sharing a meeting;
				wider intervals mean less precise estimates. Every strip runs from 0 to {stripEnd(
					whiskerScale.end
				)}; an interval reaching further ends in an arrowhead. Select a row to locate the
				affiliation on the map, or a dot to find its row. An asterisk marks a shared country code.
			</p>
		{/snippet}

		{#snippet caveat()}
			<p>
				The map locates affiliations; every dot is the same size regardless of frequency. Rates are
				withheld for {count(result.under.length)} affiliations with fewer than {count(
					result.minimum
				)} speeches this period. {#if !has.occurrences}This measure has no occurrence total; only
					speech shares are available.{/if} Rates do not identify a speaker's position.
			</p>
		{/snippet}
		{#snippet more()}
			<p>
				The minimum applies to total speeches in the selected period, regardless of the term.
				Historical names follow the source record (for example, China includes three November 1950
				PRC speeches, and <em>personal capacity</em> marks invited Rule 39 briefers).
			</p>
			{#if unmapped.length}<p>
					{count(unmapped.length)} ranked affiliations have no map position and remain in the table. Historical
					states may share a location with a successor, while retaining separate counts.
				</p>{/if}{#each collisions as [code, holders] (code)}<p>
					{code} is shared by {holders.join(' and ')}; their speech totals remain separate.
				</p>{/each}
		{/snippet}

		<section class="table-wrap">
			<h3 class="sr-only">Speakers, ranked</h3>
			{#if unmapped.length}
				<details class="map-coverage">
					<summary>Why {unmapped.length} ranked speakers are not mapped</summary>
					<p>
						The map uses source state flags and reviewed locations. Missing locations do not remove
						a speaker from the ranking.
					</p>
					<ul>
						{#each unmapped as entry (entry.speaker.country_org)}
							<li>
								{shortCountry(entry.speaker.country_org)} — {entry.speaker.entity_type === 'state'
									? 'no reviewed geographic match'
									: 'not classified as a state in the source flags'}.
							</li>
						{/each}
					</ul>
				</details>
			{/if}
			<label>Find a ranked speaker <input type="search" bind:value={speakerSearch} /></label>
			<nav class="ranking-pages" aria-label="Speaker ranking pages">
				<button type="button" disabled={rankingPage === 1} onclick={() => rankingPage--}>
					Previous
				</button>
				<span role="status">
					{matchingRows.length ? (rankingPage - 1) * pageSize + 1 : 0}–{Math.min(
						rankingPage * pageSize,
						matchingRows.length
					)} of {matchingRows.length} speakers · Page {rankingPage} of {pageCount}
				</span>
				<button type="button" disabled={rankingPage >= pageCount} onclick={() => rankingPage++}>
					Next
				</button>
			</nav>
			{#if !matchingRows.length}<p>
					No ranked speakers match this search. Clear or shorten the name.
				</p>{/if}
			<div class="scroll">
				<table>
					<caption class="sr-only">
						Speakers ranked by {label(result.order)} for {measureLabel(measure)}, {result.period
							?.label}
					</caption>
					<thead>
						<tr>
							<th scope="col">Speaker</th>
							<th scope="col" class="num">Share</th>
							<th scope="col" class="whisker-head">
								95% interval <span class="scale">0&ndash;{stripEnd(whiskerScale.end)}</span>
							</th>
							<th scope="col">Group</th>
							<th scope="col" class="num">Speeches</th>
							<th scope="col" class="num">Using the term</th>
							{#if has.occurrences}
								<th scope="col" class="num">Per {count(artefact.rate_per_tokens)} words</th>
							{/if}
						</tr>
					</thead>
					<tbody>
						{#each visibleRows as entry (entry.speaker.country_org)}
							{const w = $derived(whisker(entry.row))}
							<tr
								class={{
									picked: entry.speaker.country_org === selected,
									unmapped: !entry.speaker.mappable
								}}
							>
								<th scope="row">
									<button
										type="button"
										onclick={() =>
											(selected =
												selected === entry.speaker.country_org ? null : entry.speaker.country_org)}
									>
										{shortCountry(entry.speaker.country_org)}
									</button>
									{#if entry.speaker.iso3 && shared.has(entry.speaker.iso3)}
										<abbr
											title="This three-letter country code is held by more than one speaker in the corpus."
										>
											{entry.speaker.iso3}*
										</abbr>
									{/if}
								</th>
								<td class="num">{percent(entry.row.speech_rate ?? 0)}</td>
								<td class="whisker">
									{#if w}
										<span
											class="rail"
											style:--low={w.low}
											style:--high={w.high}
											style:--point={w.point}
											aria-hidden="true"
										>
											{#if w.past}<span class="over"></span>{/if}
										</span>
										<span class="range">
											{percent(entry.row.speech_rate_low ?? 0)}&ndash;{percent(
												entry.row.speech_rate_high ?? 0
											)}
										</span>
									{:else}
										<span class="nil">—</span>
									{/if}
								</td>
								<td>{entry.speaker.un_regional_group ?? entityType(entry.speaker.entity_type)}</td>
								<td class="num">{count(entry.row.held)}</td>
								<td class="num">{count(entry.row.speeches)}</td>
								{#if has.occurrences}
									<td class="num">{decimal(entry.row.token_rate ?? 0)}</td>
								{/if}
							</tr>
						{/each}
					</tbody>
				</table>
			</div>
		</section>

		{#if result.refusal}
			<p class="refusal">
				{#if result.refusal === 'none-sufficient'}
					No affiliation reached {count(result.minimum)} speeches in this period. Select a longer period
					to compare rates.
				{:else}
					This combination is not in the data.
				{/if}
			</p>
		{:else}
			<CountryMap
				bind:this={countryMap}
				points={drawn}
				selected={chosen?.speakers[0]!.speaker.country_org ?? null}
				onselect={(point) => {
					speakerSearch = '';
					selected = point?.speakers[0]!.speaker.country_org ?? null;
				}}
				describe={describeSpeaker}
			/>
		{/if}
	</Figure>

	{#if picked}
		<aside class="picked">
			<h2>{shortCountry(selected ?? picked[0]!.speaker.country_org)}</h2>
			{#if picked.length > 1}
				<p class="stacked">
					This point carries {picked.length} speakers, which share both a map position and a country code.
					They stay separate rows, each measured against its own speeches:
					{picked.map((s) => s.speaker.country_org).join(', ')}.
				</p>
			{/if}
			<dl>
				{#each picked as entry (entry.speaker.country_org)}
					{const link = $derived(occurrences(artefact, measure, entry))}
					<div>
						<dt>{shortCountry(entry.speaker.country_org)}</dt>
						<dd>
							{percent(entry.row.speech_rate ?? 0)} of {count(entry.row.held)} speeches
							{#if entry.row.speech_rate_low != null && entry.row.speech_rate_high != null}
								<span class="interval">
									(95% interval {percent(entry.row.speech_rate_low)}&ndash;{percent(
										entry.row.speech_rate_high
									)})
								</span>
							{/if}
							{#if has.occurrences}&middot; {count(entry.row.occurrences ?? 0)} occurrences{/if}
							&middot; {entry.speaker.first_year}&ndash;{entry.speaker.last_year}
						</dd>
						<dd class="read">
							<a
								class="more"
								href="{resolve('/usage')}?actor={encodeURIComponent(entry.speaker.country_org)}"
							>
								Cases mentioned, as classified by the model <Icon icon={ChevronRight} />
							</a>
							<span class="interval">model-derived, experimental</span>
						</dd>
						{#if link}
							<dd class="read">
								<a class="more" href="{resolve('/concordance')}?{link.query}">
									Read the occurrences <Icon icon={ChevronRight} />
								</a>
							</dd>
						{/if}
					</div>
				{/each}
			</dl>
			<p class="scoped">
				The occurrence link keeps this affiliation and {result.period?.label ?? period}. The Usage
				link opens model classifications for this affiliation.
			</p>
		</aside>
	{/if}

	<!-- The same artefact, a different block, and a question the ranking above
	     cannot answer: not how often a delegation used the word, but what
	     position it held when it spoke at all. It reads `countries.json`'s
	     `standing` block and none of the measures beside it. -->
	<Standing data={artefact} />

	<!-- The same artefact's `silence` block, and a third question: not how often a
	     delegation used the word, but whether it used it when another speaker in
	     the same meeting just had. -->
	<Silence data={artefact} />

	<InstitutionalActors data={data.institutional} />

	<!-- A second question over a second artefact, on the same page because it is
	     the same object: what a delegation said, rather than how often it said
	     one word. It reads `speaker_keyness.json` and nothing above it.

	     The id is the landing point for the chronology's link out to this figure,
	     which had been pointing at a fragment no element carried. It lives on the
	     wrapper rather than inside the component so that the component stays
	     placeable more than once on a page without minting a duplicate id. -->
	<div id="speaker-keyness">
		{#if keyness.value}
			<SpeakerKeyness data={keyness.value} />
		{:else if keyness.failure}
			<p class="error">{keyness.failure}</p>
			<button type="button" class="ghost" onclick={() => void keyness.retry()}>Try again</button>
		{:else}
			<!-- The heading carries the anchor the contents band links to, so a
			     jump to this plate lands even while its file is on its way. -->
			<h2 id={figureId({ title: KEYNESS_TITLE })} class="pending-title">{KEYNESS_TITLE}</h2>
			<p class="quiet">Loading the words each delegation uses more than the room…</p>
		{/if}
	</div>
</article>

<style>
	/* While the last plate's file is on its way: its title in the plate's own
	   place, and a line saying what is coming. */
	.pending-title {
		margin: var(--sp-6) 0 var(--sp-3);
	}

	.quiet {
		max-width: var(--measure-notes);
		font-family: var(--sans);
		font-size: var(--step--1);
		color: var(--ink-3);
	}

	.error {
		max-width: var(--measure-notes);
		font-family: var(--sans);
		font-size: var(--step--1);
		color: var(--state-bad);
	}

	.ghost {
		display: inline-flex;
		align-items: center;
		min-height: 2rem;
		padding: 0 var(--sp-3);
		background: var(--paper);
		border: var(--hair) solid var(--ink);
		font-family: var(--sans);
		font-size: var(--step--1);
		color: var(--ink);
		cursor: pointer;
	}

	.ghost:hover {
		background: var(--paper-sunk);
	}

	.table-wrap > label,
	.map-coverage {
		font-family: var(--sans);
		font-size: var(--step--1);
	}
	.map-coverage {
		margin-bottom: var(--sp-3);
	}
	.ranking-pages {
		display: flex;
		align-items: center;
		flex-wrap: wrap;
		gap: var(--sp-4);
		margin-block: var(--sp-4);
		font-family: var(--sans);
		font-size: var(--step--1);
	}
	/* No page box here: `main` in `+layout.svelte` already sets the measure, the
	   gutter and the top padding for every route. Repeating them on this
	   article inset it by a second gutter and pushed its title 51px below every
	   other page's — the same heading, in a different place, on one route. */

	.lede {
		max-width: var(--measure);
		margin-bottom: var(--sp-7);
	}

	h1 {
		margin: 0 0 var(--sp-4);
	}

	.standfirst {
		font-size: var(--step-1);
		line-height: 1.5;
		color: var(--ink-2);
		margin: 0;
	}

	/* The view switch, in the figure's control bar beside the three selects. */

	.refusal {
		font-family: var(--sans);
		font-size: var(--step--1);
		color: var(--ink-3);
		max-width: var(--measure-notes);
	}

	.picked {
		margin: var(--sp-5) 0 0;
		padding: var(--sp-4) 0;
		border-top: var(--hair) solid var(--rule);
		border-bottom: var(--hair) solid var(--rule);
	}

	.picked h2 {
		font-family: var(--sans);
		font-size: var(--step-0);
		margin: 0 0 var(--sp-2);
	}

	.stacked {
		font-family: var(--sans);
		font-size: var(--step--1);
		color: var(--ink-3);
		max-width: var(--measure-notes);
	}

	.picked dl {
		margin: 0;
	}

	.picked dt {
		font-family: var(--sans);
		font-weight: 600;
		font-size: var(--step--1);
	}

	.picked dd {
		margin: 0 0 var(--sp-2);
		font-family: var(--sans);
		font-size: var(--step--1);
		font-variant-numeric: tabular-nums lining-nums;
		color: var(--ink-2);
	}

	.more {
		display: inline-flex;
		align-items: center;
		gap: var(--sp-1);
		font-family: var(--sans);
		font-size: var(--step--1);
	}

	.picked dd.read {
		font-family: var(--sans);
		margin-bottom: var(--sp-3);
	}

	.picked dd.read span {
		color: var(--ink-3);
		margin-right: var(--sp-1);
	}

	.scoped {
		font-family: var(--sans);
		font-size: var(--step--1);
		color: var(--ink-3);
		max-width: var(--measure-notes);
		margin: 0;
	}

	.table-wrap {
		margin: 0 0 var(--sp-3);
	}

	h2 {
		font-family: var(--sans);
		font-size: var(--step-1);
		margin: 0 0 var(--sp-3);
	}

	.scroll {
		overflow-x: auto;
	}

	table {
		width: 100%;
		border-collapse: collapse;
		font-family: var(--sans);
		font-size: var(--step--1);
	}

	th,
	td {
		text-align: start;
		padding: var(--sp-2) var(--sp-3) var(--sp-2) 0;
		border-bottom: var(--hair) solid var(--rule);
		white-space: nowrap;
	}

	thead th {
		color: var(--ink);
		font-weight: 600;
		border-bottom: var(--hair) solid var(--rule-strong);
	}

	.num {
		text-align: end;
		font-family: var(--sans);
		font-variant-numeric: tabular-nums lining-nums;
	}

	tbody th {
		font-weight: 400;
	}

	/* A name that selects its row. Set as a link, not as a box, and kept to the
	   24px target every interactive thing on the site clears. */
	tbody button {
		display: inline-flex;
		align-items: center;
		min-height: 1.5rem;
		background: none;
		border: 0;
		padding: 0;
		font: inherit;
		color: var(--blue);
		cursor: pointer;
		text-align: start;
	}

	tbody button:hover {
		color: var(--blue-mid);
	}

	/* The selected row carries the page's one tint — the mark, the same gesture
	   the site uses wherever a term is found — rather than the sunk stripe the
	   zebra already owns, which would make a selected even row invisible. */
	tr.picked {
		background: var(--mark);
	}

	/* On the tint every value is set in ink: the set-back greys the whisker and
	   the code use are 4.0:1 over it, under the AA floor the suite enforces. */
	tr.picked th,
	tr.picked td,
	tr.picked button,
	tr.picked .range,
	tr.picked abbr,
	tr.picked th::after {
		color: var(--ink);
	}

	tr.unmapped th::after {
		content: ' (not mapped)';
		color: var(--ink-3);
		font-size: var(--step--2);
	}

	abbr {
		font-family: var(--sans);
		font-size: var(--step--2);
		color: var(--ink-3);
		text-decoration: none;
		margin-inline-start: var(--sp-1);
	}

	.sr-only {
		position: absolute;
		width: 1px;
		height: 1px;
		overflow: hidden;
		clip-path: inset(50%);
		white-space: nowrap;
	}
	/* The interval column: a rail the width of the cell, scaled to the widest
	   upper bound on the page, with the Wilson bounds as a bar and the rate
	   as a tick. Read left to right like the map's circles, and unlike them
	   it survives a screen reader, which gets the printed range. */
	.whisker-head {
		white-space: nowrap;
	}

	td.whisker {
		min-width: 9rem;
		white-space: nowrap;
	}

	.rail {
		position: relative;
		display: inline-block;
		vertical-align: middle;
		width: var(--sp-10);
		height: 0.75rem;
		margin-inline-end: var(--sp-4);
		background: linear-gradient(
			to right,
			transparent var(--low),
			var(--rule) var(--low),
			var(--rule) var(--high),
			transparent var(--high)
		);
	}

	.rail::after {
		content: '';
		position: absolute;
		top: -0.15rem;
		bottom: -0.15rem;
		left: var(--point);
		width: 2px;
		margin-left: -1px;
		background: var(--ink);
	}

	/* An interval past the printed end of the strip: an arrowhead beyond it. */
	.over {
		position: absolute;
		top: 0;
		bottom: 0;
		left: 100%;
		width: var(--sp-2);
		background: var(--ink-3);
		clip-path: polygon(0 0, 100% 50%, 0 100%);
	}

	.whisker-head .scale {
		font-weight: 400;
		color: var(--ink-3);
		font-size: var(--step--2);
		margin-inline-start: var(--sp-1);
		font-variant-numeric: tabular-nums lining-nums;
	}

	/* On a phone the share and its interval come straight after the name, and
	   the printed range drops under the strip so both fit the screen. */
	@media (max-width: 40rem) {
		tbody th {
			white-space: normal;
			min-width: 7rem;
		}

		.whisker-head .scale {
			display: block;
			margin-inline-start: 0;
		}

		.rail {
			display: block;
			width: var(--sp-9);
			margin-inline-end: 0;
		}

		td.whisker .range {
			display: block;
			margin-top: var(--sp-1);
		}

		td.whisker {
			min-width: 0;
		}
	}

	.range,
	.interval {
		font-family: var(--sans);
		font-size: var(--step--2);
		font-variant-numeric: tabular-nums lining-nums;
		color: var(--ink-3);
	}
</style>
