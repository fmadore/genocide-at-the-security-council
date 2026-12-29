/**
 * The fetch boundary: what it caches, and what it refuses.
 *
 * `data.ts` is the only place the dashboard meets the pipeline's artefacts, so
 * it is where a malformed or missing file has to become a sentence a reader can
 * act on rather than a blank chart. Two of its behaviours are load-bearing and
 * invisible when they work — a failed request being evicted so a retry can
 * succeed, and a successful one being fetched once — so both are pinned here.
 *
 * `json()` already takes the fetcher as an argument, so nothing below touches
 * the network or the filesystem.
 */

import { describe, expect, it, vi } from 'vitest';

/**
 * A fresh copy of the module for each test.
 *
 * The cache in `data.ts` lives at module scope, deliberately: it is what stops
 * a 10 MB concordance being fetched twice as a reader moves between views. That
 * also makes it shared state between tests, and a suite that passes only in the
 * order it happens to be written in is worse than no suite. Each test gets its
 * own module instance instead.
 */
async function fresh() {
	vi.resetModules();
	return import('./data');
}

function responder(payload: unknown, options: { ok?: boolean; status?: number } = {}) {
	const calls = { count: 0 };
	const respond = () => {
		calls.count += 1;
		return Promise.resolve({
			ok: options.ok ?? true,
			status: options.status ?? 200,
			json: () => Promise.resolve(payload)
		} as Response);
	};
	return { fetcher: respond as unknown as typeof fetch, calls };
}

const meta = { script: '04_series.py', generated: '2026-08-09T08:54:11Z' };

const annualPayload = (overrides: Record<string, unknown> = {}) => ({
	meta,
	periods: [1992, 1993],
	corpus: { speeches: [12, 14], words: [900, 1100], meetings: [3, 4] },
	terms: {},
	substantive: { speeches: [8, 9], sufficient: [true, true], terms: {} },
	...overrides
});

describe('the cache in front of the artefacts', () => {
	it('drops a failed request so the reader can try again', async () => {
		const { annual } = await fresh();
		const failure = responder(null, { ok: false, status: 503 });
		await expect(annual(failure.fetcher)).rejects.toThrow(/503/);

		// The concordance offers a "Try again" button, and it only works because
		// the rejected promise is deleted from the cache rather than kept and
		// re-thrown for the rest of the session.
		const recovery = responder(annualPayload());
		await expect(annual(recovery.fetcher)).resolves.toMatchObject({ periods: [1992, 1993] });
		expect(recovery.calls.count).toBe(1);
	});

	it('fetches one artefact once, however many views ask for it', async () => {
		const { annual } = await fresh();
		const { fetcher, calls } = responder(annualPayload());
		await annual(fetcher);
		await annual(fetcher);
		expect(calls.count).toBe(1);
	});

	it('holds three concordances and drops the least recently read', async () => {
		const { kwic } = await fresh();
		const line = (term: string) => ({ meta, term, lines: [] });
		const fetchers = Object.fromEntries(
			['a', 'b', 'c', 'd'].map((term) => [term, responder(line(term))])
		);
		const load = (term: string) => kwic(term, fetchers[term]!.fetcher);

		await load('a');
		await load('b');
		await load('c');
		// `a` is the oldest by insertion but the most recently *read*, and the
		// ceiling is about what a reader is moving between, not what they opened
		// first. Reading it again is what keeps it.
		await load('a');
		await load('d');

		await load('a');
		expect(fetchers.a!.calls.count, 'a was read most recently and should be held').toBe(1);
		await load('b');
		expect(fetchers.b!.calls.count, 'b was the least recently read of four').toBe(2);
	});

	it('goes through each page’s own fetch while prerendering', async () => {
		// SvelteKit inlines into a prerendered page the responses that page's
		// own `fetch` returned. A cache shared across pages would leave every
		// page after the first without the files an earlier one had asked for.
		vi.resetModules();
		vi.doMock('$app/env', () => ({ browser: false }));
		try {
			const { annual } = await import('./data');
			const first = responder(annualPayload());
			const second = responder(annualPayload());
			await annual(first.fetcher);
			await annual(second.fetcher);
			expect(first.calls.count).toBe(1);
			expect(second.calls.count).toBe(1);
		} finally {
			vi.doUnmock('$app/env');
		}
	});

	it('keeps every small artefact for the whole session', async () => {
		const { annual, kwic } = await fresh();
		const series = responder(annualPayload());
		await annual(series.fetcher);
		// The bounded families must not evict anything outside themselves: the
		// dozen files a route needs to render are small, and every one of them is
		// wanted again the moment the reader goes back.
		for (const term of ['a', 'b', 'c', 'd', 'e']) {
			await kwic(term, responder({ meta, term, lines: [] }).fetcher);
		}
		await annual(series.fetcher);
		expect(series.calls.count).toBe(1);
	});
});

describe('what a bad response is turned into', () => {
	it('names the unavailable file and status and offers a recovery action', async () => {
		const { collocates } = await fresh();
		const { fetcher } = responder(null, { ok: false, status: 404 });
		await expect(collocates(fetcher)).rejects.toThrow(
			/Could not load lexical\/collocates\.json \(HTTP 404\)/
		);
		await expect(collocates(fetcher)).rejects.toThrow(/Try again or reload/);
	});

	it('tells a dead connection from a file this release does not carry', async () => {
		const { collocates } = await fresh();
		// What a browser hands back when it cannot reach the origin at all, and
		// what the service worker rethrows when the file is in no cache either.
		const offline = (() =>
			Promise.reject(new TypeError('Failed to fetch'))) as unknown as typeof fetch;

		// The browser's own words name neither the problem nor the way out, and
		// the concordance and the reader print this sentence to the reader.
		await expect(collocates(offline)).rejects.toThrow(/Could not reach lexical\/collocates\.json/);
		await expect(collocates(offline)).rejects.toThrow(/no connection to the site/);
		await expect(collocates(offline)).rejects.toThrow(/Reconnect and reload/);
		// Not the status sentence: a 404 says the file is not in this release,
		// and the two recoveries are different.
		await expect(collocates(offline)).rejects.not.toThrow(/HTTP/);
	});

	it('names every missing field at once rather than one per attempt', async () => {
		const { annual } = await fresh();
		const { fetcher } = responder({ meta, periods: [1992] });
		// Reported together because a reader fixing an artefact by hand should
		// not have to reload three times to find out what else is absent.
		await expect(annual(fetcher)).rejects.toThrow(/missing required field\(s\): corpus, terms/);
	});

	it('tells a field that is absent from one that is the wrong kind', async () => {
		const { annual } = await fresh();
		const { fetcher } = responder(annualPayload({ periods: { 1992: true }, terms: [] }));
		// Two different repairs: a missing field is usually a renamed one upstream,
		// a mis-typed field is usually a changed writer. The boundary owns both
		// checks now — the validators hold no `must be an array` lines at all — so
		// this is where the wording has to stay useful.
		await expect(annual(fetcher)).rejects.toThrow(/annual\.json\.periods must be an array/);
		await expect(annual(fetcher)).rejects.toThrow(/annual\.json\.terms must be an object/);
	});

	it('reports a JSON array as a missing `meta`, not as "not an object"', async () => {
		const { json } = await fresh();
		const { fetcher } = responder([]);
		// Pinned as it behaves rather than as the guard reads: `typeof []` is
		// 'object', so an array slips past the shape check and is caught one step
		// later by the required-field check. The message is still true, just not
		// the one the guard above it was written for.
		await expect(json('probe.json', fetcher)).rejects.toThrow(
			/probe\.json is missing required field\(s\): meta/
		);
	});

	it('marks every refusal as its own, with the status when the server answered', async () => {
		const { DataError, annual, collocates } = await fresh();
		// The page error hook passes these sentences to the reader and nothing
		// else, so a refusal that left as a plain Error would reach the page as
		// "Internal Error".
		const missing = await collocates(responder(null, { ok: false, status: 404 }).fetcher).catch(
			(error: unknown) => error
		);
		expect(missing).toBeInstanceOf(DataError);
		expect((missing as InstanceType<typeof DataError>).status).toBe(404);

		const offline = (() =>
			Promise.reject(new TypeError('Failed to fetch'))) as unknown as typeof fetch;
		const unreached = await collocates(offline).catch((error: unknown) => error);
		expect(unreached).toBeInstanceOf(DataError);
		expect((unreached as InstanceType<typeof DataError>).status).toBeNull();

		const refused = await annual(responder({ meta, periods: [1992] }).fetcher).catch(
			(error: unknown) => error
		);
		expect(refused).toBeInstanceOf(DataError);
		expect((refused as Error).message).toMatch(/missing required field\(s\): corpus, terms/);
		expect((refused as InstanceType<typeof DataError>).status).toBeNull();
	});
});

describe('an artefact a page can draw without', () => {
	it('stands in for a file this release does not carry', async () => {
		const { decomposition, optional } = await fresh();
		const absent = responder(null, { ok: false, status: 404 });
		await expect(optional(decomposition(absent.fetcher))).resolves.toBeNull();
	});

	it('passes on a file that is present and refused', async () => {
		const { decomposition, optional } = await fresh();
		// The release carries the decomposition and it is wrong: that is a
		// refusal for the page to show, not an absence for it to draw around.
		const malformed = responder({ meta, term: 'genocide' });
		await expect(optional(decomposition(malformed.fetcher))).rejects.toThrow(
			/series\/decomposition\.json is missing required field\(s\): populations, splits/
		);
	});

	it('passes on a server error and a dead connection', async () => {
		const { decomposition, optional } = await fresh();
		const failing = responder(null, { ok: false, status: 503 });
		await expect(optional(decomposition(failing.fetcher))).rejects.toThrow(/HTTP 503/);
		const offline = (() =>
			Promise.reject(new TypeError('Failed to fetch'))) as unknown as typeof fetch;
		await expect(optional(decomposition(offline))).rejects.toThrow(/Could not reach/);
	});
});

describe('the payload manifest behind the footer', () => {
	it('hands over the manifest as it is, for `#lib/build` to read', async () => {
		const { payloadManifest } = await fresh();
		const manifest = { generated: '2026-09-14T08:58:33Z', git_commit: 'abc' };
		await expect(payloadManifest(responder(manifest).fetcher)).resolves.toEqual(manifest);
	});

	it('is null, never a refusal, when there is none or it cannot be reached', async () => {
		const { payloadManifest } = await fresh();
		const absent = responder(null, { ok: false, status: 404 });
		await expect(payloadManifest(absent.fetcher)).resolves.toBeNull();
		const offline = (() =>
			Promise.reject(new TypeError('Failed to fetch'))) as unknown as typeof fetch;
		await expect(payloadManifest(offline)).resolves.toBeNull();
	});
});

describe('the validators that are about the research rather than the types', () => {
	it('keeps reading scopes separate from the fixed corpus denominator', async () => {
		const { meetingIndex } = await fresh();
		const payload = {
			meta,
			corpus: { speeches: 100, meetings: 10 },
			scopes: [
				{ id: 'word', speeches: 12, meetings: 4 },
				{ id: 'vocabulary', speeches: 25, meetings: 7 },
				{ id: 'debate', speeches: 61, meetings: 4 }
			],
			meetings: []
		};
		await expect(meetingIndex(responder(payload).fetcher)).resolves.toMatchObject({
			corpus: { speeches: 100 }
		});

		const movingBase = {
			...payload,
			scopes: payload.scopes.map((scope) =>
				scope.id === 'debate' ? { ...scope, speeches: 101 } : scope
			)
		};
		const { meetingIndex: freshMeetingIndex } = await fresh();
		await expect(freshMeetingIndex(responder(movingBase).fetcher)).rejects.toThrow(
			/must fit inside the fixed corpus denominator/
		);
	});

	it('refuses a chronology event with no link to its primary record, naming which one', async () => {
		const { events } = await fresh();
		const { fetcher } = responder({
			meta,
			events: [
				{ date: '1994-04-07', source_url: 'https://digitallibrary.un.org/record/1' },
				{ date: '1995-07-11' }
			]
		});
		// Every annotation on the chronology must link to the institutional record
		// behind it — docs/PLAN.md §1.2 — and this is where that is enforced for
		// anything the dashboard is willing to draw.
		await expect(events(fetcher)).rejects.toThrow(/events\[1\] lacks a date or primary-source URL/);
	});

	it('refuses a corpus series that does not line up with its own periods', async () => {
		const { annual } = await fresh();
		const { fetcher } = responder(
			annualPayload({ corpus: { speeches: [12, 14], words: [900], meetings: [3, 4] } })
		);
		// Silently, a short array plots as a truncated line rather than an error,
		// so the misalignment has to be refused here and it has to say which
		// field is short.
		await expect(annual(fetcher)).rejects.toThrow(/corpus\.words must align with periods/);
	});

	it('refuses a share without procedural turns that is one year short', async () => {
		const { annual } = await fresh();
		const { fetcher } = responder(
			annualPayload({ substantive: { speeches: [8], sufficient: [true, true], terms: {} } })
		);
		await expect(annual(fetcher)).rejects.toThrow(/substantive\.speeches must align with periods/);
	});

	it('requires the interval a quarter is drawn with', async () => {
		const { quarterly } = await fresh();
		const { fetcher } = responder({
			...annualPayload(),
			terms: { genocide: { speeches: [1, 2], speech_rate: [0.1, 0.2] } }
		});
		await expect(quarterly(fetcher)).rejects.toThrow(/speech_rate_low must be an array/);
	});

	it('refuses a named comparison corpus that does not line up with its periods', async () => {
		const { annual } = await fresh();
		const { fetcher } = responder(
			annualPayload({
				corpora: {
					genocide_free_atrocity: {
						speeches: [2],
						speech_rate: [0.1, 0.2],
						speech_rate_low: [0.01, 0.05],
						speech_rate_high: [0.3, 0.4]
					}
				}
			})
		);
		await expect(annual(fetcher)).rejects.toThrow(
			/corpora\.genocide_free_atrocity\.speeches must align with periods/
		);
	});

	it.each([
		['NaN', Number.NaN],
		['Infinity', Number.POSITIVE_INFINITY],
		['a string', '0.86']
	])('refuses a keyness coverage of %s', async (_name, coverage) => {
		// `typeof NaN` and `typeof Infinity` are both 'number', so a type check
		// let a coverage that failed to compute through the boundary and into the
		// figure as "NaN%". A validator exists to refuse what the interface
		// cannot honestly draw, and a proportion that is not a finite number is
		// exactly that.
		const { keyness } = await fresh();
		const { fetcher } = responder({
			meta,
			keywords: [],
			keywords_unmatched: [],
			stability: { repetitions: 8 },
			coverage
		});
		await expect(keyness(fetcher)).rejects.toThrow(/coverage must be a finite number/);
	});

	const agreement = (extra: Record<string, unknown> = {}) => ({
		state: 'none',
		pairs: [],
		consensus: { state: 'none', run_ids: [], overlap: 0, unanimous_all: 0, contested_any: 0 },
		retest: [],
		...extra
	});

	/**
	 * The smallest usage payload the boundary accepts, so that each refusal below
	 * fails for the one reason it is about rather than for a missing key.
	 */
	const usagePayload = (overrides: Record<string, unknown> = {}) => ({
		meta,
		runs: [{ run_id: 'run-a', label: 'Alder 1', default: true }],
		model: { id: 'alder-1-0', run_id: 'run-a', prompt_sha256: 'a'.repeat(64) },
		prompt: 'Read the occurrence and say what it refers to.',
		referents: [{ id: 'rwanda_1994' }],
		actors: [{ country_org: 'Rwanda' }],
		minimum_occurrences: 20,
		matrix: [],
		position_by_actor: [],
		diffusion: { milestones: ['mention'], referents: [] },
		timeline: { answers: ['yes', 'no', 'unclear'], years: [], cells: [] },
		victims: {
			table: { rows: 0, checked: 0 },
			groups: [],
			decades: [],
			cells: [],
			by_actor: []
		},
		contested: { compared: 0, any: 0, fields: {} },
		agreement: agreement(),
		gold: { state: 'not_started' },
		...overrides
	});

	const selfHostedModel = () => ({
		id: 'Qwen/Qwen3.8-27B',
		run_id: 'run-a',
		hosted: false,
		prompt_sha256: 'a'.repeat(64),
		runtime: {
			route: 'openai-compatible-responses',
			served_model: 'Qwen/Qwen3.8-27B',
			model_revision: '1'.repeat(40),
			quantization: 'none',
			vllm_version: '0.28.0',
			environments: { annotator: 'locked+llm-client-overlay', server: 'vllm' },
			hardware: { gpu_model: 'NVIDIA H100 80GB HBM3', gpu_count: 1 },
			serving: {
				max_model_len: 65536,
				reasoning_parser: 'qwen3',
				tensor_parallel_size: 1,
				prefix_caching: true,
				speculative_decoding: null,
				moe_backend: null
			},
			reasoning: {
				parameter: 'reasoning_effort',
				value: 'xhigh',
				location: 'chat_template_kwargs'
			},
			sampling: { temperature: 0, top_p: 1 },
			max_output_tokens: 65536
		}
	});

	const occurrence = (extra: Record<string, unknown>) => ({
		meta,
		occurrences: [
			{
				id: 'UNSC_2014_SPV.7000_spch0001#1',
				evidence_valid: false,
				evidence_quote: '',
				contested: [],
				alts: {},
				...extra
			}
		]
	});

	it('refuses a list of runs without exactly one default, or without the run it aggregates', async () => {
		const { usage } = await fresh();
		const two = responder(
			usagePayload({
				runs: [
					{ run_id: 'run-a', label: 'Alder 1', default: true },
					{ run_id: 'run-b', label: 'Birch 2', default: true }
				]
			})
		);
		await expect(usage(two.fetcher)).rejects.toThrow(/has 2 default runs instead of one/);

		const { usage: second } = await fresh();
		const stray = responder(
			usagePayload({ runs: [{ run_id: 'run-b', label: 'Birch 2', default: true }] })
		);
		await expect(second(stray.fetcher)).rejects.toThrow(
			/aggregates run-a, which its own run list leaves out/
		);
	});

	it('fetches another run from its own folder, and refuses a file that holds a different one', async () => {
		const { usage } = await fresh();
		const { fetcher } = responder(
			usagePayload({
				runs: [
					{ run_id: 'run-a', label: 'Alder 1', default: true },
					{ run_id: 'run-b', label: 'Birch 2', default: false }
				],
				model: { id: 'birch-2', run_id: 'run-b', prompt_sha256: 'a'.repeat(64) }
			})
		);
		await expect(usage(fetcher, 'run-b')).resolves.toMatchObject({ model: { run_id: 'run-b' } });
		const asked: string[] = [];
		const named = ((url: string) => {
			asked.push(url);
			return fetcher(url);
		}) as typeof fetch;
		const { usage: second } = await fresh();
		await second(named, 'run-b');
		expect(asked).toEqual([expect.stringMatching(/data\/usage\/runs\/run-b\/usage\.json$/)]);

		const { usage: third } = await fresh();
		await expect(third(fetcher, 'run-c')).rejects.toThrow(/run-c\/usage\.json holds the run run-b/);
	});

	it('refuses a timeline year whose case answers do not add up, and a cell off the list', async () => {
		const { usage } = await fresh();
		const short = responder(
			usagePayload({
				timeline: {
					answers: ['yes', 'no', 'unclear'],
					years: [{ year: 1994, eligible: 5, concrete_case: { yes: 3, no: 1, unclear: 0 } }],
					cells: []
				}
			})
		);
		await expect(usage(short.fetcher)).rejects.toThrow(/divides 5 eligible occurrences into 4/);

		const { usage: second } = await fresh();
		const stray = responder(
			usagePayload({
				timeline: {
					answers: ['yes', 'no', 'unclear'],
					years: [],
					cells: [{ year: 1994, referent: 'atlantis', count: 1, contested: 0 }]
				}
			})
		);
		await expect(second(stray.fetcher)).rejects.toThrow(/names the referent atlantis/);
	});

	it('refuses a victims decade whose four kinds do not add up, and a speaker off the table', async () => {
		const empty = {
			table: { rows: 0, checked: 0 },
			groups: [],
			decades: [],
			cells: [],
			by_actor: []
		};
		const { usage } = await fresh();
		const short = responder(
			usagePayload({
				victims: {
					...empty,
					decades: [{ decade: 1990, eligible: 5, people: 1, unspecified: 1, ungrouped: 0, none: 2 }]
				}
			})
		);
		await expect(usage(short.fetcher)).rejects.toThrow(/divides 5 eligible occurrences into 4/);

		const { usage: second } = await fresh();
		const stray = responder(
			usagePayload({
				victims: { ...empty, by_actor: [{ group: 'Tutsi', actor: 'Atlantis', count: 1 }] }
			})
		);
		await expect(second(stray.fetcher)).rejects.toThrow(/not in the actor table/);
	});

	it('accepts complete self-hosted provenance and refuses an incomplete runtime block', async () => {
		const { usage } = await fresh();
		const valid = responder(usagePayload({ model: selfHostedModel() }));
		await expect(usage(valid.fetcher)).resolves.toMatchObject({
			model: { runtime: { model_revision: '1'.repeat(40) } }
		});

		const { usage: second } = await fresh();
		const model = selfHostedModel();
		model.runtime.model_revision = '';
		const incomplete = responder(usagePayload({ model }));
		await expect(second(incomplete.fetcher)).rejects.toThrow(
			/model_revision must be a non-empty string/
		);
	});

	it('refuses an agreement with a run that is not published, a part over its whole, and a rate over too few', async () => {
		const refuses = async (extra: Record<string, unknown>, message: RegExp) => {
			const { usage } = await fresh();
			const { fetcher } = responder(usagePayload({ agreement: agreement(extra) }));
			await expect(usage(fetcher)).rejects.toThrow(message);
		};
		const pair = {
			left_run_id: 'run-a',
			right_run_id: 'run-a',
			overlap: 4,
			contested_any: 1,
			fields: []
		};
		await refuses(
			{ pairs: [{ ...pair, right_run_id: 'run-z' }] },
			/names run-z, which is not a listed run/
		);
		await refuses(
			{ pairs: [{ ...pair, contested_any: 9 }] },
			/contests 9 of 4 compared occurrences/
		);
		await refuses(
			{ retest: [{ run_id: 'run-a', sufficient: false, fields: [{ field: 'referent' }] }] },
			/carries rates over too few passages asked twice/
		);
	});

	it('refuses an occurrence contested on a field that reads back to nothing', async () => {
		const { usageOccurrences } = await fresh();
		const { fetcher } = responder(
			occurrence({ contested: ['tone'], alts: { 'run-b': { tone: 'sharper' } } })
		);
		await expect(usageOccurrences(fetcher)).rejects.toThrow(
			/is contested on tone, which is not among the compared fields/
		);
	});

	it('refuses a disagreement no reading shows, and a reading with no disagreement', async () => {
		const { usageOccurrences } = await fresh();
		const silent = responder(
			occurrence({
				speaker_position: 'asserts',
				contested: ['speaker_position'],
				alts: { 'run-b': { speaker_position: 'asserts' } }
			})
		);
		await expect(usageOccurrences(silent.fetcher)).rejects.toThrow(
			/is contested on speaker_position/
		);

		const { usageOccurrences: second } = await fresh();
		const unasked = responder(
			occurrence({ contested: [], alts: { 'run-b': { speaker_position: 'asserts' } } })
		);
		await expect(second(unasked.fetcher)).rejects.toThrow(
			/is contested on nothing and carries 1 other readings/
		);
	});

	it('reads the referent map, and refuses a placement on no referent', async () => {
		const { usageReferents } = await fresh();
		const placed = responder({
			meta,
			runs: [{ run_id: 'run-a', label: 'Alder 1', default: true }],
			placements: { 'SC07000-01-001#1': 'rwanda_1994' }
		});
		await expect(usageReferents(placed.fetcher)).resolves.toMatchObject({
			placements: { 'SC07000-01-001#1': 'rwanda_1994' }
		});

		const { usageReferents: second } = await fresh();
		const empty = responder({
			meta,
			runs: [{ run_id: 'run-a', label: 'Alder 1', default: true }],
			placements: { 'SC07000-01-001#1': '' }
		});
		await expect(second(empty.fetcher)).rejects.toThrow(/places SC07000-01-001#1 on no referent/);
	});

	it('accepts an ordinary coverage', async () => {
		const { keyness } = await fresh();
		const { fetcher } = responder({
			meta,
			keywords: [],
			keywords_unmatched: [],
			stability: { repetitions: 8 },
			coverage: 0.8632
		});
		await expect(keyness(fetcher)).resolves.toMatchObject({ coverage: 0.8632 });
	});
});

describe('reading an identifier back to the file it came from', () => {
	it('finds the meeting and the speech behind a concordance line', async () => {
		const { meetingOf, occurrenceOf, speechOf } = await fresh();
		expect(meetingOf('SC00232-01-005#3')).toBe('SC00232-01');
		expect(speechOf('SC00232-01-005#3')).toBe('SC00232-01-005');
		expect(occurrenceOf('SC00232-01-005#3')).toBe(3);
	});

	it('leaves an identifier with no occurrence ordinal alone', async () => {
		const { meetingOf, speechOf } = await fresh();
		expect(speechOf('SC00232-01-005')).toBe('SC00232-01-005');
		expect(meetingOf('SC00232-01-005')).toBe('SC00232-01');
	});

	it('returns a meeting basename unchanged when there is no speech ordinal to strip', async () => {
		const { meetingOf } = await fresh();
		// The part number a record carries — the `-01` of `SC00232-01` — looks like
		// a speech ordinal on its own, so this asserts the one case that would make
		// the reader ask for a file that cannot exist.
		expect(meetingOf('SC00232-01#1')).toBe('SC00232-01');
		expect(meetingOf('SC00232-01')).toBe('SC00232-01');
	});

	it('rejects a missing, zero-based, or malformed occurrence ordinal', async () => {
		const { occurrenceOf } = await fresh();
		expect(occurrenceOf('SC00232-01-005')).toBeNull();
		expect(occurrenceOf('SC00232-01-005#0')).toBeNull();
		expect(occurrenceOf('SC00232-01-005#third')).toBeNull();
	});
});

describe('the speech files are stored gzipped', () => {
	const record = { meta, basename: 'SC00001-01', speeches: [{ id: 'SC00001-01-001' }] };
	const gzip = async (text: string) =>
		new Response(
			new Blob([text]).stream().pipeThrough(new CompressionStream('gzip'))
		).arrayBuffer();

	it('decompresses a gzip member the server passed through', async () => {
		const bytes = await gzip(JSON.stringify(record));
		const fetcher = (async (url: string) => {
			expect(url).toMatch(/speeches\/SC00001-01\.json\.gz$/);
			return new Response(bytes);
		}) as unknown as typeof fetch;
		const { meeting } = await fresh();
		expect((await meeting('SC00001-01', fetcher)).speeches).toHaveLength(1);
	});

	it('reads the same file already decoded by the server', async () => {
		const fetcher = (async () => new Response(JSON.stringify(record))) as unknown as typeof fetch;
		const { meeting } = await fresh();
		expect((await meeting('SC00001-01', fetcher)).basename).toBe('SC00001-01');
	});
});

/**
 * The fixtures are held to the pipeline's shape in `contract.test.ts`. This is
 * the other half: each of them, read as a page reads it. A validator that still
 * asks for a field the pipeline has stopped writing takes the page down with
 * the payload in perfect order, and neither shape check can see it.
 */
describe('every fixture through the accessor a page reads it with', () => {
	const files = import.meta.glob<unknown>('../../e2e/fixtures/data/**/*.json', {
		eager: true,
		import: 'default'
	});
	const served = ((url: string) => {
		const path = String(url).split('/data/')[1] ?? '';
		const file = files[`../../e2e/fixtures/data/${path}`];
		return Promise.resolve({
			ok: file !== undefined,
			status: file === undefined ? 404 : 200,
			json: () => Promise.resolve(file)
		} as Response);
	}) as unknown as typeof fetch;

	it.each([
		'annual',
		'quarterly',
		'monthly',
		'breakdowns',
		'changePoints',
		'events',
		'decomposition',
		'scopeIndex',
		'nodeFrames',
		'institutional',
		'countries',
		'kwicIndex',
		'usage',
		'usageOccurrences',
		'usageReferents'
	] as const)('%s', async (name) => {
		const data = await fresh();
		await expect(data[name](served)).resolves.toBeTruthy();
	});

	it.each(['usage', 'usageOccurrences', 'usageReferents'] as const)(
		'%s of every other run',
		async (name) => {
			const data = await fresh();
			const { runs } = await data.usage(served);
			expect(runs.length).toBeGreaterThan(1);
			for (const run of runs.filter((entry) => !entry.default)) {
				await expect(data[name](served, run.run_id)).resolves.toBeTruthy();
			}
		}
	);

	it('refuses a mismatched run_id inside usage() with DataError', async () => {
		const { DataError, usage } = await fresh();
		const wrongRun = ((url: string) => {
			const path = String(url).split('/data/')[1] ?? '';
			const fallback = files['../../e2e/fixtures/data/usage/usage.json'];
			return Promise.resolve({
				ok: path.includes('runs/wrong-run/usage.json'),
				status: path.includes('runs/wrong-run/usage.json') ? 200 : 404,
				json: () => Promise.resolve(fallback)
			} as Response);
		}) as unknown as typeof fetch;
		await expect(usage(wrongRun, 'wrong-run')).rejects.toBeInstanceOf(DataError);
	});
});
