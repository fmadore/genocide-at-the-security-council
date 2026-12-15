/**
 * What a wide window is used for (issue 58).
 *
 * A single 38rem cap left the right half of a research page empty. Evidence now
 * stands beside its analysis and the record takes most of its page; a narrow
 * window stacks the same things in the same order and never scrolls sideways.
 */
import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Locator, type Page } from '@playwright/test';
import { base } from '../../playwright.config';

const USAGE = `${base}/usage/?actor=Rwanda`;
const READER = `${base}/reader/SC07000-01/`;

const box = async (locator: Locator) => {
	const found = await locator.boundingBox();
	if (!found) throw new Error('not drawn');
	return found;
};

const sideways = (page: Page) =>
	page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);

for (const width of [1440, 1920, 2560]) {
	test(`evidence and the prompt use the content area at ${width}px`, async ({ page }) => {
		await page.setViewportSize({ width, height: 1000 });
		await page.goto(USAGE);
		const main = await box(page.locator('article').first());
		const item = page.locator('ol.quotations li').first();
		const quote = await box(item.locator('blockquote'));
		const analysis = await box(item.locator('.analysis'));
		expect(analysis.x).toBeGreaterThan(quote.x + quote.width);
		expect(Math.abs(analysis.y - quote.y)).toBeLessThan(4);
		expect(analysis.x + analysis.width).toBeGreaterThan(main.x + main.width - 4);

		await page.getByText(/^Show the prompt/).click();
		const prompt = await box(page.getByRole('region', { name: 'Prompt text' }));
		expect(prompt.width).toBeGreaterThan(main.width * 0.6);
		expect(await sideways(page)).toBeLessThanOrEqual(0);
	});

	test(`the record takes more of the page than its notes at ${width}px`, async ({ page }) => {
		await page.setViewportSize({ width, height: 1000 });
		await page.goto(READER);
		const record = await box(page.locator('ol.speeches'));
		const notes = await box(page.locator('aside.apparatus'));
		expect(record.width).toBeGreaterThan(notes.width * 1.5);
		expect(notes.x).toBeGreaterThan(record.x + record.width);
	});
}

for (const width of [320, 390]) {
	test(`the same content stacks in reading order at ${width}px`, async ({ page }) => {
		await page.setViewportSize({ width, height: 800 });
		await page.goto(USAGE);
		const item = page.locator('ol.quotations li').first();
		const quote = await box(item.locator('blockquote'));
		const analysis = await box(item.locator('.analysis'));
		const actions = await box(item.locator('.actions'));
		expect(analysis.y).toBeGreaterThanOrEqual(quote.y + quote.height);
		expect(actions.y).toBeGreaterThanOrEqual(analysis.y + analysis.height);
		await page.getByText(/^Show the prompt/).click();
		expect(await sideways(page)).toBeLessThanOrEqual(0);

		await page.goto(READER);
		await expect(page.locator('ol.speeches li').first()).toBeVisible();
		expect(await sideways(page)).toBeLessThanOrEqual(0);
	});
}

test("the reader's key draws the marks it explains", { tag: '@a11y' }, async ({ page }) => {
	await page.goto(READER);
	const mark = page.locator('.text mark').first();
	await expect(mark).toHaveAttribute('data-register', /.+/);
	const register = (await mark.getAttribute('data-register'))!;
	const key = page.locator(`.tally-list mark[data-register="${register}"]`);
	await expect(key).toHaveText(register);
	const drawn = (locator: Locator) =>
		locator.evaluate((element) => {
			const style = getComputedStyle(element);
			return [style.backgroundColor, style.borderBottomColor, style.borderBottomWidth];
		});
	expect(await drawn(key)).toEqual(await drawn(mark));

	const { violations } = await new AxeBuilder({ page }).analyze();
	expect(violations).toEqual([]);
});

test('highlights stay plain, and say so, when the word families cannot load', async ({ page }) => {
	await page.route('**/data/kwic/index.json', (route) => route.abort('failed'));
	await page.goto(READER);
	await expect(page.locator('aside.apparatus')).toContainText('could not be loaded');
	await expect(page.locator('.text mark').first()).toBeVisible();
	await expect(page.locator('.text mark[data-register]')).toHaveCount(0);
});
