<script lang="ts">
	/**
	 * Take this figure away: the numbers as CSV, the picture as SVG or PNG.
	 *
	 * A renderer over `export.ts`, which holds every decision about what a file
	 * contains. This decides only when the work happens — on click, never on
	 * render, because building a CSV of the whole artefact for a figure nobody
	 * downloads is work done for no reader.
	 *
	 * Both image formats are offered rather than PNG alone. `Chart.svelte` picks
	 * the SVG renderer on the argument that these figures are the part of the
	 * site most likely to leave it — into a slide, a paper, a printout — and only
	 * SVG survives that at any size. Rasterising on the way out would throw away
	 * the property the renderer was chosen for, so PNG sits beside SVG for the
	 * places that will not take vector art, and both are built from one captioned
	 * document so the two cannot disagree.
	 */
	import Download from '@lucide/svelte/icons/download';
	import Icon from './Icon.svelte';
	import { captionSvg, filename, save, saveCsv, svgHeight, svgToPng, toCsv } from './export';
	import type { ExportRequest } from './export';
	import { palette } from './theme';

	export interface DownloadSpec {
		/** Parts of the filename, slugged by `export.ts`. */
		name: (string | number | null | undefined)[];
		/** Built on click. Must return the artefact's rows, not the drawing's. */
		table?: () => ExportRequest;
		/** The figure's live `<svg>`, for the image formats. Omit for a table. */
		chart?: () => SVGSVGElement | null;
	}

	let { spec }: { spec: DownloadSpec } = $props();

	let busy = $state<string | null>(null);
	let problem = $state<string | null>(null);

	async function run(what: string, work: () => void | Promise<void>) {
		busy = what;
		problem = null;
		try {
			await work();
		} catch (error) {
			// A failed download is silent otherwise: the file simply never appears,
			// and the reader is left unsure whether they missed the save dialog.
			problem =
				error instanceof Error
					? error.message
					: 'The download failed. Try again once the figure has loaded.';
		} finally {
			busy = null;
		}
	}

	const csv = () =>
		run('csv', () => {
			const request = spec.table?.();
			if (!request) throw new Error('This figure has no table behind it.');
			saveCsv(toCsv(request), filename(spec.name, 'csv'));
		});

	/**
	 * The captioned document both image formats come from.
	 *
	 * Width and height are read off the live element rather than its attributes:
	 * the chart is sized by a ResizeObserver, so the attributes are whatever the
	 * last resize wrote, and a figure exported mid-layout would otherwise carry a
	 * stale box and letterbox itself.
	 */
	function picture() {
		const element = spec.chart?.();
		if (!element)
			throw new Error(
				'The figure is still loading. Wait for it to appear, then try the download again.'
			);
		const box = element.getBoundingClientRect();
		const width = Math.round(box.width) || Number(element.getAttribute('width')) || 900;
		const height = Math.round(box.height) || Number(element.getAttribute('height')) || 400;
		const request = spec.table?.();
		const colours = palette();
		return {
			width,
			height,
			markup: captionSvg({
				svg: new XMLSerializer().serializeToString(element),
				width,
				height,
				title: request?.title ?? 'Figure',
				filters: request?.filters,
				status: request?.status,
				provenance:
					request?.provenance ??
					({ artifact: 'unknown', script: 'unknown', generated: 'unknown' } as never),
				colours: {
					ink: colours.ink,
					faint: colours.inkFaint,
					paper: colours.panel,
					rule: colours.ruleSoft
				}
			})
		};
	}

	const svg = () =>
		run('svg', () => {
			const { markup } = picture();
			save(new Blob([markup], { type: 'image/svg+xml;charset=utf-8' }), filename(spec.name, 'svg'));
		});

	const png = () =>
		run('png', async () => {
			const { markup, width, height } = picture();
			// The captioned document's own height, so a long caption is neither
			// cropped nor squeezed: its height grows with every line it carries.
			const total = svgHeight(markup) ?? height;
			save(await svgToPng(markup, width, total), filename(spec.name, 'png'));
		});
</script>

<div class="download">
	<span class="label">Download</span>
	<div class="row">
		{#if spec.table}
			<button
				type="button"
				onclick={csv}
				disabled={busy !== null}
				title="Download the data as a spreadsheet-compatible CSV. The file states its coverage, filters and source."
			>
				<Icon icon={Download} />
				{busy === 'csv' ? 'Building…' : 'CSV'}
			</button>
		{/if}
		<!-- `spec.chart?.()`, not `spec.chart`. A figure whose body is empty still
		     supplies the accessor — it is bound to a component reference that is
		     simply null — so testing for the accessor offered SVG and PNG on a
		     plate with nothing drawn, and the click failed into "The figure is
		     still loading", which blames a load for a state the reader chose.
		     Calling it asks the question the buttons are actually about. -->
		{#if spec.chart?.()}
			<button
				type="button"
				onclick={svg}
				disabled={busy !== null}
				title="Download a scalable SVG image for editing or publication"
			>
				{busy === 'svg' ? 'Building…' : 'SVG'}
			</button>
			<button
				type="button"
				onclick={png}
				disabled={busy !== null}
				title="Download a PNG image for documents or slides"
			>
				{busy === 'png' ? 'Building…' : 'PNG'}
			</button>
		{/if}
	</div>
	{#if problem}
		<p class="problem" role="status">{problem}</p>
	{/if}
</div>

<style>
	/* Laid out along the figure's source strip rather than stacked in the
	   margin, where each button took a line of its own. What the CSV holds is
	   said once, as the button's tooltip: printed under eighteen figures it was
	   468 words nobody read twice. */
	.download {
		display: flex;
		flex-wrap: wrap;
		/* Centred, not baseline: the CSV button opens on its icon, and an icon
		   has no baseline, so the browser took the icon's bottom edge for one
		   and dropped the label below the buttons' words. The label and the
		   button text share a face and size, so centring them lines them up,
		   and the label's baseline is the one the source strip aligns to. */
		align-items: center;
		gap: var(--sp-2) var(--sp-3);
	}

	.label {
		font-family: var(--sans);
		font-size: var(--step--1);
		font-weight: 600;
		color: var(--ink);
	}

	/* The three formats as one segmented group: one control, three faces. */
	.row {
		display: flex;
		flex-wrap: wrap;
		border: var(--hair) solid var(--ink);
	}

	button {
		display: inline-flex;
		align-items: center;
		gap: var(--sp-2);
		min-height: 2rem;
		font-family: var(--sans);
		font-size: var(--step--1);
		font-weight: 500;
		padding: 0 var(--sp-3);
		background: var(--paper);
		border: 0;
		border-left: var(--hair) solid var(--ink);
		border-radius: 0;
		color: var(--ink);
		cursor: pointer;
	}

	button:first-child {
		border-left: 0;
	}

	button:hover:not(:disabled) {
		background: var(--paper-sunk);
	}

	button:disabled {
		color: var(--ink-3);
		border-color: var(--ink);
		cursor: default;
	}

	.problem {
		flex-basis: 100%;
		margin: 0;
		max-width: var(--measure-notes);
		font-family: var(--sans);
		font-size: var(--step--2);
		color: var(--ink-3);
		line-height: 1.45;
	}

	.problem {
		color: var(--state-bad);
	}
</style>
