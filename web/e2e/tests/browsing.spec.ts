import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import { readFile } from 'node:fs/promises';
import { base } from '../../playwright.config';

test('the overview ends on a route, and the masthead still reaches every page', async ({
	page
}) => {
	await page.goto(`${base}/`);
	// When, who, what was said: the standfirst's three questions, in its order.
	const route = page.locator('.onward');
	await expect(route.getByRole('heading', { level: 2 })).toHaveText(
		'Test a claim against the record'
	);
	await expect(route.locator('ol > li strong')).toHaveText(['Chronology', 'Actors', 'Concordance']);
	for (const [index, path] of ['chronology', 'actors', 'concordance'].entries()) {
		const link = route.locator('ol > li a').nth(index);
		expect(
			await link.evaluate((element) => new URL((element as HTMLAnchorElement).href).pathname)
		).toBe(`${base}/${path}`);
	}
	// The other destinations the index used to repeat are one row up, sticky.
	const sections = page.getByRole('navigation', { name: 'Sections' });
	for (const path of [
		'chronology',
		'language',
		'actors',
		'concordance',
		'usage',
		'semantic',
		'methods'
	]) {
		await expect(sections.locator(`a[href$="/${path}"]`)).toHaveCount(1);
	}
});

test('the footer says which build of the data is on the page', async ({ page }) => {
	// The fixture manifest's date and commit, and the fixture lexicon version
	// the scopes carry: one line, the commit linked to the repository.
	await page.goto(`${base}/methods/`);
	const line = page.locator('footer #build');
	await expect(line).toHaveText('Data built 5 September 2026 from commit 1a2b3c4 · lexicon 4');
	await expect(line.getByRole('link', { name: '1a2b3c4' })).toHaveAttribute(
		'href',
		'https://github.com/fmadore/genocide-at-the-security-council/commit/1a2b3c4d5e6f708192a3b4c5d6e7f80912a3b4c5'
	);
});

test(
	'speaker search supports keyboard selection, cancellation and clearing',
	{ tag: '@a11y' },
	async ({ page }) => {
		await page.goto(`${base}/concordance/?scope=debate`);
		await expect(page.locator('.status')).toContainText('4 of 4 lines');
		const speaker = page.getByRole('combobox', { name: 'Speaker', exact: true });
		await speaker.fill('rwan');
		await expect(page.getByRole('option', { name: 'Rwanda', exact: true })).toBeVisible();
		await speaker.press('ArrowDown');
		await speaker.press('Enter');
		await expect(speaker).toHaveValue('Rwanda');
		await expect(page).toHaveURL(/country=Rwanda/);
		await expect(page).toHaveURL(/scope=debate/);
		await speaker.fill('no such speaker');
		await expect(
			page.getByRole('status').filter({ hasText: 'No matching options.' })
		).toBeVisible();
		await speaker.press('Escape');
		await expect(speaker).toHaveValue('Rwanda');
		await speaker.click();
		const all = page
			.getByRole('listbox', { name: 'Speaker', exact: true })
			.getByRole('option', { name: 'All', exact: true });
		await expect(all).toBeVisible();
		const { violations } = await new AxeBuilder({ page }).analyze();
		expect(violations).toEqual([]);
		await all.click();
		await expect(page).not.toHaveURL(/country=/);
		await expect(page.locator('.status')).toContainText('4 of 4 lines');
	}
);

test('all profile speakers remain selectable beyond the first eight', async ({ page }) => {
	const fixture = JSON.parse(
		await readFile(new URL('../fixtures/data/kwic/genocide.json', import.meta.url), 'utf8')
	);
	fixture.lines = Array.from({ length: 30 }, (_, index) => ({
		...fixture.lines[0],
		id: `sample-${index}`,
		country: `Speaker ${String(index).padStart(2, '0')}`
	}));
	fixture.count = fixture.lines.length;
	await page.route('**/data/kwic/genocide.json', (route) => route.fulfill({ json: fixture }));
	await page.goto(`${base}/concordance/`);
	// The profile is closed on arrival, so the browse-all picker inside it is
	// opened the way a reader opens it.
	await page.locator('details.profile summary').click();
	const picker = page.getByRole('combobox', { name: 'Browse all 30 speaker options' });
	await picker.fill('Speaker 29');
	await page.getByRole('option', { name: 'Speaker 29 (1 line)' }).click();
	await expect(page).toHaveURL(/country=Speaker\+29/);
	await expect(page.locator('.status')).toContainText('1 of 30 lines');
});

test('ranking pages, search and full CSV retain every speaker', async ({ page }) => {
	const fixture = JSON.parse(
		await readFile(new URL('../fixtures/data/countries/countries.json', import.meta.url), 'utf8')
	);
	const names = Array.from({ length: 25 }, (_, index) => `Actor ${String(index).padStart(2, '0')}`);
	fixture.countries = names.map((country_org) => ({ ...fixture.countries[0], country_org }));
	fixture.measures.genocide.rows = names.map((country_org, index) => ({
		...fixture.measures.genocide.rows[0],
		country_org,
		speech_rate: 0.5 - index / 100
	}));
	await page.route('**/data/countries/countries.json', (route) => route.fulfill({ json: fixture }));
	await page.goto(`${base}/`);
	await expect(page.locator('.chart svg').first()).toBeVisible();
	await page
		.locator('.onward')
		.getByRole('link', { name: /^Actors/ })
		.click();
	const table = page.locator('#speakers-by-rate table');
	await expect(table.locator('tbody tr')).toHaveCount(20);
	const pages = page.getByRole('navigation', { name: 'Speaker ranking pages' });
	await pages.getByRole('button', { name: 'Next' }).click();
	await expect(page).toHaveURL(/page=2/);
	await expect(table.locator('tbody tr')).toHaveCount(5);
	await expect(pages).toContainText('21–25 of 25');
	await pages.getByRole('button', { name: 'Previous' }).click();
	await expect(table.locator('tbody tr')).toHaveCount(20);
	await page.getByRole('searchbox', { name: 'Find a ranked speaker' }).fill('Actor 24');
	await expect(page).toHaveURL(/q=Actor\+24/);
	await expect(page).not.toHaveURL(/page=2/);
	await expect(table.locator('tbody tr')).toHaveCount(1);
	await expect(pages).toContainText('Page 1 of 1');
	await table.getByRole('button', { name: 'Actor 24' }).click();
	await expect(page.locator('aside.picked h2')).toHaveText('Actor 24');
	const pending = page.waitForEvent('download');
	await page.locator('#speakers-by-rate').getByRole('button', { name: 'CSV', exact: true }).click();
	const download = await pending;
	const csv = await readFile((await download.path())!, 'utf8');
	for (const name of names) expect(csv).toContain(name);
	await page.getByRole('searchbox', { name: 'Find a ranked speaker' }).fill('missing');
	await expect(pages).toContainText('0–0 of 0');
	await expect(page.getByText('No ranked speakers match this search.')).toBeVisible();
});

test('ranking search restores from a link and clamps an unavailable page', async ({ page }) => {
	await page.goto(`${base}/actors/?q=Rwanda&page=999&scope=debate`);
	await expect(page.getByRole('searchbox', { name: 'Find a ranked speaker' })).toHaveValue(
		'Rwanda'
	);
	await expect(page.locator('#speakers-by-rate tbody tr')).toHaveCount(1);
	await expect(page.getByRole('navigation', { name: 'Speaker ranking pages' })).toContainText(
		'Page 1 of 1'
	);
	await expect(page).not.toHaveURL(/page=999/);
	await expect(page).toHaveURL(/scope=debate/);
});

/**
 * The masthead stays on screen, so its height is taken from every page a phone
 * reads. It was 210px of an 844px window at 390px, eight sections wrapping to
 * four rows (review of 19 September 2026); the sections fold behind one button
 * now, and open as a list laid over the page.
 */
test('the masthead keeps to one line on a phone, its sections behind a button', async ({
	page
}) => {
	await page.setViewportSize({ width: 390, height: 844 });
	// The button is plain HTML until hydration attaches its handler, as the
	// reading set's radios are (`scope.spec.ts`).
	await page.goto(`${base}/chronology/`, { waitUntil: 'networkidle' });
	const masthead = page.locator('header.masthead');
	const before = (await masthead.boundingBox())!.height;
	expect(before).toBeLessThan(110);
	await expect(page.getByRole('button', { name: /^Basket/ })).toBeInViewport();
	expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);

	const toggle = page.getByRole('button', { name: 'Sections', exact: true });
	const sections = page.getByRole('navigation', { name: 'Sections' });
	await expect(toggle).toHaveAttribute('aria-expanded', 'false');
	await expect(sections).toBeHidden();

	await toggle.click();
	await expect(toggle).toHaveAttribute('aria-expanded', 'true');
	await expect(sections.getByRole('link')).toHaveCount(8);
	await expect(sections.getByRole('link', { name: /Methods/ })).toBeInViewport();
	// Laid over the page, so nothing measured from the masthead moves.
	expect((await masthead.boundingBox())!.height).toBe(before);

	await page.keyboard.press('Escape');
	await expect(sections).toBeHidden();
	await expect(toggle).toBeFocused();

	await toggle.click();
	await sections.getByRole('link', { name: /Actors/ }).click();
	await expect(page).toHaveURL(/\/actors\/?$/);
	await expect(sections).toBeHidden();
});

test('every filter closes a widened list again, the pattern switch included', async ({ page }) => {
	const fixture = JSON.parse(
		await readFile(new URL('../fixtures/data/kwic/genocide.json', import.meta.url), 'utf8')
	);
	fixture.lines = Array.from({ length: 200 }, (_, index) => ({
		...fixture.lines[0],
		id: `sample-${index}`
	}));
	fixture.count = fixture.lines.length;
	await page.route('**/data/kwic/genocide.json', (route) => route.fulfill({ json: fixture }));
	await page.goto(`${base}/concordance/?q=genocide`);
	const more = page.getByRole('button', { name: 'Show 140 more' });
	await more.click();
	await expect(more).toHaveCount(0);
	await page.getByRole('checkbox', { name: /Pattern search/ }).check();
	await expect(more).toBeVisible();
});

test('the case filter reads one model at a time, and the address carries which', async ({
	page
}) => {
	await page.goto(`${base}/concordance/`);
	const labels = page.getByRole('combobox', { name: 'Labels by' });
	await expect(labels.locator('option')).toHaveText(['Alder 1', 'Birch 2', 'Cedar 3']);
	const cases = page.getByRole('combobox', { name: 'Case or concept (referent)' });
	await cases.selectOption('bosnia_srebrenica');
	await expect(cases.locator('option:checked')).toHaveText('Bosnia and Srebrenica (2)');

	// Birch read one of the two French passages as law, so its filter keeps one.
	await labels.selectOption('2026-09-06-birch-v1');
	await expect(page).toHaveURL(/run=2026-09-06-birch-v1/);
	await expect(cases.locator('option:checked')).toHaveText('Bosnia and Srebrenica (1)');

	// An address naming a run that is not there falls back, and says so.
	await page.goto(`${base}/concordance/?referent=bosnia_srebrenica&run=2025-01-01-elm-v1`);
	await expect(page.getByText('The run 2025-01-01-elm-v1 did not load')).toBeVisible();
	await expect(cases.locator('option:checked')).toHaveText('Bosnia and Srebrenica (2)');
});
