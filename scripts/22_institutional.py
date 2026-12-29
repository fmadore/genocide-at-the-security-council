"""Institutional context, UN role disaggregation, lexical substitution and OCR proxy.

Reads `speeches_flagged.parquet` and `meetings.parquet` and writes
`data/derived/institutional/institutional.json` plus `notes/22_institutional.md`.

Uses only columns already present in Sakamoto-Matsuoka v6.0 (zero new data):
- `meetings.parquet`: `RES`, `PRST`, `outcome`, `pres_country`
- `speeches_flagged.parquet`: `role`, `source_procedural`, `agenda_item_manual`,
  the five atrocity-term flags, and speech bodies for the per-decade OCR proxy.

Usage:
    python scripts/22_institutional.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import artifacts, console, frames, institutional, lexicon, notes
from lib.paths import (
    INSTITUTIONAL,
    LEXICON,
    MEETINGS,
    ROOT,
    SPEECHES_FLAGGED,
    ensure_dirs,
    write_note,
)

SPEECH_COLUMNS = [
    "row_id",
    "meeting_symbol",
    "year",
    "country_org",
    "role",
    "speaker_group",
    "agenda_item_manual",
    "source_procedural",
    "words",
    "text",
    "body_start",
    "n_genocide",
    *(f"has_{term}" for term in institutional.SUBSTITUTION_TERMS),
]

MEETING_COLUMNS = [
    "meeting_symbol",
    "year",
    "RES",
    "PRST",
    "outcome",
    "pres_country",
]


def build_note(payload: dict[str, object], lexicon_version: int) -> str:
    outcomes = payload["outcomes"]
    presidency = payload["presidency"]
    un_roles = payload["un_roles"]
    substitution = payload["substitution"]
    ocr = payload["ocr_quality"]
    crosswalk = payload["agenda_crosswalk"]

    assert isinstance(outcomes, list)
    assert isinstance(presidency, list)
    assert isinstance(un_roles, dict)
    assert isinstance(substitution, dict)
    assert isinstance(ocr, dict)
    assert isinstance(crosswalk, dict)

    def pct(value: object) -> str:
        return "withheld" if value is None else f"{float(value):.2%}"

    lines = [
        "# 22 — Institutional context, UN roles, substitution & OCR proxy",
        "",
        f"Lexicon v{lexicon_version}. All rates exclude procedural presidency turns and carry "
        "meeting-clustered Wilson 95% bounds.",
        "",
        "## Deliberation vs. decision (meeting outcomes)",
        "",
        *notes.table(
            ["Outcome", "Meetings", "Substantive speeches", "Genocide speeches", "Share"],
            [
                [
                    row["label"],
                    f"{row['meetings']:,}",
                    f"{row['speeches']:,}",
                    f"{row['genocide_speeches']:,}",
                    pct(row["speech_rate"]),
                ]
                for row in outcomes
            ],
            "lrrrr",
        ),
        "",
        "## Rotating Presidency agenda-setting (top 10 rate ratios vs. same-year meetings)",
        "",
        *notes.table(
            ["Presidency", "Meetings", "Speeches", "Presided rate", "Same-year other", "Ratio"],
            [
                [
                    row["country_org"],
                    f"{row['presided_meetings']:,}",
                    f"{row['presided_speeches']:,}",
                    pct(row["presided_rate"]),
                    pct(row["same_year_other_rate"]),
                    f"{row['rate_ratio']:.2f}x" if row["rate_ratio"] is not None else "—",
                ]
                for row in presidency[:10]
            ],
            "lrrrrr",
        ),
        "",
        "## Inside the United Nations seat (disaggregated by source `role`)",
        "",
        *notes.table(
            ["Institutional branch", "Speeches", "Meetings", "Genocide speeches", "Share"],
            [
                [
                    row["label"],
                    f"{row['speeches']:,}",
                    f"{row['meetings']:,}",
                    f"{row['genocide_speeches']:,}",
                    pct(row["speech_rate"]),
                ]
                for row in un_roles["branches"]
            ],
            "lrrrr",
        ),
        "",
        "## Within-meeting lexical substitution (non-genocide speakers in genocide meetings)",
        "",
        f"Across **{substitution['genocide_meetings']:,}** substantive meetings where someone "
        f"used *genocide*, **{substitution['within_meeting']['overall']['substitute_speeches']:,}** "
        f"of **{substitution['within_meeting']['overall']['non_genocide_speeches']:,}** "
        f"non-genocide speeches ({pct(substitution['within_meeting']['overall']['substitute_rate'])}) "
        "used *crimes against humanity*, *war crimes*, *ethnic cleansing*, or *massacre* instead.",
        "",
        *notes.table(
            ["Speaker group", "Non-genocide speeches", "Using substitute", "Share"],
            [
                [
                    row["speaker_group"],
                    f"{row['non_genocide_speeches']:,}",
                    f"{row['substitute_speeches']:,}",
                    pct(row["substitute_rate"]),
                ]
                for row in substitution["within_meeting"]["by_speaker_group"]
            ],
            "lrrr",
        ),
        "",
        "## Canonical agenda-item crosswalk",
        "",
        f"Collapsed **{crosswalk['raw_distinct']:,}** raw `agenda_item_manual` strings to "
        f"**{crosswalk['canonical_distinct']:,}** canonical items "
        f"({crosswalk['collapsed_variants']:,} duplicates/renamings unified across "
        f"{crosswalk['speeches_remapped']:,} speeches).",
        "",
        "## Per-decade OCR-artifact diagnostic",
        "",
        *notes.table(
            ["Decade", "Speeches", "Digit-letter / 10k", "Consonant garble / 10k", "Spaced / 10k", "Combined / 10k", "vs. latest"],
            [
                [
                    f"{row['decade']}s",
                    f"{row['speeches']:,}",
                    f"{row['digit_letter_per_10k']:.2f}",
                    f"{row['consonant_garble_per_10k']:.2f}",
                    f"{row['spaced_runs_per_10k']:.2f}",
                    f"{row['combined_noise_per_10k']:.2f}",
                    f"{row['ratio_to_latest']:.2f}x" if row["ratio_to_latest"] is not None else "—",
                ]
                for row in ocr["decades"]
            ],
            "lrrrrrr",
        ),
        "",
    ]
    return "\n".join(lines)


def run() -> None:
    ensure_dirs()
    console.step("Reading flagged speeches and meetings")
    lex = lexicon.load()
    speeches = frames.read(SPEECHES_FLAGGED, columns=SPEECH_COLUMNS)
    meetings = frames.read(MEETINGS, columns=MEETING_COLUMNS)

    console.step("Computing institutional outcomes, UN roles, substitution and OCR diagnostic")
    payload = institutional.build_payload(
        speeches, meetings, genocide_term=lex.terms["genocide"]
    )
    meta = artifacts.provenance(
        ROOT,
        "22_institutional.py",
        inputs=[SPEECHES_FLAGGED, MEETINGS],
        configs=[LEXICON],
        extra={
            "lexicon_version": lex.version,
            "speeches": len(speeches),
            "meetings": len(meetings),
        },
    )

    console.step("Writing institutional artefact")
    with artifacts.atomic_directory(INSTITUTIONAL) as staged:
        path = staged / "institutional.json"
        artifacts.atomic_write_json(path, {"meta": meta, **payload})
        console.info(f"wrote institutional.json ({path.stat().st_size / 1e3:,.0f} kB)")

    note = write_note("22_institutional.md", build_note(payload, lex.version))
    console.info(f"wrote {note.name}")


if __name__ == "__main__":
    console.main(run)
