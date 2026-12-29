import {
	collocates,
	institutional,
	keyness,
	network,
	nodeFrames,
	slicedCollocates
} from '#lib/data.js';
import type { PageLoad } from './$types';

// Four artefacts from 05, one from 17 and one from 22, all independent of each other.
export const load: PageLoad = async ({ fetch }) => {
	const [collocated, sliced, key, graph, frames, inst] = await Promise.all([
		collocates(fetch),
		slicedCollocates(fetch),
		keyness(fetch),
		network(fetch),
		nodeFrames(fetch),
		institutional(fetch)
	]);
	return {
		collocates: collocated,
		sliced,
		keyness: key,
		network: graph,
		frames,
		institutional: inst
	};
};
