/**
 * The densest route on the site, and until now the only one with no journey.
 *
 * It had none because it could not have one: `series/quarterly.json`,
 * `series/monthly.json` and `series/breakdowns.json` were absent from the
 * fixtures, so `/chronology` answered 500 and every spec that tried to visit it
 * failed at the door. Six plates, the calendar, the change-point test and the
 * split were therefore the least-tested code in the project — which is a
 * plausible reason this page accumulated a P0 and four P1s in review while
 * better-covered routes did not.
 *
 * Since November 2026 the fixtures also carry `series/decomposition.json`, so
 * the seventh plate, *Agenda or usage?*, is drawn and scanned with the rest.
 *
 * The fixtures carry all three states the calendar can draw — months divided
 * by, months too thin to divide by, and months the Council did not sit in —
 * because a fixture that holds only one cannot catch the day two of them merge.
 */
import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';
import { readFile } from 'node:fs/promises';
import { base } from '../../playwright.config';

test(
	'the chronology draws its seven plates from the artefacts',
	{ tag: '@a11y' },
	async ({ page }) => {
		const response = await page.goto(`${base}/chronology/`);
		expect(response?.status()).toBe(200);

		await expect(page.getByRole('heading', { name: 'Chronology', level: 1 })).toBeVisible();
		for (const plate of [
			'The reading set, year by year',
			'The word list over time',
			'Testing for a change in the rate',
			'Agenda or usage?',
			"The vocabulary's calendar",
			'The same twelve months, pooled',
			'Who says it, and in what debate'
		]) {
			await expect(page.getByRole('heading', { name: plate })).toBeVisible();
		}
		// The page's one citable result follows the word list it tests rather than
		// sitting fifth of six (review of 19 September 2026): the running head lists
		// the plates in the order the page prints them.
		await expect(
			page.getByRole('navigation', { name: 'Figures on this page' }).getByRole('link')
		).toHaveText([
			'Reading set',
			'Word list',
			'Rate change',
			'Agenda or usage?',
			'Calendar',
			'Monthly pattern',
			'Speakers & debates'
		]);
		await expect(
			page.getByRole('navigation', { name: 'Figures on this page' }).getByRole('link').first()
		).toHaveAttribute('title', 'The reading set, year by year');

		const { violations } = await new AxeBuilder({ page }).analyze();
		expect(violations).toEqual([]);
	}
);

/**
 * The word list's table, picked out by its own summary rather than by position:
 * the reading-set plate above it has carried a table too since November 2026.
 */
const plottedTable = (page: Page) =>
	page.locator('details.data-table').filter({
		has: page.locator('summary', { hasText: 'View the plotted values as a table' })
	});

test('a term the artefact does not carry is dropped, not fatal', async ({ page }) => {
	// The page opens on four named terms and the fixture lexicon carries one.
	// The chart had always filtered on "is this measure in the payload"; the
	// table had not, so an absent term reached `allMeasures[name][unit]` and
	// took the whole route down with a 500 rather than showing the three plates
	// that had nothing to do with it.
	await page.goto(`${base}/chronology/`);

	const table = plottedTable(page);
	await table.locator('summary').click();
	const headers = table.locator('thead th');
	await expect(headers).toHaveText(['Period', 'genocide']);
	await expect(table.locator('tbody tr')).toHaveCount(3);
});

test('every plotted value opens the passages behind it', async ({ page }) => {
	// The chart offers this on a click. Until the table carried the same links a
	// click was the only way to it, on a page where the grid, the pooled months
	// and the split all carry links in their own tables.
	await page.goto(`${base}/chronology/`);
	const table = plottedTable(page);
	await table.locator('summary').click();

	const row = table.locator('tbody tr').filter({ hasText: '1994' }).first();
	const value = row.getByRole('link').first();
	await expect(value).toHaveAttribute(
		'href',
		`${base}/concordance?term=genocide&from=1994&to=1994`
	);

	// Reached the way a keyboard reader reaches it, not by a synthetic click.
	await value.focus();
	await page.keyboard.press('Enter');
	await expect(page).toHaveURL(/from=1994&to=1994/);
});

test('the calendar tells a withheld month from one the Council did not sit in', async ({
	page
}) => {
	await page.goto(`${base}/chronology/`);
	const grid = page.locator('svg.grid');
	await expect(grid).toBeVisible();

	const counts = await grid.evaluate((svg) => {
		const cells = [...svg.querySelectorAll('rect')].filter((r) => r.querySelector('title'));
		const bucket = { drawn: 0, withheld: 0, unobserved: 0 };
		for (const cell of cells) {
			const title = cell.querySelector('title')?.textContent ?? '';
			if (/withheld/.test(title)) bucket.withheld += 1;
			else if (/held no speeches/.test(title)) bucket.unobserved += 1;
			else bucket.drawn += 1;
		}
		const hatched = cells.filter((r) => (r.getAttribute('fill') ?? '').includes('url(')).length;
		const key = [...svg.querySelectorAll('text')]
			.map((t) => t.textContent ?? '')
			.filter((t) => /no rate|no sitting/.test(t));
		return { cells: cells.length, ...bucket, hatched, key };
	});

	// The complete grid, and every cell in exactly one state.
	expect(counts.cells).toBe(36);
	expect(counts.drawn + counts.withheld + counts.unobserved).toBe(36);
	expect(counts.withheld).toBeGreaterThan(0);
	expect(counts.unobserved).toBeGreaterThan(0);

	// The hatch means one thing, and the key counts exactly what it marks. Both
	// refusals used to be hatched while the key named only the first of them.
	expect(counts.hatched).toBe(counts.withheld);
	expect(counts.key).toEqual([`no rate (${counts.withheld})`, `no sitting (${counts.unobserved})`]);
});

/**
 * The chronology with a variant monthly artefact.
 *
 * Interception sees browser requests, and the first load of a page is answered
 * by the server, so the variant is served on a client-side navigation from the
 * concordance, where the page's load runs in the browser.
 */
async function chronologyWithMonthly(page: Page, change: (monthly: MonthlyFixture) => void) {
	const monthly = JSON.parse(
		await readFile(new URL('../fixtures/data/series/monthly.json', import.meta.url), 'utf8')
	) as MonthlyFixture;
	change(monthly);
	await page.route('**/data/series/monthly.json', (route) => route.fulfill({ json: monthly }));
	await page.goto(`${base}/concordance/`);
	await expect(page.locator('.status')).toContainText('4 of 4 lines');
	await page
		.getByRole('navigation', { name: 'Sections' })
		.getByRole('link', { name: /Chronology/ })
		.click();
	await expect(page.getByRole('heading', { name: 'Chronology', level: 1 })).toBeVisible();
}

interface MonthlyFixture {
	sufficient: boolean[];
	terms: Record<string, unknown>;
	month_of_year: { measures: Record<string, unknown> };
}

const calendarOf = (page: Page) =>
	page.locator('figure.figure').filter({
		has: page.getByRole('heading', { name: "The vocabulary's calendar", level: 2 })
	});

test(
	'a calendar with no month to draw offers the same measure by year',
	{ tag: '@a11y' },
	async ({ page }) => {
		await chronologyWithMonthly(page, (monthly) => {
			monthly.sufficient = monthly.sufficient.map(() => false);
		});
		const calendar = calendarOf(page);
		await expect(calendar.locator('p.empty')).toContainText('No month reached 6 speeches.');
		await expect(new AxeBuilder({ page }).analyze()).resolves.toMatchObject({ violations: [] });

		// The way out goes to the word list, by year, with focus on the plate's
		// own title rather than on its entry in the running head.
		await calendar.getByRole('button', { name: 'Show genocide by year' }).click();
		const title = page.locator('#the-word-list-over-time h2 a');
		await expect(title).toBeFocused();
		await expect(title).toBeInViewport();
		await expect(page.getByRole('combobox', { name: 'Time interval' })).toHaveValue('year');
		await expect(page.getByRole('button', { name: /^genocide/ }).first()).toHaveAttribute(
			'aria-pressed',
			'true'
		);
	}
);

test('a calendar with no measure in the data offers the yearly series instead', async ({
	page
}) => {
	await chronologyWithMonthly(page, (monthly) => {
		monthly.terms = {};
		monthly.month_of_year.measures = {};
	});
	const calendar = calendarOf(page);
	await expect(calendar.locator('p.empty')).toContainText('This measure is not in the data.');
	await calendar.getByRole('button', { name: 'Show the word list by year' }).click();
	await expect(page.locator('#the-word-list-over-time h2 a')).toBeFocused();
});

test('the calendar stays legible at a phone width', async ({ page }) => {
	// The grid used to be drawn at a fixed 1,220 user units and scaled into its
	// column, which at 390px rendered every label at 2.52 CSS pixels.
	await page.setViewportSize({ width: 390, height: 780 });
	await page.goto(`${base}/chronology/`);
	const grid = page.locator('svg.grid');
	await expect(grid).toBeVisible();

	// Polled: the drawing is built from its measured column, so the first frame
	// carries the size it was rendered at on the server and the observer corrects
	// it on the next one.
	await expect
		.poll(
			() =>
				grid.evaluate((svg) => {
					const box = svg.getBoundingClientRect();
					const viewBox = Number((svg.getAttribute('viewBox') ?? '0 0 1 1').split(' ')[2]);
					const scale = box.width / viewBox;
					const sizes = [...svg.querySelectorAll('text')].map(
						(t) => Number(t.getAttribute('font-size')) * scale
					);
					return Math.round(Math.min(...sizes) * 10) / 10;
				}),
			{ message: 'the smallest label the calendar draws, in CSS pixels' }
		)
		.toBeGreaterThanOrEqual(10);

	// And the page still does not scroll sideways at the reflow width.
	expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});

test('the band is the meeting-clustered interval where the artefact carries one', async ({
	page
}) => {
	// The fixture carries both intervals for 1994: Wilson 8.07%–41.62% and,
	// from resampling whole meetings, 5.00%–45.00%. The chart's tooltip states
	// the interval the band is drawn from, so it is the one to read back.
	await page.goto(`${base}/chronology/`);
	const figure = page.locator('figure.figure').filter({
		has: page.getByRole('heading', { name: 'The word list over time', level: 2 })
	});
	const plot = figure.locator('.chart').first();
	await expect(plot.locator('svg')).toBeVisible({ timeout: 15_000 });
	// The middle of the plot is 1994, the middle of the three fixture years.
	await plot.hover();
	await expect(plot).toContainText('5.00%–45.00%');
	await expect(plot).not.toContainText('8.07%–41.62%');
});

test('the rate test draws its split, and an unaccepted one says it is not a finding', async ({
	page
}) => {
	// The fixture's one split, in 1994, has p = 0.31 against a per-test 0.025.
	await page.goto(`${base}/chronology/`);
	const figure = page.locator('figure.figure').filter({
		has: page.getByRole('heading', { name: 'Testing for a change in the rate', level: 2 })
	});
	const drawing = figure.locator('.ratesplit svg');
	await expect(drawing).toBeVisible();
	await expect(drawing).toHaveAccessibleName(/before 1994, .* from 1994\./);
	// Dashed, in the drawing and in words.
	await expect(drawing.locator('path[stroke-dasharray="6 4"]').first()).toBeAttached();
	const verdicts = figure.locator('ul.verdicts li');
	await expect(verdicts).toHaveCount(2);
	await expect(verdicts.first()).toContainText('does not clear the corrected threshold');
	await expect(verdicts.first()).toContainText('Drawn dashed: a best split, not a finding.');
	// The same test again without the presidency's procedural turns.
	await expect(verdicts.nth(1)).toContainText('Without procedural turns.');
	await expect(verdicts.nth(1)).toContainText('does not clear the threshold');
});

/** The chronology, or another route, with one artefact changed (served on a client navigation). */
async function routeWith<T>(
	page: Page,
	file: string,
	change: (artefact: T) => void,
	link: RegExp = /Chronology/
) {
	const artefact = JSON.parse(
		await readFile(new URL(`../fixtures/data/${file}`, import.meta.url), 'utf8')
	) as T;
	change(artefact);
	await page.route(`**/data/${file}`, (route) => route.fulfill({ json: artefact }));
	await page.goto(`${base}/concordance/`);
	await expect(page.locator('.status')).toContainText('4 of 4 lines');
	await page
		.getByRole('navigation', { name: 'Sections' })
		.getByRole('link', { name: link })
		.click();
}

interface SplitRow {
	period: number;
	category: string;
	held: number;
	speech_rate: number | null;
}

test('a split cell too thin for a rate is withheld in the table and leaves the axis alone', async ({
	page
}) => {
	// The fixture's E10 in 2023 held 4 speeches against a minimum of 20. The
	// variant also gives it the rate a payload from before the rule would have
	// carried, 1 in 1, which used to set the axis to 100%.
	await routeWith<{ measures: { genocide: { speaker_group: { rows: SplitRow[] } } } }>(
		page,
		'series/breakdowns.json',
		(artefact) => {
			const row = artefact.measures.genocide.speaker_group.rows.find(
				(r) => r.period === 2023 && r.category === 'E10'
			)!;
			row.speech_rate = 1;
		}
	);
	const figure = page.locator('figure.figure').filter({
		has: page.getByRole('heading', { name: 'Who says it, and in what debate', level: 2 })
	});
	const table = figure.locator('details.data-table');
	await table.locator('summary').click();
	const thin = table.locator('tbody tr').filter({ hasText: '2023' }).filter({ hasText: 'E10' });
	await expect(thin.locator('td').nth(4)).toHaveText('withheld');
	const kept = table.locator('tbody tr').filter({ hasText: '1994' }).filter({ hasText: 'P5' });
	await expect(kept.locator('td').nth(4)).toHaveText('25.00%');

	// The axis is scaled to the drawn rates, the largest 25%: no tick past it.
	const svg = figure.locator('.chart svg').first();
	await expect(svg).toBeVisible({ timeout: 15_000 });
	const ticks = await svg.evaluate((node) =>
		[...node.querySelectorAll('text')]
			.map((t) => (t.textContent ?? '').trim())
			.filter((t) => /^\d+%$/.test(t))
			.map((t) => Number(t.slice(0, -1)))
	);
	expect(ticks.length).toBeGreaterThan(1);
	expect(Math.max(...ticks)).toBeLessThanOrEqual(25);
});

test('the quarterly table says withheld for a quarter too thin for a rate', async ({ page }) => {
	// 2023-Q4 held 10 speeches against the quarterly fixture's minimum of 25.
	await page.goto(`${base}/chronology/`, { waitUntil: 'networkidle' });
	await page.getByRole('combobox', { name: 'Time interval' }).selectOption('quarter');
	const figure = page.locator('figure.figure').filter({
		has: page.getByRole('heading', { name: 'The word list over time', level: 2 })
	});
	const table = figure.locator('details.data-table');
	await table.locator('summary').click();
	await expect(table.locator('tbody tr')).toHaveCount(12);
	const last = table.locator('tbody tr').filter({ hasText: '2023-Q4' });
	await expect(last.locator('td').nth(1)).toHaveText('withheld');
	const before = table.locator('tbody tr').filter({ hasText: '2023-Q3' });
	await expect(before.locator('td').nth(1)).toHaveText('8.00%');
	await expect(figure).toContainText('1 quarter held fewer than 25 speeches');
});

interface AnnualFixture {
	sufficient: boolean[];
	terms: Record<string, Record<string, unknown>>;
}

/** The annual fixture with its last year withheld: counts kept, every rate null. */
function withholdLastYear(annual: AnnualFixture) {
	annual.sufficient[2] = false;
	const term = annual.terms.genocide!;
	for (const key of [
		'speech_rate',
		'speech_rate_low',
		'speech_rate_high',
		'speech_rate_cluster_low',
		'speech_rate_cluster_high',
		'token_rate'
	]) {
		(term[key] as (number | null)[])[2] = null;
	}
}

test('the chronology still draws, and says withheld, with a null annual rate', async ({ page }) => {
	await routeWith<AnnualFixture>(page, 'series/annual.json', withholdLastYear);
	await expect(page.getByRole('heading', { name: 'Chronology', level: 1 })).toBeVisible();
	const figure = page.locator('figure.figure').filter({
		has: page.getByRole('heading', { name: 'The word list over time', level: 2 })
	});
	await expect(figure.locator('.chart svg').first()).toBeVisible({ timeout: 15_000 });
	const table = figure.locator('details.data-table');
	await table.locator('summary').click();
	await expect(
		table.locator('tbody tr').filter({ hasText: '2023' }).locator('td').nth(1)
	).toHaveText('withheld');
	await expect(
		table.locator('tbody tr').filter({ hasText: '1994' }).locator('td').nth(1)
	).toHaveText('20.00%');
	await expect(page.locator('main')).not.toContainText('NaN');
});

test('the overview still draws with a null annual rate', async ({ page }) => {
	await routeWith<AnnualFixture>(page, 'series/annual.json', withholdLastYear, /Overview/);
	const figure = page.locator('figure.figure').filter({
		has: page.getByRole('heading', { name: /Occurrences and share of speeches/, level: 2 })
	});
	await expect(figure.locator('.chart svg').first()).toBeVisible({ timeout: 15_000 });
	await expect(page.locator('main')).not.toContainText('NaN');
	await expect(page.getByText('Internal Error')).toHaveCount(0);
});

interface EventsFixture {
	events: { date: string; year: number; label: string }[];
}

for (const width of [390, 1440]) {
	test(`a reference date is drawn under its own year at ${width}px`, async ({ page }) => {
		// The rail is a second grid with its axis hidden. While each grid found its
		// own left edge, a tick stood 43px before its year.
		await routeWith<EventsFixture>(page, 'series/events.json', (artefact) => {
			const [first] = artefact.events;
			for (const year of [1992, 2023]) {
				artefact.events.push({ ...first!, year, date: `${year}-01-01`, label: `In ${year}` });
			}
		});
		const svg = page.locator('#the-word-list-over-time .chart svg').first();
		await expect(svg).toBeVisible({ timeout: 15_000 });
		// After the navigation, which goes through a menu on a phone.
		await page.setViewportSize({ width, height: 900 });

		const measure = () =>
			svg.evaluate((node) => {
				const middle = (element: Element) => {
					const box = element.getBoundingClientRect();
					return box.x + box.width / 2;
				};
				const years = [...node.querySelectorAll('text')]
					.filter((text) => /^\d{4}$/.test((text.textContent ?? '').trim()))
					.map(middle);
				// A tick is a 3 by 12 rectangle, drawn as a path; nothing else is.
				const ticks = [...node.querySelectorAll('path')]
					.filter((path) => {
						const box = path.getBoundingClientRect();
						return box.width > 1.5 && box.width < 5 && box.height > 9 && box.height < 15;
					})
					.map(middle);
				const sorted = (values: number[]) => values.sort((a, b) => a - b);
				// The widest y label still has to be inside the drawing.
				const left = Math.min(
					...[...node.querySelectorAll('text')].map((text) => text.getBoundingClientRect().x)
				);
				const drawing = node.getBoundingClientRect();
				return {
					years: sorted(years),
					ticks: sorted(ticks),
					inside: left >= drawing.x,
					redrawn: drawing.width <= window.innerWidth
				};
			});
		// Polled: the chart follows its column a frame late, and its ticks grow
		// into place.
		await expect
			.poll(async () => {
				const { years, ticks, redrawn } = await measure();
				return [years.length, ticks.length, redrawn];
			})
			.toEqual([3, 3, true]);
		const { years, ticks, inside } = await measure();
		ticks.forEach((tick, index) => expect(Math.abs(tick - years[index]!)).toBeLessThan(1));
		expect(inside).toBe(true);
	});
}

test('the share without procedural turns is a unit of its own, by year only', async ({ page }) => {
	await page.goto(`${base}/chronology/?unit=substantive_rate`);
	const unit = page.getByRole('combobox', { name: 'Unit', exact: true }).first();
	await expect(unit).toHaveValue('substantive_rate');
	const table = page
		.locator('figure.figure')
		.filter({ has: page.getByRole('heading', { name: 'The word list over time', level: 2 }) })
		.locator('details.data-table');
	await table.locator('summary').click();
	// The fixture's 1992 holds too few substantive turns for a rate; 1994's is a quarter.
	await expect(table.locator('tbody tr').nth(0)).toContainText('withheld');
	await expect(table.locator('tbody tr').nth(1)).toContainText('25.00%');

	await page.getByRole('combobox', { name: 'Time interval' }).selectOption('quarter');
	await expect(unit).toHaveValue('speech_rate');
});
