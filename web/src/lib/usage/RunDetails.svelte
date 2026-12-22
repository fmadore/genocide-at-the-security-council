<script lang="ts">
	/** How the run on screen was made: enough to run it again, or to know that nobody can. */
	import { count, decimal } from '#lib/format.js';
	import type { Usage } from '#lib/types.js';

	let { data }: { data: Usage } = $props();

	const model = $derived(data.model);
	const runtime = $derived(model.runtime);
</script>

<section class="part side-head" id="run-details" aria-labelledby="run-details-heading">
	<div>
		<h2 id="run-details-heading">How this run was made</h2>
		<p class="quiet">
			The settings behind the labels of {model.label}, the model shown on this page.
			{#if model.hosted}
				The model was asked through its maker's service, which does not say which version of the
				model answered. The labels are kept, but asking again could give different ones.
			{:else}
				The model ran on the project's own hardware, from a fixed copy of its weights.
			{/if}
		</p>
	</div>
	<dl>
		<div>
			<dt>Model</dt>
			<dd>
				<code>{model.id}</code>
				{#if runtime?.model_revision}
					&middot; revision <code>{runtime.model_revision.slice(0, 12)}</code>
				{/if}
			</dd>
		</div>
		{#if runtime}
			<div>
				<dt>Served by</dt>
				<dd>
					{#if runtime.hardware && runtime.vllm_version}
						vLLM {runtime.vllm_version} on {runtime.hardware.gpu_count} &times; {runtime.hardware
							.gpu_model}
					{:else}
						<code>{runtime.api_base ?? runtime.environments.server}</code>, a hosted service with no
						fixed version
					{/if}
				</dd>
			</div>
			<div>
				<dt>Sampling</dt>
				<dd>
					Temperature {decimal(runtime.sampling.temperature)}, top-p {decimal(
						runtime.sampling.top_p
					)}
				</dd>
			</div>
		{/if}
		<div>
			<dt>Reasoning setting</dt>
			<dd>{model.reasoning_effort}</dd>
		</div>
		<div>
			<dt>Run</dt>
			<dd><code>{model.run_id}</code> &middot; {model.run_date}</dd>
		</div>
		<div>
			<dt>Prompt</dt>
			<dd>
				v{model.prompt_version} &middot;
				<code title={model.prompt_sha256}>sha256:{model.prompt_sha256.slice(0, 12)}…</code>
			</dd>
		</div>
		<div>
			<dt>Coverage</dt>
			<dd>
				{count(model.occurrences_annotated)} of {count(model.occurrences_total)} mentions, in {count(
					model.requests
				)} requests
			</dd>
		</div>
		<div>
			<dt>Uncertain labels</dt>
			<dd>
				{count(model.abstention.verdict_uncertain)} on validity &middot; {count(
					model.abstention.referent_unclear
				)} on the case &middot; {count(model.abstention.position_unclear)} on the position
			</dd>
		</div>
		<div>
			<dt>Left out of every count</dt>
			<dd>
				{count(model.evidence_invalid)} mentions whose quotation was not found in the speech
				{#if model.parse_failures}
					&middot; {count(model.parse_failures)} answers that could not be read
				{/if}
				{#if model.truncation_count}
					&middot; {count(model.truncation_count)} answers cut short
				{/if}
			</dd>
		</div>
	</dl>
</section>

<style>
	dl {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(14rem, 1fr));
		align-content: start;
		gap: var(--sp-3) var(--sp-5);
		margin: 0;
		font-family: var(--sans);
		font-size: var(--step--1);
	}

	dt {
		font-weight: 600;
		color: var(--ink);
	}

	dd {
		margin: 0;
		color: var(--ink-2);
	}

	code {
		font-family: var(--mono);
		font-size: var(--step--2);
		color: var(--ink);
		overflow-wrap: anywhere;
	}
</style>
