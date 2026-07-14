"""
Fixture tests for the free agency value index (Player_IQ's extracted
age/rookie-deal helpers + GM_IQ.systems.fa_index + GM_IQ.systems.trades).

The player-value model itself is mocked (predict_cap_pct/value_report
return fixed values) so surplus/net-value arithmetic is verified
independent of real model weights -- correctness of the model's actual
predictions was already spot-checked separately against real, famous
cases (Deshaun Watson's 2022 contract, the 2012 RG3 trade).
"""

from unittest.mock import MagicMock

import numpy as np
import pandas as pd
import pytest

from GM_IQ.systems.fa_index import gm_fa_index, gm_signings, gm_signings_index, resolve_contract_history_teams
from GM_IQ.systems.trades import _pick_asset_value, gm_trades, gm_trades_index
from Player_IQ.systems.features import build_age_signing_lookups, estimate_age_at_signing, is_rookie_deal


# --- Player_IQ age/rookie-deal helpers ---------------------------------

@pytest.fixture
def stats_df():
    return pd.DataFrame([
        {"player_name": "Vet Player", "position": "WR", "season": 2016, "age": 24, "games": 16},
        {"player_name": "Vet Player", "position": "WR", "season": 2017, "age": 25, "games": 16},
        {"player_name": "Rookie Player", "position": "RB", "season": 2020, "age": 22, "games": 15},
    ])


def test_is_rookie_deal_true_when_signed_at_or_before_entry_season(stats_df):
    entry_year, _, _ = build_age_signing_lookups(stats_df)
    assert is_rookie_deal("Rookie Player", 2020, entry_year) is True
    assert is_rookie_deal("Rookie Player", 2019, entry_year) is True  # signed before entry too


def test_is_rookie_deal_false_for_a_later_second_contract(stats_df):
    entry_year, _, _ = build_age_signing_lookups(stats_df)
    assert is_rookie_deal("Rookie Player", 2024, entry_year) is False


def test_is_rookie_deal_false_for_unknown_player(stats_df):
    entry_year, _, _ = build_age_signing_lookups(stats_df)
    assert is_rookie_deal("Nobody Ever Seen", 2020, entry_year) is False


def test_estimate_age_at_signing_backcalculates_from_current_age(stats_df):
    entry_year, _, min_season = build_age_signing_lookups(stats_df)
    age_now = {"vet player": 30.0}
    from datetime import datetime
    this_year = datetime.now().year
    age = estimate_age_at_signing("Vet Player", this_year - 2, entry_year, age_now, min_season)
    assert age == pytest.approx(28.0)


def test_estimate_age_at_signing_falls_back_to_entry_based_estimate(stats_df):
    entry_year, age_now, min_season = build_age_signing_lookups(stats_df)
    # Rookie Player entered 2020 (age_now empty, no current-contracts cache passed)
    age = estimate_age_at_signing("Rookie Player", 2023, entry_year, age_now, min_season)
    assert age == pytest.approx(22.0 + (2023 - 2020))


def test_estimate_age_at_signing_league_average_fallback_for_unknown_player(stats_df):
    entry_year, age_now, min_season = build_age_signing_lookups(stats_df)
    assert estimate_age_at_signing("Total Stranger", 2020, entry_year, age_now, min_season) == 26.0


# --- GM_IQ.systems.fa_index: team resolution ---------------------------

def test_resolve_contract_history_teams_drops_multi_team_rows_and_resolves_nicknames():
    df = pd.DataFrame([
        {"player_name": "A", "team": "Bengals", "position": "QB", "signed_year": 2020, "cap_pct": 5.0},
        {"player_name": "B", "team": "GB/NYJ", "position": "WR", "signed_year": 2020, "cap_pct": 3.0},
    ])
    resolved = resolve_contract_history_teams(df)
    assert len(resolved) == 1
    assert resolved.iloc[0]["team"] == "CIN"


# --- GM_IQ.systems.fa_index: signings (mocked model) --------------------

@pytest.fixture
def signings_stats_df():
    return pd.DataFrame([
        {"player_name": "Vet Player", "position": "WR", "season": 2016, "age": 24, "games": 16},
        {"player_name": "Vet Player", "position": "WR", "season": 2017, "age": 25, "games": 16},
    ])


@pytest.fixture
def mock_model():
    model = MagicMock()
    model.predict_cap_pct.return_value = np.array([10.0])
    return model


def test_gm_signings_computes_surplus_against_mocked_prediction(mock_model, signings_stats_df):
    history_df = pd.DataFrame([
        {"player_name": "Vet Player", "team": "Bengals", "position": "WR", "signed_year": 2018, "cap_pct": 7.0},
    ])
    tenures_df = pd.DataFrame([
        {"gm_id": "duke", "team": "CIN", "start_season": 2018, "end_season": 2018, "decision_weight": 1.0},
    ])
    signings = gm_signings(tenures_df, history_df, signings_stats_df, mock_model)
    assert len(signings) == 1
    row = signings.iloc[0]
    assert row["predicted_cap_pct"] == pytest.approx(10.0)
    assert row["surplus"] == pytest.approx(3.0)   # predicted 10 - actual 7
    assert bool(row["hit"]) is True


def test_gm_signings_excludes_rookie_deals(mock_model, signings_stats_df):
    # Signed the same year the player's first stats season shows up -> rookie-scale, excluded.
    history_df = pd.DataFrame([
        {"player_name": "Vet Player", "team": "Bengals", "position": "WR", "signed_year": 2016, "cap_pct": 1.0},
    ])
    tenures_df = pd.DataFrame([
        {"gm_id": "duke", "team": "CIN", "start_season": 2016, "end_season": 2016, "decision_weight": 1.0},
    ])
    signings = gm_signings(tenures_df, history_df, signings_stats_df, mock_model)
    assert signings.empty


def test_gm_signings_index_aggregates_hit_rate_and_surplus(mock_model, signings_stats_df):
    history_df = pd.DataFrame([
        {"player_name": "Vet Player", "team": "Bengals", "position": "WR", "signed_year": 2018, "cap_pct": 7.0},
        {"player_name": "Vet Player", "team": "Bengals", "position": "WR", "signed_year": 2019, "cap_pct": 15.0},
    ])
    tenures_df = pd.DataFrame([
        {"gm_id": "duke", "team": "CIN", "start_season": 2018, "end_season": 2019, "decision_weight": 1.0},
    ])
    index = gm_signings_index(tenures_df, history_df, signings_stats_df, mock_model).set_index("gm_id")
    assert index.loc["duke", "total_signings"] == 2
    assert index.loc["duke", "hits"] == 1   # 10>=7 hit, 10>=15 miss
    assert index.loc["duke", "signings_hit_rate"] == pytest.approx(0.5)
    assert index.loc["duke", "signings_surplus_per_deal"] == pytest.approx(((10 - 7) + (10 - 15)) / 2)


# --- GM_IQ.systems.trades ------------------------------------------------

def test_pick_asset_value_uses_resolved_pick_number():
    row = pd.Series({"pick_number": 1, "pick_round": 1})
    assert _pick_asset_value(row) == pytest.approx(3000.0)  # JJ chart #1 overall


def test_pick_asset_value_falls_back_to_round_midpoint_when_unresolved():
    row = pd.Series({"pick_number": np.nan, "pick_round": 1})
    # Round 1 midpoint = overall pick 16
    from Draft_IQ.systems.draft_value import get_pick_value
    assert _pick_asset_value(row) == pytest.approx(get_pick_value(16))


def test_gm_trades_nets_pick_only_trade_correctly():
    # Team A gives its own #1 overall pick, receives Team B's #32 overall pick.
    trades_df = pd.DataFrame([
        {"trade_id": 1, "season": 2020, "gave": "TMA", "received": "TMB",
         "pick_season": 2020, "pick_round": 1, "pick_number": 1, "conditional": 0, "pfr_id": None, "pfr_name": None},
        {"trade_id": 1, "season": 2020, "gave": "TMB", "received": "TMA",
         "pick_season": 2020, "pick_round": 1, "pick_number": 32, "conditional": 0, "pfr_id": None, "pfr_name": None},
    ])
    tenures_df = pd.DataFrame([
        {"gm_id": "gm-a", "team": "TMA", "start_season": 2020, "end_season": 2020, "decision_weight": 1.0},
        {"gm_id": "gm-b", "team": "TMB", "start_season": 2020, "end_season": 2020, "decision_weight": 1.0},
    ])
    stats_df = pd.DataFrame(columns=["player_name", "position", "season", "age"])
    model = MagicMock()

    trades = gm_trades(tenures_df, trades_df, stats_df, model, benchmarks={}).set_index("gm_id")
    from Draft_IQ.systems.draft_value import get_pick_value
    expected_a_net = get_pick_value(32) - get_pick_value(1)   # A gave #1, got #32
    assert trades.loc["gm-a", "net_value"] == pytest.approx(expected_a_net)
    assert trades.loc["gm-a", "hit"] == (expected_a_net > 0)
    assert trades.loc["gm-b", "net_value"] == pytest.approx(-expected_a_net)


def test_gm_trades_index_matches_manual_aggregation():
    trades_df = pd.DataFrame([
        {"trade_id": 1, "season": 2020, "gave": "TMA", "received": "TMB",
         "pick_season": 2020, "pick_round": 1, "pick_number": 1, "conditional": 0, "pfr_id": None, "pfr_name": None},
        {"trade_id": 1, "season": 2020, "gave": "TMB", "received": "TMA",
         "pick_season": 2020, "pick_round": 1, "pick_number": 32, "conditional": 0, "pfr_id": None, "pfr_name": None},
    ])
    tenures_df = pd.DataFrame([
        {"gm_id": "gm-a", "team": "TMA", "start_season": 2020, "end_season": 2020, "decision_weight": 1.0},
    ])
    stats_df = pd.DataFrame(columns=["player_name", "position", "season", "age"])
    model = MagicMock()

    index = gm_trades_index(tenures_df, trades_df, stats_df, model, benchmarks={}).set_index("gm_id")
    assert index.loc["gm-a", "total_trades"] == 1


# --- GM_IQ.systems.fa_index: composite blend -----------------------------

def test_gm_fa_index_missing_leg_defaults_to_average_not_dropped(mock_model, signings_stats_df, monkeypatch):
    # gm-only-signings has no trades at all; its trades_z should default to
    # 0 (average) rather than excluding it from the composite.
    history_df = pd.DataFrame([
        {"player_name": "Vet Player", "team": "Bengals", "position": "WR", "signed_year": 2018, "cap_pct": 7.0},
    ])
    trades_df = pd.DataFrame(columns=["trade_id", "season", "gave", "received",
                                       "pick_season", "pick_round", "pick_number", "conditional", "pfr_id", "pfr_name"])
    tenures_df = pd.DataFrame([
        {"gm_id": "duke", "team": "CIN", "start_season": 2018, "end_season": 2018, "decision_weight": 1.0},
    ])
    index = gm_fa_index(tenures_df, history_df, trades_df, signings_stats_df, mock_model, benchmarks={}).set_index("gm_id")
    assert index.loc["duke", "total_trades"] == 0
    assert index.loc["duke", "total_waiver_claims"] == 0
    # Only one GM in the pool -> zscore std is 0 -> composite falls back to 0.
    assert index.loc["duke", "composite_index"] == pytest.approx(0.0)
