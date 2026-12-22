<script lang="ts">
	/** The prompt as it was sent, and the controlled list that went with it. */
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import Icon from '#lib/Icon.svelte';
	import ScrollRegion from '#lib/ScrollRegion.svelte';
	import { count, termLabel } from '#lib/format.js';
	import type { Usage } from '#lib/types.js';
	import {
		instrumentOccurrences,
		instrumentReferents,
		instrumentVersion,
		referentNames
	} from '#lib/usage.js';

	let { data }: { data: Usage } = $props();

	const shortSha = $derived(`${data.model.prompt_sha256.slice(0, 12)}…`);
	const listVersion = $derived(instrumentVersion(data));
	const offered = $derived(instrumentReferents(data));
	const names = $derived(referentNames(data.referents));
	const referentLabel = (id: string) => names.get(id) ?? termLabel(id);
</script>

<section class="part prompt-block side-head">
	<div>
		<h2>Instructions and categories</h2>
		<p class="quiet">
			These are the instructions (the <em>prompt</em>) and category definitions every model was
			given. They document how the models were asked to classify passages. The version and content
			identifier let you distinguish this run from later revisions.
		</p>
	</div>
	<div>
		<details class="data-table">
			<summary>
				<Icon icon={ChevronRight} />Show the prompt <code>sha256:{shortSha}</code>
			</summary>
			<!-- svelte-ignore a11y_no_noninteractive_tabindex (It scrolls on its own, and a keyboard has to be able to scroll it.) -->
			<pre tabindex="0" role="region" aria-label="Prompt text">{data.prompt}</pre>
		</details>
		<details class="data-table referent-codebook">
			<summary>
				<Icon icon={ChevronRight} />Show the controlled referent list (version {listVersion},
				{count(offered.length)} identifiers)
			</summary>
			<ScrollRegion label="Controlled referent list">
				<table class="plain">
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
								<td class="number">{count(instrumentOccurrences(data, entry))}</td>
							</tr>
						{/each}
					</tbody>
				</table>
			</ScrollRegion>
		</details>
	</div>
</section>

<style>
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
</style>
