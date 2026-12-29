"""High-leverage DH analyses over existing Sakamoto-Matsuoka v6.0 columns.

Five deterministic, zero-new-data analyses built strictly from columns already
present in `speeches_flagged.parquet` and `meetings.parquet`:

1. **Deliberation vs. decision (`outcomes`)**: genocide prevalence, token rate,
   and grammatical frame composition across Council meeting outcomes (adopted
   resolutions, Presidential Statements, vetoed/rejected drafts, communiqués,
   and purely deliberative debates).
2. **Rotating Presidency agenda-setting (`presidency`)**: genocide prevalence in
   meetings presided over by each Council member compared against all other
   substantive meetings in the exact same years.
3. **Disaggregating the United Nations (`un_roles`)**: splits the composite
   `United Nations` actor using the source `role` column into judicial/tribunal,
   prevention/human-rights, humanitarian/relief, executive Secretariat, and
   peacekeeping/political voices.
4. **Within-meeting lexical substitution (`substitution`)**: decade compositional
   shares among atrocity-bearing speeches (testing displacement of `massacre` by
   `genocide` and legal atrocity terms) and within-meeting substitution (when
   one delegation says `genocide`, how often non-genocide speakers in the same
   meeting invoke `crimes against humanity`, `war crimes`, `ethnic cleansing`,
   or `massacre` instead).
5. **Per-decade OCR-quality diagnostic (`ocr_quality`)**: deterministic
   text-noise proxies (digit-in-word OCR substitutions, impossible consonant
   clusters, spaced-out single-letter runs) across 1946-2026 relative to the
   born-digital 2020s baseline (`docs/ROADMAP.md` #20).

Every rate uses substantive turns (`~source_procedural`) and meeting-clustered
Wilson 95% confidence intervals (:func:`lib.series.design_effect`).
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Sequence
from typing import Any

import numpy as np
import pandas as pd

from . import actors, frames, lexicon, node_frames, series, series_payload

OUTCOME_ORDER: tuple[tuple[str, str], ...] = (
    ("resolution", "Adopted resolution (RES)"),
    ("presidential_statement", "Presidential statement (PRST)"),
    ("vetoed_or_rejected", "Vetoed or rejected draft"),
    ("communique", "Official communiqué"),
    ("deliberative", "Deliberative / open debate"),
)

UN_ROLE_BRANCHES: tuple[tuple[str, str, re.Pattern[str]], ...] = (
    (
        "judicial_and_tribunals",
        "Judicial & international tribunals",
        re.compile(
            r"\b(prosecutor|tribunal|court|judge|registrar|mechanism|icj|icc|icty|ictr|irmct)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "prevention_and_human_rights",
        "Genocide prevention & human rights",
        re.compile(
            r"\b(prevention\s+of\s+genocide|human\s+rights|ohchr|special\s+rapporteur"
            r"|independent\s+expert|commission\s+of\s+inquiry|fact[- ]finding)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "humanitarian_and_relief",
        "Humanitarian & relief agencies",
        re.compile(
            r"\b(humanitarian|emergency\s+relief|ocha|unhcr|refugees?|unicef|children"
            r"|wfp|world\s+food|unrwa|relief|world\s+health|who)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "executive_secretariat",
        "Executive Secretariat (SG / DSG)",
        re.compile(
            r"^(acting\s+|deputy\s+)?secretary[- ]general\b|\bchef\s+de\s+cabinet\b",
            re.IGNORECASE,
        ),
    ),
    (
        "peacekeeping_and_political",
        "Peacekeeping, political & special envoys",
        re.compile(
            r"\b(peacekeeping|political|peacebuilding|special\s+representative|special\s+envoy"
            r"|special\s+coordinator|truce|disarmament|mission|security\s+council\s+affairs"
            r"|assistant\s+secretary[- ]general|under[- ]?secretary[- ]general)\b",
            re.IGNORECASE,
        ),
    ),
)

UN_OTHER_BRANCH = ("other_or_unlabelled", "Other or unlabelled UN role")

SUBSTITUTION_TERMS: tuple[str, ...] = (
    "genocide",
    "crimes_against_humanity",
    "war_crimes",
    "ethnic_cleansing",
    "massacre",
)

ALTERNATIVE_TERMS: tuple[str, ...] = (
    "crimes_against_humanity",
    "war_crimes",
    "ethnic_cleansing",
    "massacre",
)

_VETO_RE = re.compile(r"\b(veto(?:ed|es)?|not\s+adopted|rejected)\b", re.IGNORECASE)
_COMM_RE = re.compile(r"communiqu", re.IGNORECASE)

# Deterministic OCR-noise patterns evaluated on lowercase whitespace tokens.
_WORD_TOKEN_RE = re.compile(r"[a-z0-9]+")
_MIXED_ALNUM_RE = re.compile(r"^(?=.*[a-z])(?=.*\d)[a-z0-9]{4,}$")
_BENIGN_ALNUM_RE = re.compile(
    r"^(?:\d+(?:st|nd|rd|th|s)|r2p|e10|p5|g[0-9]+|covid19|h1n1|ak47|b52|f16|f35|s300|s400|m23|c130|mi24|su25|t72)$"
)
_CONSONANT_RUN_RE = re.compile(r"[bcdfghjklmnpqrstvwxz]{5,}")
_BENIGN_CONSONANT_RE = re.compile(
    r"(?:ngths?|ghts|rlds?|stry|tchs|pths|nchs|rchs|sch[mlnr]|twelfth|sync|rhythm|chrst|strng)"
)
_SPACED_LETTERS_RE = re.compile(r"(?:^|\s)(?:[b-hj-z]\s+){3,}[b-hj-z](?:\s|$)")


def _nonempty_flag(value: object) -> bool:
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return False
    text = str(value).strip()
    return bool(text) and text not in {"--", "nan", "None", "<NA>"}


def classify_outcome(res: object, prst: object, outcome: object) -> str:
    """Assign one mutually exclusive institutional outcome class to a meeting."""
    outcome_text = "" if not _nonempty_flag(outcome) else str(outcome).strip()
    if _VETO_RE.search(outcome_text):
        return "vetoed_or_rejected"
    if _nonempty_flag(res):
        return "resolution"
    if _nonempty_flag(prst):
        return "presidential_statement"
    if _COMM_RE.search(outcome_text):
        return "communique"
    return "deliberative"


def classify_un_role(role: object) -> str:
    """Map a United Nations speaker's source `role` to an institutional branch."""
    if role is None or (isinstance(role, float) and np.isnan(role)):
        return UN_OTHER_BRANCH[0]
    text = str(role).strip()
    if not text:
        return UN_OTHER_BRANCH[0]
    for key, _, pattern in UN_ROLE_BRANCHES:
        if pattern.search(text):
            return key
    return UN_OTHER_BRANCH[0]


def _clustered_rate(
    frame: pd.DataFrame, flag_col: str, minimum: int = 1
) -> tuple[float | None, float | None, float | None]:
    n = len(frame)
    if n < minimum or n == 0:
        return None, None, None
    flags = frame[flag_col].astype(bool)
    rate = float(flags.mean())
    if "meeting_symbol" in frame.columns and not frame["meeting_symbol"].isna().all():
        per_m = flags.groupby(frame["meeting_symbol"], sort=True)
        k_m = per_m.sum().to_numpy(dtype=float)
        n_m = per_m.size().to_numpy(dtype=float)
        eff = series.design_effect(k_m, n_m)
        lo, hi = series.wilson_interval(k_m.sum() / eff, n_m.sum() / eff)
    else:
        lo, hi = series.wilson_interval(float(flags.sum()), float(n))
    return round(rate, 6), round(float(lo), 6), round(float(hi), 6)


def _substantive(speeches: pd.DataFrame) -> pd.DataFrame:
    if "source_procedural" in speeches.columns:
        return speeches.loc[~actors.procedural_mask(speeches["source_procedural"])]
    return speeches


def outcome_analysis(
    speeches: pd.DataFrame,
    meetings: pd.DataFrame,
    genocide_term: lexicon.Term | None = None,
    minimum: int = actors.MIN_SPEECHES,
) -> list[dict[str, object]]:
    """Compare genocide prevalence and frame mix across meeting outcome types."""
    sub = _substantive(speeches)
    mtg = meetings.drop_duplicates("meeting_symbol").copy()
    mtg["outcome_class"] = [
        classify_outcome(r, p, o)
        for r, p, o in zip(mtg["RES"], mtg["PRST"], mtg["outcome"], strict=True)
    ]
    joined = sub.merge(
        mtg[["meeting_symbol", "outcome_class"]], on="meeting_symbol", how="left"
    )
    joined["outcome_class"] = joined["outcome_class"].fillna("deliberative")

    rows: list[dict[str, Any]] = []
    has_text = (
        genocide_term is not None
        and "text" in joined.columns
        and "body_start" in joined.columns
    )
    for key, label in OUTCOME_ORDER:
        part = joined.loc[joined["outcome_class"] == key]
        n = len(part)
        words = int(part["words"].sum()) if n else 0
        gen_sp = int(part["has_genocide"].astype(bool).sum()) if n else 0
        gen_occ = int(part["n_genocide"].sum()) if n else 0
        rate, lo, hi = _clustered_rate(part, "has_genocide", minimum=minimum)
        token_rate = (
            round(gen_occ / words * series.RATE_PER, 4) if n >= minimum and words > 0 else None
        )
        top_frames: list[dict[str, object]] = []
        if has_text and gen_sp > 0 and genocide_term is not None:
            counts: Counter[str] = Counter()
            bearing = part.loc[part["has_genocide"].astype(bool)]
            for body in frames.body(bearing):
                for match in genocide_term.regex.finditer(body):
                    win = node_frames.window_at(body, match.start(), match.end())
                    counts[node_frames.classify(win)] += 1
            total_occ = sum(counts.values())
            if total_occ > 0:
                top_frames = [
                    {
                        "frame": frame_name,
                        "occurrences": int(cnt),
                        "share": round(cnt / total_occ, 4),
                    }
                    for frame_name, cnt in counts.most_common(4)
                ]
        rows.append(
            {
                "outcome": key,
                "label": label,
                "meetings": int(part["meeting_symbol"].nunique()) if n else 0,
                "speeches": int(n),
                "words": words,
                "genocide_speeches": gen_sp,
                "genocide_occurrences": gen_occ,
                "sufficient": bool(n >= minimum),
                "speech_rate": rate,
                "speech_rate_low": lo,
                "speech_rate_high": hi,
                "token_rate": token_rate,
                "top_frames": top_frames,
            }
        )
    return rows


def presidency_analysis(
    speeches: pd.DataFrame,
    meetings: pd.DataFrame,
    minimum: int = 50,
) -> list[dict[str, Any]]:
    """Test whether a Council member's rotating Presidency elevates genocide debates.

    Compares genocide speech rates during meetings presided over by each country
    against all other substantive meetings held in the exact same calendar years.
    """
    sub = _substantive(speeches)
    mtg = meetings.drop_duplicates("meeting_symbol")[["meeting_symbol", "pres_country"]].copy()
    mtg["pres_country"] = mtg["pres_country"].fillna("").astype(str).str.strip()
    joined = sub.merge(mtg, on="meeting_symbol", how="left")
    joined["pres_country"] = joined["pres_country"].fillna("")
    known = joined.loc[joined["pres_country"] != ""]
    if known.empty:
        return []

    rows: list[dict[str, Any]] = []
    for country, presided in known.groupby("pres_country", sort=True):
        n = len(presided)
        if n < minimum:
            continue
        years = sorted(int(y) for y in presided["year"].unique())
        same_year_other = known.loc[
            known["year"].isin(years) & (known["pres_country"] != country)
        ]
        if same_year_other.empty:
            continue
        rate, lo, hi = _clustered_rate(presided, "has_genocide", minimum=minimum)
        other_rate, _, _ = _clustered_rate(same_year_other, "has_genocide", minimum=1)
        ratio = (
            round(rate / other_rate, 3)
            if rate is not None and other_rate is not None and other_rate > 0
            else None
        )
        rows.append(
            {
                "country_org": str(country),
                "years_presided": len(years),
                "presided_meetings": int(presided["meeting_symbol"].nunique()),
                "presided_speeches": int(n),
                "presided_genocide": int(presided["has_genocide"].astype(bool).sum()),
                "presided_rate": rate,
                "presided_rate_low": lo,
                "presided_rate_high": hi,
                "same_year_other_speeches": len(same_year_other),
                "same_year_other_rate": other_rate,
                "rate_ratio": ratio,
            }
        )
    rows.sort(
        key=lambda row: (
            -(float(row["rate_ratio"]) if row["rate_ratio"] is not None else -1.0),
            -int(row["presided_speeches"]),
            str(row["country_org"]),
        )
    )
    return rows


def un_role_analysis(
    speeches: pd.DataFrame, minimum: int = 30
) -> dict[str, object]:
    """Disaggregate `United Nations` substantive speeches by institutional role."""
    sub = _substantive(speeches)
    un = sub.loc[sub["country_org"] == "United Nations"].copy()
    if un.empty:
        return {"total_speeches": 0, "branches": []}
    un["branch"] = un["role"].map(classify_un_role) if "role" in un.columns else UN_OTHER_BRANCH[0]

    labels = {key: label for key, label, _ in UN_ROLE_BRANCHES}
    labels[UN_OTHER_BRANCH[0]] = UN_OTHER_BRANCH[1]
    order = [key for key, _, _ in UN_ROLE_BRANCHES] + [UN_OTHER_BRANCH[0]]

    branches: list[dict[str, Any]] = []
    for key in order:
        part = un.loc[un["branch"] == key]
        n = len(part)
        if n == 0:
            continue
        words = int(part["words"].sum())
        gen_sp = int(part["has_genocide"].astype(bool).sum())
        gen_occ = int(part["n_genocide"].sum())
        rate, lo, hi = _clustered_rate(part, "has_genocide", minimum=minimum)
        token_rate = (
            round(gen_occ / words * series.RATE_PER, 4) if n >= minimum and words > 0 else None
        )
        top_roles: list[dict[str, object]] = []
        if "role" in part.columns:
            role_counts = (
                part["role"]
                .fillna("")
                .astype(str)
                .str.strip()
                .loc[lambda s: s != ""]
                .value_counts()
                .head(3)
            )
            top_roles = [
                {"role": str(role_name), "speeches": int(cnt)}
                for role_name, cnt in role_counts.items()
            ]
        branches.append(
            {
                "branch": key,
                "label": labels[key],
                "speeches": int(n),
                "meetings": int(part["meeting_symbol"].nunique()),
                "words": words,
                "genocide_speeches": gen_sp,
                "genocide_occurrences": gen_occ,
                "sufficient": bool(n >= minimum),
                "speech_rate": rate,
                "speech_rate_low": lo,
                "speech_rate_high": hi,
                "token_rate": token_rate,
                "top_roles": top_roles,
            }
        )
    branches.sort(
        key=lambda row: (
            -(float(row["speech_rate"]) if row["speech_rate"] is not None else -1.0),
            -int(row["speeches"]),
        )
    )
    return {
        "total_speeches": len(un),
        "total_meetings": int(un["meeting_symbol"].nunique()),
        "minimum_speeches": int(minimum),
        "branches": branches,
    }


def lexical_substitution(
    speeches: pd.DataFrame, minimum: int = 30
) -> dict[str, object]:
    """Compositional atrocity shares by decade and within-meeting substitution."""
    sub = _substantive(speeches).copy()
    needed = [f"has_{t}" for t in SUBSTITUTION_TERMS]
    if missing := [col for col in needed if col not in sub.columns]:
        raise KeyError(f"lexical_substitution needs columns: {', '.join(missing)}")

    sub["decade"] = (sub["year"] // 10 * 10).astype(int)
    for col in needed:
        sub[col] = sub[col].fillna(False).astype(bool)

    any_atrocity = sub[needed].any(axis=1)
    by_decade: list[dict[str, object]] = []
    for decade, group in sub.groupby("decade", sort=True):
        atroc = group.loc[any_atrocity.loc[group.index]]
        total_atroc = len(atroc)
        counts = {t: int(atroc[f"has_{t}"].sum()) for t in SUBSTITUTION_TERMS}
        shares = {
            t: (round(counts[t] / total_atroc, 4) if total_atroc >= minimum else None)
            for t in SUBSTITUTION_TERMS
        }
        by_decade.append(
            {
                "decade": int(decade),
                "substantive_speeches": len(group),
                "atrocity_speeches": int(total_atroc),
                "sufficient": bool(total_atroc >= minimum),
                "counts": counts,
                "shares": shares,
            }
        )

    # Within-meeting substitution: meetings where at least one substantive
    # speech used `genocide`, looking at substantive speeches that did NOT use
    # `genocide` in that same sitting.
    gen_meetings = set(sub.loc[sub["has_genocide"], "meeting_symbol"].unique())
    non_gen = sub.loc[
        sub["meeting_symbol"].isin(gen_meetings) & (~sub["has_genocide"])
    ].copy()
    alt_cols = [f"has_{t}" for t in ALTERNATIVE_TERMS]
    non_gen["has_substitute"] = non_gen[alt_cols].any(axis=1)

    def _sub_row(part: pd.DataFrame, label_key: str, label_val: object) -> dict[str, object]:
        n = len(part)
        any_cnt = int(part["has_substitute"].sum()) if n else 0
        rate, lo, hi = _clustered_rate(part, "has_substitute", minimum=minimum)
        per_term = {
            t: {
                "speeches": int(part[f"has_{t}"].sum()) if n else 0,
                "rate": round(float(part[f"has_{t}"].mean()), 6) if n >= minimum else None,
            }
            for t in ALTERNATIVE_TERMS
        }
        return {
            label_key: label_val,
            "meetings": int(part["meeting_symbol"].nunique()) if n else 0,
            "non_genocide_speeches": int(n),
            "substitute_speeches": any_cnt,
            "sufficient": bool(n >= minimum),
            "substitute_rate": rate,
            "substitute_rate_low": lo,
            "substitute_rate_high": hi,
            "by_term": per_term,
        }

    overall = _sub_row(non_gen, "scope", "all_genocide_meetings")
    by_group = (
        [
            _sub_row(group, "speaker_group", str(name))
            for name, group in non_gen.groupby("speaker_group", sort=True)
        ]
        if "speaker_group" in non_gen.columns
        else []
    )
    by_decade_sub = [
        _sub_row(group, "decade", int(dec))
        for dec, group in non_gen.groupby("decade", sort=True)
    ]

    return {
        "terms": list(SUBSTITUTION_TERMS),
        "alternatives": list(ALTERNATIVE_TERMS),
        "minimum_speeches": int(minimum),
        "genocide_meetings": len(gen_meetings),
        "by_decade": by_decade,
        "within_meeting": {
            "overall": overall,
            "by_speaker_group": by_group,
            "by_decade": by_decade_sub,
        },
    }


def _ocr_counts(body: str) -> tuple[int, int, int, int]:
    """Return (tokens, mixed_alnum, consonant_garble, spaced_runs) for one speech body."""
    lower = body.lower()
    tokens = _WORD_TOKEN_RE.findall(lower)
    n_tok = len(tokens)
    mixed = 0
    consonant = 0
    for tok in tokens:
        if _MIXED_ALNUM_RE.match(tok) and not _BENIGN_ALNUM_RE.match(tok):
            mixed += 1
        elif (
            len(tok) >= 5
            and tok.isalpha()
            and _CONSONANT_RUN_RE.search(tok)
            and not _BENIGN_CONSONANT_RE.search(tok)
        ):
            consonant += 1
    spaced = len(_SPACED_LETTERS_RE.findall(lower))
    return n_tok, mixed, consonant, spaced


def ocr_quality_by_decade(speeches: pd.DataFrame) -> dict[str, object]:
    """Deterministic per-decade OCR-artifact diagnostic over substantive speech bodies."""
    sub = _substantive(speeches).copy()
    sub["decade"] = (sub["year"] // 10 * 10).astype(int)
    bodies = frames.body(sub)

    totals: dict[int, list[int]] = {}
    for decade, body in zip(sub["decade"].tolist(), bodies.tolist(), strict=True):
        tok, mixed, cons, spaced = _ocr_counts(body)
        bucket = totals.setdefault(int(decade), [0, 0, 0, 0, 0])
        bucket[0] += 1
        bucket[1] += tok
        bucket[2] += mixed
        bucket[3] += cons
        bucket[4] += spaced

    decades_rows: list[dict[str, Any]] = []
    for decade in sorted(totals):
        sp, tok, mixed, cons, spaced = totals[decade]
        denom = max(tok, 1) / 10_000.0
        combined = (mixed + cons + spaced) / denom
        decades_rows.append(
            {
                "decade": decade,
                "speeches": sp,
                "tokens": tok,
                "digit_letter_per_10k": round(mixed / denom, 2),
                "consonant_garble_per_10k": round(cons / denom, 2),
                "spaced_runs_per_10k": round(spaced / denom, 2),
                "combined_noise_per_10k": round(combined, 2),
            }
        )

    baseline = next(
        (float(r["combined_noise_per_10k"]) for r in reversed(decades_rows) if r["tokens"] > 0),
        None,
    )
    for row in decades_rows:
        row["ratio_to_latest"] = (
            round(float(row["combined_noise_per_10k"]) / baseline, 2)
            if baseline and baseline > 0
            else None
        )

    return {
        "method": (
            "Deterministic lexical-artifact proxy per 10,000 tokens over substantive speech "
            "bodies: non-standard letter-digit hybrids (excluding ordinals and common UN "
            "acronyms), 5+ consecutive consonant clusters (excluding standard English clusters), "
            "and spaced-out single-letter runs. Measures relative scan noise across decades; "
            "not an OCR word-error-rate ground truth."
        ),
        "baseline_decade": decades_rows[-1]["decade"] if decades_rows else None,
        "decades": decades_rows,
    }


def agenda_crosswalk_summary(speeches: pd.DataFrame) -> dict[str, object]:
    """Audit summary of canonical agenda-item normalisation."""
    if "agenda_item_manual" not in speeches.columns:
        return {"raw_distinct": 0, "canonical_distinct": 0, "collapsed_variants": 0, "unified": []}
    raw = speeches["agenda_item_manual"].fillna("Unknown").astype(str)
    canon = series_payload.canonical_agenda(raw)
    changed_mask = raw != canon
    grouped: dict[str, Counter[str]] = {}
    for orig, mapped in zip(raw[changed_mask], canon[changed_mask], strict=True):
        grouped.setdefault(str(mapped), Counter())[str(orig)] += 1
    unified = [
        {
            "canonical": target,
            "speeches_remapped": int(sum(sources.values())),
            "raw_variants": [
                {"raw": name, "speeches": int(cnt)} for name, cnt in sources.most_common(5)
            ],
        }
        for target, sources in sorted(
            grouped.items(), key=lambda item: (-sum(item[1].values()), item[0])
        )[:15]
    ]
    raw_n = int(raw.nunique())
    canon_n = int(canon.nunique())
    return {
        "raw_distinct": raw_n,
        "canonical_distinct": canon_n,
        "collapsed_variants": raw_n - canon_n,
        "speeches_remapped": int(changed_mask.sum()),
        "unified": unified,
    }


def build_payload(
    speeches: pd.DataFrame,
    meetings: pd.DataFrame,
    genocide_term: lexicon.Term | None = None,
    *,
    outcome_minimum: int = actors.MIN_SPEECHES,
    presidency_minimum: int = 50,
    un_role_minimum: int = 30,
    substitution_minimum: int = 30,
    include_ocr: bool = True,
) -> dict[str, object]:
    """Compute all five zero-new-data institutional and diagnostic blocks."""
    out: dict[str, object] = {
        "outcomes": outcome_analysis(
            speeches, meetings, genocide_term=genocide_term, minimum=outcome_minimum
        ),
        "presidency": presidency_analysis(speeches, meetings, minimum=presidency_minimum),
        "un_roles": un_role_analysis(speeches, minimum=un_role_minimum),
        "substitution": lexical_substitution(speeches, minimum=substitution_minimum),
        "agenda_crosswalk": agenda_crosswalk_summary(speeches),
    }
    if include_ocr and "text" in speeches.columns and "body_start" in speeches.columns:
        out["ocr_quality"] = ocr_quality_by_decade(speeches)
    else:
        out["ocr_quality"] = {"method": "", "baseline_decade": None, "decades": []}
    return out


def format_note_rows(rows: Sequence[dict[str, object]]) -> list[str]:
    """Compact summary helper for step 22's findings note."""
    return [str(r) for r in rows]
