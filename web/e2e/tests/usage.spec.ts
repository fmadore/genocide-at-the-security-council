/**
 * The experimental layer, exercised through the real routes over tiny fixtures.
 *
 * What these journeys hold is the part of the view a unit test cannot: that the
 * marking is on the page before any figure is, that a cell is a control a
 * reader can actually reach, and that the label in it reads back to the
 * sentence and the speech it came from. The arithmetic beneath all of that —
 * which rows are drawn, what is withheld, where a key press goes — is pinned in
 * `src/lib/usage.test.ts` and is not re-asserted here.
 */

import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import type { Page } from '@playwright/test';
import { readFile } from 'node:fs/promises';
import { base } from '../../playwright.config';

const usage = `${base}/usage/`;

async function expectNoAxeViolations(page: Page) {
	const { violations } = await new AxeBuilder({ page }).analyze();
	expect(violations).toEqual([]);
}

/**
 * Open the view and wait for the client to have taken it over.
 *
 * The page is server-rendered, so the matrix is on screen and inert for a
 * moment before hydration attaches its handlers, and a click inside that window
 * is simply lost. The gate is a behaviour rather than a timeout: a control the
 * URL cannot be read for is dropped on the first write the client makes, so the
 * unreadable `sort` disappearing is the client arriving — and asserting it here
 * is also the only place that rule is exercised in a browser.
 */
async function openUsage(page: Page) {
	await page.goto(`${usage}?sort=vibes`);
	await expect(page).toHaveURL(/\/usage\/$/);
}

/** The matrix figure, picked out by its own heading rather than by position. */
const matrixOf = (page: Page) =>
	page.locator('figure.figure').filter({
		has: page.getByRole('heading', { name: 'Which genocide each delegation means', level: 2 })
	});

/** The passages behind a cell. */
const evidenceOf = (page: Page) => page.locator('section[aria-labelledby="evidence-heading"]');

/** The diffusion figure, likewise. */
const diffusionOf = (page: Page) =>
	page.locator('figure.figure').filter({
		has: page.getByRole('heading', { name: 'When each delegation first said it', level: 2 })
	});

/** The reading list of passages the models read differently. */
const contestedOf = (page: Page) =>
	page.locator('figure.figure').filter({
		has: page.getByRole('heading', { name: 'The contested passages', level: 2 })
	});

/** The cases stacked year by year. */
const timelineOf = (page: Page) =>
	page.locator('figure.figure').filter({
		has: page.getByRole('heading', { name: 'Cases over time', level: 2 })
	});

test(
	'the page says whose reading this is before it draws anything',
	{ tag: '@a11y' },
	async ({ page }) => {
		await openUsage(page);
		await expect(
			page.getByRole('heading', { name: 'What the word was doing', level: 1 })
		).toBeVisible();

		// The status, above the first figure in the document.
		const status = page.locator('section.status');
		await expect(status).toContainText('Experimental: labels written by language models');
		await expect(status).toContainText('Alder 1, Birch 2 and Cedar 3 read the same mentions');
		await expect(status).toContainText('None of them is the reference.');
		await expect(status).toContainText('No person has checked the labels yet');
		await expect(status).toContainText('Every figure and download on this page shows Alder 1');
		const first = await matrixOf(page).boundingBox();
		expect((await status.boundingBox())!.y).toBeLessThan(first!.y);

		// How the run was made is at the end, where the status links to it.
		const details = page.locator('#run-details');
		await expect(details).toContainText('alder-1-2026-08-01');
		await expect(details).toContainText('sha256:0f1e2d3c4b5a…');
		await expect(details).toContainText('12 of 12 mentions');
		// An untouched gold sample is reported as untouched, never as a zero score.
		await expect(page.locator('#human-reference')).toContainText(
			'0 of 200 sampled entries are coded, so there is nothing to compare yet.'
		);
		await page.getByText('Show the controlled referent list (version 1, 5 identifiers)').click();
		const codebook = page.locator('details.referent-codebook');
		await expect(codebook).toContainText('rwanda_1994');
		await expect(codebook).toContainText(
			'The 1994 genocide against the Tutsi in Rwanda and its aftermath.'
		);
		await expect(codebook.getByRole('row', { name: /Rwanda \(1994\)/ })).toContainText('3');

		const matrix = matrixOf(page);
		// Referents ranked by weight, with the meta referent moved past the cases
		// even though it ties the largest of them on count — and the abstention code
		// given no column at all, because an occurrence carrying it is not placed.
		await expect(matrix.locator('thead th button')).toHaveText([
			'Rwanda (1994)',
			'Bosnia and Srebrenica',
			'The Holocaust',
			'Genocide Convention and legal definition'
		]);
		const speakers = matrix.locator('th.who button');
		await expect(speakers).toHaveCount(3);
		await expect(speakers.nth(0)).toContainText('Rwanda');
		await expect(speakers.nth(2)).toContainText('European Union');

		// The cut and the empty column are stated rather than left to be noticed.
		await expect(matrix.locator('p.disclosure')).toContainText(
			'Showing 3 of 3 affiliations with assigned mentions.'
		);
		await expect(matrix.locator('p.disclosure')).toContainText(
			'1 column has no assigned mentions among the displayed rows.'
		);

		await expectNoAxeViolations(page);
	}
);

test(
	'the matrix opens full screen, remains readable, and restores keyboard focus',
	{ tag: '@a11y' },
	async ({ page }) => {
		// Exercise the fixed overlay used by iOS Safari, where the element Fullscreen
		// API is absent. Chromium's native path is covered by the same component state.
		await page.addInitScript(() => {
			Object.defineProperty(HTMLElement.prototype, 'requestFullscreen', {
				value: undefined,
				configurable: true
			});
		});
		await openUsage(page);
		const matrix = matrixOf(page);
		const trigger = matrix.getByRole('button', {
			name: 'View full screen: Which genocide each delegation means'
		});
		await trigger.click();

		await expect(matrix).toHaveClass(/fullscreen-open/);
		await expect(matrix.locator('[data-provenance="model"]')).toBeVisible();
		await expect(
			matrix.getByRole('button', { name: /^Rwanda × Rwanda \(1994\): 2 occurrences/ })
		).toBeVisible();
		await page.keyboard.press('Escape');
		await expect(matrix).not.toHaveClass(/fullscreen-open/);
		await expect(trigger).toBeFocused();
		await expectNoAxeViolations(page);
	}
);

test(
	'a cell opens the occurrences behind it, and a way into the record',
	{ tag: '@a11y' },
	async ({ page }) => {
		await openUsage(page);
		const matrix = matrixOf(page);

		await matrix.getByRole('button', { name: /^Rwanda × Rwanda \(1994\): 2 occurrences/ }).click();
		await expect(page).toHaveURL(/\?actor=Rwanda&referent=rwanda_1994$/);

		const evidence = evidenceOf(page);
		await expect(
			page.getByRole('heading', { name: 'Rwanda on Rwanda (1994)', level: 2 })
		).toBeVisible();
		await expect(evidence.locator('ol.quotations li')).toHaveCount(2);
		await expect(evidence.locator('blockquote').first()).toHaveText(
			'We warned that genocide could occur.'
		);
		await expect(evidence.locator('.position-label').first()).toHaveText('Conditional');
		await expect(evidence.locator('.position-label').nth(1)).toHaveText('Rejects');

		// Annotation schema 3's six fields, shown where the run answered them and
		// absent where it did not. The first occurrence in the fixture stands for a
		// run coded against schema 3 and the rest for one coded against schema 2,
		// which has no image of any of the six: an empty value is "never asked" and
		// must not be rendered as an answer.
		const answered = evidence.locator('ol.quotations li').nth(0).locator('dl.schema-fields');
		await expect(answered.locator('dt')).toHaveText([
			'Referent read from',
			'Accused',
			'Victim group',
			'Speaker’s own State accused',
			'Salience',
			'Rationale'
		]);
		await expect(answered.locator('dd').first()).toHaveText('passage');
		// The label as the model wrote it, then the group the checked table counts it under.
		await expect(answered.locator('dd').nth(2)).toHaveText(
			'the Tutsi in Rwanda — grouped as Tutsi'
		);
		await expect(
			evidence.locator('ol.quotations li').nth(1).locator('dl.schema-fields')
		).toHaveCount(0);

		// The link carries the term, the speech and the exact occurrence, so the
		// reader opens on the span the label was read from.
		await expect(
			evidence.getByRole('link', { name: 'Read the whole speech' }).first()
		).toHaveAttribute(
			'href',
			`${base}/reader/SC07000-01?term=genocide&speech=SC07000-01-001&occurrence=SC07000-01-001%231`
		);
		// The concordance cannot name one line, so the link lands on the delegation
		// and the record it came from.
		await expect(
			evidence.getByRole('link', { name: 'See in concordance' }).first()
		).toHaveAttribute('href', `${base}/concordance?term=genocide&country=Rwanda&spv=S%2FPV.7000`);

		await expectNoAxeViolations(page);
	}
);

test('the unit toggle is written into the URL and hatches what it withholds', async ({ page }) => {
	await openUsage(page);
	const matrix = matrixOf(page);
	const eu = matrix.getByRole('button', { name: /^European Union × Rwanda \(1994\)/ });

	// A count is published at every denominator; the same cell as a share is not.
	await expect(eu).toHaveAttribute('data-state', 'drawn');

	await page.getByRole('button', { name: 'Share of its own' }).click();
	await expect(page).toHaveURL(/\?unit=share$/);
	await expect(eu).toHaveAttribute('data-state', 'withheld-share');
	await expect(eu).toHaveAttribute('aria-label', /share withheld — fewer than 3 eligible/);
	await expect(matrix.locator('.key')).toContainText('share withheld (1)');
});

test('a copied URL restores the same reading of the matrix', async ({ page }) => {
	await page.goto(`${usage}?actor=France&referent=bosnia_srebrenica&unit=share&sort=name`);

	await expect(page.getByRole('button', { name: 'Share of its own' })).toHaveAttribute(
		'aria-pressed',
		'true'
	);
	await expect(page.getByRole('combobox', { name: 'Ordered by' })).toHaveValue('name');
	await expect(
		page.getByRole('heading', { name: 'France on Bosnia and Srebrenica', level: 2 })
	).toBeVisible();

	const evidence = evidenceOf(page);
	await expect(evidence.locator('ol.quotations li')).toHaveCount(2);
	await expect(evidence.locator('blockquote').first()).toHaveText(
		'The Council must call this genocide by its name.'
	);
	// The model's own span is narrower than the sentence, so it is shown as well.
	await expect(evidence.locator('ol.quotations li').first()).toContainText(
		'Quotation used by the model'
	);
	await expect(evidence.locator('ol.quotations li').first()).toContainText(
		'“must call this genocide by its name”'
	);
	await expect(page).toHaveURL(
		/\/usage\/\?actor=France&referent=bosnia_srebrenica&unit=share&sort=name$/
	);
});

test(
	'the diffusion figure draws one referent and lists the firsts behind it',
	{ tag: '@a11y' },
	async ({ page }) => {
		await openUsage(page);
		const figure = diffusionOf(page);

		// With nothing selected the figure falls back to the first named case the
		// chronology carries, and the curve's own key names what was drawn.
		await expect(figure.getByRole('combobox', { name: 'Case or concept' })).toHaveValue(
			'rwanda_1994'
		);
		await expect(figure.locator('.key')).toContainText('Placed the word on it');
		await expect(figure.locator('.key')).toContainText('Refused the word for it');
		await expect(figure.getByRole('img')).toHaveAttribute(
			'aria-label',
			/Cumulative delegations for Rwanda \(1994\)/
		);

		// The chronology is the accessible figure: the same steps, in order, as text.
		const rows = figure.locator('table.chronology tbody tr');
		await expect(rows).toHaveCount(4);
		await expect(rows.nth(0)).toContainText('Rwanda');
		await expect(rows.nth(0)).toContainText('Placed the word on it');
		await expect(rows.nth(1)).toContainText('Refused the word for it');
		await expect(rows.nth(3)).toContainText('European Union');
		await expect(rows.nth(3)).toContainText('Asserted it');

		// The link into the record is built from the line identifier alone, and the
		// concordance link needs a record symbol this fixture has no line for.
		await expect(rows.nth(0).getByRole('link').first()).toHaveAttribute(
			'href',
			`${base}/reader/SC07000-01?term=genocide&speech=SC07000-01-001&occurrence=SC07000-01-001%231`
		);
		await expect(rows.nth(2).getByRole('link', { name: 'concordance' })).toHaveCount(0);

		await expectNoAxeViolations(page);
	}
);

/** The position figure, likewise. */
const rejectsOf = (page: Page) =>
	page.locator('figure.figure').filter({
		has: page.getByRole('heading', { name: 'Who rejects the word', level: 2 })
	});

test(
	'who rejects the word is counts only, with no share, interval or mark',
	{ tag: '@a11y' },
	async ({ page }) => {
		// Decided on 9 October 2026: until human coding has measured how often the
		// `rejects` label is right, no delegation is marked as unusual and none is
		// ordered by its share of rejections. The fixture still carries the shares,
		// the intervals and the flag; the page must print none of them.
		await openUsage(page);
		const figure = rejectsOf(page);
		const table = figure.locator('table.positions');

		await expect(table.locator('thead th')).toHaveText([
			'Delegation',
			'Eligible mentions',
			'Speeches with a rejection',
			'Mentions rejecting',
			'Positions'
		]);
		// Rwanda has one rejection and France none, so Rwanda first; the European
		// Union is under the minimum of three and has no band.
		await expect(table.locator('tbody th[scope="row"]')).toHaveText(['Rwanda', 'France']);
		await expect(table.locator('tbody tr').first().locator('td.num')).toHaveText(['5', '1', '1']);
		// The bar starts with the rejection, and every band resolves to a colour: a
		// band named after a position the stylesheet does not declare is
		// transparent, which is how this plate once drew no bars at all.
		const bands = table.locator('tbody tr').first().locator('.bar i');
		await expect(bands.first()).toHaveAttribute('title', 'Rejects: 1');
		const fills = await bands.evaluateAll((parts) =>
			parts.map((part) => getComputedStyle(part).backgroundColor)
		);
		expect(fills.length).toBeGreaterThan(1);
		expect(fills).not.toContain('rgba(0, 0, 0, 0)');
		await expect(table.locator('abbr')).toHaveCount(0);
		await expect(figure).not.toContainText('95% interval');
		await expect(figure).toContainText('No delegation is marked as unusual');

		// The full table lists the speaker under the minimum apart, under words
		// rather than a fainter ink alone.
		await figure.getByText('All position counts, withheld delegations included').click();
		const full = figure.getByRole('region', { name: 'All position counts' });
		await expect(
			full.getByText('Fewer than 3 eligible mentions, so no band in the figure')
		).toBeVisible();
		await expect(full.getByRole('columnheader', { name: 'Rejection share' })).toHaveCount(0);
		await expect(full.locator('tr.withheld th')).toHaveText(['European Union']);

		// And the file says the same: counts, and why a row has no band.
		const pending = page.waitForEvent('download');
		await figure.getByRole('button', { name: 'CSV', exact: true }).click();
		const csv = await readFile((await (await pending).path())!, 'utf8');
		// The byte-order mark Excel needs comes first, before the comment rows.
		const header = csv
			.slice(csv.indexOf('#'))
			.split('\r\n')
			.find((line) => !line.startsWith('#'))!;
		expect(header.split(',')).not.toContain('share_rejects');
		expect(header.split(',')).toContain('sufficient');
		expect(csv).toContain(
			'# on screen: ordered by: speeches with an occurrence labelled rejects, then occurrences, then name'
		);
		// Under the title, the run's status as the payload states it: the fixture
		// run reached all twelve occurrences, and nobody has coded the sample.
		expect(csv).toContain(
			'# figure: Who rejects the word\r\n' +
				'# status: labels from an unvalidated model run awaiting human checking ' +
				'(Alder 1, run 2026-09-01-alder-v1: all 12 occurrences annotated)\r\n'
		);

		await expectNoAxeViolations(page);
	}
);

test('the referent picker moves both figures, and the URL carries it', async ({ page }) => {
	await openUsage(page);
	const figure = diffusionOf(page);

	await figure.getByRole('combobox', { name: 'Case or concept' }).selectOption('bosnia_srebrenica');
	await expect(page).toHaveURL(/\?referent=bosnia_srebrenica$/);

	// One state, two figures: the matrix column is now the selected one.
	await expect(
		matrixOf(page).getByRole('button', { name: 'Bosnia and Srebrenica', exact: true })
	).toHaveAttribute('aria-pressed', 'true');

	// Two of the three models place the case differently, so its first dates would
	// be one model's rather than the record's. The figure says so instead.
	await expect(figure.locator('p.refusal')).toContainText(
		'First-mention dates are withheld for Bosnia and Srebrenica.'
	);
	await expect(figure.locator('p.refusal')).toContainText('an F1 of 0.67');
	await expect(figure.locator('table.chronology')).toHaveCount(0);

	// Rwanda they place alike. Its record symbol comes from the concordance file,
	// and it is what makes the second link addressable at all.
	await figure.getByRole('combobox', { name: 'Case or concept' }).selectOption('rwanda_1994');
	await expect(
		figure.locator('table.chronology tbody tr').first().getByRole('link', { name: 'concordance' })
	).toHaveAttribute('href', `${base}/concordance?term=genocide&country=Rwanda&spv=S%2FPV.7000`);
});

test('the whole matrix is one tab stop, and the arrow keys move inside it', async ({ page }) => {
	await openUsage(page);
	const matrix = matrixOf(page);

	const first = matrix.getByRole('button', { name: /^Rwanda × Rwanda \(1994\)/ });
	await first.focus();
	await page.keyboard.press('ArrowRight');

	const next = matrix.getByRole('button', {
		name: 'Rwanda × Bosnia and Srebrenica: no occurrence placed here.'
	});
	await expect(next).toBeFocused();
	// Every other cell is out of the tab order while one of them holds it.
	await expect(first).toHaveAttribute('tabindex', '-1');
	await expect(next).toHaveAttribute('tabindex', '0');

	await page.keyboard.press('Enter');
	await expect(page).toHaveURL(/referent=bosnia_srebrenica/);
	// A pairing the matrix counts and the quotation file has nothing for says so
	// rather than showing an empty list.
	await expect(evidenceOf(page)).toContainText('No counted occurrence carries that pairing.');
});

/* ---- several models ------------------------------------------------------- *
 * The published models had the same instructions and the same occurrences. What
 * these journeys hold is that the page lets none of them be read as the answer:
 * the one on screen is named, another is one click away and in the address, and
 * a contested passage carries every reading with the model that gave it.
 * --------------------------------------------------------------------------- */

test(
	'another model is one click away, and the address carries it',
	{ tag: '@a11y' },
	async ({ page }) => {
		await openUsage(page);
		const models = page.getByRole('group', { name: 'Show the labels of' });
		await expect(models.getByRole('button')).toHaveText(['Alder 1', 'Birch 2', 'Cedar 3']);
		await expect(models.getByRole('button', { name: 'Alder 1' })).toHaveAttribute(
			'aria-pressed',
			'true'
		);

		await models.getByRole('button', { name: 'Birch 2' }).click();
		await expect(page).toHaveURL(/\/usage\/\?run=2026-09-06-birch-v1$/);
		await expect(page.locator('section.status')).toContainText(
			'Every figure and download on this page shows Birch 2'
		);
		// The figures are Birch's: it read the French passage as law, not Bosnia.
		await matrixOf(page)
			.getByRole('button', { name: /^France × Genocide Convention.*: 1 occurrence/ })
			.click();
		const quotations = evidenceOf(page).locator('ol.quotations li');
		await expect(quotations).toHaveCount(1);
		await expect(quotations.locator('.position-label')).toHaveText('Rejects');
		// The choice travels with the selection, so the address is one citation.
		await expect(page).toHaveURL(/run=2026-09-06-birch-v1/);
		await expect(page).toHaveURL(/actor=France/);
		await expect(page.locator('#run-details')).toContainText('birch-2-2026-07-15');
		await expectNoAxeViolations(page);

		// The default is written as nothing, so a plain address follows it.
		await models.getByRole('button', { name: 'Alder 1' }).click();
		await expect(page).not.toHaveURL(/run=/);
	}
);

test('a shared address opens on its model, and an unpublished one says so', async ({ page }) => {
	await page.goto(`${usage}?run=2026-09-08-cedar-v1&actor=France&referent=bosnia_srebrenica`);
	await expect(page.locator('section.status')).toContainText('shows Cedar 3');
	await expect(evidenceOf(page).locator('ol.quotations li .position-label')).toHaveText([
		'Rejects',
		'Reports without a position'
	]);

	await page.goto(`${usage}?run=2025-01-01-elm-v1`);
	await expect(page.locator('section.status')).toContainText(
		'The address asks for the run 2025-01-01-elm-v1, which is not published here.'
	);
	await expect(page.locator('section.status')).toContainText('shows Alder 1');
});

test('a run that cannot be loaded says so and leaves the figures on their own model', async ({
	page
}) => {
	await page.route('**/data/usage/runs/2026-09-06-birch-v1/usage.json', (route) =>
		route.fulfill({ status: 404, body: '' })
	);
	await openUsage(page);
	await page
		.getByRole('group', { name: 'Show the labels of' })
		.getByRole('button', { name: 'Birch 2' })
		.click();
	const status = page.locator('section.status');
	await expect(status).toContainText('The labels of Birch 2 could not be loaded');
	await expect(page.locator('#run-details')).toContainText('alder-1-2026-08-01');

	await page.unroute('**/data/usage/runs/2026-09-06-birch-v1/usage.json');
	await status.getByRole('button', { name: 'Try again' }).click();
	await expect(status).toContainText('shows Birch 2');
});

test(
	'the models are compared pair by pair, with what agreement does not show',
	{ tag: '@a11y' },
	async ({ page }) => {
		await openUsage(page);
		const compared = page.locator('#model-agreement');
		await expect(compared).toContainText('It does not show that the label is right.');
		await expect(compared.getByRole('heading', { level: 3 })).toHaveText([
			'All 3 models',
			'Alder 1 and Birch 2',
			'Alder 1 and Cedar 3',
			'Birch 2 and Cedar 3',
			'Reading these tables',
			'The same model, asked twice'
		]);
		await expect(compared).toContainText('agree on every field for 2');

		const rows = compared
			.getByRole('region', { name: 'Agreement between Alder 1 and Birch 2', exact: true })
			.locator('tbody tr');
		await expect(rows).toHaveCount(5);
		await expect(rows.nth(0)).toContainText('verdict');
		// With every row in one category there is no chance agreement to correct for,
		// and a kappa of 0.00 would read as two models agreeing by luck alone.
		await expect(rows.nth(0)).toContainText('—');
		await expect(rows.nth(3)).toContainText('50.00%');
		// Three passages asked twice are no measurement, and get no rate.
		await expect(compared).toContainText(
			'Birch 2 was asked again about only 3 mentions, below the 200 needed for a rate.'
		);
		await expectNoAxeViolations(page);
	}
);

test('a contested quotation carries every other reading, each under its model', async ({
	page
}) => {
	await page.goto(`${usage}?actor=France&referent=bosnia_srebrenica`);
	const quotations = evidenceOf(page).locator('ol.quotations li');
	await expect(quotations).toHaveCount(2);

	// The models agreed about the second occurrence, so only the first is marked.
	await expect(quotations.nth(1).locator('.disputed')).toHaveCount(0);
	const disputed = quotations.nth(0).locator('.disputed');
	await expect(disputed).toContainText('The models read this differently');
	await expect(disputed.locator('dt')).toHaveText(['speaker position', 'function', 'referent']);
	// Two models with one reading are one reading, held by both.
	await expect(disputed.locator('dd').nth(0).locator('.reading')).toHaveText([
		'Asserts Alder 1',
		'Rejects Birch 2 and Cedar 3'
	]);
	await expect(disputed.locator('dd').nth(2).locator('.reading')).toHaveText([
		'Bosnia and Srebrenica Alder 1',
		'Genocide Convention and legal definition Birch 2'
	]);
});

test('the contested filter narrows the quotations and the URL carries it', async ({ page }) => {
	await page.goto(`${usage}?actor=Rwanda&referent=rwanda_1994`);
	const evidence = evidenceOf(page);
	await expect(evidence.locator('ol.quotations li')).toHaveCount(2);

	const filter = page.getByRole('checkbox', { name: /Model disagreements only/ });
	await expect(filter).toBeVisible();
	await filter.check();

	await expect(page).toHaveURL(/\?actor=Rwanda&referent=rwanda_1994&contested=1$/);
	await expect(evidence.locator('ol.quotations li')).toHaveCount(1);
	await expect(evidence.locator('ol.quotations li .disputed dt')).toHaveText('speaker position');
	// The denominator travels with the filtered count, so a narrowed list never
	// reads as the whole of what was behind the cell.
	await expect(evidence).toContainText('1 occurrence, of 2 behind this pairing');
});

test('a copied URL restores the contested filter', async ({ page }) => {
	await page.goto(`${usage}?actor=Rwanda&referent=rwanda_1994&contested=1`);
	await expect(page.getByRole('checkbox', { name: /Model disagreements only/ })).toBeChecked();
	await expect(
		page.locator('section[aria-labelledby="evidence-heading"] ol.quotations li')
	).toHaveCount(1);
	await expect(page).toHaveURL(/\/usage\/\?actor=Rwanda&referent=rwanda_1994&contested=1$/);
});

test('opening the page does not fetch the annotations or the concordance', async ({ page }) => {
	// Together 15 MB on the real payload, and needed only by a drill-down or the
	// contested list near the foot of the page (audit of 19 November 2026).
	const heavy: string[] = [];
	page.on('request', (request) => {
		const url = request.url();
		if (url.includes('/data/usage/occurrences.json') || url.includes('/data/kwic/genocide.json'))
			heavy.push(url);
	});
	await openUsage(page);
	await expect(matrixOf(page)).toBeVisible();
	await page.waitForLoadState('networkidle');
	expect(heavy).toEqual([]);

	await contestedOf(page).scrollIntoViewIfNeeded();
	await expect.poll(() => heavy.length).toBe(2);
});

test(
	'the reading list ranks the contested passages hardest first',
	{ tag: '@a11y' },
	async ({ page }) => {
		await openUsage(page);
		const figure = contestedOf(page);
		// The list's two files load when the reader reaches it, not on open.
		await figure.scrollIntoViewIfNeeded();
		const rows = figure.locator('ol > li');
		await expect(rows).toHaveCount(2);

		// Three fields apart in 2015 above one field apart in 2014: the order is how
		// much the models disagree, not the date.
		await expect(rows.nth(0)).toContainText('France');
		await expect(rows.nth(0)).toContainText('8 July 2015');
		await expect(rows.nth(0).locator('dt')).toHaveText([
			'speaker position',
			'function',
			'referent'
		]);
		await expect(rows.nth(0).locator('.reading .other')).toHaveText([
			'Rejects',
			'accusation or qualification',
			'Genocide Convention and legal definition'
		]);
		await expect(rows.nth(1)).toContainText('Rwanda');

		// The reader link idiom the chronology uses: the identifier is the link.
		await expect(rows.nth(0).getByRole('link').first()).toHaveAttribute(
			'href',
			`${base}/reader/SC07481-01?term=genocide&speech=SC07481-01-007&occurrence=SC07481-01-007%231`
		);
		await expect(rows.nth(0).getByRole('link', { name: 'concordance' })).toHaveAttribute(
			'href',
			`${base}/concordance?term=genocide&country=France&spv=S%2FPV.7481`
		);

		await expect(figure.locator('p.disclosure')).toContainText(
			'2 of 2 contested mentions are shown, out of 4 compared.'
		);
		await expect(figure).toContainText('the models can agree on the same mistake');

		await expectNoAxeViolations(page);
	}
);

test(
	'cases over time says how many of each count another model labelled differently',
	{ tag: '@a11y' },
	async ({ page }) => {
		await openUsage(page);
		const figure = timelineOf(page);
		await figure.getByText('View the stacked counts as a table').click();
		await expect(figure.locator('.table-note')).toContainText('Birch 2');

		// The count keeps its link and its own accessible name; the disagreement is
		// text beside it. A year without the case carries neither.
		const rwanda = figure.locator('tbody tr', { hasText: '1994' }).locator('td').nth(1);
		await expect(rwanda.getByRole('link')).toHaveText('2');
		await expect(rwanda.locator('.differ')).toHaveText('1 differs');
		const after = figure.locator('tbody tr', { hasText: '1995' }).locator('td').nth(1);
		await expect(after).toHaveText('0');

		// The tooltip says the same, with what a difference is.
		const plot = figure.locator('.chart svg');
		await plot.scrollIntoViewIfNeeded();
		const box = (await plot.boundingBox())!;
		await page.mouse.move(box.x + box.width * 0.25, box.y + box.height * 0.4);
		await expect(figure.locator('.chart')).toContainText(': 2, 1 differs');
		await expect(figure.locator('.chart')).toContainText('at least one different label');
		await page.mouse.move(0, 0);

		await expectNoAxeViolations(page);
	}
);

test('a build with one model shows no comparison', { tag: '@a11y' }, async ({ page }) => {
	const body = await readFile(
		new URL('../fixtures/data/usage/usage.json', import.meta.url),
		'utf8'
	);
	const payload = JSON.parse(body) as { runs: unknown[]; agreement: unknown; contested: unknown };
	// The artefact's own shape for one published run: same keys, nothing compared.
	payload.runs = payload.runs.slice(0, 1);
	payload.contested = { compared: 0, any: 0, fields: {} };
	payload.agreement = {
		state: 'none',
		pairs: [],
		consensus: {
			state: 'none',
			run_ids: [],
			overlap: 0,
			unanimous_all: 0,
			contested_any: 0,
			fields: [],
			function_unanimous: 0,
			function_unanimous_share: null
		},
		retest: []
	};
	await page.route('**/data/usage/usage.json', (route) =>
		route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(payload) })
	);

	const labels = JSON.parse(
		await readFile(new URL('../fixtures/data/usage/occurrences.json', import.meta.url), 'utf8')
	) as { occurrences: { contested: string[]; alts: object }[] };
	for (const occurrence of labels.occurrences)
		Object.assign(occurrence, { contested: [], alts: {} });
	await page.route('**/data/usage/occurrences.json', (route) =>
		route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(labels) })
	);

	// Interception sees browser requests, and the first load of a page is answered
	// by the server. Arriving from another section runs the view's load in the
	// browser, which is where the variant payload can be substituted. A chart
	// drawn on the Overview means the page has hydrated and the router owns the
	// link; a click before that is a full page load, answered by the server.
	await page.goto(`${base}/`);
	await expect(page.locator('.chart svg').first()).toBeVisible();
	await page
		.getByRole('navigation', { name: 'Sections' })
		.getByRole('link', { name: 'Usage' })
		.click();
	await expect(
		page.getByRole('heading', { name: 'What the word was doing', level: 1 })
	).toBeVisible();

	// The status is untouched; everything that needs a second model is gone.
	await expect(page.locator('section.status')).toContainText('Alder 1 read the mentions.');
	await expect(page.getByRole('group', { name: 'Show the labels of' })).toHaveCount(0);
	await expect(page.locator('#model-agreement')).toHaveCount(0);
	await expect(contestedOf(page)).toHaveCount(0);
	await timelineOf(page).getByText('View the stacked counts as a table').click();
	await expect(timelineOf(page).locator('table')).toBeVisible();
	await expect(timelineOf(page).locator('.table-note, .differ')).toHaveCount(0);
	await expect(timelineOf(page)).not.toContainText('another model');

	// And the filter, even with a cell open: an empty shell is not the honest
	// shape here, an absence is.
	await matrixOf(page)
		.getByRole('button', { name: /^Rwanda × Rwanda \(1994\): 2 occurrences/ })
		.click();
	await expect(
		page.locator('section[aria-labelledby="evidence-heading"] ol.quotations li')
	).toHaveCount(2);
	await expect(page.getByRole('checkbox', { name: /Model disagreements only/ })).toHaveCount(0);
	await expect(evidenceOf(page).locator('.disputed')).toHaveCount(0);

	await expectNoAxeViolations(page);
});

test('column labels sort highest occurrence counts first and retain the order after reload', async ({
	page
}) => {
	await openUsage(page);
	const matrix = matrixOf(page);
	const header = matrix
		.locator('thead')
		.getByRole('button', { name: 'Bosnia and Srebrenica', exact: true });
	await header.click();
	await expect(matrix.locator('th[aria-sort="descending"]')).toContainText('Bosnia and Srebrenica');
	await expect(matrix.getByLabel('Ordered by')).toHaveValue('referent:bosnia_srebrenica');
	const counts = await matrix
		.locator('tbody tr')
		.evaluateAll((rows) =>
			rows.map((row) => Number(row.querySelectorAll('td')[1]?.textContent?.trim() || 0))
		);
	expect(counts).toEqual([...counts].sort((a, b) => b - a));
	await expect(page).toHaveURL(/sort=referent%3Abosnia_srebrenica/);
	await page.reload();
	await expect(matrix.locator('th[aria-sort="descending"]')).toContainText('Bosnia and Srebrenica');
	await expect(matrix.getByLabel('Ordered by')).toHaveValue('referent:bosnia_srebrenica');
});

test(
	'the victim figures say they are model-derived and that the grouping is an unchecked AI draft',
	{ tag: '@a11y' },
	async ({ page }) => {
		await openUsage(page);
		const figureOf = (name: string) =>
			page.locator('figure.figure').filter({ has: page.getByRole('heading', { name, level: 2 }) });

		const byDecade = figureOf('Who is named as the victim');
		await expect(byDecade.locator('.provenance')).toHaveText('Model-derived · experimental');
		// The peoples first, the group that names none under the rule.
		await expect(byDecade.locator('tbody th')).toHaveText([
			'Bosniaks (Bosnian Muslims)',
			'Tutsi',
			'Victims and survivors (unspecified)'
		]);
		await expect(byDecade.locator('thead th').nth(1)).toHaveText('1990s');
		await expect(byDecade).toContainText(
			'The 1,328 rows of the grouping table were drafted by AI and none has yet been checked by a person.'
		);

		const naming = figureOf('Naming a people, or not');
		await expect(naming.locator('.provenance')).toHaveText('Model-derived · experimental');
		await expect(naming).toContainText('drafted by AI');

		const byActor = figureOf('Which delegations name which people');
		await expect(byActor.locator('.provenance')).toHaveText('Model-derived · experimental');
		// Rwanda's unspecified victims do not count towards its rank; the name breaks the tie.
		await expect(byActor.locator('tbody th')).toHaveText(['France', 'Rwanda']);
		await expect(byActor.locator('thead th')).toHaveText([
			'Delegation',
			'Bosniaks (Bosnian Muslims)',
			'Tutsi',
			'All'
		]);

		await byActor.scrollIntoViewIfNeeded();
		await expectNoAxeViolations(page);
	}
);

test('row labels sort the referents by that delegation’s counts and retain the order after reload', async ({
	page
}) => {
	await openUsage(page);
	const matrix = matrixOf(page);
	const heads = () =>
		matrix
			.locator('thead th button')
			.evaluateAll((buttons) => buttons.map((button) => button.textContent?.trim()));
	await matrix
		.locator('tbody th')
		.getByRole('button', { name: /^France/ })
		.click();
	await expect(matrix.locator('tbody th[aria-sort="descending"]')).toContainText('France');
	await expect(page.getByLabel('Column order')).toHaveValue('France');
	// France placed Bosnia twice and the Convention once, so those two lead.
	expect((await heads()).slice(0, 2)).toEqual([
		'Bosnia and Srebrenica',
		'Genocide Convention and legal definition'
	]);
	await expect(page).toHaveURL(/columns=France/);
	await page.reload();
	// The order is read back from the URL once the page has hydrated, which under
	// the load of the whole suite can take longer than the default five seconds.
	await expect(matrix.locator('tbody th[aria-sort="descending"]')).toContainText('France', {
		timeout: 15_000
	});
	expect((await heads())[0]).toBe('Bosnia and Srebrenica');
});

test('a non-default usage deep link fetches only that run’s occurrences and keeps ?run= on evidence links', async ({
	page
}) => {
	const requested: string[] = [];
	page.on('request', (req) => {
		if (req.url().includes('/usage/')) requested.push(req.url());
	});
	await page.goto(`${base}/usage/?run=2026-09-06-birch-v1&actor=Rwanda&referent=rwanda_1994`, {
		waitUntil: 'networkidle'
	});
	const evidence = evidenceOf(page);
	await expect(evidence.locator('ol.quotations li').first()).toBeVisible();
	expect(requested.some((url) => url.endsWith('/usage/occurrences.json'))).toBe(false);
	expect(
		requested.some((url) => url.endsWith('/usage/runs/2026-09-06-birch-v1/occurrences.json'))
	).toBe(true);
	await expect(
		evidence.getByRole('link', { name: /Read the whole speech/i }).first()
	).toHaveAttribute('href', /run=2026-09-06-birch-v1/);
	await expect(evidence.getByRole('link', { name: /See in concordance/i }).first()).toHaveAttribute(
		'href',
		/run=2026-09-06-birch-v1/
	);
});

test('concordance accepts the default run id cleanly and recovers an unknown run without trapping Back', async ({
	page
}) => {
	await page.goto(`${base}/concordance/?referent=rwanda_1994&run=2026-09-01-alder-v1`, {
		waitUntil: 'networkidle'
	});
	await expect(page.locator('text=not published')).toHaveCount(0);
	await expect(page).not.toHaveURL(/run=2026-09-01-alder-v1/);

	// Navigate from Overview to an invalid ?run= on Concordance, then press Back:
	// recovery must replaceState rather than pushState, so Back returns to Overview.
	await page.goto(`${base}/`, { waitUntil: 'networkidle' });
	await page.goto(`${base}/concordance/?run=does-not-exist`, { waitUntil: 'networkidle' });
	await expect(page).not.toHaveURL(/run=does-not-exist/);
	await page.goBack({ waitUntil: 'networkidle' });
	await expect(page).not.toHaveURL(/\/concordance/);
});
