/** The two ways back from a label to the record. */

import { CONCORDANCE_DEFAULTS, readerQuery } from '../concordance';
import { meetingOf } from '../data';
import type { KwicLine } from '../types';
import { USAGE_TERM } from './labels';

/** Query string for a route, without the leading `?`. The route is the caller's. */
export interface EvidenceLink {
	query: string;
}

export interface ReaderLink extends EvidenceLink {
	/** The meeting file the speech lives in — `/reader/[meeting]`'s parameter. */
	meeting: string;
}

/**
 * The way back into the record from a line identifier alone.
 *
 * Shared by the drill-down and the diffusion chronology because it is one
 * decision — which term the reader arrives on, and which occurrence is
 * highlighted — and two copies of it would be two answers to "what does this
 * link open".
 */
export const readerLink = (lineId: string, run = ''): ReaderLink => ({
	meeting: meetingOf(lineId),
	query: readerQuery({ ...CONCORDANCE_DEFAULTS, term: USAGE_TERM, run }, lineId)
});

/**
 * The way back into the concordance, which cannot name one line.
 *
 * The link lands on the delegation and the record the line came from — the
 * smallest set the concordance can express that certainly contains it. Both
 * halves are read off the concordance line rather than off the annotation, so
 * nothing here re-derives who said what or in which meeting.
 */
export const concordanceLink = (line: KwicLine, run = ''): EvidenceLink => {
	const params = new URLSearchParams({
		term: USAGE_TERM,
		country: line.country,
		spv: line.spv
	});
	if (run) params.set('run', run);
	return { query: params.toString() };
};
