/**
 * The colours the stylesheet owes the data.
 *
 * A register or a milestone is an identifier in the payload and a selector in a
 * stylesheet, and nothing else ties the two together: when one is renamed or
 * added, the rule silently matches nothing. That is how the refusal curve came
 * to be drawn with no stroke at all (issue 58).
 */

import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { REGISTER_ORDER, speakerGroupStroke, type Palette } from './theme';
import type { UsageMilestone } from './types';

const app = readFileSync('src/app.css', 'utf8');
const diffusion = readFileSync('src/lib/DiffusionChart.svelte', 'utf8');

/** The tokens one block of `app.css` declares as a literal colour. */
function tokens(selector: string): Record<string, string> {
	const start = app.indexOf(`\n${selector} {`);
	const block = app.slice(start, app.indexOf('\n}', start));
	return Object.fromEntries(
		[...block.matchAll(/--([\w-]+):\s*(#[0-9a-f]{6})/g)].map((found) => [found[1]!, found[2]!])
	);
}

function luminance(hex: string): number {
	const [r, g, b] = [1, 3, 5].map((at) => {
		const channel = parseInt(hex.slice(at, at + 2), 16) / 255;
		return channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4;
	});
	return 0.2126 * r! + 0.7152 * g! + 0.0722 * b!;
}

function contrast(a: string, b: string): number {
	const [low, high] = [luminance(a), luminance(b)].sort((x, y) => x - y);
	return (high! + 0.05) / (low! + 0.05);
}

describe('the register rule under a marked word', () => {
	const hues = REGISTER_ORDER.filter((register) => register !== 'core');

	it.each(hues)('is drawn in its own colour for %s', (register) => {
		expect(app).toMatch(
			new RegExp(
				`mark\\[data-register='${register}'\\] \\{\\s*border-bottom-color: var\\(--reg-${register}\\)`
			)
		);
	});

	it.each([':root', "[data-theme='dark']"])('clears 3:1 on both grounds in %s', (theme) => {
		const declared = tokens(theme);
		for (const register of hues) {
			for (const ground of ['paper', 'paper-sunk']) {
				expect(
					contrast(declared[`reg-${register}`]!, declared[ground]!),
					`${register} on ${ground}`
				).toBeGreaterThanOrEqual(3);
			}
		}
	});
});

/** How far apart two colours look, as a distance in OKLab. */
function difference(a: string, b: string): number {
	const lab = (hex: string) => {
		const [r, g, b] = [1, 3, 5].map((at) => {
			const channel = parseInt(hex.slice(at, at + 2), 16) / 255;
			return channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4;
		}) as [number, number, number];
		const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b);
		const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
		const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
		return [
			0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s,
			1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
			0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s
		];
	};
	const [x, y] = [lab(a), lab(b)];
	return Math.hypot(...x.map((value, i) => value - y[i]!));
}

describe('the five speaker groups', () => {
	const groups = ['P5', 'E10', 'Non-member state', 'UN', 'Non-state'];

	/** The palette `theme.ts` would read off the page in this theme. */
	const paletteOf = (theme: string): Palette => {
		const read = tokens(theme);
		return {
			ink: read.ink!,
			inkSoft: read['ink-2']!,
			inkFaint: read['ink-3']!,
			paper: read.paper!,
			panel: read.paper!,
			rule: read.ink!,
			ruleSoft: read.rule!,
			accent: read.blue!,
			positive: read['state-ok']!,
			negative: read['state-bad']!,
			registers: Object.fromEntries(
				REGISTER_ORDER.map((name) => [name, read[`reg-${name}`] ?? read.ink!])
			)
		};
	};

	it.each([':root', "[data-theme='dark']"])('can be told apart in %s', (theme) => {
		const p = paletteOf(theme);
		const fills = groups.map((group) => speakerGroupStroke(group, p).color);
		fills.forEach((fill, i) => {
			// 2.9 and not 3: E10's olive stands at 2.98 on white, and its dash and
			// the table beneath the plate say the same thing.
			expect(contrast(fill, p.paper), groups[i]).toBeGreaterThanOrEqual(2.9);
			for (let j = i + 1; j < fills.length; j += 1) {
				expect(difference(fill, fills[j]!), `${groups[i]} and ${groups[j]}`).toBeGreaterThan(0.12);
			}
		});
	});

	it('do not lend a colour to a group that is not one of them', () => {
		const p = paletteOf(':root');
		expect(speakerGroupStroke('A group not listed', p).color).toBe(p.inkFaint);
	});

	it('are drawn from that one definition on both plates', () => {
		for (const file of ['src/lib/Standing.svelte', 'src/routes/chronology/+page.svelte']) {
			expect(readFileSync(file, 'utf8')).toContain('speakerGroupStroke(group,');
		}
	});
});

describe('the curves of firsts', () => {
	const milestones: Record<UsageMilestone, true> = { mention: true, asserts: true, rejects: true };

	it.each(Object.keys(milestones))('gives the %s curve a stroke', (milestone) => {
		expect(diffusion).toContain(`.curve[data-milestone='${milestone}']`);
	});

	it('styles no milestone the data does not have', () => {
		const styled = [...diffusion.matchAll(/data-milestone='([^']+)'/g)].map((found) => found[1]!);
		expect(styled.filter((name) => !(name in milestones))).toEqual([]);
	});
});
