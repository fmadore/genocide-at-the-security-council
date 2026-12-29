import { annual, changePoints, institutional, keyness, kwicIndex } from '#lib/data.js';
import type { PageLoad } from './$types';

// Five artefacts from four different steps, read here only for the version
// identifiers, OCR diagnostics and counts the page prints. See
// `chronology/+page.ts` for why they are requested together rather than in sequence.
export const load: PageLoad = async ({ fetch }) => {
	const [series, breaks, key, kwic, inst] = await Promise.all([
		annual(fetch),
		changePoints(fetch),
		keyness(fetch),
		kwicIndex(fetch),
		institutional(fetch)
	]);
	return { series, breaks, keyness: key, kwic, institutional: inst };
};
