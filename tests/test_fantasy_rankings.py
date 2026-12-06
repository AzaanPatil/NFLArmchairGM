"""
Tests for Fantasy_IQ.systems.rankings:
  - fixture tests for season_rankings()'s filtering/ranking mechanics
    and next_season_projection()'s recency-weighting + trend logic
  - real spot-checks against Player_IQ/data/raw/all_stats.csv, values
    verified during planning: 2023 Christian McCaffrey was the real
    PPR RB1 that season; 2023 Justin Jefferson's injury-shortened
    10-game season should rank low by total points but high by
    points-per-game -- a good test that the two rankings diverge.
"""

import pandas as pd
import pytest

from Fantasy_IQ.systems.rankings import next_season_projection, season_rankings
from Player_IQ.data_scraping.scrape_player_stats import load_stats_cache


@pytest.fixture
def stats_df():
    return pd.DataFrame([
        # Rising RB: two consecutive seasons, most recent is the dataset's latest season.
        {"espn_id": 1, "player_name": "Rising Back", "team": "AAA", "position": "RB",
         "season": 2023, "age": 22, "games": 16, "rush_yards": 1280, "rush_tds": 0,
         "receptions": 0, "rec_yards": 0, "rec_tds": 0, "pass_yards": 0, "pass_tds": 0, "pass_ints": 0},
        {"espn_id": 1, "player_name": "Rising Back", "team": "AAA", "position": "RB",
         "season": 2024, "age": 23, "games": 16, "rush_yards": 1600, "rush_tds": 0,
         "receptions": 0, "rec_yards": 0, "rec_tds": 0, "pass_yards": 0, "pass_tds": 0, "pass_ints": 0},
        # Long-retired RB: last seen well before the dataset's latest season.
        {"espn_id": 2, "player_name": "Old Timer", "team": "BBB", "position": "RB",
         "season": 2018, "age": 28, "games": 16, "rush_yards": 800, "rush_tds": 0,
         "receptions": 0, "rec_yards": 0, "rec_tds": 0, "pass_yards": 0, "pass_tds": 0, "pass_ints": 0},
        # An LB row -- must be excluded from fantasy rankings entirely.
        {"espn_id": 3, "player_name": "Some Linebacker", "team": "CCC", "position": "LB",
         "season": 2024, "age": 25, "games": 16, "rush_yards": 0, "rush_tds": 0,
         "receptions": 0, "rec_yards": 0, "rec_tds": 0, "pass_yards": 0, "pass_tds": 0, "pass_ints": 0,
         "tackles": 90},
        # A WR for position-filter / cross-position-ranking checks.
        {"espn_id": 4, "player_name": "Steady Receiver", "team": "DDD", "position": "WR",
         "season": 2024, "age": 26, "games": 16, "rush_yards": 0, "rush_tds": 0,
         "receptions": 90, "rec_yards": 900, "rec_tds": 0, "pass_yards": 0, "pass_tds": 0, "pass_ints": 0},
    ])


# --- season_rankings ----------------------------------------------------

def test_excludes_non_fantasy_positions(stats_df):
    ranked = season_rankings(stats_df, 2024, "ppr")
    assert "Some Linebacker" not in ranked["player_name"].values


def test_rank_and_position_rank_assigned_in_descending_points_order(stats_df):
    ranked = season_rankings(stats_df, 2024, "ppr")
    assert list(ranked["rank"]) == sorted(ranked["rank"])
    assert ranked.iloc[0]["fantasy_points"] >= ranked.iloc[-1]["fantasy_points"]
    # Only one RB in the 2024 slice, so it must be position_rank 1.
    rb_row = ranked[ranked["position"] == "RB"].iloc[0]
    assert rb_row["position_rank"] == 1


def test_points_per_game_divides_points_by_games(stats_df):
    ranked = season_rankings(stats_df, 2024, "ppr", position="RB")
    row = ranked.iloc[0]
    assert row["points_per_game"] == round(row["fantasy_points"] / row["games"], 2)


def test_position_filter_returns_only_that_position(stats_df):
    ranked = season_rankings(stats_df, 2024, "ppr", position="WR")
    assert set(ranked["position"]) == {"WR"}


def test_unplayed_season_returns_empty_frame(stats_df):
    ranked = season_rankings(stats_df, 1999, "ppr")
    assert ranked.empty


# --- next_season_projection ---------------------------------------------

def test_excludes_players_not_recently_active(stats_df):
    proj = next_season_projection(stats_df, "ppr", position="RB")
    assert "Old Timer" not in proj["player_name"].values
    assert "Rising Back" in proj["player_name"].values


def test_projection_blends_last_two_seasons_by_recency_weight(stats_df):
    proj = next_season_projection(stats_df, "ppr", position="RB")
    row = proj[proj["player_name"] == "Rising Back"].iloc[0]

    # 2024 ppg = 160.0/16 = 10.0; 2023 ppg = 128.0/16 = 8.0
    expected_ppg = round(10.0 * 0.65 + 8.0 * 0.35, 2)
    expected_points = round(expected_ppg * 16.5, 2)

    assert row["projected_ppg"] == expected_ppg
    assert row["projected_points"] == expected_points
    assert row["basis_seasons"] == [2024, 2023]


def test_single_season_player_projects_from_that_season_alone():
    df = pd.DataFrame([{
        "espn_id": 9, "player_name": "One Year Wonder", "team": "ZZZ", "position": "WR",
        "season": 2024, "age": 24, "games": 16, "rush_yards": 0, "rush_tds": 0,
        "receptions": 80, "rec_yards": 800, "rec_tds": 0, "pass_yards": 0, "pass_tds": 0, "pass_ints": 0,
    }])
    proj = next_season_projection(df, "ppr")
    row = proj.iloc[0]
    assert row["basis_seasons"] == [2024]
    # single season -> trailing_ppg is just that season's ppg (weight normalises to 1.0)
    ppg_2024 = round((80 + 80.0) / 16, 2)  # 80 receptions*1 + 800*0.1 = 160 pts / 16 games
    assert row["projected_ppg"] == ppg_2024


# --- real-data spot checks ------------------------------------------------

@pytest.fixture(scope="module")
def real_stats_df():
    try:
        return load_stats_cache()
    except FileNotFoundError:
        pytest.skip("No Player_IQ stats cache present -- run the scraper first.")


def test_2023_mccaffrey_is_the_real_ppr_rb1(real_stats_df):
    ranked = season_rankings(real_stats_df, 2023, "ppr", position="RB")
    rb1 = ranked.iloc[0]
    assert "McCaffrey" in rb1["player_name"]
    assert rb1["position_rank"] == 1


def test_2023_jefferson_ranks_low_by_total_but_high_by_ppg(real_stats_df):
    ranked = season_rankings(real_stats_df, 2023, "ppr", position="WR")
    jj = ranked[ranked["player_name"].str.contains("Justin Jefferson", na=False)].iloc[0]

    # His shortened (10-game) season should NOT crack the total-points top 10...
    assert jj["position_rank"] > 10
    # ...but by points-per-game he should be elite (top 5 among qualified WRs).
    by_ppg = ranked.sort_values("points_per_game", ascending=False).reset_index(drop=True)
    jj_ppg_rank = by_ppg[by_ppg["player_name"].str.contains("Justin Jefferson", na=False)].index[0] + 1
    assert jj_ppg_rank <= 5
