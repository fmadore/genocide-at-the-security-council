import { countries, institutional } from '#lib/data.js';
import type { PageLoad } from './$types';

export const load: PageLoad = async ({ fetch }) => {
	// Two small artefacts up front (`countries.json` + 65 kB `institutional.json`).
	// `countries/speaker_keyness.json` (2.3 MB) is fetched in the browser once the
	// page is drawn, for the last plate only.
	const [countriesData, institutionalData] = await Promise.all([
		countries(fetch),
		institutional(fetch)
	]);
	return { countries: countriesData, institutional: institutionalData };
};
