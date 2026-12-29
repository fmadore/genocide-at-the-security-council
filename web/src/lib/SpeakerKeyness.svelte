<script lang="ts">
	/**
	 * What one delegation says that the room did not.
	 *
	 * A renderer over `keyness.ts`, which holds every decision: which speakers
	 * are drawable, which are refused and why, how long a bar is, and what the
	 * download contains. Nothing here computes a number.
	 *
	 * The bar *is* the table. `docs/PLAN.md` §7 requires every visual to link to
	 * the table behind it and for the two to be generated from one artefact; the
	 * strongest form of that is for them to be the same element, so the bar is
	 * drawn in the row's own background and the figures sit in its cells. There
	 * is no second rendering to drift.
	 *
	 * The mark carries the direction of the effect and nothing else: over-use is
	 * a filled wash of ink, under-use an open dashed box. Not the register
	 * palette — teal and brick are claims about vocabulary shelves, and lending
	 * them to "more" and "less" said a word was legal or contentious (review of
	 * 10 November 2026) — and never the accent, which is interaction only. Length carries the log ratio, which is the column a reader should
	 * be looking at: on tens of thousands of tokens almost everything is
	 * significant, and G² would draw a picture of how much a delegation spoke.
	 * Since 10 November 2026 that is the *conservative* log ratio where the
	 * payload has one (`keyness.keywordEffect`), with the point estimate printed in a
	 * column of its own, so a word used a handful of times draws no bar at all.
	 */
	import { resolve } from '$app/paths';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import Figure from './Figure.svelte';
	import Icon from './Icon.svelte';
	import { provenanceOf } from './export';
	import type { ExportRequest } from './export';
	import { count, decimal, percent, shortCountry, signed } from './format';
	import {
		EXPORT_COLUMNS,
		conservative,
		exportRows,
		neverPaired,
		pick,
		published,
		removed,
		selfReferenceShare,
		withheld
	} from './keyness';
	import type { Reading } from './keyness';
	import type { SpeakerKeyness } from './types';

	let { data }: { data: SpeakerKeyness } = $props();

	const drawable = $derived(published(data));
	const refused = $derived(withheld(data));
	const unpaired = $derived(neverPaired(data));

	/* The largest speaker by matched pairs, so the figure opens on something
	   rather than on a prompt. */
	let chosen = $state<string | null>(null);
	const name = $derived(chosen ?? drawable[0]?.country_org ?? null);

	/* Named `control` rather than `reading`: `Figure` takes a snippet called
	   `reading` and the two cannot share a name in one component. */
	let control = $state<Reading>('matched');
	let rows = $state(20);

	const plan = $derived(pick(data, name, control, rows));
	const speaker = $derived(plan.speaker);
	const fell = $derived(speaker ? removed(speaker) : null);
	const marked = $derived(selfReferenceShare(plan.rows));
	/* Whether this table carries the conservative estimate; an older payload
	   does not, and is drawn and printed by its log ratio alone. */
	const lrc = $derived(
		conservative(
			control === 'matched' ? (speaker?.keywords ?? null) : (speaker?.keywords_unmatched ?? null)
		)
	);

	/**
	 * The download: both readings in full, not the twenty rows on screen.
	 *
	 * §7.5's first constraint — a file containing only what happened to be
	 * visible is a screenshot with commas in it. The `reading` column is what
	 * keeps the two tables from being read as one.
	 */
	function table(): ExportRequest {
		return {
			title: `Matched keyness — ${shortCountry(speaker?.country_org ?? '')}`,
			columns: EXPORT_COLUMNS,
			rows: speaker ? exportRows(speaker) : [],
			provenance: provenanceOf(data.meta, 'countries/speaker_keyness.json'),
			filters: [
				`speaker: ${speaker?.country_org ?? '—'}`,
				`matched on: ${data.matched_on.join(', ')}`,
				`pairs: ${speaker?.pairs ?? 0} of ${speaker?.held ?? 0} speeches ` +
					`(${percent(speaker?.coverage ?? 0)} coverage)`,
				`seed: ${data.seed}`
			],
			scope:
				`both readings at full length — ${data.limit} rows each as the artefact holds ` +
				`them, not the ${rows} drawn — with the stability interval where one exists`
		};
	}
</script>

<Figure
	title="What a delegation says that the room does not"
	question="Which words are more frequent in this affiliation's speeches than in the comparison speeches?"
	source="12_speaker_keyness.py → countries/speaker_keyness.json"
	note={lrc
		? 'Bar length shows the smallest difference the counts support, so a rare word draws a short bar however exclusive it is. A filled bar is a word the delegation uses more; an open dashed one, less.'
		: 'Bar length shows the size of the difference, not the confidence in it. A filled bar is a word the delegation uses more; an open dashed one, less.'}
	download={{ name: ['unsc', 'keyness', speaker?.country_org ?? 'none', control], table }}
>
	{#snippet controls()}
		<label>
			Speaker
			<!-- Bound to the effective speaker rather than to `chosen`, which is
			     null until someone picks: a control showing blank beside a figure
			     drawing Russia is a control that is lying about its own state. -->
			<select value={name} onchange={(event) => (chosen = event.currentTarget.value)}>
				{#each drawable as row (row.country_org)}
					<option value={row.country_org}>
						{shortCountry(row.country_org)} ({count(row.pairs)})
					</option>
				{/each}
				{#if refused.length}
					<optgroup label="No table available">
						{#each refused as row (row.country_org)}
							<option value={row.country_org}>{shortCountry(row.country_org)}</option>
						{/each}
					</optgroup>
				{/if}
			</select>
		</label>
		<label>
			Compared against
			<select bind:value={control}>
				<option value="matched">Speeches matched by context</option>
				<option value="unmatched">The whole corpus</option>
			</select>
		</label>
		<label>
			Rows
			<select bind:value={rows}>
				{#each [10, 20, 40] as size (size)}<option value={size}>{size}</option>{/each}
			</select>
		</label>
	{/snippet}

	{#snippet reading()}
		<p>
			{#if lrc}Rows rank by a conservative estimate: the smallest frequency ratio the counts
				support, allowing for every word tested; bars and the first number show it (+1: at least
				double).{:else}Rows and bars: log ratio after a G² threshold (+1: twice as frequent).{/if}
			An asterisk marks words in the affiliation's name.
			{#if control === 'matched'}Brackets: the log ratio's range over {data.repetitions} comparison draws.{/if}
		</p>
	{/snippet}

	{#snippet caveat()}
		<p>
			{#if control === 'matched'}Comparison speeches share the year, agenda category and speaker
				group, but may differ in other ways.{:else}The comparison uses the rest of the corpus, so
				topic and period differences can affect the ranking.{/if} Distinctive vocabulary does not establish
			policy or belief. The name-word marker misses indirect self-references.
		</p>
	{/snippet}
	{#snippet more()}
		{#if lrc}<p>
				The log ratio beside the estimate is the ratio as counted. A word used only a handful of
				times cannot rank, however exclusive it is.
			</p>{/if}
		<p>
			This table covers the affiliation's paired speeches, whether or not they mention genocide. <strong>
				Coverage
			</strong>
			is the share of its speech record with a suitable partner. The speech and meeting columns count
			where a word occurs; <strong>DP</strong> measures concentration, from broadly distributed near
			0 to concentrated near 1.
			<a href="{resolve('/methods')}#lexical-measures">Measure definitions</a>.
		</p>
		<p>
			The record is in English. Speeches delivered in another official language reach it through UN
			interpretation and translation, and the source does not say which speeches did, so some of a
			delegation's distinctive words may be its translators' usage rather than its own.
		</p>
		<p>
			The <a href="{resolve('/language')}#compared-with-a-like-for-like-speech">Language page</a> separately
			compares speeches mentioning genocide with those without it.
		</p>
	{/snippet}

	{#if plan.missing}
		<p class="refusal">That speaker is not in the data.</p>
	{:else if plan.refusal}
		<div class="refusal">
			<p>
				<strong>{shortCountry(speaker?.country_org ?? '')} has no published comparison.</strong> The available
				matches do not meet the thresholds below. Choose another affiliation.
			</p>
			{#if plan.refusal.because.includes('coverage')}
				<p>
					Comparable speeches were found for {count(plan.refusal.pairs)} of {count(
						plan.refusal.held
					)} speeches ({percent(plan.refusal.coverage)}), below the required {percent(
						data.minimum_coverage
					)} coverage. Results would describe only the part of the record with suitable comparison speeches.
				</p>
			{/if}
			{#if plan.refusal.because.includes('pairs')}
				<p>
					Only {count(plan.refusal.pairs)} of its {count(plan.refusal.held)} speeches found a partner,
					below the {count(data.minimum_pairs)} pairs this figure requires.
				</p>
			{/if}
		</div>
	{:else if speaker}
		<!-- The target is the same in both readings; what it is compared against is
		     not, so the line says which. Printing the control's word count under the
		     unmatched reading would name a denominator that reading never used. -->
		<p class="denominator">
			<strong>{count(speaker.pairs)} paired speeches</strong> out of {count(speaker.held)} ({percent(
				speaker.coverage
			)} of its record) &middot;
			{count(speaker.target_tokens ?? 0)} words against
			{#if control === 'matched'}
				{count(speaker.control_tokens ?? 0)} in the comparison set
				{#if fell !== null}
					&middot; {fell.left} of the {fell.of} largest unpaired differences are no longer among the largest
					once paired{#if fell.drop !== null}; the others fell by a median of {decimal(fell.drop)} on
						the log-ratio scale{/if}
				{/if}
			{:else}
				the rest of the corpus
			{/if}
		</p>

		<table class="bars">
			<caption class="sr-only">
				Keywords for {speaker.country_org}, {control === 'matched'
					? 'against a matched control'
					: 'against the whole corpus'}
			</caption>
			<thead>
				<tr>
					<th scope="col">Word</th>
					{#if lrc}
						<th
							scope="col"
							class="num"
							title="The smallest log ratio the counts support once every word tested is allowed for: +1 means at least twice as frequent."
						>
							Conservative
						</th>
					{/if}
					<th
						scope="col"
						class="num"
						title="+1 means twice as frequent; +2 means four times. Negative values mean less frequent."
					>
						Log ratio
					</th>
					<th scope="col" class="num">This speaker</th>
					<th scope="col" class="num">Compared with</th>
					<th
						scope="col"
						class="num"
						title="Tests a difference in word frequency; a larger value can also reflect more text."
					>
						G²
					</th>
					<th scope="col" class="num">Speeches / meetings</th>
					<th
						scope="col"
						class="num"
						title="Dispersion: near 0 is broadly distributed relative to speech length; near 1 is concentrated."
					>
						Spread (DP)
					</th>
				</tr>
			</thead>
			<tbody>
				{#each plan.rows as row (row.word)}
					<tr>
						<th scope="row">
							<span class="word">
								<a
									class="word-link"
									href="{resolve('/concordance')}?term=genocide&country={encodeURIComponent(
										speaker.country_org
									)}&q={encodeURIComponent(row.word)}"
									title="Search concordance lines mentioning genocide by {shortCountry(
										speaker.country_org
									)} containing “{row.word}”"
								>
									{row.word}
								</a>{#if row.selfReference}<abbr title="A word from this speaker's own name.">
										*
									</abbr>{/if}
							</span>
						</th>
						{#if lrc}
							<td class="num effect-cell">
								<span
									class={['bar', { under: row.effect < 0 }]}
									style="--weight: {row.weight}"
									aria-hidden="true"
								></span>
								<span class="val">{signed(row.effect)}</span>
							</td>
						{/if}
						<td class={['num', { point: lrc, 'effect-cell': !lrc }]}>
							{#if !lrc}
								<span
									class={['bar', { under: row.effect < 0 }]}
									style="--weight: {row.weight}"
									aria-hidden="true"
								></span>
							{/if}
							<span class="val">{signed(row.logRatio)}</span>
							{#if row.interval}
								<span class="interval">
									[{signed(row.interval.low)}, {signed(row.interval.high)}]
								</span>
							{/if}
						</td>
						<td class="num">{count(row.target)}</td>
						<td class="num">{count(row.reference)}</td>
						<td class="num">{count(Math.round(row.g2))}</td>
						<td class="num">
							{count(row.documents)} / {row.meetings == null ? '—' : count(row.meetings)}
						</td>
						<td class="num">{decimal(row.dp)}</td>
					</tr>
				{/each}
			</tbody>
		</table>

		{#if marked.marked}
			<p class="note-self">
				{marked.marked} of the {marked.of} rows drawn are the speaker naming itself.
			</p>
		{/if}

		<section class="agenda">
			<h3>Most frequent agenda categories</h3>
			<p>
				The comparison matches on these agenda categories. {shortCountry(speaker.country_org)} spoke on
				{count(speaker.agenda.items)} categories; {percent(speaker.agenda.concentration)} of its speeches
				concerned the three most frequent.
			</p>
			<ul>
				{#each speaker.agenda.top as item (item.item)}
					<li>
						<span>{item.item}</span>
						<span class="share">{percent(item.share)}</span>
					</li>
				{/each}
				{#if speaker.agenda.other.speeches}
					<li class="rest">
						<span>{count(speaker.agenda.items - speaker.agenda.top.length)} further items</span>
						<span class="share">{percent(speaker.agenda.other.share)}</span>
					</li>
				{/if}
			</ul>
		</section>
	{/if}
</Figure>

<section class="apparatus">
	<h3>Who is not here</h3>
	<ul>
		<li>
			<strong>{count(unpaired)} speakers were never paired at all.</strong> They delivered fewer
			than
			{count(data.minimum_pairs)} speeches, so no comparison could be built. Their absence from this comparison
			does not imply an absence of distinctive language.
		</li>
		{#if refused.length}
			<li>
				<strong>{count(refused.length)} were paired and then held back.</strong> Select one to see
				its matching coverage and the reason its table is withheld:
				{refused
					.map((row) => `${shortCountry(row.country_org)} (${percent(row.coverage)})`)
					.join(', ')}.
			</li>
		{/if}
		<li>
			<strong>A distinctive word is not a position.</strong>
			A delegation that frequently names a conflict may be condemning it, reporting on it, or chairing
			the debate about it.
			<a class="more" href={resolve('/concordance')}>
				Read the speeches <Icon icon={ChevronRight} />
			</a>
		</li>
	</ul>
</section>

<style>
	.denominator {
		margin: 0 0 var(--sp-4);
		font-family: var(--sans);
		font-size: var(--step--1);
		color: var(--ink-2);
	}

	/* The 2px coloured bar is gone. What a refusal is, is carried the way every
	   other kind is carried on this site: a square of its colour beside the
	   words, with the words themselves in ink. */
	.refusal {
		max-width: var(--measure-notes);
		font-family: var(--sans);
		font-size: var(--step--1);
		line-height: 1.55;
		color: var(--ink-2);
	}

	.refusal::before {
		content: '';
		float: inline-start;
		width: 0.625rem;
		height: 0.625rem;
		margin: 0.45em var(--sp-2) 0 0;
		background: var(--state-warn);
	}

	.refusal :global(p) {
		margin: 0 0 0.6em;
	}

	table.bars {
		width: 100%;
		border-collapse: collapse;
	}

	.bars th[scope='row'] {
		font-weight: 400;
		text-align: left;
		padding-left: var(--sp-2);
		min-width: 10rem;
	}

	.word-link {
		color: inherit;
		text-decoration: none;
	}

	.word-link:hover {
		color: var(--blue);
		text-decoration: underline;
	}

	/* The bar sits behind the numeric effect cell rather than behind the word
	   label, keeping text crisp while visually aligning magnitude with its value. */
	.effect-cell {
		position: relative;
		min-width: 6.5rem;
	}

	.bar {
		position: absolute;
		inset: 2px auto 2px 0;
		width: calc(var(--weight) * 100%);
		box-sizing: border-box;
		background: color-mix(in oklab, var(--ink) 14%, transparent);
		border-inline-end: var(--hair) solid var(--ink);
	}

	.bar.under {
		background: transparent;
		border: var(--hair) dashed var(--ink-3);
	}

	.word,
	.val {
		position: relative;
	}

	.bars abbr {
		text-decoration: none;
		color: var(--ink-3);
		cursor: help;
	}

	/* The point estimate, printed after the conservative figure the bar draws:
	   readable, but second. */
	.point {
		color: var(--ink-3);
	}

	.interval {
		font-family: var(--sans);
		font-variant-numeric: tabular-nums lining-nums;
		font-size: var(--step--2);
		color: var(--ink-3);
		white-space: nowrap;
		margin-left: 0.4em;
	}

	.note-self {
		margin: var(--sp-3) 0 0;
		font-family: var(--sans);
		font-size: var(--step--2);
		color: var(--ink-3);
	}

	.agenda {
		margin-top: var(--sp-5);
		padding-top: var(--sp-4);
		border-top: var(--hair) solid var(--rule);
		max-width: var(--measure);
	}

	/* An h3 under the figure's h2, never an h4: the level may not skip. Drawn
	   at the weight the h4 had. */
	.agenda h3 {
		margin: 0 0 var(--sp-2);
		font-size: var(--step-0);
		font-weight: 500;
	}

	.agenda p {
		margin: 0 0 var(--sp-3);
		font-family: var(--sans);
		font-size: var(--step--1);
		color: var(--ink-2);
		line-height: 1.5;
	}

	.agenda ul {
		list-style: none;
		margin: 0;
		padding: 0;
		font-family: var(--sans);
		font-size: var(--step--1);
	}

	.agenda li {
		display: flex;
		justify-content: space-between;
		gap: var(--sp-4);
		padding: 0.2rem 0;
		border-bottom: var(--hair) solid var(--rule);
	}

	.agenda .rest {
		color: var(--ink-3);
	}

	.share {
		font-variant-numeric: tabular-nums lining-nums;
		color: var(--ink-3);
	}

	.apparatus {
		margin: var(--sp-7) 0 var(--sp-8);
		padding-top: var(--sp-4);
		border-top: var(--hair) solid var(--ink);
		max-width: var(--measure-notes);
	}

	.apparatus h3 {
		font-size: var(--step-1);
		margin: 0 0 var(--sp-3);
	}

	.apparatus ul {
		margin: 0;
		padding-left: var(--sp-4);
		font-family: var(--sans);
		font-size: var(--step--1);
		line-height: 1.55;
		color: var(--ink-2);
	}

	.apparatus li {
		margin-bottom: var(--sp-3);
	}

	.more {
		display: inline-flex;
		align-items: center;
		gap: 0.25em;
		white-space: nowrap;
	}
</style>
