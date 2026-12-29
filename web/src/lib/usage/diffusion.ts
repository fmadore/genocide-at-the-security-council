/**
 * How a referent spread through the Council.
 *
 * One referent at a time, and three curves over it: the delegations that have
 * placed the word on it at all, the ones that have asserted it, and the ones
 * that have refused the word for it. Each event is a *first*, so a curve only
 * ever rises, and its height counts delegations rather than occurrences. It is
 * a curve of speech in this record: a flat stretch is as often an empty Council
 * calendar as a silence about the case.
 *
 * Everything the drawing needs is computed here, coordinates included. The
 * component holds the tokens and the shapes, and no arithmetic that could
 * disagree with the table underneath it.
 */

import { termLabel } from '../format';
import type { KwicLine, Usage, UsageDiffusionEvent, UsageMilestone } from '../types';
import { positionLabel } from './labels';
import { concordanceLink, readerLink } from './links';
import type { EvidenceLink, ReaderLink } from './links';
import type { UsageState } from './state';

/**
 * Below this F1 between two models, a referent's chronology is withheld.
 *
 * A first is a claim about a *date*, and a date is the first occurrence a label
 * fell on. Where two models place a referent on the same occurrences three
 * times in five, the first of them depends on which model was asked.
 */
export const DIFFUSION_RELIABILITY = 0.8;

/**
 * How reliably each referent survives another model, keyed by referent id.
 *
 * The lowest F1 between the model on screen and each of the others, so one
 * agreeing model cannot hide one that does not. Null where either placed the
 * referent too rarely for a rate, which must not be read as a low score:
 * `diffusionPlan` withholds on both and says which it is.
 */
export function referentReliability(data: Usage): ReadonlyMap<string, number | null> {
	const own = data.model.run_id;
	const lowest = new Map<string, number | null>();
	for (const pair of data.agreement.pairs) {
		if (pair.left_run_id !== own && pair.right_run_id !== own) continue;
		for (const row of pair.referents) {
			const before = lowest.get(row.referent);
			lowest.set(
				row.referent,
				before === undefined
					? row.f1
					: before === null || row.f1 === null
						? null
						: Math.min(before, row.f1)
			);
		}
	}
	return lowest;
}

/** The three firsts, in the order that settles a tie between them. */
export const MILESTONES: readonly UsageMilestone[] = ['mention', 'asserts', 'rejects'];

/**
 * Back to front, which is not the rank.
 *
 * Assertion is the reading the figure is for, so it is drawn last and sits on
 * top; refusal is the counter-curve and is drawn under it; the faint envelope of
 * every delegation that placed the word at all goes down first.
 */
const DRAW_ORDER: readonly UsageMilestone[] = ['mention', 'rejects', 'asserts'];

const MILESTONE_LABELS: Record<UsageMilestone, string> = {
	mention: 'Placed the word on it',
	asserts: 'Asserted it',
	rejects: 'Refused the word for it'
};

/** What a milestone is called on screen. An unknown value degrades to readable words. */
export const milestoneLabel = (milestone: string): string =>
	MILESTONE_LABELS[milestone as UsageMilestone] ?? termLabel(milestone);

/**
 * Where a milestone sits when a date and an identifier cannot separate two
 * events — which is the normal case, because one occurrence can be both a first
 * mention and a first assertion. An unlisted milestone sorts last rather than
 * first, so a fourth one added upstream cannot silently displace these three.
 */
export const milestoneRank = (milestone: string): number => {
	const rank = MILESTONES.indexOf(milestone as UsageMilestone);
	return rank < 0 ? MILESTONES.length : rank;
};

const WIDTH = 720;
const HEIGHT = 180;
/** Room a stroke and an event marker need at the edges of the box. */
const PAD = 5;

/**
 * The drawing's own coordinate space, and the only place its size is written.
 *
 * A viewBox rather than pixels: the component scales it to whatever width the
 * figure gets, uniformly, so nothing in it is stretched. The four edges are
 * given rather than derived, because a component that worked out where its own
 * baseline goes would be a second answer to a question this module has already
 * answered — and the one that drifts is always the one further from the data.
 */
export const DIFFUSION_BOX = {
	width: WIDTH,
	height: HEIGHT,
	left: PAD,
	right: WIDTH - PAD,
	top: PAD,
	bottom: HEIGHT - PAD
} as const;

const PLOT = { width: WIDTH - 2 * PAD, height: HEIGHT - 2 * PAD };

/** Box units a step needs to itself before a mark on it reads as one mark. */
const MARKER_ROOM = 8;

export interface DiffusionPoint {
	/** `YYYY-MM-DD`. */
	date: string;
	actor: string;
	speaker_position: string;
	positionLabel: string;
	/** The KWIC line identifier, which is this project's locator for a use. */
	id: string;
	/** Delegations that had crossed this milestone once this one had. Never falls. */
	value: number;
	x: number;
	y: number;
}

export interface DiffusionSeries {
	milestone: UsageMilestone;
	label: string;
	points: DiffusionPoint[];
	/** Delegations that ever crossed it: the height the curve ends at. */
	total: number;
	/** The step through those points, in `DIFFUSION_BOX` coordinates. */
	path: string;
	/**
	 * The radius of the mark on each step, or zero for no marks at all.
	 *
	 * A dozen delegations are a dozen events and each one is worth pointing at;
	 * a hundred and forty-six are a curve, and marks four units wide five units
	 * apart stop being marks and become a bead chain along a line that already
	 * shows the same thing. The threshold is the room a mark needs to read as
	 * one, so the figure draws them exactly while they can be told apart.
	 */
	marker: number;
	/**
	 * Whether the figure draws this curve.
	 *
	 * A milestone nothing crossed is not drawn: a flat line along the floor reads
	 * as a measured nothing rather than as an absence, and the totals beside the
	 * figure say it in words instead. `mention` has a second condition — it is
	 * dropped when it is the same curve as `asserts`, delegation for delegation
	 * and date for date, because two lines drawn on top of each other are one
	 * line with a legend that promises two readings.
	 */
	drawn: boolean;
}

/** A year on the time axis, positioned rather than spaced. */
export interface DiffusionTick {
	label: string;
	/** In `DIFFUSION_BOX` coordinates, for a rule inside the drawing. */
	x: number;
	/** The same position as a percentage, for a label in the markup around it. */
	percent: number;
	/**
	 * Which end of the label sits at that position.
	 *
	 * A centred label at 1% hangs off the left of the figure and one at 99% off
	 * the right, where it would push a scrollbar onto the figure body. The two
	 * outermost ticks are therefore anchored by their own edge instead.
	 */
	anchor: 'start' | 'middle' | 'end';
}

/** One entry of the referent picker. Only referents the block carries events for. */
export interface DiffusionOption {
	id: string;
	label: string;
	/** From `data.referents`: `case`, `historical`, `meta` or `reserved`. */
	kind: string;
	events: number;
	/** Distinct delegations with any event at all. */
	delegations: number;
}

/**
 * How the horizontal time axis is framed: across the whole block (so switching
 * cases keeps dates fixed in place) or zoomed to the chosen case's own span.
 */
export type DiffusionZoom = 'record' | 'case';

/**
 * Why there is no curve: the run recorded no first for any referent at all, or
 * the referent the reader selected has none. Two different sentences, so the
 * figure can say which rather than going blank in one voice.
 */
export type DiffusionRefusal = 'no-diffusion' | 'no-events' | 'unstable-referent';

export interface DiffusionPlan {
	/** The referent in force, which is the selected one or the documented default. */
	referent: string;
	label: string;
	options: DiffusionOption[];
	/** All three milestones, drawn or not, so the totals can be stated in full. */
	series: DiffusionSeries[];
	/** The ones with a curve, back to front. */
	drawn: DiffusionSeries[];
	/**
	 * Delegations that ever crossed each milestone, drawn or not.
	 *
	 * Kept beside the series because a milestone the figure declines to draw is
	 * still a number the figure has to be able to state: "nobody refused the word
	 * for this one" is a finding, and it is one only prose can carry.
	 */
	totals: Record<UsageMilestone, number>;
	ticks: DiffusionTick[];
	levels: DiffusionLevel[];
	/** The first and last dated event in the whole block, not in this referent's. */
	span: { from: string; to: string };
	/** The top of the vertical scale: the tallest drawn curve's final height. */
	high: number;
	/**
	 * The lowest F1 between the shown model and another on this referent, or null
	 * where one of them placed it too rarely to measure. Read with
	 * `refusal === 'unstable-referent'`, which is what it governs.
	 */
	reliability?: number | null;
	/** Events behind the drawn curves — the chronology's own length. */
	events: number;
	/**
	 * Affiliations exposed to the referent: they spoke in a meeting where it was
	 * named. The number the curves' heights are read against.
	 */
	exposed: number;
	refusal: DiffusionRefusal | null;
}

/** A date as a number. `NaN` for anything unparseable, which is then not spanned. */
const stamp = (date: string): number => Date.parse(date);

export const byDateThenId = (a: UsageDiffusionEvent, b: UsageDiffusionEvent) =>
	a.date.localeCompare(b.date) ||
	a.id.localeCompare(b.id) ||
	milestoneRank(a.milestone) - milestoneRank(b.milestone);

/**
 * The time axis, taken from every referent in the block rather than from the one
 * on screen.
 *
 * Switching referents then moves the curve along a fixed axis instead of
 * rescaling it: 1994 is in the same place in both pictures, which is the whole
 * point of being able to switch. A referent whose events span two years would
 * otherwise be drawn as wide as one that spans thirty.
 */
function spanOf(referents: readonly (readonly UsageDiffusionEvent[])[]) {
	let from = Number.POSITIVE_INFINITY;
	let to = Number.NEGATIVE_INFINITY;
	let fromDate = '';
	let toDate = '';
	for (const events of referents) {
		for (const event of events) {
			const at = stamp(event.date);
			if (!Number.isFinite(at)) continue;
			if (at < from) [from, fromDate] = [at, event.date];
			if (at > to) [to, toDate] = [at, event.date];
		}
	}
	return { from, to, fromDate, toDate };
}

/** A labelled level of the vertical scale. */
export interface DiffusionLevel {
	value: number;
	/** In `DIFFUSION_BOX` coordinates, for the rule across the drawing. */
	y: number;
	/** The same height as a percentage of the drawing, for the label beside it. */
	percent: number;
}

/**
 * Three or four round numbers up to the top of the scale, and zero.
 *
 * The axis used to print its two ends alone, so the height of any curve
 * between them had to be guessed (review of 21 December 2026, C9).
 */
function levelsFor(high: number): DiffusionLevel[] {
	if (high <= 0) return [];
	const step = [1, 2, 5, 10, 20, 25, 50, 100, 200, 500].find((size) => high / size <= 4) ?? high;
	return Array.from({ length: Math.floor(high / step) + 1 }, (_, at) => {
		const value = at * step;
		const y = DIFFUSION_BOX.top + (1 - value / high) * PLOT.height;
		return { value, y, percent: (y / HEIGHT) * 100 };
	});
}

/** Year steps that read as round numbers, smallest first. */
const TICK_STEPS = [1, 2, 5, 10, 20, 25, 50];
const MAX_TICKS = 7;

function ticksFor(from: number, to: number, x: (at: number) => number): DiffusionTick[] {
	if (!Number.isFinite(from) || !Number.isFinite(to)) return [];
	const first = new Date(from).getUTCFullYear();
	const last = new Date(to).getUTCFullYear();
	const widest = TICK_STEPS[TICK_STEPS.length - 1]!;
	const step = TICK_STEPS.find((size) => (last - first) / size <= MAX_TICKS) ?? widest;
	const ticks: DiffusionTick[] = [];
	for (let year = Math.ceil(first / step) * step; year <= last; year += step) {
		const at = stamp(`${year}-01-01`);
		// A January that falls before the first event or after the last is a rule
		// drawn outside the plot: the axis is the data's span, not the decade's.
		if (at < from || at > to) continue;
		const position = x(at);
		const percent = ((position - DIFFUSION_BOX.left) / PLOT.width) * 100;
		ticks.push({
			label: String(year),
			x: position,
			percent,
			anchor: percent < 6 ? 'start' : percent > 94 ? 'end' : 'middle'
		});
	}
	return ticks;
}

/** Two curves are the same curve when they step at the same moment for the same speaker. */
const sameCurve = (
	a: readonly { event: UsageDiffusionEvent }[],
	b: readonly { event: UsageDiffusionEvent }[]
) =>
	a.length === b.length &&
	a.every(
		({ event }, index) =>
			event.actor === b[index]!.event.actor && event.date === b[index]!.event.date
	);

const noTotals = (): Record<UsageMilestone, number> =>
	Object.fromEntries(MILESTONES.map((milestone) => [milestone, 0])) as Record<
		UsageMilestone,
		number
	>;

const blank = (refusal: DiffusionRefusal, referent = '', label = ''): DiffusionPlan => ({
	referent,
	label,
	options: [],
	series: [],
	drawn: [],
	totals: noTotals(),
	ticks: [],
	levels: [],
	span: { from: '', to: '' },
	high: 0,
	events: 0,
	exposed: 0,
	refusal
});

/**
 * When each delegation first said it, first asserted it, first refused it.
 *
 * The selection is the page's one referent state, shared with the matrix: a
 * column heading and this figure's picker set the same value, so the two figures
 * are always showing the same genocide. With nothing selected the figure falls
 * back to the first *case* the block carries — a named genocide rather than the
 * Convention or the legal definition, which have a chronology but not one anyone
 * would call a diffusion.
 */
export function diffusionPlan(
	data: Usage,
	state: UsageState,
	zoom: DiffusionZoom = 'record'
): DiffusionPlan {
	const known = new Map(data.referents.map((referent) => [referent.id, referent]));
	const nameOf = (id: string) => known.get(id)?.label ?? termLabel(id);

	// A referent the block carries and has no event for is the same nothing as a
	// referent it does not carry: it would be an option that refuses when picked.
	const carried = data.diffusion.referents.filter((entry) => entry.events.length > 0);
	if (!carried.length) return blank('no-diffusion');

	const options: DiffusionOption[] = carried.map((entry) => ({
		id: entry.id,
		label: nameOf(entry.id),
		kind: known.get(entry.id)?.kind ?? '',
		events: entry.events.length,
		delegations: new Set(entry.events.map((event) => event.actor)).size
	}));

	const fallback = options.find((option) => option.kind === 'case') ?? options[0]!;
	const wanted = state.referent || fallback.id;
	const chosen = carried.find((entry) => entry.id === wanted);
	if (!chosen) {
		// A referent selected in the matrix that the chronology has nothing for.
		// Its option is appended anyway, so the picker still shows what is in force
		// rather than jumping to a referent nobody asked for.
		return {
			...blank('no-events', wanted, nameOf(wanted)),
			options: [
				...options,
				{
					id: wanted,
					label: nameOf(wanted),
					kind: known.get(wanted)?.kind ?? '',
					events: 0,
					delegations: 0
				}
			]
		};
	}

	const { from, to, fromDate, toDate } =
		zoom === 'case' ? spanOf([chosen.events]) : spanOf(carried.map((entry) => entry.events));
	const width = to - from;
	// A block holding one dated event has no span to scale against; the step is
	// drawn down the middle rather than divided by zero.
	const x = (at: number) =>
		Number.isFinite(at) && width > 0
			? DIFFUSION_BOX.left + ((at - from) / width) * PLOT.width
			: DIFFUSION_BOX.left + PLOT.width / 2;

	// A chronology is a claim about dates, and a date here is the first
	// occurrence a label fell on. Where two models place a referent on the same
	// occurrences fewer than four times in five, the first of them depends on
	// which model was asked, so the curve is withheld and the reason given.
	const reliable = referentReliability(data).get(chosen.id);
	if (
		data.agreement.state === 'computed' &&
		(reliable === undefined || reliable === null || reliable < DIFFUSION_RELIABILITY)
	) {
		return {
			...blank('unstable-referent', chosen.id, nameOf(chosen.id)),
			options,
			reliability: reliable ?? null
		};
	}

	const ordered = [...chosen.events].sort(byDateThenId);
	const counted = MILESTONES.map((milestone) => {
		const seen = new Set<string>();
		const points = ordered
			.filter((event) => event.milestone === milestone)
			.map((event) => {
				// Distinct delegations rather than events. The artefact writes one
				// event per delegation and milestone, so the two agree — but a curve
				// that would climb twice for one delegation if it ever stopped
				// agreeing is a curve that says something the caption does not.
				seen.add(event.actor);
				return { event, value: seen.size };
			});
		return { milestone, points };
	});

	const assertions = counted.find((entry) => entry.milestone === 'asserts')?.points ?? [];
	const drawnMilestones = new Set(
		counted
			.filter(({ milestone, points }) => {
				if (!points.length) return false;
				if (milestone !== 'mention') return true;
				return !sameCurve(points, assertions);
			})
			.map((entry) => entry.milestone)
	);

	const high = Math.max(
		0,
		...counted
			.filter((entry) => drawnMilestones.has(entry.milestone))
			.map((entry) => entry.points.at(-1)?.value ?? 0)
	);
	const y = (value: number) =>
		DIFFUSION_BOX.top + (1 - (high > 0 ? value / high : 0)) * PLOT.height;

	const series: DiffusionSeries[] = counted.map(({ milestone, points }) => {
		const placed: DiffusionPoint[] = points.map(({ event, value }) => ({
			date: event.date,
			actor: event.actor,
			speaker_position: event.speaker_position,
			positionLabel: positionLabel(event.speaker_position),
			id: event.id,
			value,
			x: x(stamp(event.date)),
			y: y(value)
		}));
		const spacing = placed.length ? PLOT.width / placed.length : 0;
		return {
			milestone,
			label: milestoneLabel(milestone),
			points: placed,
			total: placed.at(-1)?.value ?? 0,
			path: stepPath(placed, y(0)),
			marker: spacing >= MARKER_ROOM ? (milestone === 'mention' ? 1.8 : 2.4) : 0,
			drawn: drawnMilestones.has(milestone)
		};
	});

	const drawn = DRAW_ORDER.flatMap((milestone) =>
		series.filter((entry) => entry.milestone === milestone && entry.drawn)
	);

	return {
		referent: chosen.id,
		label: nameOf(chosen.id),
		options,
		series,
		drawn,
		totals: Object.fromEntries(series.map((entry) => [entry.milestone, entry.total])) as Record<
			UsageMilestone,
			number
		>,
		ticks: ticksFor(from, to, x),
		levels: levelsFor(high),
		span: { from: fromDate, to: toDate },
		high,
		events: drawn.reduce((total, entry) => total + entry.points.length, 0),
		exposed: chosen.exposed,
		// A referent with events and no curve is possible: a run that declared a
		// fourth milestone would put every event of it on a series this figure has
		// no reading for. It refuses in the same words rather than drawing an empty
		// pair of axes under a key with nothing in it.
		refusal: drawn.length ? null : 'no-events'
	};
}

/**
 * A cumulative count drawn as what it is: a floor, a jump at each event, and a
 * flat run to the right-hand edge.
 *
 * Steps rather than a straight line between events, because the quantity does
 * not pass through the values in between. Nothing joined 1997 through 2003 in
 * the gap between two delegations, and a sloped segment would draw exactly that.
 */
function stepPath(points: readonly DiffusionPoint[], floor: number): string {
	if (!points.length) return '';
	const round = (value: number) => value.toFixed(1);
	const parts = [`M ${round(DIFFUSION_BOX.left)},${round(floor)}`];
	for (const point of points) parts.push(`H ${round(point.x)}`, `V ${round(point.y)}`);
	parts.push(`H ${round(DIFFUSION_BOX.right)}`);
	return parts.join(' ');
}

/**
 * The chronology the curve summarises: one row per event, oldest first.
 *
 * **Two links, and only one of them is free.** `/reader` is addressed by the
 * line identifier alone, which every event carries, so that link is always
 * there. The concordance cannot be addressed without the record symbol, and the
 * symbol lives in `kwic/genocide.json` — a file this page fetches only when a
 * reader opens something. So the concordance link is null until the concordance
 * is loaded, rather than the whole table waiting on several megabytes nobody
 * asked for.
 *
 * **The rows are the drawn curves' own events.** A milestone the figure declines
 * to draw is one whose events are already in the table under another name — that
 * is the condition for dropping it — so listing them again would be the same
 * occurrence twice. The CSV beside the figure carries every event of every
 * referent regardless.
 */
export interface DiffusionRow {
	/** The KWIC line identifier. */
	id: string;
	date: string;
	actor: string;
	milestone: UsageMilestone;
	milestoneLabel: string;
	speaker_position: string;
	positionLabel: string;
	/** Which delegation this was to cross that milestone. 1 is the first. */
	ordinal: number;
	reader: ReaderLink;
	/** The record symbol, empty until the concordance for the term is loaded. */
	spv: string;
	/** Null for the same reason. Never a link built from the identifier alone. */
	concordance: EvidenceLink | null;
}

export function diffusionChronology(
	plan: DiffusionPlan,
	lines: readonly KwicLine[] = [],
	run = ''
): DiffusionRow[] {
	const byId = new Map(lines.map((line) => [line.id, line]));
	const rows: DiffusionRow[] = plan.drawn.flatMap((series) =>
		series.points.map((point) => {
			const line = byId.get(point.id);
			return {
				id: point.id,
				date: point.date,
				actor: point.actor,
				milestone: series.milestone,
				milestoneLabel: series.label,
				speaker_position: point.speaker_position,
				positionLabel: point.positionLabel,
				ordinal: point.value,
				reader: readerLink(point.id, run),
				spv: line?.spv ?? '',
				concordance: line ? concordanceLink(line, run) : null
			};
		})
	);

	// The artefact's own order, rebuilt after the flattening: date first,
	// identifier next, and the milestone last, because one occurrence can be two
	// events and nothing else separates them.
	return rows.sort(
		(a, b) =>
			a.date.localeCompare(b.date) ||
			a.id.localeCompare(b.id) ||
			milestoneRank(a.milestone) - milestoneRank(b.milestone)
	);
}
