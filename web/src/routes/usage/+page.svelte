<script lang="ts">
	import ScrollRegion from '#lib/ScrollRegion.svelte';
	/**
	 * The experimental layer: which genocide a delegation meant, and what it was
	 * doing with the word.
	 *
	 * Every reading on this page is a model's, and the page is arranged around
	 * saying so before it says anything else — the apparatus block is the first
	 * thing under the standfirst, not a footnote at the bottom. Nothing here
	 * decides anything: `#lib/usage` settles what is drawn, what is withheld and
	 * what a key press does, and `#lib/data` refuses a payload that would let this
	 * page publish something the model did not say.
	 */
	import { resolve } from '$app/paths';
	import ArrowRight from '@lucide/svelte/icons/arrow-right';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import CasesOverTime from '#lib/CasesOverTime.svelte';
	import VictimFigures from '#lib/VictimFigures.svelte';
	import DiffusionChart from '#lib/DiffusionChart.svelte';
	import Figure from '#lib/Figure.svelte';
	import Contents from '#lib/Contents.svelte';
	import Icon from '#lib/Icon.svelte';
	import PageMeta from '#lib/PageMeta.svelte';
	import UsageMatrix from '#lib/UsageMatrix.svelte';
	import { kwic, usageOccurrences } from '#lib/data.js';
	import { provenanceOf } from '#lib/export.js';
	import type { ExportRequest } from '#lib/export.js';
	import { count, decimal, isoDate, percent, shortCountry, termLabel } from '#lib/format.js';
	import { segments } from '#lib/highlight.js';
	import { PAGE_METADATA, REPOSITORY } from '#lib/seo.js';
	import {
		CONTESTED_COLUMNS,
		DIFFUSION_COLUMNS,
		MATRIX_COLUMNS,
		POSITIONS,
		POSITION_COLUMNS,
		USAGE_TERM,
		comparisonApparatus,
		comparisonInstruments,
		consensusApparatus,
		contestedExportRows,
		contestedList,
		diffusionChronology,
		diffusionExportRows,
		diffusionPlan,
		drillDown,
		goldProgress,
		instrumentOccurrences,
		instrumentReferents,
		instrumentVersion,
		isInstrumentDependent,
		matrixExportRows,
		matrixPlan,
		readUsageState,
		selectUsage,
		positionExportRows,
		retestRows,
		positionLabel,
		positionProfiles,
		runStatus,
		usageParams
	} from '#lib/usage.js';
	import type {
		DiffusionPoint,
		DiffusionSeries,
		MatrixCell,
		PositionSegment,
		UsageSort,
		UsageState,
		UsageUnit
	} from '#lib/usage.js';
	import type {
		KwicFile,
		KwicLine,
		PositionCounts,
		UsageActor,
		UsageOccurrences,
		UsageReferent
	} from '#lib/types.js';
	import { urlState } from '#lib/url-state.svelte.js';
	import { Resource } from '#lib/resource.svelte.js';
	import { onReached } from '#lib/reached.js';
	import type { PageData } from './$types';

	let { data }: { data: PageData } = $props();
	const artefact = $derived(data.usage);

	let actor = $state('');
	let referent = $state('');
	let unit = $state<UsageUnit>('count');
	let sort = $state<UsageSort>('assigned');
	let columns = $state('');
	let contested = $state(false);
	/**
	 * How many quotations of the drill-down are on screen. Presentation only:
	 * a new selection or filter starts again at twenty, "Show more" widens it.
	 */
	let shown = $derived.by(() => {
		void [actor, referent, contested];
		return 20;
	});

	const current = (): UsageState => ({ actor, referent, unit, sort, columns, contested });

	/** Keep the URL in step, so any reading of this matrix is citable. */
	urlState({
		read: (params) => {
			const state = readUsageState(params, artefact);
			actor = state.actor;
			referent = state.referent;
			unit = state.unit;
			sort = state.sort;
			columns = state.columns;
			contested = state.contested;
		},
		write: () => usageParams(current())
	});

	const plan = $derived(matrixPlan(artefact, current()));
	const profiles = $derived(positionProfiles(artefact));
	const gold = $derived(goldProgress(artefact));
	/* Partial, unvalidated, awaiting human checking — whatever the payload says
	   of the run, printed under the title of every file this page hands out. */
	const status = $derived(runStatus(artefact));
	const selected = $derived(Boolean(actor || referent));
	/* The second opinion, or the empty block that says none was run. Everything
	   about it on this page is drawn on `computed` and on nothing else: under
	   `none` there is no section, no figure and no filter, which is the state the
	   published payload is in. */
	const comparison = $derived(comparisonApparatus(artefact));
	const comparisons = $derived(comparisonInstruments(artefact));
	const consensus = $derived(consensusApparatus(artefact));
	const comparisonModels = $derived(
		new Map(comparisons.map((entry) => [entry.runId, entry.model]))
	);
	const comparisonModelNames = $derived(comparisons.map((entry) => entry.model).join(', '));
	/** Short readable model label for compact per-row disagreement tags. */
	const shortModel = (model: string) => model.split('/').pop() ?? model;
	/* Each model against another run of itself, over the pilot occurrences both
	   reached. The floor the cross-model column has to be read against: two
	   models differing on a fifth of the speaker_position labels says nothing until a
	   reader knows how far one model differs from itself. */
	const retest = $derived(retestRows(artefact));
	/** One field's observed agreement in one retest, or a dash. */
	const retestField = (run: (typeof retest)[number], field: string) =>
		run.fields.find((row) => row.field === field)?.observedText ?? '—';
	const referentLabel = (id: string) =>
		artefact.referents.find((entry) => entry.id === id)?.label ?? termLabel(id);
	/* The controlled list as this run was offered it: `#lib/usage`. */
	const listVersion = $derived(instrumentVersion(artefact));
	const offered = $derived(instrumentReferents(artefact));

	/* ---- the evidence, fetched at the first drill-down and not before -------
	   Two artefacts, requested together rather than in sequence: they are
	   independent files and neither alone yields a quotation. `fetched` is a
	   plain variable rather than state because it guards the effect that fills
	   the state — a guard that was itself a dependency would run the effect a
	   second time to discover that it had already run.

	   A build carrying a second opinion also needs them for the reading list of
	   contested passages, a figure near the foot of the page: the annotations
	   carry which occurrences the two runs read differently, and the concordance
	   carries the date, the delegation and the sentence they are read back to.
	   It asked for both on load, 15 MB on every visit, until the audit of 19
	   November 2026; now they come when a reader opens a cell or comes within a
	   screen of that figure (`lib/reached.ts`), whichever is first. */
	const evidenceFiles = new Resource<[UsageOccurrences, KwicFile]>();
	const annotations = $derived(evidenceFiles.value?.[0] ?? null);
	const lines = $derived<KwicLine[]>(evidenceFiles.value?.[1].lines ?? []);
	const loading = $derived(evidenceFiles.loading);
	const failure = $derived(evidenceFiles.failure);
	let fetched = false;

	let contestedMark = $state<HTMLElement | null>(null);
	let contestedNear = $state(false);
	$effect(() => {
		if (!contestedMark) return;
		return onReached(contestedMark, 800, () => (contestedNear = true));
	});

	const wanted = $derived(selected || contestedNear);

	$effect(() => {
		if (!wanted || fetched) return;
		fetched = true;
		void evidenceFiles.load(() => Promise.all([usageOccurrences(), kwic(USAGE_TERM)]));
	});

	function again() {
		void evidenceFiles.retry();
	}

	/* One enumeration of a selection's occurrences, asked twice: the filter is a
	   flag on `drillDown` rather than a predicate written here, so the list the
	   control narrows and the list it narrows to are the same code. */
	const allEvidence = $derived(
		drillDown(annotations?.occurrences ?? [], lines, actor, referent, {
			compared: comparison.computed,
			referents: artefact.referents,
			comparisonModels
		})
	);
	const contestedEvidence = $derived(
		comparison.computed
			? drillDown(annotations?.occurrences ?? [], lines, actor, referent, {
					compared: true,
					contestedOnly: true,
					referents: artefact.referents,
					comparisonModels
				})
			: []
	);
	const evidence = $derived(contested ? contestedEvidence : allEvidence);

	function pick(nextActor: string, nextReferent: string) {
		const next = selectUsage(current(), nextActor, nextReferent);
		actor = next.actor;
		referent = next.referent;
	}

	/* ---- the diffusion of one referent --------------------------------------
	   The same `referent` the matrix sets, read a second way: one state, two
	   figures, and a column heading and this figure's picker are the same
	   control. The chronology takes whatever concordance lines are in hand — it
	   needs none of them for its own rows, only for the link back into the
	   concordance, which cannot be addressed without a record symbol. */
	const diffusion = $derived(diffusionPlan(artefact, current()));
	const chronology = $derived(diffusionChronology(diffusion, lines));

	/* ---- the passages the two runs read differently -------------------------
	   Built from the same two artefacts the drill-down uses, and empty until both
	   are in hand. It is a reading list rather than an error report: the labels
	   the rest of this page counts are the published run's, here and everywhere. */
	const listing = $derived(contestedList(artefact, annotations?.occurrences ?? [], lines));

	const stepLabel = (point: DiffusionPoint, series: DiffusionSeries) =>
		`${shortCountry(point.actor)}, ${isoDate(point.date)}: ${series.label.toLowerCase()}. ` +
		`${count(point.value)} of ${count(series.total)} delegations by then. ` +
		`Position: ${point.positionLabel.toLowerCase()}.`;

	const diffusionDescription = $derived(
		`Cumulative delegations for ${diffusion.label}, ${isoDate(diffusion.span.from)} to ` +
			`${isoDate(diffusion.span.to)}: ` +
			diffusion.drawn
				.map((series) => `${series.label.toLowerCase()}, ${count(series.total)}`)
				.join('; ') +
			'. Every step is listed in the chronology below the figure.'
	);

	/* ---- how the two units are written -------------------------------------
	   A cell is read at a glance and is 2.6rem wide, so a share is rounded to
	   the nearest point there and stated exactly in the cell's own title. */
	const cellFigure = (value: number) =>
		unit === 'share'
			? // A cell exists only where there is at least one occurrence, so a share
				// that rounds to nothing is written as under one, never as "0%".
				value > 0 && value < 0.005
				? '<1%'
				: `${Math.round(value * 100)}%`
			: count(value);

	const SORT_LABELS: Partial<Record<UsageSort, string>> = {
		assigned: 'occurrences placed on a referent',
		occurrences: 'occurrences of the word',
		name: 'name'
	};

	/** Every speaker_position a set of counts actually holds, as a sentence. */
	const describePositions = (positions: PositionCounts, total: number) =>
		POSITIONS.filter((speaker_position) => (positions[speaker_position] ?? 0) > 0)
			.map(
				(speaker_position) =>
					`${positionLabel(speaker_position).toLowerCase()} ${count(positions[speaker_position])}` +
					(total > 0 ? ` (${percent(positions[speaker_position] / total)})` : '')
			)
			.join(', ');

	function cellLabel(cell: MatrixCell, speaker: UsageActor, subject: UsageReferent): string {
		const who = shortCountry(speaker.country_org);
		if (cell.count === 0) {
			return `${who} × ${subject.label}: no occurrence placed here.`;
		}
		const share =
			cell.share === null
				? `share withheld — fewer than ${count(artefact.minimum_occurrences)} eligible occurrences`
				: `${percent(cell.share)} of its ${count(speaker.assigned)} placed occurrences`;
		const many = cell.count === 1 ? 'occurrence' : 'occurrences';
		// The contested share belongs on the cell rather than only in the
		// apparatus: a reader who drills into one cell is reading that cell, and
		// how much of it the two instruments read differently is the caveat that
		// applies to the number under the cursor.
		const disputed =
			comparison.computed && cell.contestedShare !== null
				? comparisons.length > 1
					? ` ${count(cell.contested)} of them read differently by at least one comparison model (${comparisonModelNames}) (${percent(cell.contestedShare)}).`
					: ` ${count(cell.contested)} of them read differently by ${comparison.model} (${percent(cell.contestedShare)}).`
				: '';
		return (
			`${who} × ${subject.label}: ${count(cell.count)} ${many}, ${share}. ` +
			`${describePositions(cell.positions, cell.count)}.${disputed}`
		);
	}

	/* The order a profile bar is drawn and keyed in: heaviest ink first, so every
	   bar starts with its rejections at the same left edge and the rows can be
	   compared on the one band the figure is about. `no_position` is drawn last
	   and empty, because there is no position to weigh. */
	const PROFILE_ORDER: readonly string[] = [
		'rejects',
		'reports_without_position',
		'conditional',
		'asserts',
		'unclear',
		'not_applicable',
		'no_position'
	];
	const slug = (speaker_position: string) => speaker_position.replace(/_/g, '-');
	const profileKey = $derived(
		[...POSITIONS].sort((a, b) => PROFILE_ORDER.indexOf(a) - PROFILE_ORDER.indexOf(b))
	);
	const profileParts = (parts: PositionSegment[]) =>
		parts
			.filter((part) => part.count > 0)
			.sort(
				(a, b) =>
					PROFILE_ORDER.indexOf(a.speaker_position) - PROFILE_ORDER.indexOf(b.speaker_position)
			);

	const sha = $derived(artefact.model.prompt_sha256);
	const shortSha = $derived(`${sha.slice(0, 12)}…`);

	const GOLD_STATE: Record<string, string> = {
		not_started: 'not started',
		in_progress: 'in progress',
		complete: 'complete'
	};

	/* ---- the two downloads ------------------------------------------------- */

	const onScreen = () => [
		`unit: ${unit === 'share' ? "share of the delegation's placed occurrences" : 'occurrences'}`,
		`rows: ${plan.rows.length} of ${plan.disclosure.speakers} speakers with anything placed, ordered by ${SORT_LABELS[sort] ?? `${referentLabel(sort.slice(9))} occurrences, highest first`}`,
		`columns: ${columns ? `${columns}'s occurrences, highest first` : 'occurrences placed, highest first'}`,
		`minimum for a share: ${artefact.minimum_occurrences} eligible occurrences`,
		`labels: ${artefact.model.id}, run ${artefact.model.run_id}, prompt v${artefact.model.prompt_version} sha256:${sha}`
	];

	function matrixTable(): ExportRequest {
		return {
			title: 'Which genocide each delegation means',
			columns: MATRIX_COLUMNS,
			rows: matrixExportRows(artefact),
			provenance: provenanceOf(artefact.meta, 'usage/usage.json'),
			status,
			filters: onScreen(),
			scope:
				`every filled cell the artefact holds — ${count(artefact.matrix.length)} pairings over ` +
				`${count(artefact.actors.length)} speakers and ${count(artefact.referents.length)} referents, ` +
				`including the ${count(plan.disclosure.hiddenRows)} rows the figure's cap left out and the ` +
				`speakers whose shares are withheld, whose share column is null beside a sufficient flag`
		};
	}

	function diffusionTable(): ExportRequest {
		const events = artefact.diffusion.referents.reduce(
			(total, entry) => total + entry.events.length,
			0
		);
		return {
			title: 'When each delegation first said it',
			columns: DIFFUSION_COLUMNS,
			rows: diffusionExportRows(artefact),
			provenance: provenanceOf(artefact.meta, 'usage/usage.json'),
			status,
			filters: [
				`on screen: ${diffusion.label}`,
				`milestones: first placed use, first assertion, first refusal of the word`,
				`labels: ${artefact.model.id}, run ${artefact.model.run_id}`
			],
			scope:
				`every first the run recorded — ${count(events)} events over ` +
				`${count(artefact.diffusion.referents.length)} referents, not the one referent the ` +
				`figure is showing and not only the curves it drew`
		};
	}

	function contestedTable(): ExportRequest {
		return {
			title: 'The contested passages',
			columns: CONTESTED_COLUMNS,
			rows: contestedExportRows(artefact, annotations?.occurrences ?? [], lines),
			provenance: provenanceOf(artefact.meta, 'usage/occurrences.json'),
			status,
			filters: [
				`published run: ${artefact.model.id}, run ${artefact.model.run_id}`,
				`second opinion: ${comparison.model}, run ${comparison.runId}`,
				`compared over: ${comparison.overlap} occurrences carrying a label from both runs`,
				`agreement between two models is stability across instruments, never accuracy`
			],
			scope:
				`every occurrence the two runs read differently — ${count(listing.contested)} of ` +
				`${count(comparison.overlap)} compared — not the ${count(listing.rows.length)} the figure ` +
				`draws, and including the ${count(listing.unquotable)} the concordance file has no line ` +
				`for, whose date and delegation are written null`
		};
	}

	function positionTable(): ExportRequest {
		return {
			title: 'Who rejects the word',
			columns: POSITION_COLUMNS,
			rows: positionExportRows(artefact),
			provenance: provenanceOf(artefact.meta, 'usage/usage.json'),
			status,
			filters: [
				`ordered by: occurrences labelled rejects, then name`,
				`minimum for a band: ${artefact.minimum_occurrences} eligible occurrences`,
				`counts only: no rejection share, interval or mark until human coding has checked the rejects label`,
				`labels: ${artefact.model.id}, run ${artefact.model.run_id}`
			],
			scope:
				`every speaker the run produced position counts for, including the ` +
				`${count(profiles.withheld.length)} under the minimum, whose sufficient column is false`
		};
	}
</script>

<PageMeta meta={PAGE_METADATA['/usage/']} />

<article>
	<header class="lede">
		<h1>What the word was doing</h1>
		<p class="standfirst">
			Examine which events or concepts speakers associate with <em>genocide</em> and whether they
			assert, reject or report a claim. {#if artefact.model.occurrences_annotated > 0}The tables
				summarise language-model classifications. Open the quotations to assess them in context.{:else}No
				model classifications are available in this release. The figures below will remain empty
				until a run is published; word counts and source speeches remain available elsewhere.{/if}
		</p>
	</header>

	<!-- The apparatus first, before any figure. A reader who stops after the
	     opening paragraph should already know whose reading this is. -->
	<section class="experiment" aria-labelledby="experiment-heading">
		<span class="label" id="experiment-heading">Experimental — model-derived</span>
		<p class="governing">
			These are <strong>experimental model classifications</strong>. A <em>referent</em> is the case
			or concept a mention concerns; <em>speaker position</em> describes how the passage presents the
			claim. Human coding provides a separate reference for evaluation, with disagreements recorded. The
			progress figures below show how much has been reviewed. Word counts elsewhere do not depend on these
			labels.
		</p>
		{#if artefact.model.occurrences_annotated > 0 && artefact.model.occurrences_annotated < artefact.model.occurrences_total}
			<p class="governing">
				<strong>Partial preview.</strong>
				{count(artefact.model.occurrences_annotated)} of
				{count(artefact.model.occurrences_total)} occurrences are annotated;
				{count(artefact.model.occurrences_total - artefact.model.occurrences_annotated)} are missing.
				Counts may change when the remaining responses are recovered.
			</p>
		{/if}
		{#if artefact.model.occurrences_annotated > 0 && gold.state === 'not_started'}
			<p class="governing">
				<strong>Human validation has not started.</strong> Use these classifications to explore passages,
				not as validated research findings. Quotations with invalid evidence are excluded from the discourse
				figures.
			</p>
		{/if}
		<dl>
			<div>
				<dt>Model</dt>
				<dd>
					<code>{artefact.model.id}</code>
					{#if artefact.model.runtime}
						&middot; revision <code>{artefact.model.runtime.model_revision.slice(0, 12)}</code>
					{/if}
				</dd>
			</div>
			{#if artefact.model.runtime}
				<div>
					<dt>Computing setup</dt>
					<dd>
						vLLM {artefact.model.runtime.vllm_version} on {artefact.model.runtime.hardware
							.gpu_count}
						&times; {artefact.model.runtime.hardware.gpu_model}; project-controlled hardware
					</dd>
				</div>
			{/if}
			<div>
				<dt>Run</dt>
				<dd><code>{artefact.model.run_id}</code> &middot; {artefact.model.run_date}</dd>
			</div>
			<div>
				<dt>Prompt</dt>
				<dd>
					v{artefact.model.prompt_version} &middot;
					<code title={sha}>sha256:{shortSha}</code>
				</dd>
			</div>
			<div>
				<dt>Reasoning setting</dt>
				<dd>{artefact.model.reasoning_effort}</dd>
			</div>
			<div>
				<dt>Coverage</dt>
				<dd>
					{count(artefact.model.occurrences_annotated)} of {count(artefact.model.occurrences_total)} occurrences,
					over {count(artefact.model.requests)} requests
				</dd>
			</div>
			<div>
				<dt>Uncertain labels</dt>
				<dd>
					{count(artefact.model.abstention.verdict_uncertain)} validity decisions &middot;
					{count(artefact.model.abstention.referent_unclear)} cases or concepts &middot;
					{count(artefact.model.abstention.position_unclear)} speaker positions
				</dd>
			</div>
			<div>
				<dt>Excluded responses</dt>
				<dd>
					{count(artefact.model.parse_failures)} responses without valid annotations &middot;
					{#if artefact.model.truncation_count !== undefined}
						{count(artefact.model.truncation_count)} incomplete responses &middot;
					{/if}
					{count(artefact.model.evidence_invalid)} invalid evidence quotations
				</dd>
			</div>
			<div>
				<dt>Human reference sample</dt>
				<dd>
					{GOLD_STATE[gold.state] ?? gold.state} &mdash; {count(gold.coded)} of {count(
						gold.sampleSize
					)} coded
				</dd>
			</div>
		</dl>

		<!-- Nothing at all where no comparison run was made, which is the ordinary
		     state and the published one. An empty table under a heading promising a
		     second opinion would read as two models agreeing on nothing. -->
		{#if comparison.computed}
			<div class="second-opinion">
				<h2>{comparisons.length > 1 ? 'Cross-model comparison' : 'Second opinion'}</h2>
				<p class="governing">
					{#if comparisons.length > 1}
						{comparisons.length} independent comparison models classified the same occurrences using the
						same instructions. Agreement measures consistency across instruments; models can still misread
						the same passage in the same way. Each instrument is reported separately below — labels are
						never merged — and the main figures use the published run alone. Human coding is needed to
						evaluate accuracy.
					{:else}
						A second model classified the same occurrences using {comparison.samePrompt
							? 'the same instructions'
							: 'the instructions shown below'}. Agreement measures consistency between the models;
						both can misread the same passage. The main figures use the published run. Human coding
						is needed to evaluate accuracy.
					{/if}
				</p>

				{#if consensus.computed}
					<h3>Three-way consensus</h3>
					<p class="quiet">
						Over the <strong>{count(consensus.overlap)}</strong> occurrences annotated by all
						{consensus.models.length} instruments ({#each consensus.models as m, i (m.runId)}{#if i > 0},
							{/if}<code>{m.model}</code>{/each}), all {consensus.models.length} assign identical labels
						across every compared field on
						<strong>{count(consensus.unanimousAll)}</strong> occurrences
						{#if consensus.unanimousAllShare !== null}({percent(consensus.unanimousAllShare)}){/if};
						<strong>{count(consensus.contestedAny)}</strong>
						{#if consensus.contestedShare !== null}({percent(consensus.contestedShare)}){/if}
						differ on at least one field. On the multi-label <code>function</code> field, all
						{consensus.models.length} models assign the exact same set on
						<strong>{count(consensus.functionUnanimous)}</strong> occurrences ({consensus.functionUnanimousShareText}).
					</p>
					{#if consensus.fields.length}
						<ScrollRegion label="Three-way consensus by field" tall>
							<table>
								<caption class="sr-only">
									Unanimous agreement, two-of-three majority, and three-way splits across all three
									models for each single-label field
								</caption>
								<thead>
									<tr>
										<th scope="col">Field</th>
										<th scope="col" class="num">Compared</th>
										<th scope="col" class="num">All {consensus.models.length} agree</th>
										<th scope="col" class="num">Majority</th>
										<th scope="col" class="num">All differ</th>
										<th scope="col" class="num">Unanimous share</th>
									</tr>
								</thead>
								<tbody>
									{#each consensus.fields as row (row.field)}
										<tr>
											<th scope="row">{row.label}</th>
											<td class="num">{count(row.n)}</td>
											<td class="num">{count(row.unanimous)}</td>
											<td class="num">{count(row.majority)}</td>
											<td class="num">{count(row.noMajority)}</td>
											<td class="num">{row.unanimousShareText}</td>
										</tr>
									{/each}
								</tbody>
							</table>
						</ScrollRegion>
					{/if}
				{/if}

				{#each comparisons as comp, compIdx (comp.runId)}
					{#if comparisons.length > 1}
						<h3><code>{comp.model}</code> vs <code>{comp.published}</code></h3>
					{/if}
					<dl>
						<div>
							<dt>{comparisons.length > 1 ? 'Comparison model' : 'Second model'}</dt>
							<dd><code>{comp.model}</code></dd>
						</div>
						<div>
							<dt>Run</dt>
							<dd>
								<code>{comp.runId || '—'}</code>
								{#if comp.runDate}&middot; {comp.runDate}{/if}
							</dd>
						</div>
						<div>
							<dt>Reasoning setting</dt>
							<dd>{comp.reasoningEffort || '—'}</dd>
						</div>
						<div>
							<dt>Annotated</dt>
							<dd>
								{count(comp.annotated)} of {count(comp.total)} occurrences
								{#if comp.coverage !== null}&middot; {percent(comp.coverage)}{/if}
							</dd>
						</div>
						<div>
							<dt>Compared</dt>
							<dd>{count(comp.overlap)} carry a label from both runs</dd>
						</div>
						<div>
							<dt>Excluded responses</dt>
							<dd>
								{count(comp.abstained)}
								{comp.abstained === 1 ? 'abstention' : 'abstentions'} &middot;
								{count(comp.evidenceInvalid)} invalid evidence quotations
							</dd>
						</div>
					</dl>

					{#if comp.fields.length}
						<ScrollRegion label="Agreement between {comp.published} and {comp.model}" tall>
							<table>
								<caption class="sr-only">
									How far the published run and {comp.model} agree, field by field, over the occurrences
									both of them reached
								</caption>
								<thead>
									<tr>
										<th scope="col">Field</th>
										<th scope="col" class="num">Compared</th>
										<th scope="col" class="num">Agreement</th>
										<th scope="col" class="num">Kappa</th>
										<th scope="col" class="num">PABAK</th>
										<th scope="col" class="num">Contested</th>
										{#if compIdx === 0}
											{#each retest as run (run.which)}
												<th scope="col" class="num">Same model, twice</th>
											{/each}
										{/if}
									</tr>
								</thead>
								<tbody>
									{#each comp.fields as row (row.field)}
										<tr>
											<th scope="row">{row.label}</th>
											<td class="num">{count(row.n)}</td>
											<td class="num">{row.observedText}</td>
											<td class="num" class:withheld={row.kappaWithheld}>{row.kappaText}</td>
											<td class="num">{row.pabakText}</td>
											<td class="num">{count(row.contested)}</td>
											{#if compIdx === 0}
												{#each retest as run (run.which)}
													<td class="num">{retestField(run, row.field)}</td>
												{/each}
											{/if}
										</tr>
									{/each}
								</tbody>
							</table>
						</ScrollRegion>
						<p class="quiet">
							A passage can receive several rhetorical-function labels. Their mean overlap between
							runs is {comp.functionJaccardText} (Jaccard similarity: 1 means identical sets). Krippendorff's
							α is {comp.functionAlphaText}; it adjusts for chance agreement using a distance
							measure for partially overlapping sets (MASI). The runs assign different sets to {count(
								comp.functionContested
							)} occurrences.
						</p>
						{#if compIdx === 0}
							<p class="quiet">
								Observed agreement is the share of identical labels. Kappa adjusts for agreement
								expected from each run's label frequencies. It is withheld when fewer than 1% of
								labels fall outside a run's most common category. PABAK uses an alternative,
								equal-category chance baseline. Read both with the category counts; neither
								validates the interpretation.
							</p>
							{#if retest.length}
								<p class="quiet">
									<strong>Same model, twice</strong> compares repeated runs using identical
									instructions. This shows whether classifications change even without changing
									models. {#each retest as run (run.which)}<code>
											{run.model}
										</code>
										returned identical labels across all compared fields for {count(run.identical)} of
										{count(run.overlap)} occurrences.
									{/each}Compare this variation with the differences between models.
								</p>
							{/if}
						{/if}
						{#if comp.functionLabels.length}
							<ScrollRegion label="Agreement per function label ({comp.model})" tall>
								<table>
									<caption class="sr-only">
										How far {comp.published} and {comp.model} agree that each function label applies
									</caption>
									<thead>
										<tr>
											<th scope="col">Function</th>
											<th scope="col" class="num">{artefact.model.id}</th>
											<th scope="col" class="num">{comp.model}</th>
											<th scope="col" class="num">Agreement</th>
											<th scope="col" class="num">Kappa</th>
										</tr>
									</thead>
									<tbody>
										{#each comp.functionLabels as row (row.label)}
											<tr>
												<th scope="row">{row.label}</th>
												<td class="num">{count(row.left)}</td>
												<td class="num">{count(row.right)}</td>
												<td class="num">{row.observedText}</td>
												<td class="num">{row.kappaText}</td>
											</tr>
										{/each}
									</tbody>
								</table>
							</ScrollRegion>
						{/if}
						<p class="quiet">
							<strong>
								{count(comp.contestedAny)} of {count(comp.overlap)} compared occurrences
							</strong>
							{#if comp.contestedShare !== null}({percent(comp.contestedShare)}){/if}
							are read differently by <code>{comp.model}</code> on at least one compared field.
						</p>
					{:else}
						<p class="quiet">
							The two runs reached no occurrence in common, so there is nothing to compute agreement
							over.
						</p>
					{/if}
				{/each}

				{#each consensus.pairwise as pair (`${pair.leftRunId}:${pair.rightRunId}`)}
					<h3><code>{pair.leftModel}</code> vs <code>{pair.rightModel}</code></h3>
					<ScrollRegion label="Agreement between {pair.leftModel} and {pair.rightModel}" tall>
						<table>
							<caption class="sr-only">
								Cross-instrument agreement between {pair.leftModel} and {pair.rightModel} over their
								{count(pair.overlap)} shared occurrences
							</caption>
							<thead>
								<tr>
									<th scope="col">Field</th>
									<th scope="col" class="num">Compared</th>
									<th scope="col" class="num">Agreement</th>
									<th scope="col" class="num">Kappa</th>
									<th scope="col" class="num">PABAK</th>
									<th scope="col" class="num">Contested</th>
								</tr>
							</thead>
							<tbody>
								{#each pair.fields as row (row.field)}
									<tr>
										<th scope="row">{row.label}</th>
										<td class="num">{count(row.n)}</td>
										<td class="num">{row.observedText}</td>
										<td class="num" class:withheld={row.kappaWithheld}>{row.kappaText}</td>
										<td class="num">{row.pabakText}</td>
										<td class="num">{count(row.contested)}</td>
									</tr>
								{/each}
							</tbody>
						</table>
					</ScrollRegion>
					<p class="quiet">
						Function set overlap between <code>{pair.leftModel}</code> and
						<code>{pair.rightModel}</code>: Jaccard {pair.functionJaccardText}, Krippendorff's α
						(MASI) {pair.functionAlphaText} ({count(pair.functionContested)} differing function sets;
						{count(pair.contestedAny)} of {count(pair.overlap)}
						{#if pair.contestedShare !== null}({percent(pair.contestedShare)}){/if}
						contested on at least one field).
					</p>
				{/each}

				<p class="quiet">
					Reporting another person's claim can resemble asserting it. Compare the reporting and
					assertion labels in the tables above, then read the disputed passages under
					<em>The contested passages</em> below, which are also marked wherever they appear in the quotations.
				</p>
			</div>
		{/if}
	</section>

	<Contents
		figures={[
			{ title: 'Which genocide each delegation means' },
			{ title: 'When each delegation first said it' },
			{ title: 'Cases over time' },
			{ title: 'Who rejects the word' },
			{ title: 'Who is named as the victim' },
			{ title: 'Naming a people, or not' },
			{ title: 'Which delegations name which people' }
		]}
	/>

	<Figure
		fullscreen
		title="Which genocide each delegation means"
		question="Which genocide is each delegation talking about when it says the word?"
		source="15_usage.py → usage/usage.json"
		note="Cells count individual mentions or their share, according to the selected unit. Repeated mentions within one speech count separately."
		download={{ name: ['unsc', 'usage', 'matrix', unit], table: matrixTable }}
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
				<button type="button" class="ghost" onclick={() => pick(actor, referent)}>
					Clear the selection
				</button>
			{/if}
		{/snippet}

		{#snippet reading()}
			<p>
				Rows are affiliations; columns are cases or concepts. A stronger shade means more assigned
				mentions or a larger share, depending on the unit. Column labels sort rows by highest count,
				and row labels sort columns the same way; cells open passages. The final columns cover
				general or legal discussion. Shares are withheld below {count(artefact.minimum_occurrences)} eligible
				occurrences.
			</p>
		{/snippet}
		{#snippet caveat()}
			<p>
				The model assigns the cases and concepts. A case label identifies what the passage concerns,
				not whether genocide occurred or the speaker endorsed the claim. Review status: {count(
					gold.coded
				)} of {count(gold.sampleSize)} sampled entries have human coding. Check the quotations before
				interpreting a pattern.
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
				The run placed no occurrence on any referent, so there is nothing here that could be drawn.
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
					pick(nextActor, nextReferent);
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

	<!-- The evidence, under the figure that sent the reader to it. -->
	<section class="evidence" aria-labelledby="evidence-heading">
		<h2 id="evidence-heading">
			{#if actor && referent}
				{shortCountry(actor)} on {referentLabel(referent)}
			{:else if actor}
				{shortCountry(actor)}
			{:else if referent}
				{referentLabel(referent)}
			{:else}
				The occurrences behind a cell
			{/if}
		</h2>

		<!-- Offered only where a second opinion exists to filter on, and only once a
		     selection has been made: a control over an empty list is a control that
		     cannot be seen to do anything. -->
		{#if comparison.computed && selected && !loading && !failure}
			<p class="filter">
				<label>
					<input type="checkbox" bind:checked={contested} />
					Model disagreements only ({count(contestedEvidence.length)} of {count(
						allEvidence.length
					)})
				</label>
				<span class="quiet">
					{#if comparisons.length > 1}
						The occurrences at least one comparison model ({#each comparisons as c, i (c.runId)}{#if i > 0},
							{/if}<code>{c.model}</code>{/each}) read differently from
						<code>{artefact.model.id}</code>.
					{:else}
						The occurrences <code>{comparison.model}</code> read differently from
						<code>{artefact.model.id}</code>.
					{/if}
					A disagreement identifies a passage to review; it does not establish which interpretation is
					correct.
				</span>
			</p>
		{/if}

		{#if !selected}
			<p class="quiet">
				Pick a cell, a delegation or a referent above and the occurrences behind it are listed here,
				each with the sentence it was read from and a way into the speech it came from.
			</p>
		{:else if loading}
			<p class="quiet">Loading the annotations and the concordance for {USAGE_TERM}…</p>
		{:else if failure}
			<p class="error">{failure}</p>
			<button type="button" class="ghost" onclick={again}>Try again</button>
		{:else if evidence.length === 0 && contested}
			<p class="quiet">
				The two runs agreed on every occurrence behind this pairing. Clear the filter above to read
				all {count(allEvidence.length)} of them.
			</p>
		{:else if evidence.length === 0}
			<p class="quiet">
				No annotated occurrence in this build carries that pairing. The matrix counts and the
				quotations are two artefacts, and a cell can be counted in one before the other is rebuilt.
			</p>
		{:else}
			<p class="quiet">
				{count(evidence.length)}
				{evidence.length === 1 ? 'occurrence' : 'occurrences'}{#if contested}, of {count(
						allEvidence.length
					)} behind this pairing{/if}, oldest first. The speaker position is the model's; the
				sentence is the record's.
			</p>
			<ol class="quotations">
				{#each evidence.slice(0, shown) as row (row.id)}
					<li>
						<p class="line">
							<span class="symbol">{row.spv}</span>
							<span class="who">{shortCountry(row.country)}</span>
							<span class="when">{isoDate(row.date)}</span>
						</p>
						<blockquote>
							{#each segments(row.sentence, row.keyword) as part, i (i)}{#if part.hit}<mark>
										{part.text}
									</mark>{:else}{part.text}{/if}{/each}
						</blockquote>
						<div class="analysis">
							<p class="labels">
								<span class="speaker_position" data-speaker_position={row.speaker_position}>
									{row.positionLabel}
								</span>
								{#if row.caseLabel}<span class="fn">{row.caseLabel}</span>{/if}
								{#each row.functions as name (name)}<span class="fn">{termLabel(name)}</span>{/each}
								{#if !referent}<span class="fn">{referentLabel(row.referent)}</span>{/if}
								{#if row.contested.length}
									<span class="contested">
										Contested: {row.contested.map((entry) => entry.label).join(', ')}
									</span>
								{/if}
							</p>
							{#if row.contested.length}
								<p class="second-reading">
									<span class="label">
										{comparisons.length > 1 ? 'Comparison models read' : 'The second model read'}
									</span>
									{#each row.contested as entry (entry.field)}
										<span class="pair">
											<span class="field">{entry.label}</span>
											{#if entry.readings && comparisons.length > 1}
												{#each entry.readings as reading, i (reading.runId)}
													{#if i > 0}<span class="mine">; </span>{/if}
													<strong>{reading.value}</strong>
													<span class="mine">({shortModel(reading.model)})</span>
												{/each}
											{:else}
												<strong>{entry.second}</strong>
											{/if}
											<span class="mine">&mdash; this run read {entry.published}</span>
										</span>
									{/each}
								</p>
							{/if}
							{#if row.schemaFields.length}
								<dl class="schema-fields">
									{#each row.schemaFields as field (field.label)}
										<!-- The rationale is a sentence or two where the others are a word:
										     it runs under its label, across both columns. -->
										<dt class:prose={field.label === 'Rationale'}>{field.label}</dt>
										<dd class:prose={field.label === 'Rationale'}>{field.value}</dd>
									{/each}
								</dl>
							{/if}
							{#if row.quoteDiffers}
								<p class="span">
									<span class="label">Quotation used by the model</span>
									&ldquo;{row.evidenceQuote}&rdquo;{#if !row.evidenceValid}
										<em> — not found in the speech it names</em>{/if}
								</p>
							{/if}
						</div>
						<p class="actions">
							<a
								class="button"
								href="{resolve('/reader/[meeting]', { meeting: row.reader.meeting })}?{row.reader
									.query}"
							>
								Read the whole speech<Icon icon={ArrowRight} />
							</a>
							<a href="{resolve('/concordance')}?{row.concordance.query}">See in concordance</a>
							<code class="id">{row.id}</code>
						</p>
					</li>
				{/each}
			</ol>
			{#if shown < evidence.length}
				<button type="button" class="more" onclick={() => (shown += 40)}>
					Show {count(Math.min(40, evidence.length - shown))} more
				</button>
			{/if}
		{/if}
	</section>

	<!-- The picker is declared here rather than inline so that a build with no
	     chronology at all can be handed no controls, instead of an empty control
	     bar with two rules and nothing between them. -->
	{#snippet referentPicker()}
		<label>
			Case or concept
			<select
				value={diffusion.referent}
				onchange={(event) => (referent = event.currentTarget.value)}
			>
				{#each diffusion.options as option (option.id)}
					<option value={option.id}>
						{option.label} &mdash; {option.events
							? `${count(option.delegations)} ${option.delegations === 1 ? 'delegation' : 'delegations'}`
							: 'nothing recorded'}
					</option>
				{/each}
			</select>
		</label>
	{/snippet}

	<Figure
		title="When each delegation first said it"
		question="When did each delegation first place the word on this genocide, first assert it, and first refuse it?"
		source="15_usage.py → usage/usage.json"
		note="Height is a count of delegations, not of occurrences: each is counted once, on the day it first crossed that line."
		controls={diffusion.options.length ? referentPicker : undefined}
		download={{ name: ['unsc', 'usage', 'diffusion'], table: diffusionTable }}
	>
		{#snippet reading()}
			<p>
				The solid red curve counts affiliations with an assertion recorded by that date; the dashed
				curve counts those with a rejection. The faint line, where different, counts any mention of
				the case. Each affiliation enters each curve once, at its first recorded occurrence. The
				table lists those first mentions.
			</p>
		{/snippet}
		{#snippet caveat()}
			<p>
				These are first occurrences within this corpus, as classified by the model. An absent
				affiliation may not have spoken about the case. The curves do not track subsequent changes
				of position or establish when a state adopted a policy. Model disagreement can make a case
				unavailable.
			</p>
		{/snippet}
		{#snippet more()}
			<p>
				The time axis stays fixed across cases; the vertical scale adjusts to each case's counts.
				Changing membership and speaking opportunities can affect the curves. An affiliation can
				appear in both assertion and rejection curves, and stays counted after its first mention.
			</p>
			<p>
				Where model comparison is available, a case needs F1 of at least 0.8 between runs to be
				shown. This score measures overlap in the occurrences assigned to that case. A lower score
				makes the first recorded date too dependent on the model choice; it is not a direct estimate
				of accuracy.
			</p>
		{/snippet}

		{#if diffusion.refusal === 'no-diffusion'}
			<p class="refusal">
				No first mentions are available in this data release. Use the matrix and quotations above to
				inspect any available classifications.
			</p>
		{:else if diffusion.refusal === 'no-events'}
			<p class="refusal">
				The chronology carries no first this figure can draw for
				<strong>{diffusion.label}</strong>. Pick another referent above.
			</p>
		{:else if diffusion.refusal === 'unstable-referent'}
			<p class="refusal">
				<strong>First-mention dates are withheld for {diffusion.label}.</strong> Agreement on this
				case {diffusion.reliability === null || diffusion.reliability === undefined
					? 'could not be measured'
					: `has F1 ${decimal(diffusion.reliability)}`}, below the required 0.8. Different
				assignments can change the earliest date. Counts remain available in the matrix. Select
				another case to view its chronology.
			</p>
		{:else}
			<DiffusionChart plan={diffusion} label={stepLabel} description={diffusionDescription} />

			<p class="disclosure">
				The model assigns mentions of {diffusion.label} to {count(diffusion.totals.mention)} affiliations.
				Of these, {count(diffusion.totals.asserts)} have an assertion and {count(
					diffusion.totals.rejects
				)} a rejection. An affiliation can appear in both curves if different passages receive those labels.
				{#if diffusion.exposed}
					{count(diffusion.exposed)} affiliations spoke in at least one meeting where {diffusion.label}
					was named; read the curves against that number, not against every state.
				{/if}
			</p>

			<ScrollRegion label="Chronology of firsts" tall>
				<table class="chronology">
					<caption class="sr-only">
						Every first the curves are made of, for {diffusion.label}, oldest first
					</caption>
					<thead>
						<tr>
							<th scope="col">Date</th>
							<th scope="col">Delegation</th>
							<th scope="col">Milestone</th>
							<th scope="col">Position</th>
							<th scope="col" class="num">Cumulative count</th>
							<th scope="col">Occurrence</th>
						</tr>
					</thead>
					<tbody>
						{#each chronology as row (`${row.milestone}:${row.id}`)}
							<tr>
								<td class="when">{isoDate(row.date)}</td>
								<th scope="row">{shortCountry(row.actor)}</th>
								<td>
									<span class="milestone" data-milestone={row.milestone}>{row.milestoneLabel}</span>
								</td>
								<td>
									<span class="speaker_position" data-speaker_position={row.speaker_position}>
										{row.positionLabel}
									</span>
								</td>
								<td class="num">{count(row.ordinal)}</td>
								<td class="where">
									<a
										href="{resolve('/reader/[meeting]', { meeting: row.reader.meeting })}?{row
											.reader.query}"
									>
										<code>{row.id}</code>
									</a>
									{#if row.concordance}
										<a href="{resolve('/concordance')}?{row.concordance.query}">concordance</a>
									{/if}
								</td>
							</tr>
						{/each}
					</tbody>
				</table>
			</ScrollRegion>
		{/if}
	</Figure>

	<!-- The cases by year, from the artefact's `timeline` block: the diffusion
	     curves above say who first named a case, this says when it was named. -->
	<CasesOverTime data={artefact} {status} />

	<!-- The reading list, and only where there is a second run to disagree with.
	     On a build with no comparison the figure is absent rather than empty: an
	     empty table here would read as two models that agreed about everything. -->
	{#if comparison.computed}
		<Figure
			title="The contested passages"
			question="Which passages did the two models read differently, and how?"
			source="15_usage.py → usage/occurrences.json"
			note="One row per occurrence, not per disagreement: an occurrence the two runs split on three fields is one row, ranked above one they split on a single field."
			download={{ name: ['unsc', 'usage', 'contested'], table: contestedTable }}
		>
			{#snippet reading()}
				<p>
					{#if comparisons.length > 1}
						Rows show passages labelled differently from <code>{artefact.model.id}</code> by at
						least one comparison model ({#each comparisons as c, i (c.runId)}{#if i > 0},
							{/if}<code>{c.model}</code>{/each}).
					{:else}
						Rows show passages labelled differently by <code>{comparison.model}</code> and
						<code>{artefact.model.id}</code>.
					{/if}
					Passages with more differing fields appear first. Compare the readings, then follow the identifier
					to read the full speech. Neither model's labels replace another's.
				</p>
			{/snippet}
			{#snippet caveat()}
				<p>
					Model disagreement flags different interpretations, not proven errors. Agreement can also
					conceal a shared mistake. The main figures retain the published model's classifications.
					Use the human-reference results to assess available evidence of accuracy.
				</p>
			{/snippet}

			<!-- Where the figure starts: reaching it fetches the two files it reads. -->
			<span bind:this={contestedMark}></span>
			{#if failure}
				<p class="error">{failure}</p>
				<button type="button" class="ghost" onclick={again}>Try again</button>
			{:else if !annotations}
				<p class="quiet">Loading the annotations and the concordance for {USAGE_TERM}…</p>
			{:else if listing.refusal === 'no-contest'}
				<p class="refusal">
					The two runs labelled every one of the {count(comparison.overlap)} occurrences they both reached
					the same way. That is a finding about the labels' stability and not about their accuracy.
				</p>
			{:else if listing.rows.length === 0}
				<p class="refusal">
					{count(listing.contested)} occurrences are contested and none of them could be read back to
					a sentence in the concordance for {USAGE_TERM}. They are in the CSV below.
				</p>
			{:else}
				<ScrollRegion label="Contested passages" tall>
					<table class="contested-table">
						<caption class="sr-only">
							Occurrences the published run and the second opinion labelled differently, most
							contested first, with both readings of each field they differ on
						</caption>
						<thead>
							<tr>
								<th scope="col">Date</th>
								<th scope="col">Delegation</th>
								<th scope="col">Field</th>
								<th scope="col">This run read</th>
								<th scope="col">
									{comparisons.length > 1 ? 'Comparison models read' : 'The second model read'}
								</th>
								<th scope="col">Occurrence</th>
							</tr>
						</thead>
						<tbody>
							{#each listing.rows as row (row.id)}
								<tr>
									<td class="when">{isoDate(row.date)}</td>
									<th scope="row">{shortCountry(row.actor)}</th>
									<td class="fields">
										{#each row.contested as entry (entry.field)}
											<span class="field">{entry.label}</span>
										{/each}
									</td>
									<td class="fields">
										{#each row.contested as entry (entry.field)}
											<span class="reading">{entry.published}</span>
										{/each}
									</td>
									<td class="fields">
										{#each row.contested as entry (entry.field)}
											<span class="reading other">
												{#if entry.readings && comparisons.length > 1}
													{#each entry.readings as reading, i (reading.runId)}{#if i > 0};
														{/if}{reading.value} ({shortModel(reading.model)}){/each}
												{:else}
													{entry.second}
												{/if}
											</span>
										{/each}
									</td>
									<td class="where">
										<a
											href="{resolve('/reader/[meeting]', { meeting: row.reader.meeting })}?{row
												.reader.query}"
										>
											<code>{row.id}</code>
										</a>
										<a href="{resolve('/concordance')}?{row.concordance.query}">concordance</a>
									</td>
								</tr>
							{/each}
						</tbody>
					</table>
				</ScrollRegion>

				<p class="disclosure">
					{count(listing.rows.length)} of {count(listing.contested)} contested occurrences are drawn here,
					out of {count(listing.overlap)} the two runs both reached.
					{#if listing.hidden}
						The download includes {count(listing.hidden)} additional passages beyond the table limit.
					{/if}
					{#if listing.unquotable}
						{count(listing.unquotable)}
						{listing.unquotable === 1 ? 'further occurrence is' : 'further occurrences are'} contested
						and {listing.unquotable === 1 ? 'has' : 'have'} no line in the concordance for {USAGE_TERM},
						so {listing.unquotable === 1 ? 'it' : 'they'} cannot be read back to a sentence and
						{listing.unquotable === 1 ? 'is' : 'are'} in the CSV alone.
					{/if}
				</p>
			{/if}
		</Figure>
	{/if}

	<Figure
		title="Who rejects the word"
		question="When a delegation says genocide, is it making the claim or refusing it?"
		source="15_usage.py → usage/usage.json"
		note="Width is the share of that delegation's own eligible occurrences, not of the corpus."
		download={{ name: ['unsc', 'usage', 'speaker_position'], table: positionTable }}
	>
		{#snippet reading()}
			<p>
				Each row is an affiliation with at least {count(profiles.minimum)} eligible mentions. The band
				shows how the model labelled them. The two columns count those mentions and the ones labelled
				<em>rejects</em>. Rows are ordered by that second count, then by name. Hover over an
				affiliation for all position counts.
			</p>
		{/snippet}
		{#snippet caveat()}
			<p>
				A count grows with how often a delegation spoke, and labels can misread negation or reported
				speech. No delegation is marked as unusual until human coding measures how often the
				<em>rejects</em> label is right. {count(profiles.withheld.length)}
				{profiles.withheld.length === 1 ? 'affiliation' : 'affiliations'} under {count(
					profiles.minimum
				)} eligible mentions {profiles.withheld.length === 1 ? 'appears' : 'appear'} only in the full
				table.
			</p>
		{/snippet}
		{#snippet more()}
			<p>
				<em>Asserts</em> applies genocide to a case; <em>rejects</em> disputes that
				characterisation. <em>Reports without a position</em> attributes a claim without adopting
				it. <em>Conditional</em> makes its application conditional. Other categories cover abstract uses,
				uncertainty or inapplicable cases. Each eligible mention receives one position label. These are
				classifications of passages, not fixed delegation positions.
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
			{#each profileKey as speaker_position (speaker_position)}
				<span class="swatch">
					<i style:--band="var(--position-{slug(speaker_position)})"></i>{positionLabel(
						speaker_position
					)}{#if isInstrumentDependent(speaker_position)}<abbr
							title="Model-sensitive category: reporting a claim can be classified differently from asserting it."
						>
							&nbsp;&dagger;
						</abbr>{/if}
				</span>
			{/each}
		</div>
		<p class="quiet">
			A dagger flags categories whose boundaries may depend on the model, especially reporting a
			claim versus asserting it. Use the model-comparison table and quotations to examine that
			distinction.
		</p>

		{#if profiles.rows.length === 0}
			<p class="refusal">
				No affiliation reached {count(profiles.minimum)} eligible mentions. Counts remain available below;
				there are too few mentions to display shares.
			</p>
		{:else}
			<ScrollRegion label="Position profile table" tall>
				<table class="positions">
					<caption class="sr-only">
						Delegations with at least {count(profiles.minimum)} eligible occurrences, ordered by how many
						of them the model labelled as rejecting the characterisation, then by name
					</caption>
					<thead>
						<tr>
							<th scope="col">Delegation</th>
							<th scope="col" class="num">Eligible</th>
							<th scope="col" class="num">Rejects</th>
							<th scope="col" class="profile">Positions</th>
						</tr>
					</thead>
					<tbody>
						{#each profiles.rows as row (row.actor)}
							<tr>
								<!-- Counts without their shares: a denominator of 0 leaves them out,
								     as the figure itself does until the label has been checked. -->
								<th scope="row" title={describePositions(row.positions, 0)}>
									{shortCountry(row.actor)}
								</th>
								<td class="num">{count(row.eligible)}</td>
								<td class="num">{count(row.rejects)}</td>
								<!-- The bar sits in a cell of its own, never under the whole row:
								     the name and the counts stay on plain ground. -->
								<td class="profile">
									<span class="bar" aria-hidden="true">
										{#each profileParts(row.segments) as part (part.speaker_position)}
											<i
												style:flex-grow={part.count}
												style:background="var(--position-{slug(part.speaker_position)})"
												title="{positionLabel(part.speaker_position)}: {count(part.count)}"
											></i>
										{/each}
									</span>
									<span class="sr-only">{describePositions(row.positions, 0)}</span>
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
				<table class="counts">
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

	<VictimFigures data={artefact} {status} name={shortCountry} />

	<section class="prompt-block side-head">
		<div>
			<h2>Instructions and categories</h2>
			<p class="quiet">
				These are the instructions (the <em>prompt</em>) and category definitions used for this
				model run. They document how the model was asked to classify passages. The version and
				content identifier let you distinguish this run from later revisions.
			</p>
		</div>
		<div>
			<details class="data-table">
				<summary>
					<Icon icon={ChevronRight} />Show the prompt (<code>sha256:{shortSha}</code>)
				</summary>
				<!-- svelte-ignore a11y_no_noninteractive_tabindex (It scrolls on its own, and a keyboard has to be able to scroll it.) -->
				<pre tabindex="0" role="region" aria-label="Prompt text">{artefact.prompt}</pre>
			</details>
			<details class="data-table referent-codebook">
				<summary>
					<Icon icon={ChevronRight} />Show the controlled referent list (version {listVersion},
					{count(offered.length)} identifiers)
				</summary>
				<ScrollRegion label="Controlled referent list">
					<table>
						<thead>
							<tr>
								<th scope="col">Identifier</th>
								<th scope="col">Definition</th>
								<th scope="col">Occurrences</th>
							</tr>
						</thead>
						<tbody>
							{#each offered as entry (entry.id)}
								<tr>
									<th scope="row">
										{entry.label}<br /><code>{entry.id}</code>
										{#if entry.retired}
											<br /><span class="quiet">
												Retired in version {entry.retired_in}{entry.superseded_by
													? `; succeeded by ${referentLabel(entry.superseded_by)}`
													: ''}
											</span>
										{/if}
									</th>
									<td>{entry.description}</td>
									<td class="number">{count(instrumentOccurrences(artefact, entry))}</td>
								</tr>
							{/each}
						</tbody>
					</table>
				</ScrollRegion>
			</details>
		</div>
	</section>

	<section class="agreement side-head">
		<h2>Comparison with human coding</h2>
		<div>
			{#if !gold.hasAgreement && !gold.hasModelScores && !gold.hasComparisonScores}
				<p class="quiet">
					No human-reference comparisons are available yet. The sample contains {count(
						gold.sampleSize
					)} entries covering {count(gold.uniqueOccurrences)} distinct occurrences. Two readers are to
					code each independently. Accuracy scores require agreed or adjudicated reference labels; the
					absence of a score means accuracy has not been measured.
				</p>
			{:else}
				<p class="quiet">
					{count(gold.coded)} of {count(gold.sampleSize)} sampled occurrences carry a human verdict,
					{count(gold.doubleCoded)} of them from both coders, with {count(gold.adjudicated)} adjudicated.
				</p>
				{#if gold.hasAgreement}
					<h3>Between the two coders</h3>
					<ScrollRegion label="Agreement between coders" tall>
						<table>
							<thead>
								<tr>
									<th scope="col">Field</th>
									<th scope="col" class="num">Double-coded</th>
									<th scope="col" class="num">Agreement</th>
									<th scope="col" class="num">Kappa</th>
									<th scope="col" class="num">PABAK</th>
								</tr>
							</thead>
							<tbody>
								{#each artefact.gold.human_agreement as row (row.field)}
									<tr>
										<th scope="row">{termLabel(row.field)}</th>
										<td class="num">{count(row.n)}</td>
										<td class="num">{row.observed === null ? '—' : percent(row.observed)}</td>
										<td class="num">{row.kappa === null ? '—' : decimal(row.kappa)}</td>
										<td class="num">{row.pabak === null ? '—' : decimal(row.pabak)}</td>
									</tr>
								{/each}
							</tbody>
						</table>
					</ScrollRegion>
					<p class="quiet">
						A dash means kappa is unavailable or withheld because one category accounts for more
						than 99% of a coder's labels. Observed agreement gives the share of identical decisions;
						PABAK uses an equal-category chance baseline. These statistics make different
						assumptions, so read them together with the counts.
					</p>
				{/if}
				{#if gold.hasModelScores}
					<h3>The published run against the human labels</h3>
					<p class="quiet">
						These scores compare <code>{artefact.model.id}</code> with the human reference.
						<strong>Left out</strong> reports unresolved coder disagreements excluded for that field,
						so the evaluated subset may favour easier passages. Weighted F1 gives common categories more
						weight; macro F1 weights equally the categories with at least twenty reference examples. A
						dash means no score is available.
					</p>
					<ScrollRegion label="The published run against the human labels" tall>
						<table>
							<thead>
								<tr>
									<th scope="col">Field</th>
									<th scope="col" class="num">Rows</th>
									<th scope="col" class="num">Agreed</th>
									<th scope="col" class="num">Macro F1</th>
									<th scope="col" class="num">Weighted F1</th>
									<th scope="col" class="num">Left out</th>
									<th scope="col" class="num">Abstained</th>
								</tr>
							</thead>
							<tbody>
								{#each artefact.gold.model_vs_human as row (row.field)}
									<tr>
										<th scope="row">{termLabel(row.field)}</th>
										<td class="num">{count(row.n)}</td>
										<td class="num">{percent(row.accuracy)}</td>
										<td class="num">{row.macro_f1 === null ? '—' : decimal(row.macro_f1)}</td>
										<td class="num">{row.weighted_f1 === null ? '—' : decimal(row.weighted_f1)}</td>
										<td class="num">
											{row.excluded_share === null ? '—' : percent(row.excluded_share)}
										</td>
										<td class="num">{percent(row.abstention_rate)}</td>
									</tr>
								{/each}
							</tbody>
						</table>
					</ScrollRegion>
					<details class="data-table">
						<summary><Icon icon={ChevronRight} />Scores for each category</summary>
						<ScrollRegion label="Per class scores" tall>
							<table>
								<thead>
									<tr>
										<th scope="col">Field</th>
										<th scope="col">Class</th>
										<th scope="col" class="num">Human examples</th>
										<th scope="col" class="num">Model assignments</th>
										<th scope="col" class="num">Correct assignments</th>
										<th scope="col" class="num">Precision</th>
										<th scope="col" class="num">Recall</th>
										<th scope="col" class="num">F1</th>
									</tr>
								</thead>
								<tbody>
									{#each artefact.gold.model_vs_human as field (field.field)}
										{#each field.classes as row (row.label)}
											<tr class:withheld={!row.measurable}>
												<th scope="row">{termLabel(field.field)}</th>
												<td>{positionLabel(row.label)}</td>
												<td class="num">{count(row.support)}</td>
												<td class="num">{count(row.predicted)}</td>
												<td class="num">{count(row.correct)}</td>
												<td class="num">{row.precision === null ? '—' : decimal(row.precision)}</td>
												<td class="num">{row.recall === null ? '—' : decimal(row.recall)}</td>
												<td class="num">{row.f1 === null ? '—' : decimal(row.f1)}</td>
											</tr>
										{/each}
									{/each}
								</tbody>
							</table>
						</ScrollRegion>
					</details>
				{/if}
				{#if gold.hasComparisonScores}
					<h3>The second model against the same human labels</h3>
					<p class="quiet">
						The second model is evaluated against the same human-reference sample. Compare sample
						sizes and exclusions alongside the scores. Its classifications remain separate from the
						main figures.
					</p>
					<ScrollRegion label="The second model against the same human labels" tall>
						<table>
							<thead>
								<tr>
									<th scope="col">Field</th>
									<th scope="col" class="num">Rows</th>
									<th scope="col" class="num">Agreed</th>
									<th scope="col" class="num">Macro F1</th>
									<th scope="col" class="num">Weighted F1</th>
									<th scope="col" class="num">Left out</th>
									<th scope="col" class="num">Abstained</th>
								</tr>
							</thead>
							<tbody>
								{#each artefact.gold.model_vs_human_comparison as row (row.field)}
									<tr>
										<th scope="row">{termLabel(row.field)}</th>
										<td class="num">{count(row.n)}</td>
										<td class="num">{percent(row.accuracy)}</td>
										<td class="num">{row.macro_f1 === null ? '—' : decimal(row.macro_f1)}</td>
										<td class="num">{row.weighted_f1 === null ? '—' : decimal(row.weighted_f1)}</td>
										<td class="num">
											{row.excluded_share === null ? '—' : percent(row.excluded_share)}
										</td>
										<td class="num">{percent(row.abstention_rate)}</td>
									</tr>
								{/each}
							</tbody>
						</table>
					</ScrollRegion>
				{/if}
			{/if}
		</div>
	</section>
</article>

<style>
	.lede {
		max-width: var(--measure);
		margin-bottom: var(--sp-6);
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

	/* The standing marking. A section of the programme, opened by the heavy rule
	   every section is opened by, and marked by the provenance square rather than
	   a coloured bar down its edge: the colour is a key, the same square
	   `Figure.svelte` prints beside a plate's provenance, and the words stay ink
	   so they read as a property of the page and not as a warning to dismiss. */
	.experiment {
		margin: 0 0 var(--sp-7);
		padding-top: var(--sp-3);
		border-top: var(--heavy) solid var(--ink);
	}

	.experiment .label {
		display: flex;
		align-items: center;
		gap: var(--sp-2);
		color: var(--ink);
		margin-bottom: var(--sp-2);
	}

	.experiment .label::before {
		content: '';
		width: 0.625rem;
		height: 0.625rem;
		flex: none;
		background: var(--state-warn);
	}

	.governing {
		max-width: var(--measure-notes);
		font-family: var(--sans);
		font-size: var(--step--1);
		line-height: 1.55;
		color: var(--ink-2);
		margin: 0 0 var(--sp-4);
	}

	.governing strong {
		color: var(--ink);
	}

	.experiment dl {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(14rem, 1fr));
		gap: var(--sp-3) var(--sp-5);
		margin: 0;
	}

	/* The apparatus voice `app.css` sets for `.label`: sentence case at 600, in
	   ink. Hierarchy is carried by weight and position, never by tracking. */
	.experiment dt {
		font-family: var(--sans);
		font-size: var(--step--1);
		font-weight: 600;
		color: var(--ink);
	}

	.experiment dd {
		margin: 0;
		font-family: var(--sans);
		font-size: var(--step--1);
		color: var(--ink-2);
	}

	.experiment code {
		font-family: var(--mono);
		font-size: var(--step--2);
		color: var(--ink);
		overflow-wrap: anywhere;
	}

	/* ---- the second opinion ------------------------------------------------ */

	/* Inside the standing marking rather than beside it. A second model is one
	   more instrument of the same experiment, and a block of its own — under its
	   own rule, outside the warning — would read as a firmer layer sitting on top
	   of the model's readings rather than as more of them. */
	.second-opinion {
		margin-top: var(--sp-5);
		padding-top: var(--sp-4);
		border-top: var(--hair) solid var(--rule);
	}

	/* A heading in the document's own outline, set at the weight of the block it
	   belongs to: a serif display line here would announce a section the reader
	   has not left the apparatus for. */
	.second-opinion h2 {
		font-family: var(--sans);
		font-size: var(--step-0);
		color: var(--ink);
		margin: 0 0 var(--sp-2);
	}

	.second-opinion :global(.scroll) {
		margin-top: var(--sp-3);
	}

	.second-opinion .quiet {
		margin: var(--sp-3) 0 0;
	}

	/* ---- the figure's own controls ---------------------------------------- */

	.control {
		display: inline-flex;
		align-items: center;
		gap: var(--sp-2);
	}

	.control .label {
		display: inline;
	}

	.disclosure,
	.refusal,
	.quiet {
		max-width: var(--measure-notes);
		font-family: var(--sans);
		font-size: var(--step--1);
		color: var(--ink-3);
	}

	.disclosure {
		margin: var(--sp-3) 0 0;
	}

	.error {
		font-family: var(--sans);
		font-size: var(--step--1);
		color: var(--state-bad);
		max-width: var(--measure-notes);
	}

	/* ---- the quotations ---------------------------------------------------- */

	.evidence,
	.prompt-block,
	.agreement {
		margin: 0 0 var(--sp-8);
	}

	h2 {
		font-size: var(--step-2);
		margin: 0 0 var(--sp-3);
	}

	h3 {
		font-family: var(--sans);
		font-size: var(--step-0);
		margin: var(--sp-5) 0 var(--sp-2);
	}

	.quotations {
		list-style: none;
		margin: var(--sp-4) 0 0;
		padding: 0;
	}

	.quotations li {
		padding: var(--sp-4) 0;
		border-top: var(--hair) solid var(--rule);
	}

	/* The quotation and the model's reading of it, side by side: the record on
	   the left with the way into it, the analysis on the right. The source order
	   is the reading order, and it is what a narrow window stacks. */
	@media (min-width: 64rem) {
		.quotations li {
			display: grid;
			grid-template-columns: minmax(0, 7fr) minmax(0, 5fr);
			grid-template-rows: auto auto 1fr;
			column-gap: var(--sp-7);
			align-items: start;
		}

		.quotations .line {
			grid-column: 1 / -1;
		}

		.quotations .analysis {
			grid-column: 2;
			grid-row: 2 / span 2;
		}
	}

	.line {
		display: flex;
		flex-wrap: wrap;
		gap: var(--sp-1) var(--sp-3);
		margin: 0 0 var(--sp-2);
		font-family: var(--sans);
		font-size: var(--step--1);
		color: var(--ink-3);
	}

	.line .who {
		color: var(--ink-2);
	}

	/* One hairline of ink on the leading edge: the quotation is the record
	   speaking, and the rule is the only thing that says so. */
	blockquote {
		margin: 0 0 var(--sp-3);
		padding-left: var(--sp-3);
		border-left: var(--hair) solid var(--ink);
		font-family: var(--sans);
		font-size: var(--step-0);
		line-height: 1.55;
	}

	.labels {
		display: flex;
		flex-wrap: wrap;
		align-items: baseline;
		gap: var(--sp-2) var(--sp-3);
		margin: 0 0 var(--sp-2);
		font-family: var(--sans);
		font-size: var(--step--2);
	}

	/* The speaker_position is a datum, so it carries a data colour and no control ever
	   does. The colour is a rule under the word rather than the word itself —
	   the same gesture `app.css` gives a marked term of a given register, and
	   the reason is the same one that produced it there: several of these
	   tokens are chosen to be told apart from each other on a chart, not to be
	   read as 12px text on paper, and set as text they fall short of the
	   contrast a label has to clear. Ink carries the reading; the hue carries
	   the category. A filled chip is not used either: it would read as
	   something to press. */
	.speaker_position {
		font-weight: 600;
		color: var(--ink);
		padding-bottom: 0.15em;
		box-shadow: inset 0 -2px 0 var(--rule-strong);
	}

	.speaker_position[data-speaker_position='asserts'] {
		box-shadow: inset 0 -2px 0 var(--ink);
	}
	.speaker_position[data-speaker_position='reports_without_position'] {
		box-shadow: inset 0 -2px 0 var(--ink-2);
	}
	.speaker_position[data-speaker_position='rejects'] {
		box-shadow: inset 0 -2px 0 var(--ink);
	}
	.speaker_position[data-speaker_position='conditional'] {
		box-shadow: inset 0 -2px 0 var(--ink-3);
	}
	.speaker_position[data-speaker_position='no_position'] {
		box-shadow: inset 0 -2px 0 var(--rule-strong);
	}
	.speaker_position[data-speaker_position='unclear'],
	.speaker_position[data-speaker_position='not_applicable'] {
		box-shadow: inset 0 -2px 0 var(--ink-3);
	}

	.fn {
		color: var(--ink-3);
	}

	/* The referent list is three columns wide and one of them is a definition:
	   it is the one table on this page that cannot be made to fit a narrow
	   window. It scrolls inside its own box, and it is focusable so the scroll is
	   reachable from the keyboard — the same arrangement the reference-dates and
	   available-terms tables already use. */
	/* The experimental marking at the scale of one row: the warning token the
	   whole apparatus block carries, as a rule under the word rather than a
	   filled chip — a chip would read as something to press, and the line already
	   holds three labels that are not. */
	.contested {
		font-weight: 600;
		color: var(--ink);
		padding-bottom: 0.15em;
		box-shadow: inset 0 -2px 0 var(--state-warn);
	}

	/* The amber rule is the whole of the warning, and a forced-colour mode paints
	   no shadow: without this a contested reading reads as a settled one. The
	   line is redrawn as a border, which the reader's palette does colour. */
	@media (forced-colors: active) {
		.contested,
		.contested-table .reading.other {
			border-bottom: 2px solid CanvasText;
		}
	}

	/* Set like the model's evidence span below it, which is the other place a row
	   says something about its own labels rather than about the record. */
	.second-reading {
		margin: 0 0 var(--sp-3);
		padding-top: var(--sp-2);
		border-top: var(--hair) solid var(--rule);
		font-family: var(--sans);
		font-size: var(--step--1);
		color: var(--ink-2);
	}

	/* The warning token as the provenance square the page is marked with, not as
	   a bar down the edge and not as coloured words. */
	.second-reading .label {
		display: flex;
		align-items: center;
		gap: var(--sp-2);
		margin-bottom: var(--sp-1);
		color: var(--ink);
	}

	.second-reading .label::before {
		content: '';
		width: 0.625rem;
		height: 0.625rem;
		flex: none;
		background: var(--state-warn);
	}

	.second-reading .pair {
		display: block;
	}

	.second-reading .field {
		display: inline-block;
		min-width: 6rem;
		color: var(--ink-3);
	}

	.second-reading strong {
		color: var(--ink);
		font-weight: 600;
	}

	.second-reading .mine {
		color: var(--ink-3);
	}

	/* ---- the contested filter ---------------------------------------------- */

	.filter {
		display: flex;
		flex-wrap: wrap;
		align-items: baseline;
		gap: var(--sp-1) var(--sp-3);
		margin: 0 0 var(--sp-4);
		font-family: var(--sans);
		font-size: var(--step--1);
	}

	.filter label {
		display: inline-flex;
		align-items: center;
		gap: var(--sp-2);
		color: var(--ink);
		cursor: pointer;
	}

	.filter .quiet {
		flex-basis: 100%;
		max-width: none;
		margin: 0;
	}

	/* Present only on a run coded against annotation schema 3; a schema-2 run
	   answers none of these six and the list is empty rather than blank. */
	.schema-fields {
		display: grid;
		grid-template-columns: auto 1fr;
		gap: var(--sp-1) var(--sp-2);
		margin: 0 0 var(--sp-3);
		font-family: var(--sans);
		font-size: var(--step--1);
		color: var(--ink-2);
	}

	.schema-fields dt {
		color: var(--ink-3);
	}

	.schema-fields dd {
		margin: 0;
	}

	.schema-fields .prose {
		grid-column: 1 / -1;
	}

	.span {
		margin: 0 0 var(--sp-3);
		font-family: var(--sans);
		font-size: var(--step--1);
		color: var(--ink-2);
	}

	.span .label {
		display: block;
		margin-bottom: var(--sp-1);
	}

	.span em {
		color: var(--state-bad);
	}

	.actions {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--sp-4);
		margin: 0;
		font-family: var(--sans);
		font-size: var(--step--1);
	}

	/* A link that acts as a control, so it is built as one: an ink hairline at
	   the chip height, and never an accent border. */
	.button {
		display: inline-flex;
		align-items: center;
		gap: 0.4em;
		min-height: 2rem;
		padding: 0 var(--sp-3);
		border: var(--hair) solid var(--ink);
		color: var(--ink);
		text-decoration: none;
	}

	.button:hover {
		background: var(--paper-sunk);
		color: var(--ink);
	}

	.id {
		font-family: var(--mono);
		font-size: var(--step--2);
		color: var(--ink-3);
	}

	.ghost,
	.more {
		display: inline-flex;
		align-items: center;
		gap: 0.4em;
		background: var(--paper);
		border: var(--hair) solid var(--ink);
		padding: 0 var(--sp-3);
		min-height: 2rem;
		font-family: var(--sans);
		font-size: var(--step--1);
		color: var(--ink);
		cursor: pointer;
	}

	.ghost:hover,
	.more:hover {
		background: var(--paper-sunk);
	}

	.more {
		display: flex;
		margin: var(--sp-4) auto 0;
		padding: 0 var(--sp-5);
	}

	/* ---- the chronology of firsts ------------------------------------------ */

	/* Wide enough for its own content and no wider: the identifiers are long, and
	   a table squeezed into the column would set every label three words to a
	   line. The scroll region around it is where that width goes. */
	.chronology {
		width: auto;
		min-width: 100%;
	}

	.chronology th,
	.chronology td {
		padding: var(--sp-1) var(--sp-3) var(--sp-1) 0;
		vertical-align: baseline;
		border-bottom: var(--hair) solid var(--rule);
	}

	/* The same mark as in the quotations, set quietly: a speaker_position shouted once
	   under a blockquote is emphasis, and shouted on every row of a hundred is
	   noise. The rule under the word still carries the category. */
	.chronology .speaker_position {
		font-family: var(--sans);
		font-size: var(--step--2);
		font-weight: 400;
		color: var(--ink-2);
		white-space: nowrap;
	}

	.when {
		font-family: var(--sans);
		font-size: var(--step--2);
		font-variant-numeric: tabular-nums lining-nums;
		color: var(--ink-2);
		white-space: nowrap;
	}

	/* The same gesture the speaker_position carries: a rule under the word in the colour
	   its curve is drawn in, so the table and the figure name the same thing the
	   same way. Ink carries the reading; the hue carries the category. */
	.milestone {
		font-family: var(--sans);
		font-size: var(--step--2);
		color: var(--ink-2);
		white-space: nowrap;
		padding-bottom: 0.15em;
		box-shadow: inset 0 -2px 0 var(--rule-strong);
	}

	.milestone[data-milestone='asserts'] {
		box-shadow: inset 0 -2px 0 var(--reg-contentious);
	}

	.milestone[data-milestone='rejects'] {
		box-shadow: inset 0 -2px 0 var(--ink);
	}

	.milestone[data-milestone='mention'] {
		box-shadow: inset 0 -2px 0 var(--ink-3);
	}

	/* Inline rather than a flex row: a table cell that becomes a flex container
	   leaves the table's own layout, and the column stops lining up with its
	   heading. */
	.where {
		font-family: var(--sans);
		font-size: var(--step--2);
	}

	.where a + a {
		margin-left: var(--sp-3);
	}

	/* The identifier is a citation and is never broken across lines: a table that
	   wrapped it would set every row four lines tall to save a column the scroll
	   region is there to give it. */
	.where code {
		font-family: var(--mono);
		font-size: var(--step--2);
		white-space: nowrap;
	}

	/* ---- the contested passages -------------------------------------------- */

	/* Wide enough for its own content and no wider, as the chronology is: the
	   identifiers are long and three of the columns hold a stack of labels. */
	.contested-table {
		width: auto;
		min-width: 100%;
	}

	.contested-table th,
	.contested-table td {
		padding: var(--sp-2) var(--sp-3) var(--sp-2) 0;
		vertical-align: baseline;
		border-bottom: var(--hair) solid var(--rule);
	}

	/* One line per contested field, in the same order in all three columns, so
	   the row reads across: the field, what this run read, what the other did.
	   `max-content` rather than a full-width block, so the rule under a second
	   reading is as wide as the words it marks. */
	.contested-table .fields span {
		display: block;
		width: max-content;
		white-space: nowrap;
		font-size: var(--step--2);
		line-height: 1.7;
	}

	.contested-table .field {
		color: var(--ink-3);
	}

	.contested-table .reading {
		color: var(--ink-2);
	}

	/* The same warning token the marking on a quotation carries, so the column a
	   reader has to weigh against the published one is visibly the other one. */
	.contested-table .reading.other {
		color: var(--ink);
		padding-bottom: 0.15em;
		box-shadow: inset 0 -2px 0 var(--state-warn);
	}

	/* ---- the speaker_position profile ------------------------------------------------ */

	/* Seven positions, seven weights of ink: not a register, so no hue, and
	   `--blue` appears nowhere. One ramp from paper to ink, opaque so the zebra
	   stripe cannot show through, with rejection at full ink because it is the
	   band the figure is about. The names follow the codebook's identifiers
	   (`slug` turns `no_position` into `no-position`); a name that matches no
	   identifier is an undefined variable, and an undefined variable empties the
	   whole bar rather than one band. */
	.key,
	.positions {
		--position-rejects: var(--ink);
		--position-reports-without-position: color-mix(in oklab, var(--ink) 62%, var(--paper));
		--position-conditional: color-mix(in oklab, var(--ink) 40%, var(--paper));
		--position-asserts: color-mix(in oklab, var(--ink) 22%, var(--paper));
		--position-unclear: color-mix(in oklab, var(--ink) 11%, var(--paper));
		--position-not-applicable: color-mix(in oklab, var(--ink) 5%, var(--paper));
		--position-no-position: var(--paper);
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

	/* The site's key: a 0.625rem square before the words, drawn by the same ink
	   hairline as the bar it keys, so the empty `no position` square is still a
	   square. */
	.swatch i {
		width: 0.625rem;
		height: 0.625rem;
		background: var(--band);
		border: var(--hair) solid var(--ink);
		display: inline-block;
	}

	table {
		width: 100%;
		border-collapse: collapse;
		font-family: var(--sans);
		font-size: var(--step--1);
	}

	thead th {
		position: sticky;
		top: 0;
		background: var(--paper);
		z-index: 1;
	}

	tbody th {
		font-weight: 400;
		white-space: nowrap;
		font-size: var(--step--1);
		color: var(--ink);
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

	/* A row or a cell whose figure is present but must not be ordered or quoted:
	   a delegation under the minimum for a band, a per-class rate under its
	   support floor, a kappa withheld for a flat margin. Set back rather than
	   hidden — the counts behind them are facts, and only the rate is not. */
	tbody tr.withheld th[scope='row'],
	tbody tr.withheld td,
	td.num.withheld {
		color: var(--ink-3);
	}

	/* The prompt as it was sent, behind a hairline rather than on a panel: a
	   sunk ground here would read as a card, and the page has none. Its source is
	   wrapped by hand at about 93 characters, so a wider box alone changes
	   nothing: at label size those lines fill the eight columns it stands in.
	   Where the box is narrower the lines wrap, and it only ever scrolls down. */
	pre {
		margin: var(--sp-3) 0 0;
		padding: 0 0 0 var(--sp-3);
		max-height: max(28rem, 70vh);
		overflow: auto;
		border-left: var(--hair) solid var(--ink);
		font-family: var(--mono);
		font-size: var(--step--1);
		line-height: 1.5;
		white-space: pre-wrap;
		overflow-wrap: anywhere;
	}

	.prompt-block .data-table:first-child {
		margin-top: 0;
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
