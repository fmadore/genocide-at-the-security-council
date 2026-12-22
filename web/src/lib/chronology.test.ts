import { describe, expect, it } from 'vitest';
import {
	bandedTerms,
	calendarRecovery,
	chronologyParams,
	readChronologyState,
	splitEvidenceQuery,
	termStrokes,
	type ChronologyChoices,
	type ChronologyState
} from './chronology';
import type { Palette } from './theme';

const choices: ChronologyChoices = {
	series: {
		year: ['genocide', 'war_crimes', 'massacre', 'ethnic_cleansing'],
		quarter: ['genocide', 'war_crimes', 'massacre', 'ethnic_cleansing']
	},
	calendar: {
		genocide: ['speech_rate', 'token_rate'],
		// A measure the calendar can only draw as a share. Nothing in the
		// artefact withholds an occurrence count today; the reader may still ask
		// for a unit a measure is not in, and the state has to normalise it.
		war_crimes: ['speech_rate']
	},
	splits: ['none', 'speaker_group', 'entity_type']
};

describe('the headline the chronology opens on', () => {
	/* Prefer the full word family while preserving explicit archived selections. */
	const withDerived: ChronologyChoices = {
		series: {
			year: ['genocide', 'term_subset', 'war_crimes'],
			quarter: ['genocide', 'term_subset', 'war_crimes']
		},
		calendar: {
			genocide: ['speech_rate'],
			term_subset: ['speech_rate', 'token_rate']
		},
		splits: ['none']
	};
	const withAtrocityComparison: ChronologyChoices = {
		...withDerived,
		series: {
			year: ['genocide', 'ethnic_cleansing', 'crimes_against_humanity', 'war_crimes'],
			quarter: ['genocide', 'ethnic_cleansing', 'crimes_against_humanity', 'war_crimes']
		}
	};

	it('opens on the full word family when both measures are available', () => {
		const state = readChronologyState(new URLSearchParams(''), withDerived);
		expect(state.series).toEqual(['genocide']);
		expect(state.calendarMeasure).toBe('genocide');
	});

	it('opens the R8 comparison as four explicit terms when all are available', () => {
		const state = readChronologyState(new URLSearchParams(''), withAtrocityComparison);
		expect(state.series).toEqual([
			'genocide',
			'ethnic_cleansing',
			'crimes_against_humanity',
			'war_crimes'
		]);
	});

	it('falls back to the raw term when the artefact has no derived measure', () => {
		const state = readChronologyState(new URLSearchParams(''), choices);
		expect(state.series).toEqual(['genocide']);
		expect(state.calendarMeasure).toBe('genocide');
	});

	it('still lets a reader select the explicit alternative measure', () => {
		const state = readChronologyState(new URLSearchParams('series=term_subset'), withDerived);
		expect(state.series).toEqual(['term_subset']);
	});
});

describe('chronology URL state', () => {
	it('offers the share without procedural turns by year, where it is counted', () => {
		const unit = (query: string) => readChronologyState(new URLSearchParams(query), choices).unit;
		expect(unit('unit=substantive_rate')).toBe('substantive_rate');
		expect(unit('unit=substantive_rate&grain=quarter')).toBe('speech_rate');
	});

	it('round-trips every analytical control, including ordered multi-series state', () => {
		const state: ChronologyState = {
			unit: 'token_rate',
			grain: 'quarter',
			series: ['war_crimes', 'genocide'],
			calendarMeasure: 'war_crimes',
			calendarUnit: 'speech_rate',
			split: 'entity_type'
		};
		expect(readChronologyState(chronologyParams(state, choices), choices)).toEqual(state);
	});

	it('preserves an intentionally empty series selection', () => {
		const state = readChronologyState(new URLSearchParams('series='), choices);
		expect(state.series).toEqual([]);
		expect(chronologyParams(state, choices).toString()).toBe('series=');
	});

	it('uses the selected grain when its available series differ', () => {
		const divergent: ChronologyChoices = {
			...choices,
			series: { ...choices.series, quarter: ['responsibility'] }
		};
		const state = readChronologyState(new URLSearchParams('grain=quarter'), divergent);
		expect(state.series).toEqual(['responsibility']);
		expect(chronologyParams(state, divergent).toString()).toBe('grain=quarter');
	});

	it('normalizes unknown and unsupported controls to visible defaults', () => {
		const state = readChronologyState(
			new URLSearchParams(
				'unit=ratio&grain=month&series=unknown&calendar=war_crimes&calendarUnit=token_rate&split=region'
			),
			choices
		);
		expect(state).toEqual({
			unit: 'speech_rate',
			grain: 'year',
			series: ['genocide'],
			calendarMeasure: 'war_crimes',
			calendarUnit: 'speech_rate',
			split: 'none'
		});
	});
});

describe('chronology breakdown evidence', () => {
	it('links participant type to its exact concordance category and year', () => {
		const link = splitEvidenceQuery('genocide', 'participanttype', 'Mentioned', 2014)!;
		const params = new URLSearchParams(link.query);
		expect(params.get('term')).toBe('genocide');
		expect(params.get('type')).toBe('Mentioned');
		expect(params.get('from')).toBe('2014');
		expect(params.get('to')).toBe('2014');
		expect(link.scope).toBe('Mentioned in 2014');
	});

	it('refuses a split whose category is absent from KWIC', () => {
		expect(splitEvidenceQuery('genocide', 'entity_type', 'ngo', 2014)).toBeNull();
	});
});

describe('interval bands', () => {
	it('draws a floor at the lower bound and a strip of the interval height', async () => {
		const { intervalBand } = await import('./chronology');
		const [floor, strip] = intervalBand('genocide', '#123456', [0.01, 0.02], [0.03, 0.05]);
		expect(floor.data).toEqual([0.01, 0.02]);
		const heights = strip.data as number[];
		expect(heights[0]).toBeCloseTo(0.02, 12);
		expect(heights[1]).toBeCloseTo(0.03, 12);
		expect(strip.areaStyle).toEqual({ color: '#123456', opacity: 0.14 });
		expect(floor.stack).toBe(strip.stack);
		expect(floor.tooltip?.show).toBe(false);
		expect(floor.silent).toBe(true);
	});

	it('leaves a gap where a bound is withheld rather than guessing', async () => {
		const { intervalBand } = await import('./chronology');
		const [floor, strip] = intervalBand('g', '#000', [0.01, null, 0.02], [0.03, 0.04, null]);
		expect(floor.data).toEqual([0.01, null, null]);
		const heights = strip.data as (number | null)[];
		expect(heights[0]).toBeCloseTo(0.02, 12);
		expect(heights.slice(1)).toEqual([null, null]);
	});

	it('never draws a negative strip', async () => {
		const { intervalBand } = await import('./chronology');
		const [, strip] = intervalBand('g', '#000', [0.05], [0.04]);
		expect(strip.data).toEqual([0]);
	});

	/* Two intervals can stand behind a band. The Wilson interval treats every
	   speech as independent; the meeting-clustered one resamples whole meetings
	   and is the honest one where a year's word sits in a few debates. */
	const wilson = { speech_rate_low: [0.08, 0.1], speech_rate_high: [0.4, 0.3] };

	it('draws the meeting-clustered interval where the artefact carries one', async () => {
		const { bandBounds } = await import('./chronology');
		const bounds = bandBounds({
			...wilson,
			speech_rate_cluster_low: [0.05, null],
			speech_rate_cluster_high: [0.45, null]
		});
		// Wider than Wilson in the first period; no clustered bound in the second.
		expect(bounds).toEqual({ low: [0.05, 0.1], high: [0.45, 0.3], clustered: true });
	});

	it('never draws a band narrower than the Wilson interval', async () => {
		// A period with no hits: every bootstrap resample is zero, so the
		// clustered interval is 0–0 while Wilson allows up to 3/n. And a period
		// with one hit, where the bootstrap's upper bound sits under Wilson's.
		const { bandBounds } = await import('./chronology');
		const bounds = bandBounds({
			speech_rate_low: [0, 0.0024],
			speech_rate_high: [0.184, 0.0717],
			speech_rate_cluster_low: [0, 0],
			speech_rate_cluster_high: [0, 0.027]
		});
		expect(bounds.low).toEqual([0, 0]);
		expect(bounds.high).toEqual([0.184, 0.0717]);
	});

	it('keeps a withheld rate withheld whatever the clustered arrays hold', async () => {
		const { bandBounds } = await import('./chronology');
		const bounds = bandBounds({
			speech_rate_low: [null, 0.01],
			speech_rate_high: [null, 0.03],
			speech_rate_cluster_low: [0, 0.005],
			speech_rate_cluster_high: [0, 0.04]
		});
		expect(bounds.low).toEqual([null, 0.005]);
		expect(bounds.high).toEqual([null, 0.04]);
	});

	it('draws the Wilson interval for a payload written before the clustered one', async () => {
		const { bandBounds } = await import('./chronology');
		expect(bandBounds(wilson)).toEqual({
			low: [0.08, 0.1],
			high: [0.4, 0.3],
			clustered: false
		});
	});

	it('does not mix the two intervals when only one clustered bound is present', async () => {
		const { bandBounds } = await import('./chronology');
		const bounds = bandBounds({ ...wilson, speech_rate_cluster_low: [0.05, 0.06] });
		expect(bounds.clustered).toBe(false);
		expect(bounds.low).toBe(wilson.speech_rate_low);
		expect(bounds.high).toBe(wilson.speech_rate_high);
	});

	it('tells a band from the line it belongs to', async () => {
		const { isIntervalBand, bandOwner, BAND_SUFFIX } = await import('./chronology');
		expect(isIntervalBand(`Genocide${BAND_SUFFIX}`)).toBe(true);
		expect(isIntervalBand('Genocide')).toBe(false);
		expect(isIntervalBand(undefined)).toBe(false);
		expect(bandOwner(`Genocide${BAND_SUFFIX}`)).toBe('Genocide');
		expect(bandOwner('Genocide')).toBe('Genocide');
	});
});

describe('withheld rates', () => {
	it('withholds a split cell below the minimum, whatever rate the payload carries', async () => {
		const { splitRate } = await import('./chronology');
		// 1993, non-state: one speech, and it used the word.
		expect(splitRate({ held: 1, speech_rate: 1 })).toBeNull();
		expect(splitRate({ held: 109, speech_rate: 0.303 })).toBeNull();
		expect(splitRate({ held: 125, speech_rate: 0.04 })).toBe(0.04);
		expect(splitRate({ held: 40, speech_rate: 0.1 }, 30)).toBe(0.1);
		// The artefact's own flag wins over a minimum the page assumed.
		expect(splitRate({ held: 500, speech_rate: null, sufficient: false })).toBeNull();
	});

	it('counts the periods that carry counts and no rate', async () => {
		const { withheldPeriods } = await import('./chronology');
		expect(withheldPeriods({ sufficient: [true, false, true, false] })).toBe(2);
		expect(withheldPeriods({})).toBe(0);
	});
});

/* The nine legal terms were the bug: one register hue, nine identical teal
   lines, told apart only by their end labels. The stroke ladder has to keep the
   hue (a register is a shelf, and the hue says which shelf) while making the
   lines on one shelf tellable apart, with the dash carrying as much of that as
   the colour does. */
describe('term strokes', () => {
	const p: Palette = {
		ink: '#111111',
		inkSoft: '#3d444c',
		inkFaint: '#626a74',
		paper: '#ffffff',
		panel: '#fbfbf8',
		rule: '#b7bcaf',
		ruleSoft: '#d6d9cf',
		accent: '#1b5fa8',
		positive: '#4a6b2e',
		negative: '#98333a',
		registers: {
			core: '#111111',
			legal: '#2c7069',
			preventive: '#5c7a3a'
		}
	};

	const LEGAL = [
		'genocidal_acts',
		'ethnic_cleansing',
		'crimes_against_humanity',
		'war_crimes',
		'grave_breaches',
		'atrocity_crimes',
		'mass_atrocities',
		'extermination',
		'persecution'
	];
	const registers: Record<string, string> = {
		genocide: 'core',
		genocidaires: 'core',
		prevention: 'preventive',
		...Object.fromEntries(LEGAL.map((name) => [name, 'legal']))
	};
	const registerOf = (name: string) => registers[name];

	it('keeps the headline term in full ink, solid, and the heavier weight', () => {
		const strokes = termStrokes(['genocide', ...LEGAL], registerOf, p);
		expect(strokes.get('genocide')).toEqual({
			color: p.ink,
			dash: 'solid',
			width: 2,
			mark: 'circle'
		});
	});

	it('gives every term of a register a stroke of its own', () => {
		const strokes = termStrokes(LEGAL, registerOf, p);
		const drawn = LEGAL.map((name) => strokes.get(name)!);
		expect(drawn).toHaveLength(9);
		expect(new Set(drawn.map((s) => `${s.color} ${s.dash}`)).size).toBe(9);
	});

	it('never leaves colour as the only thing separating two lines', () => {
		const strokes = termStrokes(LEGAL, registerOf, p);
		const drawn = LEGAL.map((name) => strokes.get(name)!);
		// Three lightness steps of the one hue, each crossed with the three
		// dashes: any two lines sharing a colour are drawn in different dashes.
		expect(new Set(drawn.map((s) => s.color)).size).toBe(3);
		for (const [i, a] of drawn.entries()) {
			for (const b of drawn.slice(i + 1)) {
				if (a.color === b.color) expect(a.dash).not.toBe(b.dash);
			}
		}
		expect(new Set(drawn.map((s) => s.dash))).toEqual(new Set(['solid', 'dashed', 'dotted']));
	});

	it('never leaves lightness as the only thing separating two lines of one dash', () => {
		// The converse of the test above, and the one the review of 19 September
		// 2026 found missing: three tones of one hue measure 1.56 to 2.69:1
		// against each other, so a shared dash has to be told apart by shape.
		const strokes = termStrokes(LEGAL, registerOf, p);
		const drawn = LEGAL.map((name) => strokes.get(name)!);
		for (const [i, a] of drawn.entries()) {
			for (const b of drawn.slice(i + 1)) {
				if (a.dash === b.dash) expect(a.mark).not.toBe(b.mark);
			}
		}
		expect(new Set(drawn.map((s) => `${s.dash} ${s.mark}`)).size).toBe(9);
	});

	it('keeps the register hue as the family: the first step is the hue itself', () => {
		const strokes = termStrokes(LEGAL, registerOf, p);
		expect(strokes.get(LEGAL[0]!)!.color).toBe(p.registers.legal);
		expect(termStrokes(['prevention'], registerOf, p).get('prevention')!.color).toBe(
			p.registers.preventive
		);
	});

	it('steps by position in the register, not by position in the list', () => {
		// A preventive term sitting between two legal ones must not push the
		// second legal term onto a different rung.
		const woven = termStrokes([LEGAL[0]!, 'prevention', LEGAL[1]!], registerOf, p);
		const plain = termStrokes([LEGAL[0]!, LEGAL[1]!], registerOf, p);
		expect(woven.get(LEGAL[1]!)).toEqual(plain.get(LEGAL[1]!));
	});

	it('draws a term the same way on every call, so an export matches the screen', () => {
		const names = ['genocide', 'genocidaires', ...LEGAL, 'prevention'];
		const once = termStrokes(names, registerOf, p);
		const twice = termStrokes(names, registerOf, p);
		for (const name of names) expect(twice.get(name)).toEqual(once.get(name));
	});

	it('draws a term with no register of its own in ink, never in the accent', () => {
		const stroke = termStrokes(['unfiled'], () => undefined, p).get('unfiled')!;
		expect(stroke.color).toBe(p.ink);
		expect(stroke.color).not.toBe(p.accent);
	});
});

describe('a way out of the calendar’s refusals', () => {
	const monthly = ['genocide', 'war_crimes'];
	const yearly = ['genocide', 'war_crimes', 'massacre'];

	it('offers nothing while the calendar draws', () => {
		expect(calendarRecovery(null, 'genocide', monthly, yearly)).toBeNull();
	});

	it('offers the headline measure when the asked-for one is not in the calendar', () => {
		expect(calendarRecovery('no-measure', 'massacre', monthly, yearly)).toEqual({
			kind: 'measure',
			measure: 'genocide'
		});
		expect(calendarRecovery('no-measure', 'massacre', ['war_crimes'], yearly)).toEqual({
			kind: 'measure',
			measure: 'war_crimes'
		});
	});

	it('offers the year when the calendar has no measure to fall back on', () => {
		expect(calendarRecovery('no-measure', 'massacre', [], yearly)).toEqual({
			kind: 'yearly',
			measure: 'massacre'
		});
		expect(calendarRecovery('no-measure', '', [], yearly)).toEqual({
			kind: 'yearly',
			measure: null
		});
	});

	it('offers the same measure by year when no month reached the minimum', () => {
		// The minimum is on the month's own speeches, so another measure would
		// refuse in the same way; only a coarser grain can draw.
		expect(calendarRecovery('none-drawable', 'genocide', monthly, yearly)).toEqual({
			kind: 'yearly',
			measure: 'genocide'
		});
	});
});

describe('percentDecimals', () => {
	it('gives a rare term the decimals its ticks need, and a common one a single decimal', async () => {
		const { percentDecimals } = await import('./chronology');
		expect(percentDecimals(0.065)).toBe(1); // genocide: ticks a point or so apart
		expect(percentDecimals(0.002)).toBe(3); // genocidal ideology: 0.04-point steps
		expect(percentDecimals(0.012)).toBe(2);
		expect(percentDecimals(0)).toBe(1);
	});
});

describe('which terms carry a band', () => {
	it('bands every term while there are at most two', () => {
		expect(bandedTerms(['genocide', 'atrocity'])).toEqual(['genocide', 'atrocity']);
		expect(bandedTerms(['atrocity'])).toEqual(['atrocity']);
	});

	it('keeps only the headline band past two', () => {
		expect(bandedTerms(['atrocity', 'genocide', 'war_crimes'])).toEqual(['genocide']);
		expect(bandedTerms(['atrocity', 'war_crimes', 'ethnic_cleansing'])).toEqual([]);
	});
});
