<script lang="ts">
	/**
	 * Whose labels are on screen: one button per published model.
	 *
	 * The page keeps the choice in its address. `compact` is the same control as
	 * a list, for a line with room for one word.
	 */
	import type { UsageRun } from '#lib/types.js';

	interface Props {
		runs: readonly UsageRun[];
		/** The chosen run, or `''` for the default. */
		run: string;
		onpick: (run: string) => void;
		label?: string;
		compact?: boolean;
	}

	let { runs, run, onpick, label = 'Show the labels of', compact = false }: Props = $props();

	const id = $props.id();
	const valueOf = (entry: UsageRun) => (entry.default ? '' : entry.run_id);
</script>

{#if runs.length > 1}
	{#if compact}
		<label class="compact">
			<span>{label}</span>
			<select value={run} onchange={(event) => onpick(event.currentTarget.value)}>
				{#each runs as entry (entry.run_id)}
					<option value={valueOf(entry)}>{entry.label}</option>
				{/each}
			</select>
		</label>
	{:else}
		<div class="switch">
			<span class="label" {id}>{label}</span>
			<div class="segmented" role="group" aria-labelledby={id}>
				{#each runs as entry (entry.run_id)}
					<button
						type="button"
						aria-pressed={run === valueOf(entry)}
						onclick={() => onpick(valueOf(entry))}
					>
						{entry.label}
					</button>
				{/each}
			</div>
		</div>
	{/if}
{/if}

<style>
	.switch {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--sp-2) var(--sp-3);
	}

	.switch .label {
		display: inline;
	}

	.compact {
		display: inline-flex;
		align-items: center;
		gap: var(--sp-2);
		font-family: var(--sans);
		font-size: var(--step--1);
		color: var(--ink-2);
		white-space: nowrap;
	}

	/* On a phone the words would take the width of the list beside them. The
	   name stays for a screen reader. */
	@media (max-width: 48rem) {
		.compact span {
			position: absolute;
			width: 1px;
			height: 1px;
			overflow: hidden;
			clip-path: inset(50%);
		}

		.compact select {
			max-width: 9.5rem;
		}
	}
</style>
