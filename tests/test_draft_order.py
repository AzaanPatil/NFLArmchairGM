"""
Tests for Draft_IQ.systems.draft_order (Phase 12.2).

Synthetic leagues for the rules, plus one real-data regression test:
the projected 2026 round-1 order must match ESPN's actual 2026 order,
read from the committed caches (no network).
"""

from pathlib import Path

import pandas as pd
import pytest

from Core.franchise import CURRENT_TEAM_CODES, current_team_info
from Draft_IQ.systems import draft_order as do

_ROOT = Path(__file__).parent.parent


def _game(season, week, away, away_score, home, home_score, game_type="REG"):
    return {"season": season, "week": week, "game_type": game_type,
            "away_team": away, "away_score": away_score, "home_team": home, "home_score": home_score}


# --- standings ----------------------------------------------------------------

def test_team_records_counts_wins_losses_ties_and_ignores_unplayed():
    games = pd.DataFrame([
        _game(2026, 1, "KC", 20, "BUF", 27),            # BUF beats KC
        _game(2026, 2, "BUF", 10, "MIA", 10),           # tie
        _game(2026, 3, "MIA", None, "KC", None),        # not played yet
        _game(2025, 1, "KC", 50, "BUF", 0),             # other season: ignored
    ])
    rec = do.team_records(games, 2026).set_index("team")
    assert (rec.loc["BUF", ["wins", "losses", "ties"]] == [1, 0, 1]).all()
    assert (rec.loc["KC", ["wins", "losses", "ties"]] == [0, 1, 0]).all()
    assert rec.loc["BUF", "win_pct"] == pytest.approx(0.75)
    assert rec.loc["NYJ", "games"] == 0 and rec.loc["NYJ", "win_pct"] == 0.0
    assert len(rec) == 32


def test_sos_uses_full_schedule_including_unplayed_games():
    games = pd.DataFrame([
        _game(2026, 1, "KC", 20, "BUF", 27),            # BUF 1-0, KC 0-1
        _game(2026, 1, "MIA", 0, "NYJ", 7),             # NYJ 1-0, MIA 0-1
        _game(2026, 2, "NYJ", None, "KC", None),        # KC's unplayed game vs NYJ
    ])
    rec = do.team_records(games, 2026).set_index("team")
    # KC's opponents: BUF (1-0) and NYJ (1-0) -> SOS 1.0, even though KC hasn't played NYJ.
    assert rec.loc["KC", "sos"] == pytest.approx(1.0)
    # MIA's only opponent NYJ is 1-0.
    assert rec.loc["MIA", "sos"] == pytest.approx(1.0)


def test_relocated_and_legacy_codes_are_normalized():
    games = pd.DataFrame([_game(2026, 1, "OAK", 3, "STL", 10)])
    rec = do.team_records(games, 2026).set_index("team")
    assert rec.loc["LA", "wins"] == 1 and rec.loc["LV", "losses"] == 1


# --- playoff picture ------------------------------------------------------------

def _records(win_pcts: dict[str, float]) -> pd.DataFrame:
    return pd.DataFrame([{"team": t, "win_pct": win_pcts.get(t, 0.5), "sos": 0.5} for t in CURRENT_TEAM_CODES])


def test_projected_field_is_division_leaders_plus_three_wild_cards_per_conference():
    # Every NFC West team is bad, but its leader still makes the field.
    wp = {"SEA": 0.30, "SF": 0.25, "LA": 0.20, "ARI": 0.10}
    # Strong AFC East: BUF wins the division, MIA/NYJ grab wild cards.
    wp.update({"BUF": 0.90, "MIA": 0.85, "NYJ": 0.80, "NE": 0.75})
    field = do._projected_playoff_field(_records(wp))

    assert len(field) == 14
    for conf in ("AFC", "NFC"):
        assert sum(current_team_info(t).conference == conf for t in field) == 7
    assert "SEA" in field                    # division leader at .300
    assert {"BUF", "MIA", "NYJ", "NE"} <= field


def test_postseason_tiers_order_by_round_lost_and_champion_last():
    games = pd.DataFrame([
        _game(2025, 19, "PIT", 10, "BUF", 20, "WC"),
        _game(2025, 20, "BUF", 14, "KC", 24, "DIV"),
        _game(2025, 21, "KC", 30, "BAL", 27, "CON"),
        _game(2025, 22, "PHI", 17, "KC", 21, "SB"),
    ])
    records = do.team_records(games, 2025)
    tiers, projected = do.playoff_tiers(games, 2025, records)
    assert not projected
    assert tiers["PIT"] == 1 and tiers["BUF"] == 2 and tiers["BAL"] == 3
    assert tiers["PHI"] == 4 and tiers["KC"] == 5
    assert tiers["NYJ"] == 0


def test_team_still_alive_sits_above_the_round_its_playing_in():
    games = pd.DataFrame([
        _game(2026, 19, "PIT", 10, "BUF", 20, "WC"),
        _game(2026, 20, "BUF", None, "KC", None, "DIV"),   # not played yet
    ])
    tiers, _ = do.playoff_tiers(games, 2026, do.team_records(games, 2026))
    assert tiers["PIT"] == 1
    assert tiers["BUF"] == tiers["KC"] == 2.5


def test_round_order_non_playoff_first_then_lower_sos_breaks_ties():
    games = pd.DataFrame([
        _game(2025, 19, "PIT", 10, "BUF", 20, "WC"),
        # CLE and TEN both finish 0-1. CLE's only opponent (NYJ) is 1-0;
        # TEN's (JAX) ends 1-1, so TEN had the weaker schedule (0.5 vs 1.0).
        _game(2025, 1, "CLE", 0, "NYJ", 10),
        _game(2025, 1, "TEN", 0, "JAX", 10),
        _game(2025, 2, "JAX", 0, "IND", 10),
    ])
    order = do.projected_round_order(games, 2025)["team"].tolist()
    assert order.index("TEN") < order.index("CLE")         # same record, weaker schedule picks first
    assert order[-1] == "BUF" and order[-2] == "PIT"       # playoff teams last, winner last


# --- slots + trades -------------------------------------------------------------

def test_build_slots_repeats_round_one_order():
    slots = do.build_slots(list(CURRENT_TEAM_CODES))
    assert len(slots) == 224
    assert slots["overall"].tolist() == list(range(1, 225))
    r3 = slots[slots["round"] == 3]
    assert r3["original_team"].tolist() == list(CURRENT_TEAM_CODES)
    assert r3["overall"].iloc[0] == 65 and r3["pick_in_round"].iloc[0] == 1


def _trade(trade_id, date, gave, received, rnd, year=2027, conditional=0):
    return {"trade_id": trade_id, "trade_date": date, "gave": gave, "received": received,
            "pick_season": year, "pick_round": rnd, "pick_number": None, "conditional": conditional}


def test_trade_chain_moves_pick_through_multiple_teams():
    slots = do.build_slots(list(CURRENT_TEAM_CODES))
    trades = pd.DataFrame([
        _trade(1, "2025-03-01", "NYJ", "DAL", 1),
        _trade(2, "2025-10-01", "DAL", "PHI", 1),   # DAL holds own + NYJ's -> ambiguous, own preferred
    ])
    out, unplaced = do.apply_pick_trades(slots, trades, 2027)
    r1 = out[out["round"] == 1].set_index("original_team")
    assert r1.loc["NYJ", "current_team"] == "DAL"
    assert r1.loc["DAL", "current_team"] == "PHI"
    assert "ambiguous" in r1.loc["DAL", "note"]
    assert r1.loc["NYJ", "note"].startswith("From NYJ")
    assert not unplaced


def test_unplaceable_trade_is_reported_not_dropped():
    slots = do.build_slots(list(CURRENT_TEAM_CODES))
    trades = pd.DataFrame([
        _trade(1, "2025-03-01", "NYJ", "DAL", 2),
        _trade(2, "2025-04-01", "NYJ", "MIA", 2),   # NYJ no longer has a round-2 pick
    ])
    _, unplaced = do.apply_pick_trades(slots, trades, 2027)
    assert len(unplaced) == 1 and "NYJ holds no round-2 pick" in unplaced[0]


def test_other_years_and_conditional_flags():
    slots = do.build_slots(list(CURRENT_TEAM_CODES))
    trades = pd.DataFrame([
        _trade(1, "2025-03-01", "KAN", "BUF", 4, conditional=1),    # PFR code, normalized
        _trade(2, "2025-03-01", "SEA", "DEN", 1, year=2028),        # other draft: ignored
    ])
    out, _ = do.apply_pick_trades(slots, trades, 2027)
    kc4 = out[(out["round"] == 4) & (out["original_team"] == "KC")].iloc[0]
    assert kc4.current_team == "BUF" and kc4.is_conditional and "conditional" in kc4.note
    assert not out[(out["original_team"] == "SEA") & (out["round"] == 1)].iloc[0].is_traded


# --- source selection ---------------------------------------------------------

def test_draft_order_prefers_published_espn_order():
    espn = do.build_slots(list(CURRENT_TEAM_CODES), rounds=1)
    empty_games = pd.DataFrame(columns=["season", "week", "game_type", "away_team",
                                        "away_score", "home_team", "home_score"])
    empty_trades = pd.DataFrame(columns=["trade_id", "trade_date", "gave", "received",
                                         "pick_season", "pick_round", "pick_number", "conditional"])
    _, used, _ = do.draft_order(2027, empty_games, empty_trades, espn)
    assert used == "espn"
    _, used, _ = do.draft_order(2027, empty_games, empty_trades, espn.head(10))   # partial: not published
    assert used == "projected"
    with pytest.raises(ValueError):
        do.draft_order(2027, empty_games, empty_trades, None, source="espn")


# --- real-data regression ------------------------------------------------------

def test_projected_2026_round_one_matches_the_real_2026_draft():
    """Backtest (2026-12-06): 32/32 using 2025 nflverse results vs ESPN's actual order."""
    games = pd.read_csv(_ROOT / "Coach_IQ" / "data" / "raw" / "games.csv")
    actual = pd.read_csv(_ROOT / "Draft_IQ" / "data" / "raw" / "draft_order" / "2026_espn.csv",
                         keep_default_na=False)
    projected = do.projected_round_order(games, 2025)["team"].tolist()
    real = actual[actual["round"] == 1].sort_values("overall")["original_team"].tolist()
    assert projected == real
