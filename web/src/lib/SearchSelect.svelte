<script lang="ts">
	import { tick } from 'svelte';
	let {
		label,
		options,
		value = $bindable(''),
		onchange = () => {}
	}: {
		label: string;
		options: { value: string; label: string }[];
		value?: string;
		onchange?: (value: string) => void;
	} = $props();
	const id = $props.id();
	let open = $state(false);
	let query = $state('');
	let active = $state(-1);
	let input: HTMLInputElement;
	const selectedLabel = $derived(options.find((option) => option.value === value)?.label ?? value);
	const matches = $derived(
		[{ value: '', label: 'All' }, ...options.filter((option) => option.value !== '')].filter(
			(option) =>
				`${option.label} ${option.value}`
					.toLocaleLowerCase()
					.includes(query.trim().toLocaleLowerCase())
		)
	);
	function choose(next: string) {
		value = next;
		onchange(next);
		open = false;
		query = '';
		active = -1;
	}
	function begin() {
		open = true;
		query = '';
		active = -1;
	}
	async function keyboard(event: KeyboardEvent) {
		if (event.key === 'Escape') {
			open = false;
			active = -1;
			return;
		}
		if (event.key === 'Enter' && open && active >= 0 && matches[active]) {
			event.preventDefault();
			choose(matches[active]!.value);
			return;
		}
		if (!['ArrowDown', 'ArrowUp'].includes(event.key)) return;
		event.preventDefault();
		if (!open) begin();
		active = Math.max(
			0,
			Math.min(matches.length - 1, active + (event.key === 'ArrowDown' ? 1 : -1))
		);
		await tick();
		document.getElementById(`${id}-${active}`)?.scrollIntoView({ block: 'nearest' });
	}
</script>

<div class="search-select">
	<label class="label" for={id}>{label}</label>
	<input
		bind:this={input}
		{id}
		role="combobox"
		aria-autocomplete="list"
		aria-expanded={open}
		aria-controls={`${id}-list`}
		aria-activedescendant={open && active >= 0 && matches[active] ? `${id}-${active}` : undefined}
		value={open ? query : selectedLabel}
		placeholder="All — type to search"
		onfocus={begin}
		onclick={() => {
			if (!open) begin();
		}}
		oninput={(event) => {
			query = event.currentTarget.value;
			open = true;
			active = -1;
		}}
		onkeydown={keyboard}
		onblur={() => {
			open = false;
			active = -1;
		}}
		autocomplete="off"
	/>
	{#if open}
		<!-- tabindex -1 on the list: a scrolling box is a Tab stop in Chrome, so
		     Tab from the input landed on the list, the blur below unmounted it and
		     focus fell to the body. The options are reached by the arrow keys. -->
		<div class="choices">
			<ul id={`${id}-list`} role="listbox" aria-label={label} tabindex="-1">
				{#each matches as option, index (option.value)}
					<li role="presentation">
						<button
							id={`${id}-${index}`}
							role="option"
							aria-selected={option.value === value}
							class={{ active: index === active }}
							type="button"
							tabindex="-1"
							onmousedown={(event) => event.preventDefault()}
							onclick={() => {
								choose(option.value);
								input.focus();
								open = false;
							}}
						>
							{option.label}
						</button>
					</li>
				{/each}
			</ul>
			{#if !matches.length}<p aria-hidden="true">No matching options.</p>{/if}
		</div>
	{/if}
	<!-- The live region is always in the document and only its words change: a
	     region inserted with its message already in it is one many screen readers
	     never announce. The plate above shows the same sentence to the eye. -->
	<p class="sr-only" role="status">{open && !matches.length ? 'No matching options.' : ''}</p>
</div>

<style>
	.search-select {
		position: relative;
		min-width: 0;
		font-family: var(--sans);
		font-size: var(--step--1);
	}
	/* The apparatus voice, from `app.css`: sentence case, 600, ink. The local
	   rule that set this in tracked capitals is gone. */
	label.label {
		margin-bottom: var(--sp-1);
	}
	input {
		width: 100%;
		min-width: 0;
	}
	/* A plate dropped over the page, not a card: hairline ink, square, no
	   shadow. The ink border is enough separation on paper. */
	.choices {
		position: absolute;
		z-index: 30;
		width: 100%;
		min-width: 12rem;
		max-width: calc(100vw - 2rem);
		background: var(--paper);
		border: var(--hair) solid var(--ink);
	}
	ul {
		list-style: none;
		margin: 0;
		padding: 0;
		max-height: 16rem;
		overflow-y: auto;
	}
	button {
		width: 100%;
		min-height: 2rem;
		text-align: left;
		padding: var(--sp-2) var(--sp-3);
		border: 0;
		/* Explicit rather than transparent, so a forced-colour mode and any
		   automated contrast check read the ground the text actually sits on. */
		background: var(--paper);
		white-space: normal;
		overflow-wrap: anywhere;
	}
	li:hover button {
		background: var(--paper-sunk);
	}
	/* The option the arrow keys are on: ink fill, paper text — the one active
	   state every control on the site uses. */
	button.active,
	li:hover button.active {
		background: var(--ink);
		color: var(--paper);
	}
	[aria-selected='true'] {
		font-weight: 700;
	}
	p {
		margin: 0;
		padding: var(--sp-2) var(--sp-3);
		font-size: var(--step--1);
		color: var(--ink-3);
	}
	.sr-only {
		position: absolute;
		width: 1px;
		height: 1px;
		padding: 0;
		overflow: hidden;
		clip-path: inset(50%);
		white-space: nowrap;
	}
</style>
