"""Lexicometry: collocates, keyness, and the co-occurrence network.

Three measurements, each with the same discipline: report an effect size next to
every significance figure, and say what the comparison was made against.

**Log-likelihood (G²)** ranks a word by how confidently we can say its rate
differs between two corpora. It is a significance measure, and on 58.9 million
words almost everything is significant — so every row also carries **log ratio**
(Hardie 2014), which says by how much. A word can top the G² table on a rate
difference of 1.2x; the log ratio is what stops that being read as a finding.

**Keyness needs a control, and the control needs matching.** Comparing
genocide-bearing speeches against the rest of the corpus recovers "these are
speeches about Rwanda in 1994" — the vocabulary of the occasion, not of the
concept. Each target is therefore paired with a speech from the same year, the
same agenda item and the same speaker group, and the shortfall where no such
speech exists is reported rather than absorbed.

**PMI on the lexicon network** is computed at the level of the speech: two terms
are linked when they are used in the same intervention. Normalised PMI travels
alongside because raw PMI is unbounded and rewards rarity — `genocidal_ideology`
would otherwise dominate a graph it appears in 30 speeches of.

**Significance is a floor, not a ranking** (review of 1 September 2026, §3.2).
G² on pooled token counts treats every token as independent, so a collocate
repeated fifty times in one speech ranks as if it appeared in fifty speeches.
Tables are therefore ranked by effect — the conservative log ratio for keywords,
logDice for collocates — among the rows that clear :data:`G2_FLOOR`, and every
row carries its **dispersion**: the documents and distinct meetings it appears
in, and Gries's DP, so a reader can tell a property of the register from a
property of one debate.

**An effect size is ranked by what the counts can support, not by its point
estimate.** Keyword tables were ranked by log ratio until 10 November 2026, and
the half-occurrence that stands in for a zero made that ranking promote exactly
the words it should distrust: among sixty thousand candidates, the rare word
that happens never to occur in the reference has the largest ratio of all. 82
of the matched table's top 100 rows had a reference count of zero, and it was
headed by the selection word itself and then by one debate's proper nouns.
Keyword tables are now ranked by :func:`conservative_log_ratio` (Evert 2022),
the end of a multiplicity-corrected interval for the ratio nearest to 1, under
which a word seen thirteen times cannot outrank one seen two hundred times
however exclusive it is.
"""

from __future__ import annotations

import bisect
import hashlib
import math
import re
from array import array
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from functools import cached_property

import numpy as np
import pandas as pd

from .lexicon import ANCHOR_RE, HAS, Lexicon, Term
from .paths import STOPWORDS, rel

#: Words: a letter, then letters, digits, internal apostrophes and hyphens,
#: ending on a letter or digit. A token cannot *start* with a digit —
#: resolution numbers and dates are not vocabulary, and they would swamp any
#: table they were let into — but may carry one, so `R2P` is one word rather
#: than `r` and `p`. It cannot *end* on an apostrophe or hyphen either, so a
#: scare-quoted `'genocide'` is the word `genocide` and the distanced usage
#: stays in the keyness tables.
#:
#: A letter is a lower-case Latin letter with or without diacritics, or a Greek
#: or Cyrillic one, not `[a-z]` alone: the ASCII class cut 5,383 accented word
#: types at the accent, so *régime* was counted as `r` and `gime` and *Côte
#: d'Ivoire* as `c`, `te` and `d'ivoire` (review of 24 September 2026, RV3).
#: The ranges are named rather than written as `[^\W\d_]`, which accepts the
#: same words in this corpus at twice the cost; Greek and Cyrillic are there so
#: an OCR homoglyph inside a Latin word does not cut it in two. Text is read
#: through :func:`fold` first, which is what makes lower case and one
#: apostrophe enough.
LETTERS = "a-z\u00df-\u00f6\u00f8-\u024f\u0370-\u03ff\u0400-\u04ff\u1e00-\u1eff"
TOKEN_RE = re.compile(f"[{LETTERS}](?:[{LETTERS}0-9'-]*[{LETTERS}0-9])?")

#: The curly apostrophe, named by code point: the records carry both, they are
#: identical on screen, and a possessive written with each used to be two types.
CURLY_APOSTROPHE = chr(0x2019)

#: The Turkish capital, which `str.lower` turns into two characters, a plain i
#: and a combining dot. That moved every later offset by one and cut the word
#: ("İstanbul" was counted as "i" and "stanbul").
DOTTED_CAPITAL_I = chr(0x130)

#: The tokenizer's identity, recorded by every layer built on its tokens. The
#: pattern alone is not the rule: :func:`fold` is part of it.
TOKENIZER = (
    f"{TOKEN_RE.pattern} after {DOTTED_CAPITAL_I}->i, lower() and {CURLY_APOSTROPHE}->'"
)


#: Shared decade slices across the 1946-2026 corpus, used by both 05_lexical.py
#: and lib/topics.py so lexical slices and topic samples always cover the same
#: periods. Round decades, chosen before any result was seen.
PERIODS: list[tuple[str, int, int]] = [
    ("1946-1949", 1946, 1949),
    ("1950-1959", 1950, 1959),
    ("1960-1969", 1960, 1969),
    ("1970-1979", 1970, 1979),
    ("1980-1989", 1980, 1989),
    ("1990-1999", 1990, 1999),
    ("2000-2009", 2000, 2009),
    ("2010-2019", 2010, 2019),
    ("2020-2026", 2020, 2026),
]


def fold(source: str) -> str:
    """Lower-case, with one apostrophe. Length-preserving, so offsets hold."""
    return source.replace(DOTTED_CAPITAL_I, "i").lower().replace(CURLY_APOSTROPHE, "'")


def words(source: str) -> list[str]:
    """The word tokens of `source`, by the one rule every table is counted with."""
    return TOKEN_RE.findall(fold(source))

#: Below this many occurrences in the target, a word is noise however extreme
#: its statistic. G² is unreliable on small expected counts.
MIN_COUNT = 5

#: The significance floor a row must clear before it is ranked at all: G² for
#: one degree of freedom at p < 0.001. Below it the effect size is a number
#: about noise. It is a floor and never an ordering — see the module docstring.
G2_FLOOR = 10.83

#: The family-wise error rate of :func:`conservative_log_ratio`'s interval,
#: before it is divided among the words a table tested.
LRC_ALPHA = 0.05


def load_stopwords() -> frozenset[str]:
    """Read `config/stopwords.txt` — function words only, by design."""
    if not STOPWORDS.exists():
        raise FileNotFoundError(f"{rel(STOPWORDS)} is missing")
    words = []
    for line in STOPWORDS.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            words.append(line.lower())
    return frozenset(words)


# --- Tokens ----------------------------------------------------------------


@dataclass(frozen=True)
class Tokens:
    """Words and where each one starts, so a character span can find them."""

    words: list[str]
    starts: list[int]

    def __len__(self) -> int:
        return len(self.words)

    def around(self, span: tuple[int, int], width: int) -> list[str]:
        """Up to `width` tokens either side of a character span.

        The tokens the span itself covers are excluded: a node word is not its
        own collocate.
        """
        first = bisect.bisect_left(self.starts, span[0])
        past = bisect.bisect_left(self.starts, span[1])
        return self.words[max(0, first - width) : first] + self.words[past : past + width]

    def context(self, spans: list[tuple[int, int]], width: int) -> list[str]:
        """Unique context tokens around several nodes in one speech.

        Overlapping windows are merged at token level and every node token is
        excluded. This prevents a phrase repeated in one sentence from counting
        the shared context once per occurrence.
        """
        context_indices: set[int] = set()
        node_indices: set[int] = set()
        for start, stop in spans:
            first = bisect.bisect_left(self.starts, start)
            past = bisect.bisect_left(self.starts, stop)
            node_indices.update(range(first, past))
            context_indices.update(range(max(0, first - width), min(len(self), past + width)))
        return [self.words[index] for index in sorted(context_indices - node_indices)]


def tokenise(source: str) -> Tokens:
    """Lower-case word tokens with their offsets into `source`."""
    found, starts = [], []
    for match in TOKEN_RE.finditer(fold(source)):
        found.append(match.group())
        starts.append(match.start())
    return Tokens(found, starts)


def word_count(texts) -> list[int]:
    """Words in each text, by :data:`TOKEN_RE` and by nothing else.

    The denominator of every "per 100,000 words" figure on the site, written
    into `speeches_norm.parquet` by 02 so that it is counted once and divided
    by everywhere. Before 2 September 2026 those figures divided by the
    codebook's `tokens` column — quanteda's count over the full text,
    punctuation and numbers included — which is 12.7% larger than this, so the
    rates ran 11.3% below the label they carried (review of 1 September 2026,
    §3.3).

    Counting here rather than in 02 keeps the tokeniser in one module: this is
    the same :func:`words` the keyness tables, the collocate windows and the
    language page's universe are built on, and a denominator counted by a
    second rule would eventually disagree with the numerator it divides.
    """
    return [len(words(source)) for source in texts]


def vocabulary(texts) -> Counter[str]:
    """Corpus-wide token frequencies. The reference every rate is read against."""
    counts: Counter[str] = Counter()
    for source in texts:
        counts.update(words(source))
    return counts


def document_vocabulary(texts) -> list[Counter[str]]:
    """The same counts, one `Counter` per document, for :func:`dispersion`."""
    return [Counter(words(source)) for source in texts]


# --- The corpus as counts --------------------------------------------------


def _gather(indptr: np.ndarray, rows: np.ndarray) -> np.ndarray:
    """Positions of every (document, term) entry belonging to `rows`.

    The loop-free form of ``concatenate([arange(indptr[r], indptr[r+1]) ...])``.
    Written out because the readable version allocates one array per document,
    and this is called once per speaker per seed.
    """
    starts = indptr[rows]
    lengths = indptr[rows + 1] - starts
    total = int(lengths.sum())
    if total == 0:
        return np.empty(0, dtype=np.int64)
    out_starts = np.zeros(len(rows), dtype=np.int64)
    np.cumsum(lengths[:-1], out=out_starts[1:])
    return np.arange(total) - np.repeat(out_starts, lengths) + np.repeat(starts, lengths)


@dataclass(frozen=True)
class DocumentTerms:
    """The corpus as (document, term, count) triples, in compressed row form.

    `indptr[i]:indptr[i + 1]` is document *i*'s slice of `terms` and `counts`.
    Row numbers are positions in the frame the matrix was built from, which is
    why its callers refuse anything but a positional index: a matrix that
    silently disagreed with its frame about which row is which would produce a
    perfectly plausible table for the wrong speaker.

    05 reads its matched draws from it and 12 its speakers', so a step
    tokenises the corpus once however many draws re-read the same speeches.
    """

    words: list[str]
    indptr: np.ndarray
    terms: np.ndarray
    counts: np.ndarray

    @property
    def documents(self) -> int:
        return len(self.indptr) - 1

    @property
    def entries(self) -> int:
        return len(self.terms)

    @cached_property
    def ids(self) -> dict[str, int]:
        """Each word's vocabulary id, for reading a few words out of :meth:`totals`."""
        return {word: identifier for identifier, word in enumerate(self.words)}

    def totals(self, rows: np.ndarray) -> np.ndarray:
        """Summed counts per vocabulary id over the given row positions."""
        positions = _gather(self.indptr, np.asarray(rows, dtype=np.int64))
        if len(positions) == 0:
            return np.zeros(len(self.words), dtype=np.int64)
        return np.bincount(
            self.terms[positions],
            weights=self.counts[positions],
            minlength=len(self.words),
        ).astype(np.int64)

    def counter(self, rows: np.ndarray) -> Counter[str]:
        """The same sum as a `Counter`, which is what :func:`compare` reads."""
        totals = self.totals(rows)
        present = np.flatnonzero(totals)
        return Counter({self.words[i]: int(totals[i]) for i in present})

    def counters(self, rows: np.ndarray) -> list[Counter[str]]:
        """Each row's own counts, in row order, for :func:`dispersion`.

        A row's words keep the order they first appear in its text, so each is
        the `Counter` :func:`document_vocabulary` builds from that text.
        """
        found: list[Counter[str]] = []
        for row in np.asarray(rows, dtype=np.int64).tolist():
            start, stop = int(self.indptr[row]), int(self.indptr[row + 1])
            found.append(
                Counter(
                    dict(
                        zip(
                            [self.words[term] for term in self.terms[start:stop].tolist()],
                            self.counts[start:stop].tolist(),
                            strict=True,
                        )
                    )
                )
            )
        return found

    def dispersion(
        self, rows: np.ndarray, meetings: np.ndarray | None = None
    ) -> dict[str, dict[str, object]]:
        """:func:`dispersion` over the given rows, vectorised.

        The same numbers the pure-Python version gives on the same documents —
        asserted in `tests/test_keyness.py` — computed here over the matrix
        because a speaker with two thousand speeches, re-paired twenty times,
        cannot afford to rebuild two thousand `Counter`s per draw. `meetings`
        is the meeting of every document in the *matrix* (positional, like the
        rows), or None for a null column.
        """
        rows = np.asarray(rows, dtype=np.int64)
        if rows.size == 0:
            return {}
        lengths = self.indptr[rows + 1] - self.indptr[rows]
        positions = _gather(self.indptr, rows)
        if positions.size == 0:
            return {}
        local = np.repeat(np.arange(rows.size), lengths)
        terms = self.terms[positions]
        counts = self.counts[positions].astype(float)
        sizes = np.bincount(local, weights=counts, minlength=rows.size)
        total = float(sizes.sum())
        if total <= 0:
            return {}
        expected = sizes / total
        vocabulary = len(self.words)
        frequency = np.bincount(terms, weights=counts, minlength=vocabulary)
        observed = counts / frequency[terms]
        difference = np.bincount(
            terms, weights=np.abs(expected[local] - observed), minlength=vocabulary
        )
        covered = np.bincount(terms, weights=expected[local], minlength=vocabulary)
        documents = np.bincount(terms, minlength=vocabulary)
        distinct: np.ndarray | None = None
        if meetings is not None:
            codes = pd.factorize(np.asarray(meetings)[rows])[0]
            key = np.unique(terms.astype(np.int64) * (codes.max() + 1) + codes[local])
            distinct = np.bincount(key // (codes.max() + 1), minlength=vocabulary)
        present = np.flatnonzero(frequency)
        return {
            self.words[i]: {
                "documents": int(documents[i]),
                "meetings": None if distinct is None else int(distinct[i]),
                "dp": round(float(0.5 * (difference[i] + 1.0 - covered[i])), 4),
            }
            for i in present
        }


def document_terms(texts, tokens: Callable[[str], list[str]] = words) -> DocumentTerms:
    """Count every document once, into the compressed form above.

    `tokens` turns one text into its countable units: :func:`words` by
    default, `lib.lemmas.decode` for a lemma row. Words are numbered in order
    of first appearance, so :meth:`DocumentTerms.counter` over every row is the
    `Counter` :func:`vocabulary` returns, in the same order.

    `array` rather than a list of Python ints: twenty-six million entries is
    a hundred megabytes as int32 and roughly a gigabyte as boxed integers.
    """
    vocabulary: dict[str, int] = {}
    indptr = array("q", [0])
    terms = array("i")
    counts = array("i")
    for source in texts:
        for word, count in Counter(tokens(source)).items():
            identifier = vocabulary.get(word)
            if identifier is None:
                identifier = vocabulary[word] = len(vocabulary)
            terms.append(identifier)
            counts.append(count)
        indptr.append(len(terms))
    return DocumentTerms(
        words=list(vocabulary),
        indptr=np.frombuffer(indptr, dtype=np.int64).copy(),
        terms=np.frombuffer(terms, dtype=np.int32).copy(),
        counts=np.frombuffer(counts, dtype=np.int32).copy(),
    )


# --- Dispersion ------------------------------------------------------------


def dispersion(
    documents: Sequence[Counter[str]],
    sizes: Sequence[int],
    meetings: Sequence[object] | None = None,
) -> dict[str, dict[str, object]]:
    """Per word: the documents and meetings it appears in, and Gries's DP.

    A frequency says how often; dispersion says how *evenly*. DP (Gries 2008)
    compares the share of a word's occurrences that fall in each document with
    the share of the text that document is: 0 when the word is spread exactly
    as the text is, 1 when the whole of it sits in a document of vanishing
    size. A collocate at DP 0.95 is one debate's word; at 0.3 it is the
    register's.

    `documents` are per-document counts, `sizes` their token totals (the
    windows' sizes for a collocate table, the speeches' for a keyword table),
    `meetings` the meeting each document came from, so that a word repeated
    across thirty speeches of one sitting is not mistaken for one spread across
    thirty sittings. The DP sum is taken only over documents holding the word —
    every absent document contributes exactly its expected share — which is
    what keeps this linear in the number of (document, word) pairs.
    """
    if len(documents) != len(sizes):
        raise ValueError(f"{len(documents)} documents against {len(sizes)} sizes")
    if meetings is not None and len(meetings) != len(documents):
        raise ValueError(f"{len(documents)} documents against {len(meetings)} meetings")
    total = float(sum(sizes))
    if total <= 0:
        return {}
    expected = [size / total for size in sizes]

    frequency: Counter[str] = Counter()
    for counts in documents:
        frequency.update(counts)

    difference: dict[str, float] = {}
    covered: dict[str, float] = {}
    seen_in: Counter[str] = Counter()
    seen_at: dict[str, set[object]] = {}
    for index, counts in enumerate(documents):
        share = expected[index]
        meeting = None if meetings is None else meetings[index]
        for word, count in counts.items():
            if count <= 0:
                continue
            observed = count / frequency[word]
            difference[word] = difference.get(word, 0.0) + abs(share - observed)
            covered[word] = covered.get(word, 0.0) + share
            seen_in[word] += 1
            if meetings is not None:
                seen_at.setdefault(word, set()).add(meeting)

    return {
        word: {
            "documents": seen_in[word],
            "meetings": len(seen_at[word]) if meetings is not None else None,
            "dp": round(0.5 * (difference[word] + 1.0 - covered[word]), 4),
        }
        for word in frequency
        if frequency[word] > 0
    }


# --- Statistics ------------------------------------------------------------


def log_likelihood(a: int, b: int, target_total: int, reference_total: int) -> float:
    """Signed G² for one word's rate in a target against a reference corpus.

    Positive when the word is over-represented in the target, negative when it
    is under-represented, so a single sorted table shows attraction at one end
    and repulsion at the other.
    """
    if target_total <= 0 or reference_total <= 0 or a + b == 0:
        return 0.0
    total = target_total + reference_total
    expected_target = target_total * (a + b) / total
    expected_reference = reference_total * (a + b) / total

    statistic = 0.0
    if a > 0:
        statistic += a * math.log(a / expected_target)
    if b > 0:
        statistic += b * math.log(b / expected_reference)
    statistic *= 2

    over = (a / target_total) >= (b / reference_total)
    return statistic if over else -statistic


def log_ratio(a: int, b: int, target_total: int, reference_total: int) -> float:
    """Effect size: log2 of the rate ratio, with a half-occurrence floor.

    A word absent from the reference has an infinite ratio, which no chart can
    plot. Substituting half an occurrence is the standard fix and is reported as
    what it is rather than as a measured value. It is why this is printed beside
    a keyword and no longer ranks one: the half-count gives every word absent
    from the reference a ratio set by its own frequency alone, and the rarest
    such words then head the table. :func:`conservative_log_ratio` ranks.
    """
    if target_total <= 0 or reference_total <= 0:
        return 0.0
    target_rate = max(a, 0.5) / target_total
    reference_rate = max(b, 0.5) / reference_total
    return math.log2(target_rate / reference_rate)


#: Lentz's continued fraction stops when a step changes it by less than this.
_CF_EPSILON = 1e-15
_CF_TINY = 1e-300
_CF_STEPS = 50_000

_log_gamma = np.vectorize(math.lgamma, otypes=[float])


def _log_beta(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return _log_gamma(a) + _log_gamma(b) - _log_gamma(a + b)


def _beta_fraction(a: np.ndarray, b: np.ndarray, x: np.ndarray) -> np.ndarray:
    """The continued fraction of I_x(a, b), by modified Lentz, vectorised.

    Numerical Recipes' `betacf`, run over arrays: every element takes the same
    steps, and an element leaves the loop as soon as its own fraction has
    converged, so a table of easy rows does not wait for its one hard row.
    Converges quickly for x < (a + 1) / (a + b + 2), which is the only side
    :func:`_log_betainc` calls it on.
    """
    a, b, x = (np.asarray(v, dtype=float).ravel() for v in (a, b, x))
    out = np.empty_like(x)
    live = np.arange(x.size)
    total, above, below = a + b, a + 1.0, a - 1.0
    c = np.ones_like(x)
    d = 1.0 - total * x / above
    d = 1.0 / np.where(np.abs(d) < _CF_TINY, _CF_TINY, d)
    h = d.copy()
    for m in range(1, _CF_STEPS + 1):
        if live.size == 0:
            return out
        aa, bb, xx = a[live], b[live], x[live]
        m2 = 2.0 * m
        for numerator in (
            m * (bb - m) * xx / ((below[live] + m2) * (aa + m2)),
            -(aa + m) * (total[live] + m) * xx / ((aa + m2) * (above[live] + m2)),
        ):
            d = 1.0 + numerator * d
            d = 1.0 / np.where(np.abs(d) < _CF_TINY, _CF_TINY, d)
            c = 1.0 + numerator / c
            c = np.where(np.abs(c) < _CF_TINY, _CF_TINY, c)
            step = d * c
            h = h * step
        done = np.abs(step - 1.0) < _CF_EPSILON
        if done.any():
            out[live[done]] = h[done]
            keep = ~done
            live, c, d, h = live[keep], c[keep], d[keep], h[keep]
    raise ArithmeticError(f"incomplete beta did not converge for {live.size} values")


def _log_betainc(
    a: np.ndarray, b: np.ndarray, x: np.ndarray, log_beta: np.ndarray | None = None
) -> np.ndarray:
    """log I_x(a, b), kept in logs on the lower side so a tail of 1e-300 survives."""
    a, b, x = np.broadcast_arrays(*(np.asarray(v, dtype=float) for v in (a, b, x)))
    shape = x.shape
    a, b, x = a.ravel(), b.ravel(), x.ravel()
    lb = _log_beta(a, b) if log_beta is None else np.broadcast_to(log_beta, shape).ravel()
    out = np.empty_like(x)
    out[x <= 0.0] = -np.inf
    out[x >= 1.0] = 0.0
    inside = (x > 0.0) & (x < 1.0)
    lower = inside & (x < (a + 1.0) / (a + b + 2.0))
    upper = inside & ~lower
    if lower.any():
        aa, bb, xx = a[lower], b[lower], x[lower]
        front = aa * np.log(xx) + bb * np.log1p(-xx) - lb[lower]
        out[lower] = front + np.log(_beta_fraction(aa, bb, xx)) - np.log(aa)
    if upper.any():
        aa, bb, xx = a[upper], b[upper], x[upper]
        front = aa * np.log(xx) + bb * np.log1p(-xx) - lb[upper]
        tail = np.exp(front + np.log(_beta_fraction(bb, aa, 1.0 - xx)) - np.log(bb))
        out[upper] = np.log1p(-np.minimum(tail, 1.0))
    return out.reshape(shape)


def betainc(a, b, x):
    """The regularised incomplete beta function I_x(a, b), for a, b > 0.

    Written here rather than imported because the pipeline does not depend on
    SciPy. It is the binomial tail the Clopper-Pearson interval inverts:
    P(X ≥ k) for X ~ Binomial(n, p) is I_p(k, n - k + 1), which is how
    `tests/test_reference_values.py` holds it to exact sums.
    """
    found = np.exp(_log_betainc(a, b, x))
    return float(found) if found.ndim == 0 else found


def _beta_quantile(a: np.ndarray, b: np.ndarray, log_q: np.ndarray) -> np.ndarray:
    """The x at which I_x(a, b) = q, for a, b ≥ 1 and q below the median.

    Newton's method on log I_x(a, b), which is concave in x when a, b ≥ 1
    (a log-concave density has a log-concave distribution function). From the
    right of the root one step lands on its left, and from the left every step
    approaches it without passing it, so no bracket is needed: a step that
    would leave (0, 1) is shortened, and the iteration stops when it no longer
    moves, or when the residual is down to the precision log I is computed to. It starts from the mean a / (a + b), above any q this is called with.
    """
    a, b, log_q = (np.asarray(v, dtype=float).ravel() for v in (a, b, log_q))
    lb = _log_beta(a, b)
    x = a / (a + b)
    live = np.arange(x.size)
    for _ in range(500):
        if live.size == 0:
            return x
        aa, bb, xx = a[live], b[live], x[live]
        log_i = _log_betainc(aa, bb, xx, lb[live])
        log_density = (aa - 1.0) * np.log(xx) + (bb - 1.0) * np.log1p(-xx) - lb[live]
        moved = xx - (log_i - log_q[live]) * np.exp(log_i - log_density)
        moved = np.where(moved <= 0.0, xx * 1e-3, np.minimum(moved, np.nextafter(1.0, 0.0)))
        x[live] = moved
        # Stopped by the step or by the residual: near the root, log I is
        # computed to about 1e-11, and a tighter test would chase that noise.
        settled = (np.abs(moved - xx) <= 1e-12 * xx) | (np.abs(log_i - log_q[live]) < 1e-9)
        live = live[~settled]
    raise ArithmeticError(f"beta quantile did not converge for {live.size} values")


def _cp_lower(k: np.ndarray, n: np.ndarray, log_q: np.ndarray) -> np.ndarray:
    """The Clopper-Pearson lower bound for k of n, one tail at level q."""
    k, n, log_q = np.broadcast_arrays(*(np.asarray(v, dtype=float) for v in (k, n, log_q)))
    out = np.zeros(k.shape)
    whole = (k == n) & (n > 0)
    out[whole] = np.exp(log_q[whole] / n[whole])
    some = (k > 0) & (k < n)
    if some.any():
        out[some] = _beta_quantile(k[some], n[some] - k[some] + 1.0, log_q[some])
    return out


def clopper_pearson(k, n, alpha: float = 0.05):
    """The exact two-sided interval for a binomial share, k successes of n.

    Clopper and Pearson (1934): the bounds are the shares at which the
    observed count sits in either tail with probability alpha / 2, which is
    the Beta(k, n - k + 1) and Beta(k + 1, n - k) quantiles. The ends have
    closed forms — the lower bound of n of n is (alpha / 2)^(1/n), the upper
    bound of 0 of n is 1 - (alpha / 2)^(1/n) — and are computed as such.
    Vectorised over `k` and `n`; scalars in, floats out.
    """
    k_, n_ = np.broadcast_arrays(np.asarray(k, dtype=float), np.asarray(n, dtype=float))
    log_q = np.full(k_.shape, math.log(alpha / 2.0))
    low = _cp_lower(k_, n_, log_q)
    high = np.where(n_ > 0, 1.0 - _cp_lower(n_ - k_, n_, log_q), 1.0)
    if low.ndim == 0:
        return float(low), float(high)
    return low, high


def conservative_log_ratio(
    a,
    b,
    target_total,
    reference_total,
    *,
    alpha: float = LRC_ALPHA,
    tests: int = 1,
):
    """The log ratio a table can stand behind: the conservative estimate (LRC).

    Evert, "Measuring keyness" (Digital Humanities 2022), and CQPweb's "Log
    Ratio (conservative estimate)". Given a word's n = a + b occurrences, the
    target's share of them is binomial, a ~ Binomial(n, p), with
    p = r·N1 / (r·N1 + N2) for N1 and N2 the two corpora's sizes and r the
    ratio of the word's rates. The exact Clopper-Pearson interval for p, at
    level alpha / `tests` — Bonferroni over every word the table tested —
    is mapped back to an interval for r = (p / (1 - p))·(N2 / N1), and the
    figure reported is log2 of its end *nearest 1*: positive when the whole
    interval is above 1, negative when below, and exactly 0.0 when it holds 1.

    It is :func:`log_ratio` with the uncertainty taken out of it rather than
    beside it. A zero needs no half-occurrence, because the interval is finite
    whatever the counts; and a word absent from the reference is ranked by how
    many times it was seen, not by the accident of its absence. Thirteen
    occurrences against none, among 5,000 candidates, is an interval for p
    whose lower end is (0.05 / 10,000)^(1/13) ≈ 0.39, which does not exclude
    an even split between equal corpora: a word that rare cannot be a
    keyword, however exclusive it is.

    `a`, `b` and the totals may be arrays; scalars in, a float out. Computed
    for the over-used side and mirrored, so swapping the corpora flips the
    sign exactly.
    """
    a_, b_, t1, t2 = np.broadcast_arrays(
        *(np.asarray(v, dtype=float) for v in (a, b, target_total, reference_total))
    )
    tests_ = np.broadcast_to(np.asarray(tests, dtype=float), a_.shape)
    out = np.zeros(a_.shape)
    valid = (t1 > 0) & (t2 > 0) & (a_ + b_ > 0)
    over = valid & (a_ * t2 > b_ * t1)
    under = valid & (a_ * t2 < b_ * t1)
    for side, sign, k, j, n1, n2 in (
        (over, 1.0, a_, b_, t1, t2),
        (under, -1.0, b_, a_, t2, t1),
    ):
        if not side.any():
            continue
        k, j, n1, n2 = k[side], j[side], n1[side], n2[side]
        log_q = np.log(alpha / (2.0 * tests_[side]))
        n = k + j
        # The share at r = 1. The bound clears 1 only where the observed
        # count is in the tail beyond q at p0, so the quantile is solved for
        # those rows alone: the test is one evaluation, the root forty.
        p0 = n1 / (n1 + n2)
        found = np.zeros(k.shape)
        whole = j == 0
        if whole.any():
            # (q)^(1/n) and its complement, without losing 1 - p near 1.
            log_low = log_q[whole] / n[whole]
            found[whole] = np.log2(
                np.exp(log_low) / -np.expm1(log_low) * n2[whole] / n1[whole]
            )
        some = ~whole
        if some.any():
            tail = _log_betainc(k[some], j[some] + 1.0, p0[some])
            clear = np.flatnonzero(some)[tail < log_q[some]]
            if clear.size:
                low = _beta_quantile(k[clear], j[clear] + 1.0, log_q[clear])
                found[clear] = np.log2(low / (1.0 - low) * n2[clear] / n1[clear])
        out[side] = sign * np.maximum(found, 0.0)
    out = out + 0.0  # no negative zero
    return float(out) if out.ndim == 0 else out


def log_dice(joint: int, node: int, collocate: int) -> float:
    """logDice (Rychlý 2008): the collocation measure that does not reward rarity.

    ``14 + log2(2·f(node, collocate) / (f(node) + f(collocate)))``, with 14 the
    score of a pair that never appears apart. It is independent of corpus size,
    so a value means the same thing in a 1994 slice and in the whole corpus,
    which G² and log ratio do not offer.
    """
    if joint <= 0 or node + collocate <= 0:
        return float("-inf")
    return 14.0 + math.log2(2.0 * joint / (node + collocate))


def candidates(
    target: Mapping[str, int], stopwords: frozenset[str], min_count: int = MIN_COUNT
) -> int:
    """How many words a keyword table tested: its Bonferroni family, m.

    Every word the target uses at least `min_count` times that is not a
    stopword — the words :func:`compare` computes a statistic for, whether or
    not they clear the floor. Published beside each table as `tests`, because
    the conservative estimate of a row depends on how many others were tried.
    """
    return sum(1 for word, count in target.items() if count >= min_count and word not in stopwords)


def compare(
    target: Counter[str],
    reference: Counter[str],
    target_total: int,
    reference_total: int,
    stopwords: frozenset[str],
    min_count: int = MIN_COUNT,
    limit: int | None = None,
    *,
    floor: float = G2_FLOOR,
    rank: str = "log_ratio",
    dispersion: Mapping[str, Mapping[str, object]] | None = None,
    extra: Callable[[str, int], dict[str, object]] | None = None,
    lrc: bool = True,
    alpha: float = LRC_ALPHA,
) -> list[dict[str, object]]:
    """Rank words by how much the target's rate differs from the reference.

    `reference` is expected to *contain* the target's counts — the whole corpus,
    not its complement — and they are subtracted here so the two sides of the
    contingency table do not overlap.

    A row must clear `floor` on |G²| to be kept at all, and the kept rows are
    ordered by `rank` (descending), then by G², then by word, so a tie settles
    the same way on every run. `rank` names a column the row carries: `lrc`
    for a keyword table, or a column `extra` adds — `collocates` adds `log_dice`
    and ranks on it. `log_ratio` is still accepted, for a run that has to
    reproduce the ranking keyword tables had before 10 November 2026.

    Every row carries `lrc`, :func:`conservative_log_ratio` with the
    Bonferroni family taken to be every word this call tested — the
    :func:`candidates`, before the floor — unless `lrc` is False. Under
    `rank="lrc"` the table is one-sided, as a keyword table here is: only rows
    with lrc > 0, the words the target over-uses beyond doubt, are kept. The G²
    floor still applies, and is then all but redundant: lrc > 0 is an exact
    test at alpha / m, and with the thousands of candidates a real table has,
    that is far stricter than p < 0.001. It is not implied for a family of a
    few dozen words, which is why the floor stays.

    `dispersion`, from :func:`dispersion`, contributes `documents`, `meetings`
    and `dp` to every row; a caller that has per-document counts should always
    pass it, because a table without dispersion cannot tell one debate's word
    from the register's.
    """
    if rank == "lrc" and not lrc:
        raise ValueError("cannot rank on lrc without computing it")
    tests = candidates(target, stopwords, min_count)
    rows = []
    for word, count in target.items():
        if count < min_count or word in stopwords:
            continue
        elsewhere = max(reference.get(word, 0) - count, 0)
        g2 = log_likelihood(count, elsewhere, target_total, reference_total)
        if abs(g2) < floor:
            continue
        row: dict[str, object] = {
            "word": word,
            "target": count,
            "reference": elsewhere,
            "g2": round(g2, 3),
            "log_ratio": round(log_ratio(count, elsewhere, target_total, reference_total), 3),
        }
        if lrc:
            row["lrc"] = 0.0  # filled below, for every row at once
        if extra is not None:
            row |= extra(word, count)
        if dispersion is not None:
            spread = dispersion.get(word)
            if spread is None:
                raise KeyError(f"no dispersion for {word!r}, which the target counts")
            row |= {
                "documents": spread["documents"],
                "meetings": spread["meetings"],
                "dp": spread["dp"],
            }
        rows.append(row)
    if lrc and rows:
        found = conservative_log_ratio(
            np.array([row["target"] for row in rows], dtype=float),
            np.array([row["reference"] for row in rows], dtype=float),
            target_total,
            reference_total,
            alpha=alpha,
            tests=tests,
        )
        for row, value in zip(rows, found.tolist(), strict=True):
            row["lrc"] = round(value, 3) + 0.0
    if rank == "lrc":
        rows = [row for row in rows if float(row.get("lrc", 0.0)) > 0]  # type: ignore[arg-type]
    if rows and rank not in rows[0]:
        raise KeyError(f"cannot rank on {rank!r}: rows carry {sorted(rows[0])}")
    rows.sort(key=lambda r: (-float(r[rank]), -float(r["g2"]), str(r["word"])))  # type: ignore[arg-type]
    return rows[:limit] if limit else rows


# --- Collocates ------------------------------------------------------------


def collocates(
    bodies,
    term: Term,
    width: int,
    reference: Counter[str],
    reference_total: int,
    stopwords: frozenset[str],
    min_count: int = MIN_COUNT,
    limit: int | None = 100,
    tokeniser=None,
    meetings: Sequence[object] | None = None,
    floor: float = G2_FLOOR,
) -> tuple[list[dict[str, object]], int, int]:
    """Words attracted to `term` within `width` tokens.

    Returns the ranked rows, the number of node occurrences behind them, and the
    total tokens in the windows — both needed to say how much evidence a table
    rests on. Rows are ranked by logDice among those clearing the G² floor, and
    each carries its dispersion over the node-bearing speeches: the speeches
    and meetings whose windows hold the word, and DP over the windows.

    `tokeniser(index, source) -> Tokens` overrides how a speech is turned into
    countable units; `lib.lemmas` supplies one that yields lemmas while keeping
    the surface offsets. It is a callback rather than a second parameter holding
    the lemma rows because `lemmas` imports this module, and the node spans below
    must go on being found in the original text whatever is being counted.

    `meetings` is aligned to `bodies` and names the meeting each speech came
    from; without it the `meetings` column is null rather than guessed.
    """
    window: Counter[str] = Counter()
    per_speech: list[Counter[str]] = []
    sizes: list[int] = []
    from_meetings: list[object] = []
    occurrences = 0
    for index, source in enumerate(bodies):
        matches = term.spans(source)
        if not matches:
            continue
        tokens = tokenise(source) if tokeniser is None else tokeniser(index, source)
        occurrences += len(matches)
        context = Counter(tokens.context(matches, width))
        window.update(context)
        per_speech.append(context)
        sizes.append(sum(context.values()))
        if meetings is not None:
            from_meetings.append(meetings[index])

    window_total = sum(window.values())
    spread = dispersion(per_speech, sizes, from_meetings if meetings is not None else None)
    rows = compare(
        window,
        reference,
        window_total,
        max(reference_total - window_total, 1),
        stopwords,
        min_count,
        limit,
        floor=floor,
        rank="log_dice",
        # A collocate table is ranked by logDice and its payload carries no
        # conservative estimate: a column no figure reads is not shipped.
        lrc=False,
        dispersion=spread,
        extra=lambda word, count: {
            "log_dice": round(
                log_dice(count, occurrences, max(reference.get(word, 0), count)), 3
            )
        },
    )
    return rows, occurrences, window_total


# --- Matched control -------------------------------------------------------

#: What a control speech has to match on. Year holds the occasion constant,
#: agenda item the subject, speaker group the institutional position from which
#: a speech is given. One list for 05, 12, 18 and 19, because a table matched on
#: other keys than the one it is compared with is a different measurement.
MATCH_ON: list[str] = ["year", "agenda_item_manual", "speaker_group"]

#: The control-sampling seed every matched table is drawn with unless a run
#: names another. One constant, so the published tables and the robustness runs
#: that re-read them start from the same draw.
SEED = 20_260_807


@dataclass(frozen=True)
class Strata:
    """Every row of a frame filed under its matching stratum, grouped once.

    :func:`matched_control` needs, per stratum, the rows that could serve as
    controls, in frame order. Grouping the whole corpus to find them is most of
    a pairing's cost, and 12 pairs a hundred and fifty speakers eleven times
    each against the same frame and the same keys; the grouping does not
    depend on which rows are targets, so it is done here once and every pairing
    reads it. The strata are numbered in the order `groupby(sort=True)` visits
    them and each one's rows keep frame order, which is what keeps the seeded
    draws identical to grouping afresh on every call.

    A row with a missing key belongs to no stratum (`group` is -1), as it does
    under `groupby`'s default.
    """

    index: pd.Index  #: the frame's index, to refuse a frame this was not built from
    keys: list[tuple]  #: each stratum's key, in `groupby(sort=True)` order
    rows: list[np.ndarray]  #: each stratum's row positions, ascending
    group: np.ndarray  #: each row's stratum number, or -1

    @classmethod
    def of(cls, frame: pd.DataFrame, keys: list[str]) -> Strata:
        # One column is grouped by its name rather than as a list of one, so a
        # key is the value itself; `_stratum` then makes every key the tuple
        # the stratum's seed is read from (`_stratum_rng`).
        grouped = frame.groupby(keys[0] if len(keys) == 1 else keys, sort=True)
        group = grouped.ngroup().fillna(-1).to_numpy(dtype=np.int64)
        names = [_stratum(key) for key in grouped.size().index]
        order = np.argsort(group, kind="stable")
        bounds = np.searchsorted(group[order], np.arange(len(names) + 1), side="left")
        rows = [order[bounds[g] : bounds[g + 1]] for g in range(len(names))]
        return cls(index=frame.index, keys=names, rows=rows, group=group)


@dataclass(frozen=True)
class MatchedPairs:
    """Aligned target and control indices drawn from the same strata."""

    target_index: pd.Index
    control_index: pd.Index
    matched: int  #: target speeches that found a partner
    wanted: int  #: target speeches in total
    short_strata: list[tuple[tuple, int, int]]  #: (key, wanted, found)

    @property
    def coverage(self) -> float:
        return self.matched / self.wanted if self.wanted else 0.0


def _stratum(key: object) -> tuple:
    """One group key as a tuple, however many columns it was grouped on."""
    return key if isinstance(key, tuple) else (key,)


def _stratum_rng(seed: int, key: tuple) -> np.random.Generator:
    """A generator for one stratum, from the seed and the stratum's own key.

    Until 24 September 2026 one generator served every stratum in turn, so a
    single target added anywhere shifted every later draw: widening `genocide`
    by three speeches replaced a third of the published top-100 keywords
    without changing what any of them measured (docs/ROADMAP.md, RV32). Keyed
    per stratum, a change in one debate redraws that debate's controls alone.
    """
    label = "".join(str(part) for part in key).encode("utf-8")
    return np.random.default_rng([seed, int.from_bytes(hashlib.sha256(label).digest()[:8], "big")])


def matched_control(
    frame: pd.DataFrame,
    flag: str | pd.Series,
    keys: list[str],
    seed: int = SEED,
    *,
    strata: Strata | None = None,
) -> MatchedPairs:
    """One non-target speech per target, from the same stratum.

    Sampling is without replacement inside a stratum, so no control speech is
    counted twice. Where a stratum holds fewer non-targets than targets — a
    debate in which almost everyone said the word — the shortfall is recorded
    and returned, because a control set that quietly under-covers the crisis
    years would bias the keyness table towards exactly those years.

    `flag` names a boolean column or is a boolean Series aligned to `frame`.
    The second form is what `lib.keyness` uses to make one speaker the target:
    "this delegation" is not a column of the corpus and adding one per speaker
    would mean a hundred and thirty-three passes writing a hundred and
    thirty-three columns, but it is the same pairing either way — which is the
    point of it being this function rather than a second one.

    `strata`, from :class:`Strata` over the same frame and keys, saves the
    grouping when one frame is paired many times. Without it the frame is
    grouped here, and the draws are the same either way.
    """
    if strata is None:
        strata = Strata.of(frame, keys)
    elif not strata.index.equals(frame.index):
        raise ValueError("these strata were grouped from a different frame")
    mask = frame[flag] if isinstance(flag, str) else flag
    if not mask.index.equals(frame.index):
        mask = mask.reindex(frame.index)
    is_target = mask.to_numpy(dtype=bool, na_value=False)
    labels = frame.index.to_numpy()

    picked_targets: list = []
    picked_controls: list = []
    short: list[tuple[tuple, int, int]] = []
    # Only the strata holding a target, in key order. A target with a missing
    # key has no stratum and is never paired, but still counts as wanted.
    for g in np.unique(strata.group[is_target & (strata.group >= 0)]):
        rows = strata.rows[g]
        hit = is_target[rows]
        group, candidates = rows[hit], rows[~hit]
        wanted = len(group)
        take = min(wanted, len(candidates))
        key = strata.keys[g]
        if take < wanted:
            short.append((key, wanted, take))
        if take:
            rng = _stratum_rng(seed, key)
            target_indices = labels[group]
            if take < wanted:
                target_indices = rng.choice(target_indices, take, replace=False)
            picked_targets.extend(target_indices.tolist())
            picked_controls.extend(rng.choice(labels[candidates], take, replace=False).tolist())

    return MatchedPairs(
        target_index=pd.Index(picked_targets),
        control_index=pd.Index(picked_controls),
        matched=len(picked_controls),
        wanted=int(is_target.sum()),
        short_strata=short,
    )


# --- Co-occurrence network -------------------------------------------------


def definitional_pairs(lex: Lexicon) -> list[dict[str, str]]:
    """Pairs of terms whose co-occurrence is written into the lexicon itself.

    Three ways a pair can be definitional rather than observed. A term declared
    `nested_under` another matches inside its parent's span, so the two always
    co-occur. A term declared `anchor: sentence` is counted only where the
    sentence also says `genocid*`, so it cannot appear in a speech that no
    `genocid*` term appears in: its edge to `genocide` is
    an artefact of the anchor, and it is the strongest of the three, because the
    anchor guarantees the co-occurrence in the same *sentence*. And a term whose
    pattern *contains* another term — before v4, `denial`'s pattern held
    `genocid`, so "denying the genocide" was a `genocide` hit by construction —
    co-occurs with it for the same reason, though nothing in the config says so.
    The third case is found by running each term's regex over the other's
    declared `examples`: an example is the config's own statement of what the
    pattern is for, so a second term matching it is a second term matching by
    definition. Every suppressed pair is returned with its reason, so the
    artefact can list what the graph does not draw and say why.
    """
    pairs: list[dict[str, str]] = []
    active = list(lex.active)
    # The terms the anchor is made of: those every one of whose examples is
    # itself a whole `ANCHOR_RE` match, such as `genocide`, rather than
    # `genocide_convention`, whose examples merely contain the word.
    # Derived from the config rather than named here, so splitting the node
    # word again does not leave a hard-coded pair behind.
    anchoring = {
        term.name
        for term in active
        if term.examples and all(ANCHOR_RE.fullmatch(ex) for ex in term.examples)
    }
    for i, left in enumerate(active):
        for right in active[i + 1 :]:
            if left.nested_under == right.name or right.nested_under == left.name:
                pairs.append(
                    {"source": left.name, "target": right.name, "reason": "nested"}
                )
                continue
            anchored = next(
                (
                    (a, b)
                    for a, b in ((left, right), (right, left))
                    if a.anchor is not None and b.name in anchoring
                ),
                None,
            )
            if anchored is not None:
                a, b = anchored
                pairs.append(
                    {
                        "source": a.name,
                        "target": b.name,
                        "reason": (
                            f"`{a.name}` is anchored: it is counted only in a sentence "
                            f"that also matches `{b.name}`"
                        ),
                    }
                )
                continue
            for a, b in ((left, right), (right, left)):
                hit = next((ex for ex in b.examples if a.regex.search(ex)), None)
                if hit is not None:
                    pairs.append(
                        {
                            "source": a.name,
                            "target": b.name,
                            "reason": f"`{a.name}` matches `{b.name}`'s example “{hit}”",
                        }
                    )
                    break
    return pairs


def pmi_network(
    frame: pd.DataFrame, lex: Lexicon, min_speeches: int = 20
) -> list[dict[str, object]]:
    """Pointwise mutual information between lexicon terms, at speech level.

    Two terms are linked when the same intervention uses both. Normalised PMI
    is carried alongside the raw value: PMI is unbounded and rewards rarity, so
    a term appearing in thirty speeches would otherwise own the graph. Pairs
    :func:`definitional_pairs` names are never drawn: their co-occurrence is a
    fact about the lexicon, not about the speeches.
    """
    total = len(frame)
    if total == 0:
        return []

    names = [t.name for t in lex.active]
    present = {name: frame[f"{HAS}{name}"].to_numpy() for name in names}
    counts = {name: int(present[name].sum()) for name in names}
    definitional = {
        frozenset((pair["source"], pair["target"])) for pair in definitional_pairs(lex)
    }

    edges = []
    for i, left in enumerate(names):
        for right in names[i + 1 :]:
            if frozenset((left, right)) in definitional:
                continue
            together = int((present[left] & present[right]).sum())
            if together < min_speeches:
                continue
            joint = together / total
            expected = (counts[left] / total) * (counts[right] / total)
            pmi = math.log2(joint / expected)
            edges.append(
                {
                    "source": left,
                    "target": right,
                    "speeches": together,
                    "pmi": round(pmi, 4),
                    # -log2(joint) is 0 when two terms always co-occur, which
                    # would divide by zero; that case is npmi = 1 by definition.
                    "npmi": round(pmi / -math.log2(joint), 4) if joint < 1 else 1.0,
                }
            )
    edges.sort(key=lambda e: -float(e["npmi"]))  # type: ignore[arg-type]
    return edges
