import { describe, expect, it, vi } from 'vitest';
import {
	interpretedFrom,
	isoDate,
	measureLabel,
	meetingBase,
	meetingLabel,
	namedLanguage,
	rateCell,
	termLabel,
	unSearch
} from './format';

describe('meeting symbols', () => {
	it('prints a resumed sitting the way the record is titled', () => {
		expect(meetingLabel('S/PV.3745Resumption1')).toBe('S/PV.3745 (Resumption 1)');
		expect(meetingLabel('S/PV.7155')).toBe('S/PV.7155');
	});

	it('reads the bracketed suffixes corpus v6.0 writes', () => {
		expect(meetingLabel('S/PV.3336(Resumption2)')).toBe('S/PV.3336 (Resumption 2)');
		expect(meetingLabel('S/PV.2970(PartII)')).toBe('S/PV.2970 (Part II)');
		expect(meetingLabel('S/PV.2977(PartII)(closed-resumption1)')).toBe(
			'S/PV.2977 (Part II) (closed-resumption 1)'
		);
		expect(meetingLabel('S/PV.618(communiqué)')).toBe('S/PV.618 (communiqué)');
		expect(meetingLabel('S/PV.1000 (Resumption 1)')).toBe('S/PV.1000 (Resumption 1)');
		expect(meetingLabel('S/PV.1000(Resumption)')).toBe('S/PV.1000 (Resumption)');
	});

	it('searches the Digital Library by the base symbol', () => {
		expect(meetingBase('S/PV.3745Resumption2')).toBe('S/PV.3745');
		expect(unSearch('S/PV.3745Resumption2')).toContain(encodeURIComponent('S/PV.3745'));
		expect(unSearch('S/PV.3745Resumption2')).not.toContain('Resumption');
		expect(meetingBase('S/PV.3336(Resumption2)')).toBe('S/PV.3336');
		expect(meetingBase('S/PV.2977(PartII)(closed-resumption1)')).toBe('S/PV.2977');
		expect(meetingBase('S/PV.618(communiqué)')).toBe('S/PV.618');
		expect(meetingBase('S/PV.7155')).toBe('S/PV.7155');
	});
});

describe('ISO calendar dates', () => {
	it('formats date-only strings in UTC so negative offsets never shift them back a day', () => {
		const spy = vi.spyOn(Date.prototype, 'toLocaleDateString');
		try {
			expect(isoDate('1994-04-06')).toBe('6 April 1994');
			expect(spy).toHaveBeenCalledWith('en-GB', expect.objectContaining({ timeZone: 'UTC' }));
			expect(isoDate('2026-06-23')).toBe('23 June 2026');
			expect(isoDate('not-a-date')).toBe('not-a-date');
		} finally {
			spy.mockRestore();
		}
	});
});

describe('withheld rates', () => {
	it('never prints a withheld rate as zero', () => {
		expect(rateCell(null)).toBe('withheld');
		expect(rateCell(undefined)).toBe('withheld');
		expect(rateCell(0)).toBe('0.00%');
	});
});

/** Measure identifiers are displayed consistently with term identifiers. */
describe('measure names', () => {
	it('names the derived measure rather than printing its key', () => {
		expect(measureLabel('genocide')).toBe('genocide');
	});

	it('falls back to the underscores stripped out, as the term label always did', () => {
		expect(measureLabel('crimes_against_humanity')).toBe(termLabel('crimes_against_humanity'));
		expect(measureLabel('genocide')).toBe('genocide');
	});
});

/**
 * The language field, which names a language on none of the corpus's speeches.
 *
 * Every speech carries `Unknown`. Read as "not English" it made the reader's
 * apparatus report a meeting held in English as one where every speech carried
 * a non-English label, and printed "spoke in Unknown" under every speaker.
 */
describe('the delivery-language field', () => {
	it('treats the corpus sentinel as an absent value, because that is what it is', () => {
		expect(namedLanguage('Unknown')).toBe(false);
		expect(namedLanguage('unknown')).toBe(false);
		expect(namedLanguage(null)).toBe(false);
		expect(namedLanguage(undefined)).toBe(false);
		expect(namedLanguage('')).toBe(false);
	});

	it('keeps a language the record actually names', () => {
		expect(namedLanguage('French')).toBe(true);
		expect(namedLanguage('English')).toBe(true);
	});

	it('counts as interpreted only a named language other than the record’s own', () => {
		expect(interpretedFrom('French')).toBe(true);
		expect(interpretedFrom('Spanish')).toBe(true);
		expect(interpretedFrom('English')).toBe(false);
		expect(interpretedFrom('english')).toBe(false);
		// The one that mattered: a sentinel is not a foreign language.
		expect(interpretedFrom('Unknown')).toBe(false);
		expect(interpretedFrom(null)).toBe(false);
	});
});
