"""Conditional meeting-block bootstrap for a fixed vocabulary comparison.

The same sampled multiplicity weights both arms of each meeting. These intervals
condition on the chosen speeches and vocabulary, not on the matching or ranking
procedure. They describe a hypothetical population of exchangeable meetings;
they are not uncertainty about the recorded corpus counts or historical truth.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np


def meeting_blocks(documents, meetings, words: Sequence[str]) -> dict[str, np.ndarray]:
    """Word counts plus the complete token denominator, aggregated by meeting."""
    blocks: dict[str, np.ndarray] = {}
    for counts, meeting in zip(documents, meetings, strict=True):
        if not isinstance(meeting, str) or not meeting.strip():
            raise ValueError("each speech needs a meeting symbol")
        block = blocks.setdefault(meeting, np.zeros(len(words) + 1, dtype=np.float64))
        block[:-1] += [counts[word] for word in words]
        block[-1] += sum(counts.values())
    return blocks


def bootstrap_ratios(
    target: dict[str, np.ndarray], control: dict[str, np.ndarray], words: Sequence[str],
    *, seed: int = 20260910, repetitions: int = 999, minimum_meetings: int = 20,
    minimum_support: int = 5,
) -> list[dict]:
    """Percentile 95% intervals, withheld for sparse support or >5% invalid draws.

    No half-count substitution: a zero word count in either sampled arm makes
    that word's draw undefined. All invalid counts remain in the output.
    Support thresholds are conservative reporting rules, not a calibration
    guarantee. Empty arms and nonfinite input are refused or explicitly withheld.
    """
    if repetitions < 200 or minimum_meetings < 2 or minimum_support < 1:
        raise ValueError("use at least 200 repetitions, 2 meetings and 1 support meeting")
    names = sorted(set(target) | set(control))
    if not names:
        raise ValueError("no meetings")
    zero = np.zeros(len(words) + 1)
    a = np.asarray([target.get(name, zero) for name in names])
    b = np.asarray([control.get(name, zero) for name in names])
    for block in (a, b):
        if (block.shape != (len(names), len(words) + 1)
                or not np.isfinite(block).all() or (block < 0).any()
                or (block[:, :-1] > block[:, -1:]).any()):
            raise ValueError("invalid meeting counts or denominators")
    support_a, support_b = (a[:, :-1] > 0).sum(axis=0), (b[:, :-1] > 0).sum(axis=0)
    arms_sufficient = min((a[:, -1] > 0).sum(), (b[:, -1] > 0).sum()) >= minimum_meetings
    eligible = (support_a >= minimum_support) & (support_b >= minimum_support) & arms_sufficient
    samples = np.full((repetitions, len(words)), np.nan)
    rng = np.random.default_rng(seed)
    if eligible.any():
        for start in range(0, repetitions, 32):
            size = min(32, repetitions - start)
            weights = rng.multinomial(len(names), np.full(len(names), 1 / len(names)), size=size)
            ta, tb = weights @ a, weights @ b
            arms_open = (ta[:, -1:] > 0) & (tb[:, -1:] > 0)
            a_cnt, b_cnt = ta[:, :-1], tb[:, :-1]
            with np.errstate(divide="ignore", invalid="ignore"):
                values = np.log2((a_cnt / ta[:, -1:]) / (b_cnt / tb[:, -1:]))
            # One-sided zero draws belong in the upper (+inf) or lower (-inf)
            # tail rather than being dropped as missing at random, which would
            # bias the empirical quantiles inward. Only both-zero or empty-arm
            # draws are genuinely undefined (NaN).
            defined = arms_open & ((a_cnt > 0) | (b_cnt > 0)) & eligible
            samples[start:start + size] = np.where(defined, values, np.nan)
    rows = []
    for i, word in enumerate(words):
        values = samples[:, i]
        defined_values = values[~np.isnan(values)]
        finite_count = int(np.isfinite(defined_values).sum())
        if not arms_sufficient:
            reason: str | None = "too few meetings in an arm"
        elif not eligible[i]:
            reason = "too few word-supporting meetings in an arm"
        elif len(defined_values) < repetitions * .95:
            reason = "more than 5% undefined draws"
        else:
            q_low, q_high = np.quantile(defined_values, [.025, .975])
            if np.isfinite(q_low) and np.isfinite(q_high):
                reason = None
            else:
                reason = "infinite quantile from zero-count tail draws"
        low, high = (float(q_low), float(q_high)) if reason is None else (None, None)
        rows.append({
            "word": word, "low": low, "high": high,
            "target_support_meetings": int(support_a[i]), "control_support_meetings": int(support_b[i]),
            "valid_repetitions": finite_count, "repetitions": repetitions,
            "withheld_because": reason,
        })
    return rows
