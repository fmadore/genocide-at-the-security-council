<script lang="ts">
	/**
	 * One passage's disputed fields: what the model on screen read, then each
	 * other reading with the models that share it.
	 */
	import type { ContestedField } from '#lib/usage.js';
	import { listOf } from '#lib/usage.js';

	let { fields, shown }: { fields: ContestedField[]; shown: string } = $props();

	/** Two models with the same reading are one reading, held by both. */
	const grouped = (field: ContestedField) => {
		const values = [...new Set(field.readings.map((reading) => reading.value))];
		return values.map((value) => ({
			value,
			models: listOf(
				field.readings.filter((reading) => reading.value === value).map((reading) => reading.model)
			)
		}));
	};
</script>

<dl class="readings">
	{#each fields as field (field.field)}
		<dt>{field.label}</dt>
		<dd>
			<span class="reading"><strong>{field.shown}</strong> <span class="by">{shown}</span></span>
			{#each grouped(field) as other (other.value)}
				<span class="reading">
					<strong class="other">{other.value}</strong> <span class="by">{other.models}</span>
				</span>
			{/each}
		</dd>
	{/each}
</dl>

<style>
	.readings {
		display: grid;
		grid-template-columns: minmax(6rem, auto) 1fr;
		gap: var(--sp-1) var(--sp-3);
		margin: 0;
		font-family: var(--sans);
		font-size: var(--step--1);
	}

	dt {
		color: var(--ink-3);
	}

	dd {
		display: flex;
		flex-wrap: wrap;
		gap: var(--sp-1) var(--sp-4);
		margin: 0;
	}

	strong {
		font-weight: 600;
		color: var(--ink);
	}

	/* The page's warning token under the reading that differs. */
	.other {
		padding-bottom: 0.15em;
		box-shadow: inset 0 -2px 0 var(--state-warn);
	}

	@media (forced-colors: active) {
		.other {
			border-bottom: 2px solid CanvasText;
		}
	}

	.by {
		color: var(--ink-3);
	}
</style>
