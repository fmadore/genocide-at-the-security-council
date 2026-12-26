/**
 * Which model's labels are on screen, and how a page names it.
 *
 * Every published run was made with the same instructions over the same
 * occurrences, and none of them is the reference: the first in
 * `published_runs.txt` is only the one a page opens on. A route keeps the
 * reader's choice in `?run=<run_id>` and asks these functions what it means.
 */

import type { ReadonlyURLSearchParams } from '$app/state';
import type { UsageRun } from '../types';

/**
 * The run an address asks for, or `''` for the default.
 *
 * The default's own id reads as `''` too, so one state has one address. An id
 * that is not published reads as the default; `unpublishedRun` says so.
 */
export function readRun(params: ReadonlyURLSearchParams, runs: readonly UsageRun[]): string {
	const asked = params.get('run');
	const found = runs.find((run) => run.run_id === asked);
	return found && !found.default ? found.run_id : '';
}

/** A run the address names that is not published here, for a notice. Else `''`. */
export function unpublishedRun(params: ReadonlyURLSearchParams, runs: readonly UsageRun[]): string {
	const asked = params.get('run') ?? '';
	return asked && !runs.some((run) => run.run_id === asked) ? asked : '';
}

/** The run a state's `run` stands for. */
export const runOf = (runs: readonly UsageRun[], run: string): UsageRun | undefined =>
	runs.find((entry) => (run ? entry.run_id === run : entry.default));

/** Run id to the name the interface calls its model. */
export const modelNames = (runs: readonly UsageRun[]): ReadonlyMap<string, string> =>
	new Map(runs.map((run) => [run.run_id, run.label]));

/** "Gemma 4 and Qwen 3.6", in the order given. */
export function listOf(names: readonly string[]): string {
	if (names.length < 2) return names[0] ?? '';
	return `${names.slice(0, -1).join(', ')} and ${names.at(-1)}`;
}

/** The `?run=` parameter for an artefact's model, or `''` for the default run. */
export const runParam = (data: {
	runs: readonly UsageRun[];
	model?: { run_id: string };
}): string => {
	const id = data.model?.run_id;
	if (!id) return '';
	const current = data.runs.find((entry) => entry.run_id === id);
	return current && !current.default ? current.run_id : '';
};

/** One of a run's files, as the source line of a download names it. */
export const runFile = (
	data: { runs: readonly UsageRun[]; model: { run_id: string } },
	name: 'usage' | 'occurrences' | 'referents'
): string => {
	const run = data.runs.find((entry) => entry.run_id === data.model.run_id);
	return `usage/${run?.path ?? ''}${name}.json`;
};
