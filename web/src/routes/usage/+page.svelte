<script lang="ts">
	/**
	 * The experimental layer: which genocide a delegation meant, and what it was
	 * doing with the word.
	 *
	 * Every reading on this page is a model's, one model at a time, and the page
	 * says whose before it draws anything. This file holds what its parts share:
	 * the address, the run on screen and the two evidence files. Each figure and
	 * each section is a component in `#lib/usage/`, and `#lib/usage` decides what
	 * is drawn, what is withheld and what a file contains.
	 */
	import { untrack } from 'svelte';
	import CasesOverTime from '#lib/CasesOverTime.svelte';
	import Contents from '#lib/Contents.svelte';
	import PageMeta from '#lib/PageMeta.svelte';
	import VictimFigures from '#lib/VictimFigures.svelte';
	import ContestedPlate from '#lib/usage/ContestedPlate.svelte';
	import DiffusionPlate from '#lib/usage/DiffusionPlate.svelte';
	import Evidence from '#lib/usage/Evidence.svelte';
	import HumanReference from '#lib/usage/HumanReference.svelte';
	import Instructions from '#lib/usage/Instructions.svelte';
	import MatrixPlate from '#lib/usage/MatrixPlate.svelte';
	import ModelAgreement from '#lib/usage/ModelAgreement.svelte';
	import ModelSwitch from '#lib/usage/ModelSwitch.svelte';
	import PositionsPlate from '#lib/usage/PositionsPlate.svelte';
	import RunDetails from '#lib/usage/RunDetails.svelte';
	import Status from '#lib/usage/Status.svelte';
	import '#lib/usage/usage.css';
	import { kwic, usage, usageOccurrences } from '#lib/data.js';
	import { shortCountry } from '#lib/format.js';
	import { Resource } from '#lib/resource.svelte.js';
	import { PAGE_METADATA } from '#lib/seo.js';
	import type { KwicFile, Usage, UsageOccurrences } from '#lib/types.js';
	import { urlState } from '#lib/url-state.svelte.js';
	import {
		USAGE_DEFAULTS,
		USAGE_TERM,
		readUsageState,
		runStatus,
		selectUsage,
		unpublishedRun,
		usageParams
	} from '#lib/usage.js';
	import type { UsageState } from '#lib/usage.js';
	import type { PageData } from './$types';

	let { data }: { data: PageData } = $props();

	let view = $state<UsageState>({ ...USAGE_DEFAULTS });
	let unknown = $state('');

	/** Keep the URL in step, so any reading of this page is citable, its model included. */
	urlState({
		read: (params) => {
			view = readUsageState(params, data.usage);
			unknown = unpublishedRun(params, data.usage.runs);
		},
		write: () => usageParams(view)
	});

	/* ---- the run on screen --------------------------------------------------
	   The default run comes with the page; another is fetched when it is chosen.
	   The figures keep the run they have until the new one is in hand, so
	   `artefact.model` always names the run that is drawn, and `view.run` the
	   one that was asked for. */
	const other = new Resource<Usage>();
	let chosen = $state.raw<Usage | null>(null);
	const artefact = $derived(chosen ?? data.usage);

	$effect(() => {
		const run = view.run;
		untrack(() => {
			if (!run) {
				other.reset();
				chosen = null;
			} else if (chosen?.model.run_id !== run) {
				void other
					.load(() => usage(undefined, run))
					.then((loaded) => {
						if (loaded) chosen = loaded;
					});
			}
		});
	});

	function retryRun() {
		void other.retry().then((loaded) => {
			if (loaded) chosen = loaded;
		});
	}

	function pickRun(run: string) {
		view.run = run;
		unknown = '';
	}

	/* ---- the evidence, fetched when it is first needed ----------------------
	   The labels of one run and the concordance they are read back to are 15 MB
	   together, so they wait until a reader opens a cell or comes near the list
	   of contested passages (`lib/reached.ts`). */
	const evidence = new Resource<[UsageOccurrences, KwicFile]>();
	const occurrences = $derived(evidence.value?.[0].occurrences ?? null);
	const lines = $derived(evidence.value?.[1].lines ?? []);
	let near = $state(false);
	const wanted = $derived(near || Boolean(view.actor || view.referent));
	const runReady = $derived(
		!view.run || chosen?.model.run_id === view.run || Boolean(other.failure)
	);
	const evidenceRun = $derived(chosen ? chosen.model.run_id : '');
	let asked: string | null = null;

	$effect(() => {
		if (!wanted || !runReady || asked === evidenceRun) return;
		const run = (asked = evidenceRun);
		untrack(() => {
			void evidence.load(
				() => Promise.all([usageOccurrences(undefined, run), kwic(USAGE_TERM)]),
				// One run's labels must not stand under another's name.
				{ clear: true }
			);
		});
	});

	const files = $derived({
		occurrences,
		lines,
		failure: evidence.failure,
		onretry: () => void evidence.retry()
	});

	/* Partial, unvalidated, awaiting human checking — whatever the payload says of
	   the run, printed under the title of every file this page hands out. */
	const status = $derived(runStatus(artefact));
	const compared = $derived(artefact.agreement.state === 'computed');

	function pick(actor: string, referent: string) {
		view = actor || referent ? selectUsage(view, actor, referent) : { ...view, actor, referent };
	}
</script>

<PageMeta meta={PAGE_METADATA['/usage/']} />

<article class="usage">
	<header class="lede">
		<h1>What the word was doing</h1>
		<p class="standfirst">
			Examine which events or concepts speakers associate with <em>genocide</em> and whether they
			assert, reject or report a claim.
			{#if artefact.model.occurrences_annotated > 0}
				Every table here counts labels written by a language model. You can change the model, and
				open the quotations to judge them in context.
			{:else}
				No model labels are available in this release, so the figures below are empty. Word counts
				and source speeches remain available elsewhere.
			{/if}
		</p>
	</header>

	<Status
		data={artefact}
		run={view.run}
		onpick={pickRun}
		loading={other.loading}
		failure={other.failure}
		onretry={retryRun}
		{unknown}
	/>

	<Contents
		figures={[
			{ title: 'Which genocide each delegation means', short: 'Delegation × case' },
			{ title: 'When each delegation first said it', short: 'First mentions' },
			{ title: 'Cases over time' },
			{ title: 'Who rejects the word', short: 'Rejections' },
			{ title: 'Who is named as the victim', short: 'Victims by decade' },
			{ title: 'Naming a people, or not', short: 'Naming share' },
			{ title: 'Which delegations name which people', short: 'Victims by actor' },
			...(compared
				? [
						{ title: 'The contested passages', short: 'Contested' },
						{ title: 'How the models compare', id: 'model-agreement' }
					]
				: [])
		]}
	>
		{#snippet tools()}
			<ModelSwitch runs={artefact.runs} run={view.run} onpick={pickRun} label="Labels by" compact />
		{/snippet}
	</Contents>

	<MatrixPlate
		data={artefact}
		{status}
		state={view}
		bind:unit={view.unit}
		bind:sort={view.sort}
		bind:columns={view.columns}
		onpick={pick}
	/>

	<!-- The evidence, under the figure that sent the reader to it. -->
	<Evidence
		data={artefact}
		actor={view.actor}
		referent={view.referent}
		bind:contested={view.contested}
		{...files}
	/>

	<DiffusionPlate
		data={artefact}
		{status}
		state={view}
		{lines}
		onreferent={(referent) => (view.referent = referent)}
	/>

	<CasesOverTime data={artefact} {status} run={view.run} />

	<PositionsPlate data={artefact} {status} />

	<VictimFigures data={artefact} {status} name={shortCountry} />

	{#if compared}
		<ContestedPlate data={artefact} {status} {...files} onnear={() => (near = true)} />
	{/if}

	<ModelAgreement data={artefact} />
	<HumanReference data={artefact} />
	<RunDetails data={artefact} />
	<Instructions data={artefact} />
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
</style>
