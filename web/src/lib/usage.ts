/**
 * What the usage view decides, kept out of the components that draw it.
 *
 * The view answers two questions that a count of the word `genocide` cannot:
 * which genocide a delegation means when it says the word, and what it is doing
 * with it. Both readings are a model's, and everything below is arranged so
 * that the interface can never claim more than the model said.
 *
 * **Three denominators, never one.** An occurrence is a match; an *eligible*
 * occurrence is one the model judged a real use of the word with a quotable
 * span behind it; an *assigned* occurrence is an eligible one it could place on
 * a concrete referent. The matrix counts assigned, the speaker_position profile counts
 * eligible, and `matrixPlan` reports the gap between all three rather than
 * closing it — a table whose columns sum to less than the corpus is the honest
 * shape here, and the disclosure line is what makes it readable.
 *
 * **A share below the minimum is not drawn, a count is.** The same rule
 * `actors.ts` follows, for the same reason and with the same partition on the
 * artefact's own `sufficient` flag: two occurrences out of two is not "100% of
 * this delegation's uses". But a *count* of two is a fact about the record, so
 * the cell is drawn under the count unit and hatched under the share unit. This
 * is the distinction `Standing.svelte` states in prose: a share of a known
 * total is a fact, a rate estimated from a handful is not.
 *
 * **Nothing is cut without saying so.** The row cap exists because a matrix
 * with a hundred rows is a picture nobody reads, and `MatrixDisclosure` carries
 * what the cap left out, how many occurrences went with it, how many speakers
 * the model placed nothing for, and how many referents on the list no drawn row
 * ever used. The interface prints those numbers; it does not have the option of
 * quietly showing forty rows as though they were all of them.
 *
 * **Meta referents are grouped, not ranked.** `genocide_convention_law` and
 * `genocide_in_general` are not genocides; they are ways of talking about the
 * category. Ranked by count they would sit among Rwanda and Srebrenica and read
 * as one more case, so they are moved to the end of the column order and the
 * figure draws a rule before them.
 *
 * **No model is the reference.** Every published model read the same
 * occurrences with the same instructions, and one file per model holds the same
 * figures. A page draws one of them at a time, says which, and lets the reader
 * change it. Nothing below mixes two models' labels into one count; the
 * passages they read differently are a reading list, and only human coding can
 * say which reading is right.
 *
 * The rules are in `usage/`, one file per figure; this file is the way in.
 */

export * from './usage/agreement';
export * from './usage/contested';
export * from './usage/diffusion';
export * from './usage/evidence';
export * from './usage/exports';
export * from './usage/gold';
export * from './usage/labels';
export * from './usage/links';
export * from './usage/matrix';
export * from './usage/positions';
export * from './usage/referents';
export * from './usage/runs';
export * from './usage/state';
