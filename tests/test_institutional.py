"""Tests for Step 22 (`lib/institutional.py`): zero-new-data DH analyses."""

from __future__ import annotations

import pandas as pd
import pytest
from lib import institutional


def _sample_meetings() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {"meeting_symbol": "S/PV.100", "year": 1994, "RES": "S/RES/955", "PRST": "", "outcome": "Adopted", "pres_country": "Rwanda"},
            {"meeting_symbol": "S/PV.101", "year": 1994, "RES": "", "PRST": "S/PRST/1994/21", "outcome": "Statement", "pres_country": "France"},
            {"meeting_symbol": "S/PV.102", "year": 1994, "RES": "", "PRST": "", "outcome": "Draft S/1994/1 vetoed by Russia", "pres_country": "France"},
            {"meeting_symbol": "S/PV.103", "year": 1994, "RES": "", "PRST": "", "outcome": "Official communiqué", "pres_country": "France"},
            {"meeting_symbol": "S/PV.104", "year": 2024, "RES": "", "PRST": "", "outcome": "", "pres_country": "Rwanda"},
        ]
    )


def _sample_speeches() -> pd.DataFrame:
    rows = [
        # S/PV.100 (RES, Rwanda pres): 1 genocide speech, 1 non-genocide with war_crimes, 1 procedural
        {
            "row_id": "1", "meeting_symbol": "S/PV.100", "year": 1994,
            "country_org": "United Nations", "role": "Prosecutor of the International Criminal Tribunal for Rwanda",
            "speaker_group": "un", "agenda_item_manual": "The situation concerning Rwanda",
            "source_procedural": False, "words": 100,
            "text": "The genocide in Rwanda requires prosecution before this tribunal.", "body_start": 0,
            "has_genocide": True, "n_genocide": 1,
            "has_crimes_against_humanity": False, "has_war_crimes": False,
            "has_ethnic_cleansing": False, "has_massacre": False,
        },
        {
            "row_id": "2", "meeting_symbol": "S/PV.100", "year": 1994,
            "country_org": "France", "role": "",
            "speaker_group": "p5", "agenda_item_manual": "The situation concerning Rwanda.",
            "source_procedural": False, "words": 100,
            "text": "Grave war crimes and massacres occurred across the region.", "body_start": 0,
            "has_genocide": False, "n_genocide": 0,
            "has_crimes_against_humanity": False, "has_war_crimes": True,
            "has_ethnic_cleansing": False, "has_massacre": True,
        },
        {
            "row_id": "3", "meeting_symbol": "S/PV.100", "year": 1994,
            "country_org": "Rwanda", "role": "President",
            "speaker_group": "e10", "agenda_item_manual": "The situation concerning Rwanda",
            "source_procedural": True, "words": 10,
            "text": "I thank the representative of France.", "body_start": 0,
            "has_genocide": False, "n_genocide": 0,
            "has_crimes_against_humanity": False, "has_war_crimes": False,
            "has_ethnic_cleansing": False, "has_massacre": False,
        },
        # S/PV.101 (PRST, France pres): UN SG without genocide
        {
            "row_id": "4", "meeting_symbol": "S/PV.101", "year": 1994,
            "country_org": "United Nations", "role": "Secretary-General",
            "speaker_group": "un", "agenda_item_manual": "Protection of civilians in armed conflict",
            "source_procedural": False, "words": 100,
            "text": "The Council must act to protect civilians with clear resolve.", "body_start": 0,
            "has_genocide": False, "n_genocide": 0,
            "has_crimes_against_humanity": False, "has_war_crimes": False,
            "has_ethnic_cleansing": False, "has_massacre": False,
        },
        # S/PV.102 (vetoed, France pres): UN Special Adviser on Prevention of Genocide + noisy 1990s OCR token
        {
            "row_id": "5", "meeting_symbol": "S/PV.102", "year": 1994,
            "country_org": "United Nations", "role": "Special Adviser on the Prevention of Genocide",
            "speaker_group": "un", "agenda_item_manual": "The situation in Bosnia and Herzegovina",
            "source_procedural": False, "words": 100,
            "text": "Preventing genocide requires early action against ethnic cleansing and bctdfg g3nocide.", "body_start": 0,
            "has_genocide": True, "n_genocide": 1,
            "has_crimes_against_humanity": False, "has_war_crimes": False,
            "has_ethnic_cleansing": True, "has_massacre": False,
        },
        # S/PV.104 (deliberative, 2024, Rwanda pres): clean text + crimes against humanity
        {
            "row_id": "6", "meeting_symbol": "S/PV.104", "year": 2024,
            "country_org": "United Nations", "role": "Under-Secretary-General for Humanitarian Affairs (OCHA)",
            "speaker_group": "un", "agenda_item_manual": "Protection of civilians in armed conflict",
            "source_procedural": False, "words": 100,
            "text": "Humanitarian access is urgently needed after crimes against humanity.", "body_start": 0,
            "has_genocide": False, "n_genocide": 0,
            "has_crimes_against_humanity": True, "has_war_crimes": False,
            "has_ethnic_cleansing": False, "has_massacre": False,
        },
    ]
    return pd.DataFrame(rows)


def test_classify_outcome_precedence() -> None:
    assert institutional.classify_outcome("S/RES/955", "", "Adopted") == "resolution"
    assert institutional.classify_outcome("", "S/PRST/1994/1", "") == "presidential_statement"
    assert institutional.classify_outcome("S/RES/1", "", "Draft vetoed by Russia") == "vetoed_or_rejected"
    assert institutional.classify_outcome("", "", "Official communiqué issued") == "communique"
    assert institutional.classify_outcome("", "", "") == "deliberative"


def test_classify_un_role_branches() -> None:
    assert institutional.classify_un_role("Prosecutor of the ICTR") == "judicial_and_tribunals"
    assert institutional.classify_un_role("Special Adviser on the Prevention of Genocide") == "prevention_and_human_rights"
    assert institutional.classify_un_role("Emergency Relief Coordinator (OCHA)") == "humanitarian_and_relief"
    assert institutional.classify_un_role("Secretary-General") == "executive_secretariat"
    assert institutional.classify_un_role("Special Representative of the Secretary-General") == "peacekeeping_and_political"
    assert institutional.classify_un_role("") == "other_or_unlabelled"


def test_outcome_analysis_excludes_procedural_and_reports_rates() -> None:
    rows = {
        r["outcome"]: r
        for r in institutional.outcome_analysis(_sample_speeches(), _sample_meetings(), minimum=1)
    }
    # S/PV.100 has 2 substantive speeches (row 3 procedural excluded), 1 with genocide -> 0.5
    assert rows["resolution"]["speeches"] == 2
    assert rows["resolution"]["genocide_speeches"] == 1
    assert rows["resolution"]["speech_rate"] == pytest.approx(0.5)
    assert rows["vetoed_or_rejected"]["speech_rate"] == pytest.approx(1.0)
    assert rows["presidential_statement"]["speech_rate"] == pytest.approx(0.0)


def test_presidency_compares_within_same_years() -> None:
    rows = {
        r["country_org"]: r
        for r in institutional.presidency_analysis(_sample_speeches(), _sample_meetings(), minimum=1)
    }
    # France presided over S/PV.101 (0/1) and S/PV.102 (1/1) in 1994 -> 0.5;
    # other 1994 substantive meetings: S/PV.100 (1/2 = 0.5) -> ratio 1.0.
    assert rows["France"]["presided_speeches"] == 2
    assert rows["France"]["presided_rate"] == pytest.approx(0.5)
    assert rows["France"]["same_year_other_rate"] == pytest.approx(0.5)
    assert rows["France"]["rate_ratio"] == pytest.approx(1.0)


def test_un_role_analysis_disaggregates_branches() -> None:
    block = institutional.un_role_analysis(_sample_speeches(), minimum=1)
    assert block["total_speeches"] == 4
    by_branch = {b["branch"]: b for b in block["branches"]}
    assert by_branch["judicial_and_tribunals"]["speech_rate"] == pytest.approx(1.0)
    assert by_branch["prevention_and_human_rights"]["speech_rate"] == pytest.approx(1.0)
    assert by_branch["executive_secretariat"]["speech_rate"] == pytest.approx(0.0)
    assert by_branch["humanitarian_and_relief"]["speech_rate"] == pytest.approx(0.0)


def test_lexical_substitution_counts_within_meeting_substitutes() -> None:
    sub = institutional.lexical_substitution(_sample_speeches(), minimum=1)
    assert sub["genocide_meetings"] == 2  # S/PV.100 and S/PV.102
    overall = sub["within_meeting"]["overall"]
    # Only row 2 (France in S/PV.100) is a non-genocide substantive speech in a genocide meeting,
    # and it uses both war_crimes and massacre.
    assert overall["non_genocide_speeches"] == 1
    assert overall["substitute_speeches"] == 1
    assert overall["substitute_rate"] == pytest.approx(1.0)
    assert overall["by_term"]["war_crimes"]["speeches"] == 1
    assert overall["by_term"]["massacre"]["speeches"] == 1


def test_ocr_quality_flags_noisy_1990s_above_clean_2020s() -> None:
    ocr = institutional.ocr_quality_by_decade(_sample_speeches())
    by_dec = {d["decade"]: d for d in ocr["decades"]}
    # 1990s has `wlilch` (consonant garble) and `g3nocide` (digit-letter hybrid); 2020s has 0.
    assert by_dec[1990]["digit_letter_per_10k"] > 0
    assert by_dec[1990]["consonant_garble_per_10k"] > 0
    assert by_dec[2020]["combined_noise_per_10k"] == 0.0


def test_agenda_crosswalk_collapses_punctuation_duplicates() -> None:
    cw = institutional.agenda_crosswalk_summary(_sample_speeches())
    assert cw["collapsed_variants"] >= 1
    assert cw["speeches_remapped"] >= 1
