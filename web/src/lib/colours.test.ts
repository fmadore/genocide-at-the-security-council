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
import { REGISTER_ORDER } from './theme';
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
