import pandas as pd
import pytest

from Coach_IQ.systems.coach_records import (
    coach_career_records,
    coach_stints,
    long_games,
    slugify_coach,
)


def test_slugify_coach():
    assert slugify_coach("Bill Belichick") == "bill-belichick"
    assert slugify_coach("Mike McDaniel") == "mike-mcdaniel"
    assert slugify_coach("  Extra  Spaces ") == "extra-spaces"


def _game(game_id, season, week, game_type, away_team, away_coach, away_score,
          home_team, home_coach, home_score):
    return {
        "game_id": game_id, "season": season, "week": week, "game_type": game_type,
        "away_team": away_team, "away_coach": away_coach, "away_score": away_score,
        "home_team": home_team, "home_coach": home_coach, "home_score": home_score,
        "result": home_score - away_score if home_score is not None and away_score is not None else None,
    }


@pytest.fixture
def games_df():
    return pd.DataFrame([
        _game("g1", 2020, 1, "REG", "AAA", "Coach A", 10, "BBB", "Coach B", 20),   # home win
        _game("g2", 2020, 2, "REG", "AAA", "Coach A", 20, "BBB", "Coach B", 10),   # away win
        _game("g3", 2020, 3, "REG", "AAA", "Coach A", 14, "BBB", "Coach B", 14),   # tie
        _game("g4", 2020, 19, "WC", "AAA", "Coach A", 7, "BBB", "Coach B", 21),    # playoff, home win
        _game("g5", 2020, 22, "SB", "AAA", "Coach A", 24, "BBB", "Coach B", 20),   # Super Bowl, away (Coach A) wins
        _game("g6", 2021, 1, "REG", None, None, None, None, None, None),          # unplayed, should be dropped
    ])


def test_long_games_drops_unplayed_and_computes_win_tie_correctly(games_df):
    long_df = long_games(games_df)
    # 5 played games x 2 sides = 10 rows; the unplayed g6 contributes nothing.
    assert len(long_df) == 10

    a_g1 = long_df[(long_df["game_id"] == "g1") & (long_df["team"] == "AAA")].iloc[0]
    assert a_g1["won"] == False and a_g1["is_tie"] == False   # AAA lost g1 (10-20)

    a_g3 = long_df[(long_df["game_id"] == "g3") & (long_df["team"] == "AAA")].iloc[0]
    assert a_g3["is_tie"] == True and a_g3["won"] == False


def test_coach_stints_splits_on_a_gap_in_seasons():
    long_df = pd.DataFrame([
        {"game_id": "x1", "season": 2018, "week": 1, "game_type": "REG", "team": "AAA",
         "coach": "Coach X", "coach_id": "coach-x", "won": True, "is_tie": False},
        {"game_id": "x2", "season": 2019, "week": 1, "game_type": "REG", "team": "AAA",
         "coach": "Coach X", "coach_id": "coach-x", "won": False, "is_tie": False},
        # gap: no 2020 games for coach-x/AAA
        {"game_id": "x3", "season": 2021, "week": 1, "game_type": "REG", "team": "AAA",
         "coach": "Coach X", "coach_id": "coach-x", "won": True, "is_tie": False},
    ])
    stints = coach_stints(long_df)
    assert len(stints) == 2
    seasons = sorted(zip(stints["start_season"], stints["end_season"]))
    assert seasons == [(2018, 2019), (2021, 2021)]


def test_coach_career_records_win_pct_counts_ties_as_half(games_df):
    long_df = long_games(games_df)
    records = coach_career_records(long_df).set_index("coach_id")

    coach_a = records.loc["coach-a"]
    # AAA (Coach A): g1 loss, g2 win, g3 tie, g4 (WC) loss, g5 (SB) win = 2W 2L 1T
    assert coach_a["wins"] == 2
    assert coach_a["losses"] == 2
    assert coach_a["ties"] == 1
    assert coach_a["games_coached"] == 5
    assert coach_a["win_pct"] == pytest.approx((2 + 0.5 * 1) / 5)


def test_coach_career_records_playoff_and_championship_counting(games_df):
    long_df = long_games(games_df)
    records = coach_career_records(long_df).set_index("coach_id")

    coach_a = records.loc["coach-a"]
    # g4 (WC, loss) + g5 (SB, win) are Coach A's only non-REG games
    assert coach_a["playoff_wins"] == 1
    assert coach_a["playoff_losses"] == 1
    assert coach_a["championships"] == 1   # won the SB game

    coach_b = records.loc["coach-b"]
    # Coach B lost the SB game -> zero championships despite winning the WC game
    assert coach_b["playoff_wins"] == 1
    assert coach_b["playoff_losses"] == 1
    assert coach_b["championships"] == 0


def test_coach_career_records_first_last_season(games_df):
    long_df = long_games(games_df)
    records = coach_career_records(long_df).set_index("coach_id")
    assert records.loc["coach-a", "first_season"] == 2020
    assert records.loc["coach-a", "last_season"] == 2020
