<script lang="ts">
	/**
	 * The figures on this page, as a band of anchors that stays put.
	 *
	 * Declared by the page rather than collected from the figures at run time,
	 * so the list is in the prerendered HTML and a reader with scripts off, or a
	 * crawler, gets it too. The ids come from `figures.ts`, which is also what
	 * `Figure.svelte` derives its own `id` from.
	 *
	 * R14: it used to scroll away with everything else, which helped the reader
	 * who had not started and nobody else. It now sticks under the masthead and
	 * marks where the reader is, so the last figure of a view 2,000 lines long is
	 * one key away from the first. The mark is `aria-current="location"` — the
	 * token for a place within a set of places — set in weight and in a rule as
	 * well as in colour, because a reader who cannot see the colour is exactly
	 * the reader this control was added for.
	 *
	 * One row on every viewport, scrolling sideways where it does not fit rather
	 * than becoming a second thing on a narrow screen. A sidebar has no room at
	 * 375px and a disclosure would hide the position it exists to show; a running
	 * head is what a long printed work uses, and it costs one line of height.
	 */
	import ChevronLeft from '@lucide/svelte/icons/chevron-left';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import type { Snippet } from 'svelte';
	import { page } from '$app/state';
	import Icon from './Icon.svelte';
	import { figureId } from './figures';
	import type { FigureEntry } from './figures';
	import { currentFigure } from './contents';

	/** `tools`: one control the whole page answers to, kept in reach beside the list. */
	let { figures, tools }: { figures: FigureEntry[]; tools?: Snippet } = $props();

	let band = $state.raw<HTMLElement>();
	let strip = $state.raw<HTMLElement>();
	let current = $state<string | null>(null);
	let canLeft = $state(false);
	let canRight = $state(false);

	const ids = $derived(figures.map(figureId));

	function updateEdges() {
		if (!strip) {
			canLeft = false;
			canRight = false;
			return;
		}
		const max = strip.scrollWidth - strip.clientWidth;
		canLeft = strip.scrollLeft > 2;
		canRight = max - strip.scrollLeft > 2;
	}

	function nudge(direction: -1 | 1) {
		if (!strip) return;
		const behavior = window.matchMedia('(prefers-reduced-motion: reduce)').matches
			? 'auto'
			: 'smooth';
		const delta = Math.max(180, Math.round(strip.clientWidth * 0.55));
		strip.scrollBy({ left: direction * delta, behavior });
	}

	/**
	 * Where the marked entry has to be, and the band's own height, both read from
	 * the layout rather than assumed.
	 *
	 * The reading line is `scroll-padding-top` — by definition the place a jump
	 * to an anchor parks a figure, and therefore the only line on which the mark
	 * and the jump can agree. The band's own bottom edge stands in for it before
	 * the first measurement has told the stylesheet how tall the band is.
	 */
	function measure() {
		if (!band) return;
		const padding = Number.parseFloat(getComputedStyle(document.documentElement).scrollPaddingTop);
		const tops = ids
			.map((id) => ({ id, element: document.getElementById(id) }))
			.filter((entry) => entry.element)
			.map((entry) => ({
				id: entry.id,
				top: entry.element!.getBoundingClientRect().top + window.scrollY
			}));
		current = currentFigure(tops, {
			scrollY: window.scrollY,
			viewportHeight: window.innerHeight,
			documentHeight: document.documentElement.scrollHeight,
			obstructed: Number.isFinite(padding) ? padding : band.getBoundingClientRect().bottom
		});
		// What an anchor jump has to clear, published for `scroll-padding-top`:
		// two sticky bands, and only this one knows how tall the second is.
		document.documentElement.style.setProperty('--contents-h', `${band.offsetHeight}px`);
	}

	/**
	 * Keep the marked entry in view along the band's own axis, and only that
	 * axis. `scrollIntoView` would be shorter and would also be entitled to
	 * scroll the page, which is the one thing a reader who is scrolling must not
	 * have taken away from them.
	 */
	function follow() {
		if (!strip) return;
		const behavior = window.matchMedia('(prefers-reduced-motion: reduce)').matches
			? 'auto'
			: 'smooth';
		if (!current) {
			// Above the first figure nothing is marked. The strip goes back to its
			// start, or a reader returning to the top finds it on the last entries.
			strip.scrollTo({ left: 0, behavior });
			return;
		}
		const link = strip.querySelector<HTMLElement>(`[data-figure="${CSS.escape(current)}"]`);
		if (!link) return;
		// Measured against the strip's own box rather than through `offsetLeft`,
		// whose origin is the sticky `nav` — a positioned ancestor — and therefore
		// counts the band's padding and its label as part of the entry's position.
		// A little slack either side, so a marked entry flush against an edge does
		// not read as the end of the list.
		const peek = 16;
		const item = (link.parentElement ?? link).getBoundingClientRect();
		const box = strip.getBoundingClientRect();
		const before = item.left - box.left;
		const after = item.right - box.right;
		if (before >= 0 && after <= 0) return;
		const wanted = strip.scrollLeft + (before < 0 ? before - peek : after + peek);
		strip.scrollTo({
			// Clamped here rather than left to the browser: a smooth scroll asked
			// for a position past the end settles short of it, which leaves the
			// last entry — the one a reader is most often jumping to — half drawn.
			left: Math.max(0, Math.min(wanted, strip.scrollWidth - strip.clientWidth)),
			behavior
		});
	}

	$effect(() => {
		// Re-read on navigation as well: SvelteKit returns to the top of a new
		// page, and a mark left behind would point into the page before it.
		void page.url.pathname;
		let frame = 0;
		const update = () => {
			if (frame) return;
			// One measurement a frame. A scroll event fires far more often than
			// that, and each one reads the box of every figure on the page.
			frame = requestAnimationFrame(() => {
				frame = 0;
				measure();
			});
		};
		// The first one now rather than next frame: a page restored part-way down,
		// or opened in a tab that is not painting, would otherwise mark nothing.
		measure();
		window.addEventListener('scroll', update, { passive: true });
		window.addEventListener('resize', update);
		return () => {
			window.removeEventListener('scroll', update);
			window.removeEventListener('resize', update);
			if (frame) cancelAnimationFrame(frame);
			document.documentElement.style.removeProperty('--contents-h');
		};
	});

	/* After the mark has been drawn, not while it is being worked out: the marked
	   entry is set in a heavier weight and is therefore wider than it was a moment
	   ago, and a strip measured before that reflow scrolls a few pixels short. */
	$effect(() => {
		void current;
		follow();
	});

	$effect(() => {
		void figures;
		const el = strip;
		if (!el) return;
		updateEdges();
		const observer = new ResizeObserver(updateEdges);
		observer.observe(el);
		el.addEventListener('scroll', updateEdges, { passive: true });
		void document.fonts?.ready.then(updateEdges);
		return () => {
			observer.disconnect();
			el.removeEventListener('scroll', updateEdges);
		};
	});
</script>

<nav class="contents" aria-label="Figures on this page" bind:this={band}>
	<span class="label">On this page</span>
	<div class="strip-wrap">
		{#if canLeft}
			<button
				type="button"
				class="nudge prev"
				aria-label="Scroll figure list left"
				onclick={() => nudge(-1)}
			>
				<Icon icon={ChevronLeft} />
			</button>
		{/if}
		<ol
			bind:this={strip}
			class={{
				'fade-left': canLeft && !canRight,
				'fade-right': !canLeft && canRight,
				'fade-both': canLeft && canRight
			}}
		>
			{#each figures as figure (figureId(figure))}
				<li>
					<a
						href="#{figureId(figure)}"
						data-figure={figureId(figure)}
						title={figure.short ? figure.title : undefined}
						aria-current={figureId(figure) === current ? 'location' : undefined}
					>
						{figure.short ?? figure.title}
					</a>
				</li>
			{/each}
		</ol>
		{#if canRight}
			<button
				type="button"
				class="nudge next"
				aria-label="Scroll figure list right"
				onclick={() => nudge(1)}
			>
				<Icon icon={ChevronRight} />
			</button>
		{/if}
	</div>
	{#if tools}<div class="tools">{@render tools()}</div>{/if}
</nav>

<style>
	/* The band spans the gutter as well as the column, so the page passes under
	   it rather than beside it. */
	/* The running head: it names the plate the reader is inside, which is what
	   a programme prints at the top of every page. */
	.contents {
		position: sticky;
		top: var(--masthead-h);
		z-index: var(--z-contents);
		display: flex;
		align-items: center;
		gap: var(--sp-2) var(--sp-4);
		margin: 0 calc(-1 * var(--gutter)) var(--sp-4);
		padding: var(--sp-2) var(--gutter);
		background: var(--paper);
		border-top: var(--hair) solid var(--ink);
		border-bottom: var(--hair) solid var(--rule);
		font-family: var(--sans);
		font-size: var(--step--1);
	}

	.label {
		flex: none;
		font-size: var(--step--1);
		font-weight: 600;
		color: var(--ink);
	}

	.strip-wrap {
		position: relative;
		flex: 1 1 auto;
		min-width: 0;
		display: flex;
		align-items: center;
		gap: var(--sp-1);
	}

	.tools {
		flex: none;
		margin-inline-start: auto;
	}

	/* On a narrow screen the label took two fifths of the line and said what the
	   `nav`'s own accessible name already says. The entries get the width. */
	@media (max-width: 48rem) {
		.label {
			display: none;
		}
	}

	ol {
		flex: 1 1 auto;
		display: flex;
		flex-wrap: nowrap;
		gap: var(--sp-4);
		min-width: 0;
		margin: 0;
		padding: 0;
		overflow-x: auto;
		scrollbar-width: none;
		list-style: none;
		counter-reset: figure;
	}

	ol::-webkit-scrollbar {
		display: none;
	}

	ol.fade-right {
		mask-image: linear-gradient(to right, #000 calc(100% - 2rem), transparent);
	}

	ol.fade-left {
		mask-image: linear-gradient(to left, #000 calc(100% - 2rem), transparent);
	}

	ol.fade-both {
		mask-image: linear-gradient(
			to right,
			transparent,
			#000 2rem,
			#000 calc(100% - 2rem),
			transparent
		);
	}

	.nudge {
		flex: none;
		display: inline-flex;
		align-items: center;
		justify-content: center;
		width: 1.75rem;
		min-height: 1.75rem;
		padding: 0;
		background: var(--paper);
		border: var(--hair) solid var(--rule-strong);
		border-radius: 0;
		color: var(--ink);
		cursor: pointer;
	}

	.nudge:hover {
		background: var(--paper-sunk);
	}

	li {
		flex: none;
		counter-increment: figure;
		white-space: nowrap;
	}

	/* The plate number, as the plate prints it. */
	li::before {
		content: counter(figure) '\2002';
		font-variant-numeric: tabular-nums;
		font-weight: 600;
		color: var(--ink-3);
	}

	a {
		display: inline-block;
		color: var(--ink-2);
		text-decoration: none;
		padding: var(--sp-1) 0;
	}

	a:hover {
		color: var(--ink);
		text-decoration: underline;
	}

	/* Weight and a rule, not colour: the same idiom the masthead uses for the
	   section a reader is on. An inset shadow adds nothing to the line's height,
	   so the band does not change size as the mark moves. */
	a[aria-current='location'] {
		color: var(--ink);
		font-weight: 600;
		box-shadow: inset 0 -3px 0 var(--ink);
	}

	/* As in the masthead: the shadow is not painted in a forced-colour mode, so
	   the entry a reader is on says so with an underline that costs no height. */
	@media (forced-colors: active) {
		a[aria-current='location'] {
			text-decoration: underline;
			text-decoration-thickness: 3px;
			text-underline-offset: 0.4em;
		}
	}

	@media print {
		.tools,
		.nudge {
			display: none;
		}

		.contents {
			position: static;
			margin-inline: 0;
			padding-inline: 0;
		}

		ol {
			flex-wrap: wrap;
			overflow-x: visible;
			mask-image: none;
		}
	}
</style>
