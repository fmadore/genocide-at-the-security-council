<script lang="ts">
	/** Agreement between two readings of the same occurrences, field by field. */
	import ScrollRegion from '#lib/ScrollRegion.svelte';
	import { count } from '#lib/format.js';
	import type { FieldAgreement } from '#lib/usage.js';

	let { fields, label }: { fields: FieldAgreement[]; label: string } = $props();
</script>

<ScrollRegion {label}>
	<table class="plain">
		<caption class="sr-only">{label}</caption>
		<thead>
			<tr>
				<th scope="col">Field</th>
				<th scope="col" class="num">Compared</th>
				<th scope="col" class="num">Agreement</th>
				<th scope="col" class="num">Kappa</th>
				<th scope="col" class="num">PABAK</th>
				<th scope="col" class="num">Read differently</th>
			</tr>
		</thead>
		<tbody>
			{#each fields as row (row.field)}
				<tr>
					<th scope="row">{row.label}</th>
					<td class="num">{count(row.n)}</td>
					<td class="num">{row.observedText}</td>
					<td class={['num', { withheld: row.kappaWithheld }]}>{row.kappaText}</td>
					<td class="num">{row.pabakText}</td>
					<td class="num">{count(row.contested)}</td>
				</tr>
			{/each}
		</tbody>
	</table>
</ScrollRegion>
