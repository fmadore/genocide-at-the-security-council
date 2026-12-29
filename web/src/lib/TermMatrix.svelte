<script lang="ts">
	/**
	 * The lexicon's co-occurrence as a register-ordered matrix. One cell per
	 * pair, the same position on every load; shaded by normalised PMI, hatched
	 * where too few speeches share the pair to say anything, crossed where the
	 * pair is written into the lexicon and so is not a finding.
	 *
	 * Clicking any square locks its row and column crosshair, highlights both
	 * labels and opens a compact pair summary below the grid. Hover previews the
	 * crosshair when nothing is locked. The matrix is one tab stop with arrow-key
	 * navigation so keyboard users can traverse cells without passing hundreds of
	 * stops.
	 */
	import { REGISTER_ORDER, colours, registerColour, sequential, tone } from './theme';
	import {
		MATRIX_NAV_KEYS,
		cellHighlight,
		matrixCells,
		orderTerms,
		stepCell,
		toggleSelection
	} from './matrix';
	import type { MatrixCell, MatrixSelection, MatrixTerm } from './matrix';
	import { count, decimal, termLabel } from './format';
	import type { Edge, Network } from './types';

	interface Props {
		terms: MatrixTerm[];
		edges: Edge[];
		suppressed: Network['suppressed_nested_edges'];
		minimum: number;
		href: (term: string) => string;
		description: string;
	}

	let { terms, edges, suppressed, minimum, href, description }: Props = $props();

	let element = $state<SVGSVGElement | null>(null);
	export function svg(): SVGSVGElement | null {
		return element;
	}

	const CELL = 24;
	const LABEL = 150;
	const TOP = 120;
	/* The column heads lean right at 60°, so the last one runs past the grid's
	   edge by half its length: 8 units of margin cut "mass killing" to "mass
	   killi". 72 holds a 13-character head at 11px. */
	const RIGHT = 72;
	/* The key under the grid: a row of ramp swatches and a row of refusals. */
	const KEY = 64;
	const STOPS = 10;
	const SWATCH = 16;

	const ordered = $derived(orderTerms(terms, REGISTER_ORDER));
	const cells = $derived(matrixCells(ordered, edges, suppressed));
	const size = $derived(ordered.length * CELL);
	const width = $derived(LABEL + size + RIGHT);
	const height = $derived(TOP + size + 8 + KEY);
	const keyTop = $derived(TOP + size + 20);
	const refusals = $derived(keyTop + 36);
	const index = $derived(new Map(ordered.map((term, i) => [term.name, i])));
	const cellMap = $derived(new Map(cells.map((cell) => [`${cell.row}\0${cell.col}`, cell])));
	const ramp = $derived(sequential($colours));
	const registerOf = $derived(new Map(ordered.map((term) => [term.name, term.register])));

	let selected = $state<MatrixSelection | null>(null);
	let hovered = $state<MatrixSelection | null>(null);
	let wanted = $state({ row: 0, col: 0 });

	/** Keeps a locked selection alive across period changes when both terms remain present. */
	const selectedCell = $derived(
		selected ? (cellMap.get(`${selected.row}\0${selected.col}`) ?? null) : null
	);
	const lockedSelection = $derived(
		selectedCell ? { row: selectedCell.row, col: selectedCell.col } : null
	);
	const active = $derived<MatrixSelection | null>(lockedSelection ?? hovered);
	const activeRow = $derived(active ? (index.get(active.row) ?? null) : null);
	const activeCol = $derived(active ? (index.get(active.col) ?? null) : null);

	const focusAt = $derived({
		row: Math.min(Math.max(wanted.row, 0), Math.max(0, ordered.length - 1)),
		col: Math.min(Math.max(wanted.col, 0), Math.max(0, ordered.length - 1))
	});

	/* One pattern per instance, so two matrices on one page do not share an id. */
	// `$props.id()`, not a random string: the server and the browser must agree
	// on the id, or hydration finds a pattern the cells no longer point at.
	const uid = $props.id();
	const hatchId = `hatch-${uid}`;

	const explain = (cell: MatrixCell) => {
		const pair = `${termLabel(cell.row)} & ${termLabel(cell.col)}`;
		switch (cell.state) {
			case 'self':
				return `${termLabel(cell.row)}: ${count(cell.speeches ?? 0)} speeches`;
			case 'drawn':
			case 'negative':
				return `${pair}: nPMI ${decimal(cell.npmi ?? 0)}, ${count(cell.speeches ?? 0)} speeches use both`;
			case 'below':
				return `${pair}: fewer than ${count(minimum)} speeches use both`;
			case 'definitional':
				return `${pair}: not drawn (${cell.reason})`;
		}
	};

	const fill = (cell: MatrixCell) => {
		switch (cell.state) {
			case 'drawn':
				return ramp(tone(cell.npmi ?? 0));
			case 'below':
				return `url(#${hatchId})`;
			case 'self':
				return registerColour(registerOf.get(cell.row) ?? '', $colours);
			default:
				return $colours.paper;
		}
	};

	function pick(cell: MatrixCell, row: number, col: number) {
		wanted = { row, col };
		selected = toggleSelection(lockedSelection, cell.row, cell.col);
	}

	function clear() {
		selected = null;
	}

	function onCellKey(event: KeyboardEvent, cell: MatrixCell, row: number, col: number) {
		if (event.key === 'Enter' || event.key === ' ') {
			event.preventDefault();
			pick(cell, row, col);
			return;
		}
		if (event.key === 'Escape') {
			if (lockedSelection) {
				event.preventDefault();
				clear();
			}
			return;
		}
		if (!MATRIX_NAV_KEYS.has(event.key)) return;
		event.preventDefault();
		const next = stepCell(ordered.length, row, col, event.key);
		if (!next) return;
		wanted = next;
		element
			?.querySelector<SVGGElement>(`g.cell[data-row='${next.row}'][data-col='${next.col}']`)
			?.focus();
	}
</script>

<!-- A square grid cannot reflow, so it is never drawn smaller than its own
     cells: below that width the plate scrolls sideways instead of shrinking
     the matrix to 0.4 of itself, which set its terms at under 5px on a phone
     and left 56 links 8px tall. Every term inside is a link, and the cells
     share one roving tab stop. -->
<div class="frame">
	<svg
		bind:this={element}
		viewBox="0 0 {width} {height}"
		width="100%"
		style:min-width="{width}px"
		role="group"
		aria-label={description}
		style:font-family="var(--sans)"
		class="matrix"
		onmouseleave={() => (hovered = null)}
	>
		<defs>
			<pattern
				id={hatchId}
				width="6"
				height="6"
				patternUnits="userSpaceOnUse"
				patternTransform="rotate(45)"
			>
				<!-- The calendar's hatch: the soft rule at a wide pitch, so a pair
				     with too few speeches stays quieter than any drawn cell. -->
				<line x1="0" y1="0" x2="0" y2="6" stroke={$colours.ruleSoft} stroke-width="1" />
			</pattern>
		</defs>

		<!-- Row and column labels. Matching terms turn bold and carry a small
		     accent indicator beside the grid edge so the selected pair reads at a
		     glance without eye-tracing across the matrix. -->
		{#each ordered as term, i (term.name)}
			{const isRowActive = $derived(active?.row === term.name)}
			{const isColActive = $derived(active?.col === term.name)}
			<a href={href(term.name)} class={{ active: isRowActive }}>
				{#if isRowActive}
					<rect
						x={LABEL - 5}
						y={TOP + i * CELL + CELL / 2 - 2.5}
						width="3"
						height="5"
						fill={$colours.accent}
					/>
				{/if}
				<text
					x={LABEL - 8}
					y={TOP + i * CELL + CELL / 2 + 4}
					text-anchor="end"
					font-size="11"
					font-weight={isRowActive ? 700 : 400}
					text-decoration={isRowActive ? 'underline' : undefined}
					fill={registerColour(term.register, $colours)}
				>
					{termLabel(term.name)}
				</text>
			</a>
			<a href={href(term.name)} class={{ active: isColActive }}>
				{#if isColActive}
					<rect
						x={LABEL + i * CELL + CELL / 2 - 2.5}
						y={TOP - 5}
						width="5"
						height="3"
						fill={$colours.accent}
					/>
				{/if}
				<text
					transform="rotate(-60 {LABEL + i * CELL + CELL / 2} {TOP - 8})"
					x={LABEL + i * CELL + CELL / 2}
					y={TOP - 8}
					font-size="11"
					font-weight={isColActive ? 700 : 400}
					text-decoration={isColActive ? 'underline' : undefined}
					fill={registerColour(term.register, $colours)}
				>
					{termLabel(term.name)}
				</text>
			</a>
		{/each}

		<!-- Cells. Off-crosshair cells soften gently while an active pair is shown;
		     the selected cell and its symmetric mirror are framed on top below so
		     neighbouring strokes never clip them. -->
		{#each cells as cell (cell.row + ' ' + cell.col)}
			{const r = $derived(index.get(cell.row) ?? 0)}
			{const c = $derived(index.get(cell.col) ?? 0)}
			{const cx = $derived(LABEL + c * CELL)}
			{const cy = $derived(TOP + r * CELL)}
			{const relation = $derived(cellHighlight(cell, active))}
			{const isSelected = $derived(
				lockedSelection !== null &&
					lockedSelection.row === cell.row &&
					lockedSelection.col === cell.col
			)}
			{const dimmed = $derived(relation === 'dim')}
			<g
				class={['cell', { selected: isSelected }]}
				role="button"
				tabindex={focusAt.row === r && focusAt.col === c ? 0 : -1}
				aria-pressed={isSelected}
				aria-label={explain(cell)}
				data-row={r}
				data-col={c}
				opacity={dimmed ? (lockedSelection ? 0.42 : 0.78) : 1}
				onclick={() => pick(cell, r, c)}
				onkeydown={(event) => onCellKey(event, cell, r, c)}
				onmouseenter={() => (hovered = { row: cell.row, col: cell.col })}
				onmouseleave={() => {
					if (hovered?.row === cell.row && hovered?.col === cell.col) hovered = null;
				}}
			>
				<title>{explain(cell)}</title>
				<rect
					x={cx + 0.5}
					y={cy + 0.5}
					width={CELL - 1}
					height={CELL - 1}
					fill={fill(cell)}
					fill-opacity={cell.state === 'self' ? 0.35 : 1}
					stroke={$colours.ruleSoft}
					stroke-width="0.5"
				/>
				{#if cell.state === 'definitional' || cell.state === 'negative'}
					<text
						x={cx + CELL / 2}
						y={cy + CELL / 2 + 4}
						text-anchor="middle"
						font-size="12"
						fill={$colours.inkFaint}
						aria-hidden="true"
					>
						{cell.state === 'definitional' ? 'x' : '-'}
					</text>
				{/if}
			</g>
		{/each}

		<!-- Crosshair bands and selected-cell outlines, painted above cells with
		     pointer-events disabled so clicks always land on the squares beneath. -->
		{#if activeRow !== null && activeCol !== null}
			<g pointer-events="none" class="crosshair">
				<rect
					x={LABEL}
					y={TOP + activeRow * CELL}
					width={size}
					height={CELL}
					fill={$colours.accent}
					fill-opacity={lockedSelection ? 0.06 : 0.04}
					stroke={$colours.accent}
					stroke-opacity={lockedSelection ? 0.45 : 0.28}
					stroke-width="1"
				/>
				<rect
					x={LABEL + activeCol * CELL}
					y={TOP}
					width={CELL}
					height={size}
					fill={$colours.accent}
					fill-opacity={lockedSelection ? 0.06 : 0.04}
					stroke={$colours.accent}
					stroke-opacity={lockedSelection ? 0.45 : 0.28}
					stroke-width="1"
				/>
				{#if activeRow !== activeCol}
					<!-- Symmetric mirror cell across the diagonal -->
					<rect
						x={LABEL + activeRow * CELL + 1}
						y={TOP + activeCol * CELL + 1}
						width={CELL - 2}
						height={CELL - 2}
						fill="none"
						stroke={$colours.accent}
						stroke-opacity={lockedSelection ? 0.75 : 0.45}
						stroke-width="1.25"
						stroke-dasharray="3 2"
					/>
				{/if}
				<!-- Primary active cell: paper inner hairline + accent outer frame so
				     it holds contrast on both light paper and full-ink cells. -->
				<rect
					x={LABEL + activeCol * CELL + 2}
					y={TOP + activeRow * CELL + 2}
					width={CELL - 4}
					height={CELL - 4}
					fill="none"
					stroke={$colours.paper}
					stroke-width="1"
				/>
				<rect
					x={LABEL + activeCol * CELL + 0.75}
					y={TOP + activeRow * CELL + 0.75}
					width={CELL - 1.5}
					height={CELL - 1.5}
					fill="none"
					stroke={$colours.accent}
					stroke-width={lockedSelection ? 2 : 1.5}
				/>
			</g>
		{/if}

		<!-- The key, inside the picture so a downloaded file still says what its
		     shades mean, drawn the way the calendar's is: swatches at even steps of
		     the *value*, so it stays a correct lookup table under the square-root
		     placement. It reads the same in both themes because it is the ramp. -->
		{#each Array.from({ length: STOPS }, (_, i) => i) as stop (stop)}
			<rect
				x={LABEL + stop * SWATCH}
				y={keyTop}
				width={SWATCH}
				height="10"
				fill={ramp(tone((stop + 0.5) / STOPS))}
				stroke={$colours.ruleSoft}
				stroke-width="0.5"
			/>
		{/each}
		<text x={LABEL} y={keyTop + 23} font-size="11" fill={$colours.inkFaint}>0</text>
		<text
			x={LABEL + STOPS * SWATCH}
			y={keyTop + 23}
			text-anchor="end"
			font-size="11"
			fill={$colours.inkFaint}
		>
			1
		</text>
		<text x={LABEL + STOPS * SWATCH + 14} y={keyTop + 9} font-size="12" fill={$colours.inkFaint}>
			association (nPMI)
		</text>
		<rect
			x={LABEL}
			y={refusals}
			width={SWATCH}
			height="10"
			fill="url(#{hatchId})"
			stroke={$colours.ruleSoft}
			stroke-width="0.5"
		/>
		<text x={LABEL + SWATCH + 6} y={refusals + 9} font-size="12" fill={$colours.inkFaint}>
			fewer than {count(minimum)} speeches use both
		</text>
		<text
			x={LABEL + 250 + SWATCH / 2}
			y={refusals + 10}
			text-anchor="middle"
			font-size="12"
			fill={$colours.inkFaint}
		>
			x
		</text>
		<text x={LABEL + 250 + SWATCH + 6} y={refusals + 9} font-size="12" fill={$colours.inkFaint}>
			patterns overlap, not drawn
		</text>
		<text
			x={LABEL + 450 + SWATCH / 2}
			y={refusals + 10}
			text-anchor="middle"
			font-size="12"
			fill={$colours.inkFaint}
		>
			-
		</text>
		<text x={LABEL + 450 + SWATCH + 6} y={refusals + 9} font-size="12" fill={$colours.inkFaint}>
			below chance
		</text>
	</svg>
</div>

<div class="readout" aria-live="polite">
	{#if selectedCell}
		<div class="selection">
			<div class="selection-body">
				<strong class="pair">
					{#if selectedCell.state === 'self'}
						{termLabel(selectedCell.row)}
					{:else}
						{termLabel(selectedCell.row)} &amp; {termLabel(selectedCell.col)}
					{/if}
				</strong>
				<span class="detail">
					{#if selectedCell.state === 'self'}
						{count(selectedCell.speeches ?? 0)} speeches use this term.
					{:else if selectedCell.state === 'drawn'}
						nPMI {decimal(selectedCell.npmi ?? 0)} &middot; {count(selectedCell.speeches ?? 0)} shared
						speeches.
					{:else if selectedCell.state === 'negative'}
						nPMI {decimal(selectedCell.npmi ?? 0)} &middot; {count(selectedCell.speeches ?? 0)} shared
						speeches (below chance).
					{:else if selectedCell.state === 'below'}
						Fewer than {count(minimum)} shared speeches; not shaded.
					{:else}
						Overlapping search patterns ({selectedCell.reason}); not drawn.
					{/if}
				</span>
				<span class="links">
					<a href={href(selectedCell.row)}>
						Read <em>{termLabel(selectedCell.row)}</em> in concordance
					</a>
					{#if selectedCell.row !== selectedCell.col}
						<a href={href(selectedCell.col)}>
							Read <em>{termLabel(selectedCell.col)}</em> in concordance
						</a>
					{/if}
				</span>
			</div>
			<button type="button" class="ghost clear" onclick={clear}>Clear</button>
		</div>
	{:else}
		<p class="hint">
			Select a square to highlight its row and column and inspect the pair. Use arrow keys to move
			inside the grid.
		</p>
	{/if}
</div>

<style>
	.frame {
		overflow-x: auto;
	}

	.matrix {
		display: block;
		max-width: 100%;
		height: auto;
	}

	.matrix a:hover text,
	.matrix a:focus-visible text {
		text-decoration: underline;
	}

	.cell {
		cursor: pointer;
	}

	.cell:hover rect {
		stroke: var(--blue);
		stroke-width: 1;
	}

	.cell:focus-visible {
		outline: 2px solid var(--blue-flag);
		outline-offset: 1px;
	}

	.readout {
		margin-top: var(--sp-2);
	}

	.hint {
		margin: 0;
		font-family: var(--sans);
		font-size: var(--step--2);
		color: var(--ink-3);
	}

	.selection {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		justify-content: space-between;
		gap: var(--sp-2) var(--sp-4);
		padding: var(--sp-2) var(--sp-3);
		background: var(--paper-sunk);
		border-left: var(--heavy) solid var(--blue);
		font-family: var(--sans);
		font-size: var(--step--1);
	}

	.selection-body {
		display: flex;
		flex-wrap: wrap;
		align-items: baseline;
		gap: var(--sp-1) var(--sp-4);
	}

	.pair {
		color: var(--ink);
		font-weight: 600;
	}

	.detail {
		color: var(--ink-2);
		font-variant-numeric: tabular-nums lining-nums;
	}

	.links {
		display: inline-flex;
		flex-wrap: wrap;
		gap: var(--sp-3);
		font-size: var(--step--2);
	}

	.clear {
		min-height: 2rem;
		padding: 0 var(--sp-3);
		font-size: var(--step--2);
	}
</style>
