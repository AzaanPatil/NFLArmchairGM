import pandas as pd
import pytest

from GM_IQ.systems.percentiles import add_eligibility, percentile_rank, tag_specialists, tenure_seasons
from GM_IQ.systems.positions import position_breakdown


# --- tenure_seasons / eligibility -----------------------------------------

def test_tenure_seasons_sums_multiple_stints():
    tenures_df = pd.DataFrame([
        {"gm_id": "bruce", "team": "WAS", "start_season": 2009, "end_season": 2015},
        {"gm_id": "bruce", "team": "WAS", "start_season": 2017, "end_season": 2019},
    ])
    seasons = tenure_seasons(tenures_df, as_of_year=2026)
    assert seasons["bruce"] == (2015 - 2009 + 1) + (2019 - 2017 + 1)


def test_tenure_seasons_still_active_counts_through_as_of_year():
    tenures_df = pd.DataFrame([
        {"gm_id": "current-gm", "team": "BAL", "start_season": 2020, "end_season": None},
    ])
    seasons = tenure_seasons(tenures_df, as_of_year=2026)
    assert seasons["current-gm"] == 2026 - 2020 + 1


def test_add_eligibility_requires_both_seasons_and_count():
    tenures_df = pd.DataFrame([
        {"gm_id": "long-thin", "team": "A", "start_season": 2015, "end_season": 2025},   # 11 seasons, few picks
        {"gm_id": "short-heavy", "team": "B", "start_season": 2024, "end_season": 2025},  # 2 seasons, many picks
        {"gm_id": "qualified", "team": "C", "start_season": 2018, "end_season": 2025},    # 8 seasons, many picks
    ])
    index_df = pd.DataFrame([
        {"gm_id": "long-thin", "total_picks": 5},
        {"gm_id": "short-heavy", "total_picks": 40},
        {"gm_id": "qualified", "total_picks": 40},
    ])
    result = add_eligibility(index_df, tenures_df, "total_picks", "picks", min_seasons=3, min_count=20, as_of_year=2026).set_index("gm_id")

    assert result.loc["long-thin", "eligible"] == False
    assert "picks" in result.loc["long-thin", "ineligible_reason"]
    assert result.loc["short-heavy", "eligible"] == False
    assert "season" in result.loc["short-heavy", "ineligible_reason"]
    assert result.loc["qualified", "eligible"] == True
    assert result.loc["qualified", "ineligible_reason"] == ""


# --- percentile_rank / tag_specialists ------------------------------------

def test_percentile_rank_only_ranks_within_eligible_pool():
    df = pd.DataFrame([
        {"gm_id": "a", "eligible": True, "score": 10.0},
        {"gm_id": "b", "eligible": True, "score": 20.0},
        {"gm_id": "c", "eligible": True, "score": 30.0},
        {"gm_id": "d", "eligible": False, "score": 1000.0},  # would dominate if included
    ])
    pct = percentile_rank(df, "score")
    assert pd.isna(pct[3])  # ineligible GM gets no percentile at all
    assert pct[2] == 100.0  # top of the ELIGIBLE-only pool (3rd highest overall, but ineligible d excluded)
    assert pct[0] < pct[1] < pct[2]


def test_tag_specialists_requires_eligible_and_above_threshold():
    df = pd.DataFrame([
        {"eligible": True, "pct": 95.0},
        {"eligible": True, "pct": 85.0},
        {"eligible": False, "pct": 99.0},  # ineligible even with a great raw number
    ])
    df["pct_for_tagging"] = df["pct"].where(df["eligible"])  # simulate NaN for ineligible, as percentile_rank would
    tags = tag_specialists(df.assign(pct=df["pct_for_tagging"]), "pct", threshold=90.0)
    assert list(tags) == [True, False, False]


# --- position_breakdown ---------------------------------------------------

def test_position_breakdown_ranks_top_and_bottom_by_avg_surplus():
    rows_df = pd.DataFrame([
        # CB: 3 picks, strong average
        {"pos_group": "CB", "surplus": 10.0, "hit": True},
        {"pos_group": "CB", "surplus": 8.0, "hit": True},
        {"pos_group": "CB", "surplus": 6.0, "hit": True},
        # OL: 3 picks, weak average
        {"pos_group": "OL", "surplus": -5.0, "hit": False},
        {"pos_group": "OL", "surplus": -3.0, "hit": False},
        {"pos_group": "OL", "surplus": -1.0, "hit": True},
        # QB: only 1 pick -- below the min_n=3 floor
        {"pos_group": "QB", "surplus": 100.0, "hit": True},
    ])
    result = position_breakdown(rows_df, min_n=3)

    assert result["insufficient_sample"] == ["QB"]
    top_groups = [r["position_group"] for r in result["top5"]]
    assert top_groups[0] == "CB"
    bottom_groups = [r["position_group"] for r in result["bottom5"]]
    assert bottom_groups[0] == "OL"  # worst position listed first


def test_position_breakdown_empty_input():
    result = position_breakdown(pd.DataFrame(columns=["pos_group", "surplus", "hit"]))
    assert result == {"top5": [], "bottom5": [], "insufficient_sample": []}
