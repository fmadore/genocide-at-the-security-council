<script lang="ts">
	import ScrollRegion from '#lib/ScrollRegion.svelte';
	import SearchSelect from '#lib/SearchSelect.svelte';
	import { untrack } from 'svelte';
	import { resolve } from '$app/paths';
	import { browser } from '$app/env';
	import { page } from '$app/state';
	import { urlState } from '#lib/url-state.svelte.js';
	import ArrowRight from '@lucide/svelte/icons/arrow-right';
	import Bookmark from '@lucide/svelte/icons/bookmark';
	import Check from '@lucide/svelte/icons/check';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import Download from '@lucide/svelte/icons/download';
	import ExternalLink from '@lucide/svelte/icons/external-link';
	import X from '@lucide/svelte/icons/x';
	import { basket } from '#lib/basket.svelte.js';
	import { occurrenceItem, stampsOf } from '#lib/basket.js';
	import {
		CONCORDANCE_DEFAULTS,
		CORPUS_END_YEAR,
		CORPUS_START_YEAR,
		concordanceParams,
		exportFilters,
		facetClick,
		filterConcordance,
		profileResult,
		readConcordanceState,
		readerQuery,
		referentMap,
		yearClick,
		clearFilter,
		concordanceQuery,
		filtersInForce,
		historyStep,
		hitsBeyond
	} from '#lib/concordance.js';
	import type {
		ConcordanceSort,
		ConcordanceState,
		FacetDimension,
		FilterKey
	} from '#lib/concordance.js';
	import { USAGE_TERM, runStatus } from '#lib/usage.js';
	import ResultProfile from '#lib/ResultProfile.svelte';
	import { Resource } from '#lib/resource.svelte.js';
	import ModelSwitch from '#lib/usage/ModelSwitch.svelte';
	import { kwic, meetingOf, usage, usageReferents } from '#lib/data.js';
	import { filename, provenanceOf, saveCsv, toCsv } from '#lib/export.js';
	import type { ExportRequest } from '#lib/export.js';
	import Figure from '#lib/Figure.svelte';
	import Icon from '#lib/Icon.svelte';
	import PageMeta from '#lib/PageMeta.svelte';
	import {
		MONTH_NAMES,
		bytes,
		count,
		isoDate,
		meetingLabel,
		shortCountry,
		termLabel,
		unSearch
	} from '#lib/format.js';
	import { DEFAULT_SCOPE, reading, readScope, scopeOf, withScope } from '#lib/scope.js';
	import { segments } from '#lib/highlight.js';
	import { PAGE_METADATA } from '#lib/seo.js';
	import type { KwicFile, KwicLine, UsageRun } from '#lib/types.js';
	import type { PageData } from './$types';

	/** One model's labels, as the referent filter uses them. */
	interface Labels {
		placed: Map<string, string>;
		names: ReadonlyMap<string, string>;
		runs: UsageRun[];
		status: string | null;
	}

	let { data }: { data: PageData } = $props();

	/* --- The reading set the masthead selected -----------------------------
	   A count here is of a delegation's own speeches inside the set; the rates
	   this page publishes elsewhere keep their own bases.

	   `url.searchParams` is unreadable while a page is prerendered, by design: a
	   static file cannot depend on a query string. The answer there is the
	   default, which is the guarantee R9 makes anyway — a URL carrying no scope
	   renders what the site rendered before R9 — and hydration applies the rest. */
	const scope = $derived(browser ? readScope(page.url.searchParams) : DEFAULT_SCOPE);
	const chosenScope = $derived(scopeOf(data.scopeIndex, scope));
	/* Ranked by count rather than by rate: a rate needs the actor view's declared
	   minimum, and these are shortcuts into the lines, not a measurement. */
	const inScope = $derived(
		data.scopeIndex.delegations
			.map((cut) => ({ country_org: cut.country_org, ...reading(cut, scope) }))
			.filter((row) => row.speeches > 0)
			.sort((a, b) => b.speeches - a.speeches)
			.slice(0, 12)
	);

	/* A segmented control rather than a select: five short words, all visible at
	   once, because which sort is in force changes what the column of nodes
	   means and should never be one click out of sight.

	   These labels are column names and the exported file's `sorted by:` line is
	   prose, so the two registers differ by design — but they must never
	   contradict, which is what `describeSort` is for and what its test asserts.
	   Change a label here and change it there. */
	const SORTS: { value: ConcordanceSort; label: string; hint: string }[] = [
		{ value: 'date', label: 'Date', hint: 'Oldest first, then by speech identifier' },
		{ value: 'country', label: 'Speaker', hint: 'Alphabetical by speaker' },
		{ value: 'agenda', label: 'Agenda', hint: 'Alphabetical by agenda item' },
		{
			value: 'left',
			label: 'Left',
			hint: 'Alphabetical on the word before the match, read backwards'
		},
		{ value: 'right', label: 'Right', hint: 'Alphabetical on the word after the match' }
	];

	const PAGE = 60;

	let term = $state('genocide');
	/**
	 * What the reader is typing, and what the lines are actually filtered by.
	 *
	 * `filtered` re-filters and re-sorts every line of the term — 51,000 of them
	 * for `genocide`, and the left and right sorts are reversed-string
	 * comparisons over the whole set. Deriving that from the box directly did all
	 * of it per keystroke, and threw away every result but the last. `applied`
	 * lags the box by `SETTLE` milliseconds and everything downstream reads it:
	 * the filter, the highlight, the export and the URL, so what is on screen,
	 * what a reader downloads and what they can cite are one query rather than
	 * three at different ages. `applied()` below is a different thing: the list
	 * of every narrowing in force, written into the exported file.
	 *
	 * The other controls are deliberately not debounced. They are discrete —
	 * a country, a sort, a month — and a reader who picks one has finished
	 * choosing.
	 */
	let query = $state('');
	let searched = $state('');
	let group = $state('');
	let country = $state('');
	let participantType = $state('');
	let agenda = $state('');
	/** One meeting symbol, so the reader can come back the way it sent you. */
	let spv = $state('');
	/* The referent facet: model-derived, from the run `run` names (empty for the
	   default), and only for the term the models read. The two artefacts it
	   needs are fetched when that term or another model is chosen, and the
	   control is not offered otherwise. */
	let referent = $state('');
	let run = $state('');
	const labels = new Resource<Labels>();
	const referentOf = $derived(labels.value?.placed ?? null);
	const referentName = (id: string) => labels.value?.names.get(id) ?? termLabel(id);
	/** A run the address asked for that did not load, once the default stands in. */
	let missingRun = $state('');
	let from = $state(CORPUS_START_YEAR);
	let to = $state(CORPUS_END_YEAR);
	/* A month of the year, orthogonal to the year bounds above: `month = 6` with
	   from = to = 2014 is one square of the heatmap, and the same month with the
	   years left alone is one row of the calendar beside it. What the parameter
	   means, and what an unreadable one does, is `#lib/concordance`. */
	let month = $state<number | null>(null);
	let sort = $state<ConcordanceSort>('date');
	let regex = $state(false);
	/* How many lines are on screen. Any change to the filter resets the
	   window; "Show more" widens it until the next one. It depends on the whole
	   state rather than on a list of it, which had left out the referent and
	   the regular-expression switch. */
	let shown = $derived.by(() => {
		void currentState();
		return PAGE;
	});
	let expanded = $state<string | null>(null);
	/* Secondary metadata filters sit inside a compact disclosure so the KWIC
	   lines appear above the fold on desktop, auto-opening whenever a deep link
	   or interaction activates any of those filters. */
	let moreFiltersOpen = $state(false);
	const secondaryActiveCount = $derived(
		(group ? 1 : 0) + (participantType ? 1 : 0) + (agenda ? 1 : 0) + (month !== null ? 1 : 0)
	);

	/* Loading from the first paint, not from the first fetch.

	   The effect below cannot start the fetch until `url.ready`, and a page that
	   reported `loading = false` in the meantime would paint "0 of 0 lines", an
	   export of nothing and "No passages match" over a 6.2 MB file still on its
	   way — a false zero that blames the reader's filters for it. The state
	   starts where the page actually is: nothing has arrived yet. */
	const kwicFile = new Resource<KwicFile>({ loading: true });
	const file = $derived(kwicFile.value);
	const loading = $derived(kwicFile.loading);
	const failure = $derived(kwicFile.failure);

	/* Not-yet-loaded and nothing-matched are different facts about the same
	   empty list, and only one of them may be stated. `loaded` is the second:
	   the term's file is here, it is the file for the term on screen, and
	   nothing failed on the way. Everything that asserts a count — the profile,
	   the tally, the empty state — waits for it. */
	const loaded = $derived(!loading && !failure && file !== null);

	/** Put a state read from a URL into the controls, all at once. */
	function apply(state: ConcordanceState) {
		term = state.term;
		query = searched = state.query;
		group = state.group;
		country = state.country;
		participantType = state.participantType;
		agenda = state.agenda;
		spv = state.spv;
		referent = state.referent;
		run = state.run;
		from = state.from;
		to = state.to;
		month = state.month;
		sort = state.sort;
		regex = state.regex;
		if (state.group || state.participantType || state.agenda || state.month !== null) {
			moreFiltersOpen = true;
		}
	}

	/**
	 * Keep the URL in step, so any view of the concordance is citable — and so
	 * that Back undoes a narrowing, and Back and Forward between this page's
	 * own entries restore the narrowing each one holds. Whether a change pushes
	 * an entry or replaces one is `historyStep`'s decision; `step` only
	 * supplies the facts.
	 */
	const url = urlState({
		read: (params) => apply(readConcordanceState(params)),
		/* The scope is layout state and this page owns everything else in the
		   query, so it is merged back in here: a page that rebuilt its own URL
		   from its own controls would silently drop the reader's reading set on
		   the next keystroke. */
		write: () => withScope(concordanceParams(currentState()), scope),
		step: (next) => {
			const current = concordanceQuery(new URLSearchParams(location.search));
			const step = historyStep(next, current, {
				first: !written,
				typing: settling,
				replace: replacing
			});
			written = true;
			settling = false;
			replacing = false;
			return step;
		},
		restore: (search) => apply(readConcordanceState(new URLSearchParams(search)))
	});
	/** Whether the URL has been written once: the first write only canonicalises it. */
	let written = false;

	/** Long enough to cover typing, short enough not to feel like a wait. */
	const SETTLE = 200;

	/**
	 * Set when `searched` was moved by the box settling, and read once by the
	 * URL below. A plain variable, not state: it says how the last change was
	 * made, and nothing should redraw because of it. Reset, a chip or Back can
	 * clear the search too, and those are steps a reader may want to undo.
	 */
	let settling = false;
	/** Set when canonicalising or recovering a URL run id without trapping Back. */
	let replacing = false;

	$effect(() => {
		const typed = query;
		if (typed === searched) return;
		const timer = setTimeout(() => {
			settling = true;
			searched = typed;
		}, SETTLE);
		return () => clearTimeout(timer);
	});

	const entries = $derived([...data.index.terms].sort((a, b) => b.count - a.count));
	const entry = $derived(entries.find((e) => e.term === term));

	const currentState = () => ({
		term,
		query: searched,
		regex,
		group,
		country,
		participantType,
		agenda,
		spv,
		referent,
		run,
		from,
		to,
		month,
		sort
	});

	/* The query is built in `#lib/concordance` rather than here: the usage view
	   links into the reader from its own quotations, and two copies of this
	   would be two links free to disagree about what the reader receives. */
	function readerHref(line: KwicLine): string {
		const query = readerQuery(currentState(), line.id);
		return `${resolve('/reader/[meeting]', { meeting: meetingOf(line.id) })}?${query}`;
	}

	$effect(() => {
		if (!url.ready) return;
		const wanted = term;
		void kwicFile.load(() => kwic(wanted));
	});

	const lines = $derived(file?.lines ?? []);

	/**
	 * Which contexts hold the reader's search term only where the line is cut,
	 * measured here and judged by `hitsBeyond`. Those contexts are marked, and
	 * the clipped end carries the hit's own rule, so a row that matched is never
	 * a row that seems not to.
	 */
	let kwicList = $state.raw<HTMLElement>();

	function markClipped() {
		if (!kwicList) return;
		for (const side of kwicList.querySelectorAll<HTMLElement>('.left, .right')) {
			const hits = [...side.querySelectorAll('mark.hit')].map((hit) => hit.getBoundingClientRect());
			side.classList.toggle('hit-beyond', hitsBeyond(side.getBoundingClientRect(), hits));
		}
	}

	$effect(() => {
		void [filtered, shown, searched, regex, expanded];
		const list = kwicList;
		if (!list) return;
		// Measured now, once the rows are in the document — not on the next
		// frame, which a tab in the background never draws. A resize waits for
		// a frame, because it arrives many times a second while a window moves.
		markClipped();
		let frame = 0;
		const observer = new ResizeObserver(() => {
			cancelAnimationFrame(frame);
			frame = requestAnimationFrame(markClipped);
		});
		observer.observe(list);
		return () => {
			cancelAnimationFrame(frame);
			observer.disconnect();
		};
	});

	const groups = $derived([...new Set(lines.map((l) => l.group))].sort());
	const countries = $derived(
		[...new Set(lines.map((l) => l.country))].sort((a, b) =>
			shortCountry(a).localeCompare(shortCountry(b))
		)
	);
	const agendas = $derived([...new Set(lines.map((l) => l.agenda))].sort());
	const participantTypes = $derived([...new Set(lines.map((l) => l.type))].sort());

	const referentsOffered = $derived(term === USAGE_TERM);

	/* One run's referent per occurrence, and the controlled list's labels, loaded
	   once the term the models read is on screen. A referent in the URL for any
	   other term is dropped by the filter's own rule: without the map it keeps
	   nothing, and the status line says so. */
	let asked: string | null = null;
	$effect(() => {
		if (!url.ready || !referentsOffered || asked === run) return;
		const wanted = (asked = run);
		untrack(() => {
			const knownDefault = Boolean(
				wanted && labels.value?.runs.some((entry) => entry.run_id === wanted && entry.default)
			);
			const target = knownDefault ? '' : wanted;
			void labels
				.load(
					async () => {
						const fetchPair = async (id: string) => {
							const [referents, one] = await Promise.all([
								usageReferents(undefined, id),
								usage(undefined, id)
							]);
							return {
								placed: referentMap(referents.placements),
								names: new Map(one.referents.map((r) => [r.id, r.label])),
								runs: referents.runs,
								/* What the payload says of the run, for the file a referent-filtered
								   list is downloaded as. */
								status: runStatus(one)
							};
						};
						try {
							return await fetchPair(target);
						} catch (error) {
							if (!target) throw error;
							const fallback = await fetchPair('');
							if (fallback.runs.some((entry) => entry.run_id === target && entry.default)) {
								return fallback;
							}
							throw error;
						}
					},
					// One model's placements must not filter under another's name.
					{ clear: true }
				)
				.then((loaded) => {
					if (!wanted || run !== wanted) return;
					if (loaded) {
						if (loaded.runs.some((entry) => entry.run_id === wanted && entry.default)) {
							asked = '';
							replacing = true;
							run = '';
						}
						return;
					}
					missingRun = wanted;
					replacing = true;
					run = '';
				});
		});
	});

	function pickRun(next: string) {
		missingRun = '';
		run = next;
	}

	/* Referents the loaded lines actually carry, with their counts, for the control. */
	const referentOptions = $derived.by(() => {
		if (!referentOf) return [] as { id: string; label: string; count: number }[];
		const counts: Record<string, number> = {};
		for (const line of lines) {
			const id = referentOf.get(line.id);
			if (id) counts[id] = (counts[id] ?? 0) + 1;
		}
		return Object.entries(counts)
			.map(([id, count]) => ({ id, label: referentName(id), count }))
			.sort((a, b) => b.count - a.count || a.label.localeCompare(b.label));
	});

	const result = $derived(
		filterConcordance(lines, currentState(), referentsOffered ? referentOf : null)
	);
	const badRegex = $derived(result.badRegex);
	const filtered = $derived(result.lines);

	/* Profiled from the filtered lines, never from `lines`: the filter is
	   already the expensive pass over as many as 51,000 rows, and counting the
	   set it produced is what the panel is for. */
	const profile = $derived(profileResult(filtered));

	/** The panel narrows by writing the same state the selects and URL do. */
	function applyFacet(dimension: FacetDimension, value: string) {
		const next = facetClick(currentState(), dimension, value);
		group = next.group;
		country = next.country;
		participantType = next.participantType;
		agenda = next.agenda;
	}

	function applyYear(year: number) {
		const next = yearClick(currentState(), year);
		from = next.from;
		to = next.to;
	}

	/* The snapshot is taken from the line the reader is looking at, and stamped
	   with the KWIC file's own provenance, so the basket can say later what
	   version of the word list the occurrence was numbered under. */
	function keep(line: KwicLine) {
		const stamps = stampsOf(file?.meta ?? data.index.meta);
		basket.add(occurrenceItem(line, term, new Date().toISOString(), stamps));
	}

	function reset() {
		// Immediately, not after `SETTLE`: clearing every filter at once is not
		// typing, and a reader who asked for the whole term should get it now.
		query = searched = '';
		group = '';
		country = '';
		participantType = '';
		agenda = '';
		spv = '';
		referent = '';
		run = missingRun = '';
		from = CONCORDANCE_DEFAULTS.from;
		to = CONCORDANCE_DEFAULTS.to;
		month = null;
		sort = 'date';
		regex = false;
	}

	/**
	 * The concordance is the one export that may legitimately be a subset.
	 *
	 * docs/PLAN.md §7.5 forbids exporting "whatever happened to be visible",
	 * because a figure's top-N cut is a display decision the reader did not make.
	 * A concordance filter is the opposite: it *is* the reader's question, and
	 * returning 51,000 lines to someone who asked for Rwanda in 1994 answers a
	 * different one. So both are offered and each says which it is — the button
	 * under the results takes the filtered lines, the figure's own control takes
	 * every line for the term.
	 */
	function table(rows: KwicLine[], scope: string, filters: string[]): ExportRequest {
		return {
			title: `Keyword in context — ${termLabel(term)}`,
			columns: [
				'id',
				'spv',
				'date',
				'country',
				'group',
				'participant_type',
				'agenda',
				'keyword',
				'sentence'
			],
			rows: rows.map((l) => [
				l.id,
				l.spv,
				l.date,
				l.country,
				l.group,
				l.type,
				l.agenda,
				l.kw,
				l.sent
			]),
			// The kwic payload is fetched per term rather than loaded with the page,
			// so its manifest is on `file` and not on `data`.
			provenance: provenanceOf(file?.meta ?? data.index.meta, `kwic/${term}.json`),
			filters,
			scope,
			// The lines are the record's own, but under a referent filter which of
			// them are in the file is the model's decision, and the file says so.
			status: referentsOffered && referent && labels.value ? labels.value.status : null
		};
	}

	/** Every narrowing in force, as a chip that clears it alone: `filtersInForce`. */
	const inForce = $derived(
		filtersInForce(currentState(), {
			meeting: meetingLabel,
			referent: referentName
		})
	);

	function clear(key: FilterKey) {
		apply(clearFilter(currentState(), key));
	}

	/** What the reader actually narrowed by, for the file's own record: `exportFilters`. */
	const applied = () =>
		exportFilters(currentState(), {
			meeting: meetingLabel,
			referent: referentName
		});

	function download() {
		saveCsv(
			toCsv(
				table(
					filtered,
					`the ${filtered.length} lines matching the filters below, of ${lines.length} for this term`,
					applied()
				)
			),
			filename(['unsc', term, 'concordance', 'filtered'], 'csv')
		);
	}
</script>

<PageMeta meta={PAGE_METADATA['/concordance/']} />

<article>
	<header class="lede">
		<h1>Concordance</h1>
		<p class="standfirst">
			Read each match for a search term with up to {data.index.meta.width as number} characters of context
			on either side; narrow screens show less. This <em>concordance</em> connects the dashboard's counts
			to passages. Select a line to see the full sentence, citation details and a link to the complete
			speech.
		</p>
	</header>

	<!-- "Skip to results" is in the layout, beside "Skip to content": in the
	     article it was the 14th stop, behind the masthead, the basket, the theme
	     and the reading set (review of 19 September 2026). -->

	<!-- The reading set, and the way into it. R9's scope names a population of
	     speeches; here it names the delegations that population covers, and each
	     one is a filter on the lines below. The line list itself is not narrowed
	     by the scope: every published concordance URL would return fewer lines
	     than it did, and no existing link may change what it means. -->
	<section class="reading-set">
		<h2>The reading set: {chosenScope.label.toLowerCase()}</h2>
		<!-- The set's definition and its size are on the control in the masthead;
		     repeating them here would be the same sentence twice on one screen.
		     What this section adds is who is in it. -->
		<p class="hint">
			These affiliations have the most speeches in the selected reading set. Select one to filter
			the passages below by affiliation. The reading set itself does not restrict those results; its
			counts describe speeches, while the results count individual matches.
		</p>
		<div class="delegates">
			{#each inScope as row (row.country_org)}
				<button
					type="button"
					class="chip"
					aria-pressed={country === row.country_org}
					disabled={loading}
					onclick={() => (country = country === row.country_org ? '' : row.country_org)}
				>
					{shortCountry(row.country_org)}
					<span class="n">{count(row.speeches)}</span>
				</button>
			{/each}
		</div>
		<p class="source symbol">09_export_speeches.py &rarr; scopes.json</p>
	</section>

	<Figure
		title="Keyword in context"
		question="What was actually said, each of the {count(entry?.count ?? 0)} times?"
		source={`08_kwic.py → kwic/${term}.json${referentsOffered && referent && referentOf ? '; 15_usage.py → usage/referents.json' : ''}`}
	>
		{#snippet controls()}
			<label>
				Term
				<select bind:value={term}>
					{#each entries as e (e.term)}
						<option value={e.term}>{termLabel(e.term)} ({count(e.count)})</option>
					{/each}
				</select>
			</label>
			<label>
				Search
				<input
					type="search"
					bind:value={query}
					placeholder="Words in the context…"
					class={{ bad: badRegex }}
					aria-invalid={badRegex}
					aria-describedby={badRegex ? 'regex-error' : undefined}
				/>
			</label>
			<label class="check">
				<input type="checkbox" bind:checked={regex} /> Pattern search (regex)
			</label>
			<div class="sort">
				<span class="label" id="sort-label">Sort</span>
				<div class="segmented" role="group" aria-labelledby="sort-label">
					{#each SORTS as option (option.value)}
						<button
							type="button"
							title={option.hint}
							aria-pressed={sort === option.value}
							onclick={() => (sort = option.value)}
						>
							{option.label}
						</button>
					{/each}
				</div>
			</div>
		{/snippet}

		{#snippet reading()}
			<p>
				The bold centre is the matched text; either side shows up to {data.index.meta
					.width as number}
				characters of context. Search covers the whole {data.index.meta.width as number} characters, including
				any part cut off on screen. Select a line to read the full sentence and citation details. Sort
				by left or right context to group similar phrases alphabetically.
			</p>
		{/snippet}
		{#snippet caveat()}
			<p>
				A concordance line shows that a word was used, not the speaker's stance: &ldquo;we reject
				the claim that this is genocide&rdquo; and &ldquo;this is genocide&rdquo; each count once.
				Read the sentence at least; the speech is one click away.
			</p>
		{/snippet}

		<div class="filters">
			<SearchSelect
				label="Speaker"
				options={countries.map((c) => ({ value: c, label: shortCountry(c) }))}
				bind:value={country}
			/>
			<!-- A label names only the first control inside it, so each box carries
			     its own name; without it the second was an unnamed spin button. -->
			<label>
				Years
				<input
					type="number"
					min={CORPUS_START_YEAR}
					max={CORPUS_END_YEAR}
					aria-label="Years from"
					bind:value={from}
				/>
				<span>&ndash;</span>
				<input
					type="number"
					min={CORPUS_START_YEAR}
					max={CORPUS_END_YEAR}
					aria-label="Years to"
					bind:value={to}
				/>
			</label>
			{#if referentsOffered}
				<label>
					Case or concept (referent)
					<select bind:value={referent} disabled={!referentOf}>
						<option value="">All</option>
						{#each referentOptions as option (option.id)}
							<option value={option.id}>{option.label} ({count(option.count)})</option>
						{/each}
					</select>
					<span class="model-derived">
						{labels.failure
							? "unavailable: the model's labels did not load"
							: 'model-derived, experimental'}
					</span>
				</label>
				{#if labels.value}
					<ModelSwitch runs={labels.value.runs} {run} onpick={pickRun} label="Labels by" compact />
				{/if}
				{#if missingRun}
					<span class="model-derived">
						The run {missingRun} did not load, so the filter uses the default model.
					</span>
				{/if}
			{/if}
			<button class="ghost" onclick={reset}>Reset filters</button>
		</div>

		<details class="more-filters" bind:open={moreFiltersOpen}>
			<summary>
				<Icon icon={ChevronRight} />More filters (speaker group, role, agenda, month){#if secondaryActiveCount}
					<span class="active-count">{secondaryActiveCount} active</span>
				{/if}
			</summary>
			<div class="filters secondary">
				<label>
					Speaker group
					<select bind:value={group}>
						<option value="">All</option>
						{#each groups as g (g)}<option value={g}>{g}</option>{/each}
					</select>
				</label>
				<label>
					Participant type
					<select bind:value={participantType}>
						<option value="">All</option>
						{#each participantTypes as type (type)}<option value={type}>{type}</option>{/each}
					</select>
				</label>
				<!-- A combobox, as Speaker is: 252 agenda items in a bare select was a
				     list to scroll, where the speaker's 300 delegations could be typed. -->
				<SearchSelect
					label="Agenda item"
					options={agendas.map((a) => ({ value: a, label: a }))}
					bind:value={agenda}
				/>
				<!-- The month of the year, not a month of one year: with the years above
				     left alone this is every June in the corpus, which is the row the
				     pooled calendar draws. It is also the disclosure for the filter — a
				     URL asking for an impossible month reads as "All" here, and the
				     concordance never claims a month it is not showing. -->
				<label>
					Month
					<select bind:value={month}>
						<option value={null}>All</option>
						{#each MONTH_NAMES as name, index (name)}
							<option value={index + 1}>{name}</option>
						{/each}
					</select>
				</label>
			</div>
		</details>

		{#if inForce.length}
			<ul class="in-force" aria-label="Filters in force">
				{#each inForce as chip (chip.key)}
					<li>
						<button type="button" class="chip" onclick={() => clear(chip.key)}>
							<span class="chip-label">{chip.label}</span>
							<span class={['chip-value', { symbol: chip.symbol }]}>{chip.value}</span>
							<Icon icon={X} />
							<span class="sr">Clear the {chip.label.toLowerCase()} filter</span>
						</button>
					</li>
				{/each}
			</ul>
		{/if}

		{#if loaded && lines.length}
			<ResultProfile
				{profile}
				state={currentState()}
				firstYear={CONCORDANCE_DEFAULTS.from}
				lastYear={CONCORDANCE_DEFAULTS.to}
				onfacet={applyFacet}
				onyear={applyYear}
			/>
		{/if}

		<div class="status" aria-live="polite">
			{#if loading}
				<span>Loading {termLabel(term)} — {bytes(entry?.bytes ?? 0)}…</span>
			{:else if failure}
				<span class="error">{failure}</span>
				<button class="ghost" onclick={() => kwicFile.retry()}>Try again</button>
			{:else}
				<span>
					<strong>{count(filtered.length)}</strong> of {count(lines.length)} lines
					{#if filtered.length !== lines.length}after filtering{/if}
				</span>
				<button class="ghost" onclick={download} disabled={!filtered.length}>
					<Icon icon={Download} />
					Export {count(filtered.length)} to CSV
				</button>
			{/if}
			{#if badRegex}<span id="regex-error" class="error">
					This search pattern is invalid. Correct it or turn off Pattern search to search for
					ordinary text.
				</span>{/if}
		</div>

		<!-- The header and the lines read one template, declared on this wrapper,
		     so the columns stand in the same places whether the list under them
		     holds seven thousand rows or none. -->
		<div class="kwic-axis">
			<div class="columns" aria-hidden="true">
				<span>Record &middot; speaker</span>
				<span class="c-left">Left context</span>
				<span class="c-node">Match</span>
				<span>Right context</span>
			</div>

			<!-- The target of the skip link above: focusable only programmatically, so
			     the jump puts the reader at the head of the evidence without adding a
			     stop of its own to the order it exists to shorten. -->
			<div class="kwic" role="list" id="results" tabindex="-1" bind:this={kwicList}>
				{#each filtered.slice(0, shown) as line (line.id)}
					<div class="row" role="listitem">
						<button
							class="line"
							onclick={() => (expanded = expanded === line.id ? null : line.id)}
							aria-expanded={expanded === line.id}
						>
							<span class="meta">
								<span class="spv">{meetingLabel(line.spv)}</span>
								<span class="who">{shortCountry(line.country)}</span>
							</span>
							<span class="left">
								<span class="ltr">
									{#each segments(line.left, searched, regex) as part, i (i)}{#if part.hit}<mark
												class="hit"
											>
												{part.text}
											</mark>{:else}{part.text}{/if}{/each}
								</span>
							</span>
							<span class="kw">
								<mark>
									{#each segments(line.kw, searched, regex) as part, i (i)}{#if part.hit}<mark
												class="hit"
											>
												{part.text}
											</mark>{:else}{part.text}{/if}{/each}
								</mark>
							</span>
							<span class="right">
								{#each segments(line.right, searched, regex) as part, i (i)}{#if part.hit}<mark
											class="hit"
										>
											{part.text}
										</mark>{:else}{part.text}{/if}{/each}
							</span>
						</button>

						{#if expanded === line.id}
							{const held = $derived(basket.has({ kind: 'occurrence', term, id: line.id }))}
							<div class="detail">
								<!-- Two layers, the same two as the line above: the node carries
							     the wash, the reader's query carries the rule under the word.
							     Segmented in that order so a query that matches the node is
							     drawn as both rather than losing one to the other. -->
								<blockquote>
									{#each segments(line.sent, line.kw) as part, i (i)}{#if part.hit}<mark>
												{#each segments(part.text, searched, regex) as bit, j (j)}{#if bit.hit}<mark
															class="hit"
														>
															{bit.text}
														</mark>{:else}{bit.text}{/if}{/each}
											</mark>{:else}{#each segments(part.text, searched, regex) as bit, j (j)}{#if bit.hit}<mark
														class="hit"
													>
														{bit.text}
													</mark>{:else}{bit.text}{/if}{/each}{/if}{/each}
								</blockquote>
								<dl>
									<div>
										<dt>Speaker</dt>
										<dd>
											{line.country}
											{#if line.iso3}<span class="iso">{line.iso3}</span>{/if}
										</dd>
									</div>
									<div>
										<dt>Speaker group and role</dt>
										<dd>{line.group} · {line.type}</dd>
									</div>
									<div>
										<dt>Date</dt>
										<dd>{isoDate(line.date)}</dd>
									</div>
									<div>
										<dt>Agenda item</dt>
										<dd>{line.agenda}</dd>
									</div>
									<div>
										<dt>Record</dt>
										<dd>
											<a class="symbol" href={unSearch(line.spv)}>
												{meetingLabel(line.spv)}<Icon icon={ExternalLink} />
											</a>
										</dd>
									</div>
								</dl>
								<p class="actions">
									<a class="button" href={readerHref(line)}>
										Read the whole speech<Icon icon={ArrowRight} />
									</a>
									<button type="button" class="ghost" disabled={held} onclick={() => keep(line)}>
										<Icon icon={held ? Check : Bookmark} />
										{held ? 'In the basket' : 'Add to basket'}
									</button>
									<code class="id">{line.id}</code>
								</p>
							</div>
						{/if}
					</div>
				{/each}
			</div>
		</div>

		{#if shown < filtered.length}
			<button class="more" onclick={() => (shown += PAGE * 4)}>
				Show {count(Math.min(PAGE * 4, filtered.length - shown))} more
			</button>
		{:else if loaded && filtered.length === 0}
			<p class="empty">No passages match. Clear the search or reset the filters.</p>
		{/if}
	</Figure>

	<section class="terms">
		<h2>What is available</h2>
		<p class="hint">
			{count(entries.reduce((a, e) => a + e.count, 0))} lines across {entries.length} terms, some of them
			single words and some short phrases. Each term is held in its own file, downloaded when you select
			it.
		</p>
		<ScrollRegion label="Available terms table">
			<table>
				<thead>
					<tr>
						<th>Term</th>
						<th>Word family</th>
						<th class="num">Lines</th>
						<th class="num">Speeches</th>
						<th class="num">File size</th>
						<th class="num">Median sentence length</th>
					</tr>
				</thead>
				<tbody>
					{#each entries as e (e.term)}
						<tr class={{ current: e.term === term }}>
							<td>
								<button class="link" onclick={() => (term = e.term)}>{termLabel(e.term)}</button>
							</td>
							<td>{e.register}</td>
							<td class="num">{count(e.count)}</td>
							<td class="num">{count(e.speeches)}</td>
							<td class="num">{bytes(e.bytes)}</td>
							<td class="num">{e.sentence_median} chars</td>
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
		margin-bottom: var(--sp-4);
	}

	.standfirst {
		font-size: var(--step-1);
		line-height: 1.5;
		color: var(--ink-2);
	}

	label,
	.sort {
		display: inline-flex;
		flex-wrap: wrap;
		max-width: 100%;
		align-items: center;
		gap: var(--sp-2);
		font-family: var(--sans);
		font-size: var(--step--1);
		font-weight: 600;
		color: var(--ink);
	}

	/* The global `.label` is the apparatus voice; only its box changes here, so
	   the sort's name sits on the same line as the group it names. */
	.sort .label {
		display: inline;
	}

	/* The one control the global rule cannot size: a checkbox is a glyph, not a
	   field, so it keeps its own square and the label carries the target. */
	.check {
		min-height: 2.5rem;
	}

	input[type='checkbox'] {
		width: 1rem;
		height: 1rem;
		min-height: 0;
		margin: 0;
		padding: 0;
		accent-color: var(--ink);
	}

	.sort .segmented {
		max-width: 100%;
		flex-wrap: wrap;
	}

	/* The label is the apparatus voice and the field is not: `font: inherit` in
	   `app.css` would otherwise carry the label's weight into the value a reader
	   chose. */
	select,
	input {
		max-width: 16rem;
		font-weight: 400;
	}

	input[type='number'] {
		width: 5.5rem;
	}

	input.bad {
		border-color: var(--state-bad);
	}

	.filters {
		display: flex;
		flex-wrap: wrap;
		gap: var(--sp-2) var(--sp-4);
		align-items: center;
		padding: var(--sp-2) 0;
	}

	.more-filters {
		margin-bottom: var(--sp-2);
		border-top: var(--hair) solid var(--rule);
		padding-top: var(--sp-1);
	}

	.more-filters summary {
		display: inline-flex;
		align-items: center;
		gap: var(--sp-1);
		min-height: 1.75rem;
		font-family: var(--sans);
		font-size: var(--step--1);
		font-weight: 500;
		color: var(--ink-2);
		cursor: pointer;
		list-style: none;
	}

	.more-filters summary::-webkit-details-marker {
		display: none;
	}

	.more-filters[open] summary :global(.icon) {
		transform: rotate(90deg);
	}

	.more-filters summary :global(.icon) {
		transition: transform var(--dur) var(--ease);
	}

	.more-filters .active-count {
		margin-left: var(--sp-1);
		padding: 0 0.35rem;
		background: var(--ink);
		color: var(--paper);
		font-size: var(--step--2);
		font-variant-numeric: tabular-nums;
	}

	.filters.secondary {
		padding-top: var(--sp-2);
	}

	.filters > label {
		max-width: 100%;
		flex-wrap: wrap;
	}

	.filters select {
		max-width: min(16rem, 100%);
	}

	/* The tally is a citation of the view itself: how much of the file the
	   filters have left, in the same face as every other number that could be
	   pasted somewhere. */
	.status {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--sp-4);
		padding: var(--sp-2) 0 var(--sp-3);
		border-bottom: var(--hair) solid var(--rule-strong);
		font-family: var(--sans);
		font-size: var(--step--1);
		font-variant-numeric: tabular-nums lining-nums;
		color: var(--ink-2);
	}

	.status strong {
		color: var(--ink);
	}

	.error {
		color: var(--state-bad);
	}

	/* The buttons on this page are the global button: an ink hairline, the
	   standard height, a sunk ground under the pointer. Only the box each one
	   sits in is set here. */
	.ghost,
	.more {
		display: inline-flex;
		align-items: center;
		gap: 0.4em;
	}

	/* A term in the table is a control that must not push the row taller than
	   the numbers beside it, so it is set as the link it reads as — with the
	   24px target the pointer needs. */
	.link {
		display: inline-flex;
		align-items: center;
		min-height: 1.5rem;
		padding: 0;
		border: 0;
		background: none;
		font-size: var(--step--1);
		color: var(--blue);
		text-decoration: underline;
		text-underline-offset: 0.18em;
	}

	.link:hover {
		background: none;
		color: var(--ink);
	}

	/* An active filter that came in through the URL, and the way back out of it;
	   the same face as the delegation chips below. */
	.chip {
		display: inline-flex;
		align-items: center;
		gap: 0.4em;
		min-height: 2rem;
		padding: 0 var(--sp-3);
		background: var(--paper);
		border: var(--hair) solid var(--ink);
		color: var(--ink);
	}

	.chip:hover {
		background: var(--paper-sunk);
	}

	/* One row of chips under the filter bar, each naming its control in the
	   label voice and its value in ink, so the row reads as a sentence of what
	   has been applied rather than as a set of tags. */
	.in-force {
		display: flex;
		flex-wrap: wrap;
		gap: var(--sp-2);
		margin: 0 0 var(--sp-3);
		padding: 0;
		list-style: none;
		font-family: var(--sans);
		font-size: var(--step--1);
	}

	.in-force .chip {
		max-width: 100%;
	}

	.chip-label {
		color: var(--ink-3);
		font-weight: 600;
	}

	/* An agenda item can run to a hundred characters; the chip keeps one line. */
	.chip-value {
		min-width: 0;
		max-width: 24rem;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}

	.sr {
		position: absolute;
		width: 1px;
		height: 1px;
		overflow: hidden;
		clip-path: inset(50%);
		white-space: nowrap;
	}

	.more {
		display: flex;
		margin: var(--sp-4) auto 0;
		padding: 0 var(--sp-5);
	}

	/* ---- the concordance proper -------------------------------------------
	   A true KWIC: one fixed axis down the middle of the page with the node on
	   it, the left context right-aligned against it and the right context
	   running away from it. Sorting on either context then makes recurring
	   grammatical frames stack up as shapes in the column.

	   One template, declared once and read by the header and every row, so the
	   header keeps its columns over an empty list: the record column is as wide
	   as a meeting symbol set in the typewriter face needs and no wider, and the
	   two contexts divide everything that is left. */
	.kwic-axis {
		--kwic: 9rem minmax(0, 1fr) minmax(4rem, auto) minmax(0, 1fr);
	}

	.columns,
	.line {
		display: grid;
		grid-template-columns: var(--kwic);
		gap: 0 var(--sp-3);
		align-items: baseline;
	}

	.columns {
		padding: 0 var(--sp-2) var(--sp-2);
		border-bottom: var(--hair) solid var(--rule-strong);
		font-family: var(--sans);
		font-size: var(--step--1);
		font-weight: 600;
		letter-spacing: 0;
		color: var(--ink);
	}

	.c-left {
		text-align: right;
	}

	.c-node {
		text-align: center;
	}

	.kwic {
		font-family: var(--sans);
		font-size: var(--step--1);
		line-height: 1.6;
	}

	.row {
		border-bottom: var(--hair) solid var(--rule);
	}

	.row:nth-child(even) {
		background: var(--paper-sunk);
	}

	.line {
		width: 100%;
		text-align: left;
		background: none;
		border: none;
		border-radius: 0;
		min-height: 0;
		padding: var(--sp-2);
		cursor: pointer;
		font-family: inherit;
		font-size: inherit;
		color: inherit;
	}

	/* No bar and no colour: the line a reader is holding open is the one sunk
	   into the ground, and the rule under it is closed in ink. */
	.line:hover,
	.line[aria-expanded='true'] {
		background: var(--paper-sunk);
	}

	.row:has(.line[aria-expanded='true']) {
		background: var(--paper-sunk);
		border-bottom-color: var(--ink);
	}

	.meta {
		display: flex;
		flex-direction: column;
		font-family: var(--sans);
		font-size: var(--step--2);
		line-height: 1.4;
		color: var(--ink-2);
		overflow: hidden;
	}

	/* The meeting symbol is the primary key a reader carries away: the one
	   thing on the line set in the typewriter face. */
	.spv {
		font-family: var(--mono);
		font-variant-numeric: tabular-nums;
		white-space: nowrap;
	}

	.who {
		color: var(--ink-2);
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}

	/* `direction: rtl` truncates the left context at its far end rather than at
	   the node; the inner span puts the text itself back into logical order so
	   trailing punctuation does not migrate to the wrong side. */
	.left {
		text-align: right;
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
		direction: rtl;
		color: var(--ink-2);
	}

	.ltr {
		direction: ltr;
		unicode-bidi: embed;
	}

	.kw {
		text-align: center;
		white-space: nowrap;
	}

	.kw mark {
		font-weight: 600;
	}

	/* Two marks with two jobs. The node carries the wash, because it is what the
	   concordance was built around; the reader's own query carries a rule under
	   the word, so a search for the node itself reads as both at once instead of
	   styling the same characters twice. */
	mark.hit {
		background: none;
		/* `--blue`, not `--blue-flag`. The flag blue measured 3.14:1 on paper and
		   2.80:1 on the zebra row — under the 3:1 floor a non-text indicator has
		   to clear, and this rule is the only code the reader's own search term
		   carries. It was also the focus-ring token, so one colour was saying
		   two things on the same row. `--blue` is 7.0:1 and is the interaction
		   layer's own value; the ring keeps the flag to itself. */
		box-shadow: inset 0 -2px 0 var(--blue);
	}

	/* The rule under a query hit is a shadow and is not painted in a
	   forced-colour mode, which would leave the reader's own search looking like
	   ordinary context beside a node that keeps the UA's mark colours. A border
	   draws the same line in the reader's palette. */
	@media (forced-colors: active) {
		mark.hit {
			border-bottom: 2px solid CanvasText;
		}
	}

	.right {
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
		color: var(--ink-2);
	}

	/* A context whose only search hits lie past its cut end: the hit's own rule,
	   under the ellipsis, at the end the word is hidden behind. A border rather
	   than a shadow, so a forced-colour mode paints it too. */
	.left:global(.hit-beyond),
	.right:global(.hit-beyond) {
		position: relative;
	}

	.left:global(.hit-beyond)::after,
	.right:global(.hit-beyond)::after {
		content: '';
		position: absolute;
		bottom: 0.1em;
		width: 1.25em;
		border-bottom: 2px solid var(--blue);
	}

	.left:global(.hit-beyond)::after {
		left: 0;
	}

	.right:global(.hit-beyond)::after {
		right: 0;
	}

	/* The axis narrows; it does not break up. A context that wraps loses the
	   ellipsis with it, and the line then starts and ends mid-word with nothing
	   to say so — which is what a phone reader met. So the three columns of the
	   concordance survive to the smallest width, and it is the record that
	   moves: onto its own line above, where it has room for the symbol and the
	   speaker side by side. */
	@media (max-width: 40rem) {
		.columns {
			display: none;
		}

		.line {
			grid-template-columns: minmax(0, 1fr) minmax(2.5rem, auto) minmax(0, 1fr);
			grid-template-areas:
				'record record record'
				'left node right';
			gap: var(--sp-1) var(--sp-2);
		}

		.meta {
			grid-area: record;
			flex-direction: row;
			gap: var(--sp-2);
			align-items: baseline;
		}

		.left {
			grid-area: left;
		}

		.kw {
			grid-area: node;
			overflow: hidden;
			text-overflow: ellipsis;
		}

		.right {
			grid-area: right;
		}
	}

	.detail {
		padding: var(--sp-3) var(--sp-2) var(--sp-4) 9.75rem;
	}

	@media (max-width: 40rem) {
		.detail {
			padding-left: var(--sp-2);
		}
	}

	blockquote {
		margin: 0 0 var(--sp-3);
		padding-left: var(--sp-3);
		border-left: var(--hair) solid var(--ink);
		font-family: var(--sans);
		font-size: var(--step-0);
		line-height: 1.55;
	}

	/* The sentence and what is known about it, side by side: the detail is as
	   wide as the list, and stacked it left its right half empty. */
	@media (min-width: 64rem) {
		.detail {
			display: grid;
			grid-template-columns: minmax(0, 7fr) minmax(0, 5fr);
			grid-template-rows: auto 1fr;
			column-gap: var(--sp-7);
			align-items: start;
		}

		.detail dl {
			grid-column: 2;
			grid-row: 1 / span 2;
		}
	}

	.detail dl {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(11rem, 1fr));
		gap: var(--sp-2) var(--sp-5);
		margin: 0 0 var(--sp-3);
	}

	.detail dt {
		font-family: var(--sans);
		font-size: var(--step--1);
		font-weight: 600;
		letter-spacing: 0;
		color: var(--ink);
	}

	.detail dd {
		margin: 0;
		font-family: var(--sans);
		font-size: var(--step--1);
	}

	.detail dd a {
		display: inline-flex;
		align-items: center;
		gap: 0.3em;
	}

	.iso {
		color: var(--ink-3);
		font-family: var(--sans);
		font-size: var(--step--2);
	}

	.actions {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--sp-4);
		margin: 0;
	}

	/* A link that acts: the same ink hairline and the same height as the button
	   beside it, so the two actions under a passage read as one pair. */
	.button {
		display: inline-flex;
		align-items: center;
		gap: 0.4em;
		min-height: 2.5rem;
		padding: 0 var(--sp-3);
		border: var(--hair) solid var(--ink);
		color: var(--ink);
		text-decoration: none;
		font-family: var(--sans);
		font-size: var(--step--1);
	}

	.button:hover {
		background: var(--paper-sunk);
		color: var(--ink);
	}

	.button:hover :global(.icon) {
		transform: translateX(0.2rem);
	}

	.button :global(.icon) {
		transition: transform var(--dur) var(--ease);
	}

	.id {
		font-family: var(--mono);
		font-size: var(--step--2);
		color: var(--ink-3);
	}

	.empty {
		color: var(--ink-2);
		padding: var(--sp-6) 0;
	}

	.terms {
		margin-top: var(--sp-7);
	}

	.terms h2,
	.reading-set h2 {
		font-size: var(--step-2);
	}

	/* A band of shortcuts, not a figure: the numbers are counts the reader can
	   act on, and the source line is here because everything with numbers on
	   this site says where they came from. */
	.reading-set {
		margin-bottom: var(--sp-4);
		padding-bottom: var(--sp-3);
		border-bottom: var(--hair) solid var(--rule);
	}

	.reading-set h2 {
		margin-bottom: var(--sp-2);
	}

	.delegates {
		display: flex;
		flex-wrap: wrap;
		gap: var(--sp-2);
	}

	/* A count, not a citation: the typewriter face is kept for the symbols. */
	.delegates .n {
		font-size: var(--step--2);
		font-weight: 400;
		font-variant-numeric: tabular-nums lining-nums;
	}

	/* Disabled while the term's lines are still arriving: the speaker filter is
	   built from the lines, so a click landing before them would be a filter the
	   select could not hold. */
	.delegates .chip[disabled] {
		opacity: 0.5;
		cursor: progress;
	}

	/* Chosen is filled, the way every pressed control on the site is filled. */
	.delegates .chip[aria-pressed='true'],
	.delegates .chip[aria-pressed='true']:hover {
		background: var(--ink);
		color: var(--paper);
	}

	/* The fill is what says "filtering by this delegation", and a forced-colour
	   mode takes fills away. The system's selected pair says it instead. */
	@media (forced-colors: active) {
		.delegates .chip[aria-pressed='true'],
		.delegates .chip[aria-pressed='true']:hover {
			background: Highlight;
			color: HighlightText;
		}
	}

	.reading-set .source {
		margin-top: var(--sp-3);
		font-size: var(--step--2);
		color: var(--ink-3);
	}

	.hint {
		max-width: var(--measure-notes);
		font-family: var(--sans);
		font-size: var(--step--1);
		color: var(--ink-2);
	}

	/* The term on screen, marked in the table by weight and by an ink rule
	   rather than by a panel of its own. */
	tr.current td {
		background: var(--paper-sunk);
		border-bottom-color: var(--ink);
		font-weight: 600;
	}

	.model-derived {
		font-family: var(--sans);
		font-size: var(--step--2);
		color: var(--ink-3);
	}
</style>
