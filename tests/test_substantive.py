"""The share of speeches using the word, with and without procedural turns."""

from __future__ import annotations

from conftest import make_speeches
from lib import lexicon, series_payload


def record():
    """Two decades of the same debates, the second with twice the procedural turns.

    Every substantive rate is one in four throughout; only the President's
    turns change, so any trend the all-turns share shows is theirs.
    """
    rows = []
    for year, procedural in ((1990, 100), (2000, 300)):
        for i in range(200):
            rows.append(
                {
                    "year": year,
                    "meeting_symbol": f"S/PV.{year}{i % 20:02d}",
                    "text": "Mr. President: genocide." if i % 4 == 0 else "Mr. President: peace.",
                }
            )
        rows += [
            {"year": year, "meeting_symbol": f"S/PV.{year}{i % 20:02d}", "source_procedural": True}
            for i in range(procedural)
        ]
    return make_speeches(rows, flagged=True)


def test_a_change_in_procedure_is_not_a_change_in_use() -> None:
    frame, lex = record(), lexicon.load()
    annual, _ = series_payload.build_series(frame, lex, "year", minimum=125)
    substantive = series_payload.build_substantive(frame, lex, 125)
    assert substantive["speeches"] == [200, 200]
    assert substantive["terms"]["genocide"]["speech_rate"] == [0.25, 0.25]
    assert annual["terms"]["genocide"]["speech_rate"] == [round(50 / 300, 6), 0.1]


def test_a_year_is_withheld_on_its_own_denominator() -> None:
    """Enough turns in all and too few substantive ones: no share without them."""
    substantive = series_payload.build_substantive(record(), lexicon.load(), 250)
    assert substantive["sufficient"] == [False, False]
    assert substantive["terms"]["genocide"]["speech_rate"] == [None, None]


def test_the_decomposition_is_taken_over_both_populations() -> None:
    block = series_payload.build_decomposition(record())
    assert [entry["id"] for entry in block["populations"]] == ["substantive", "all"]
    assert [entry["speeches"] for entry in block["populations"]] == [400, 800]
    for name, change in (("substantive", 0.0), ("all", round(0.1 - 50 / 300, 6))):
        for rows in block["splits"][name].values():
            assert [row["change"] for row in rows] == [change]
