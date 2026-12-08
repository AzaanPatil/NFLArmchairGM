"""
Phase 15.1: the nflverse player directory (Core.players) and pricing real
trade players with it (GM_IQ.systems.trades.price_trade_assets).

Before 15.1 every player in a real trade went unpriced, because ages came
from the stats cache's empty `age` column. These tests pin the fix.
"""

import os
import time
from datetime import date
from unittest.mock import MagicMock

import numpy as np
import pandas as pd
import pytest
import requests

import Core.players as players
from Core.players import PlayerDirectory, age_on, clean_id
from GM_IQ.systems.trades import NO_NAME, NO_STATS, gm_trades, price_trade_assets


# --- Core.players ---------------------------------------------------------

def test_clean_id_handles_ints_floats_and_blanks():
    assert clean_id(3139477) == "3139477"
    assert clean_id(3139477.0) == "3139477"
    assert clean_id("3139477.0") == "3139477"
    assert clean_id(" MahoPa00 ") == "MahoPa00"
    assert clean_id(None) is None
    assert clean_id(float("nan")) is None
    assert clean_id("") is None


def test_age_on_counts_fractional_years():
    assert age_on("1995-09-17", date(2022, 3, 16)) == pytest.approx(26.49, abs=0.01)
    assert age_on("1995-09-17", date(2025, 9, 17)) == pytest.approx(30.0, abs=0.01)
    assert age_on(None, date(2022, 1, 1)) is None
    assert age_on(float("nan"), date(2022, 1, 1)) is None
    assert age_on("not a date", date(2022, 1, 1)) is None


@pytest.fixture
def directory():
    return PlayerDirectory(pd.DataFrame([
        {"display_name": "Star Receiver", "pfr_id": "StarRe00", "espn_id": "100.0", "otc_id": "9",
         "gsis_id": "00-1", "birth_date": "1994-03-01", "position": "WR"},
        {"display_name": "Old Guard", "pfr_id": "OldGu00", "espn_id": None, "otc_id": None,
         "gsis_id": "00-2", "birth_date": "1980-01-01", "position": "G"},
    ]))


def test_directory_finds_by_any_id(directory):
    assert directory.find(pfr_id="StarRe00")["display_name"] == "Star Receiver"
    assert directory.find(espn_id=100)["display_name"] == "Star Receiver"
    assert directory.find(otc_id=9.0)["display_name"] == "Star Receiver"
    assert directory.find(pfr_id="Nobody00") is None
    assert directory.find() is None


def test_download_uses_a_fresh_cache_without_the_network(tmp_path, monkeypatch):
    path = tmp_path / "players.csv"
    pd.DataFrame([{"pfr_id": "A", "espn_id": "1"}]).to_csv(path, index=False)
    monkeypatch.setattr(players.requests, "get", MagicMock(side_effect=AssertionError("no network")))
    assert players.download_players(path=path)["pfr_id"].tolist() == ["A"]


def test_download_falls_back_to_a_stale_cache_when_offline(tmp_path, monkeypatch):
    path = tmp_path / "players.csv"
    pd.DataFrame([{"pfr_id": "A", "espn_id": "1"}]).to_csv(path, index=False)
    old = time.time() - 60 * 86400
    os.utime(path, (old, old))
    monkeypatch.setattr(players.requests, "get", MagicMock(side_effect=requests.ConnectionError("offline")))
    assert players.download_players(path=path)["pfr_id"].tolist() == ["A"]


# --- pricing players in real trades ---------------------------------------

@pytest.fixture
def stats_df():
    # Real stats-cache shape: espn_id filled, age empty (the ESPN scrape never filled it).
    return pd.DataFrame([
        {"player_name": "Star Receiver", "espn_id": 100, "position": "WR", "season": 2019, "age": np.nan, "games": 16},
        {"player_name": "Star Receiver", "espn_id": 100, "position": "WR", "season": 2020, "age": np.nan, "games": 16},
        {"player_name": "Star Receiver", "espn_id": 100, "position": "WR", "season": 2022, "age": np.nan, "games": 16},
    ])


@pytest.fixture
def model():
    m = MagicMock()
    m.value_report.return_value = {"current_jj_value": 1234.0}
    return m


def _trade(**player):
    base = {"trade_id": 7, "season": 2021, "trade_date": "2021-03-18", "gave": "TMA", "received": "TMB",
            "pick_season": np.nan, "pick_round": np.nan, "pick_number": np.nan, "conditional": 0,
            "pfr_id": None, "pfr_name": None}
    pick = {**base, "gave": "TMB", "received": "TMA", "pick_season": 2021, "pick_round": 1, "pick_number": 32}
    return pd.DataFrame([{**base, **player}, pick])


def test_player_priced_by_id_with_age_from_birth_date(stats_df, model, directory):
    priced = price_trade_assets(_trade(pfr_id="StarRe00", pfr_name="Star Receiver"), stats_df, model, {}, directory)
    player = priced[priced["asset_kind"] == "player"].iloc[0]
    assert player["value"] == pytest.approx(1234.0)
    assert player["position"] == "WR"
    assert player["age"] == pytest.approx(27.05, abs=0.01)     # born 1994-03-01, traded 2021-03-18
    assert player["unpriced_reason"] is None
    # Valued as of the trade: only stats up to the trade's season (2022 is ignored by the anchor).
    args, kwargs = model.value_report.call_args
    assert args[0] == "Star Receiver" and kwargs["current_year"] == 2021


def test_player_found_by_name_still_gets_a_birth_date(stats_df, model, directory):
    priced = price_trade_assets(_trade(pfr_id=None, pfr_name="Star Receiver"), stats_df, model, {}, directory)
    player = priced[priced["asset_kind"] == "player"].iloc[0]
    assert player["age"] == pytest.approx(27.05, abs=0.01)


def test_unpriceable_players_say_why(stats_df, model, directory):
    no_stats = price_trade_assets(_trade(pfr_id="OldGu00", pfr_name="Old Guard"), stats_df, model, {}, directory)
    assert no_stats.loc[no_stats["asset_kind"] == "player", "unpriced_reason"].iloc[0] == NO_STATS
    nameless = price_trade_assets(_trade(), stats_df, model, {}, directory)
    assert nameless.loc[nameless["asset_kind"] == "player", "unpriced_reason"].iloc[0] == NO_NAME
    model.value_report.assert_not_called()


def test_pick_only_trades_never_load_the_directory(stats_df, model, monkeypatch):
    import GM_IQ.systems.trades as trades
    monkeypatch.setattr(trades, "load_player_directory", MagicMock(side_effect=AssertionError("not needed")))
    picks = _trade().iloc[[1]]
    priced = price_trade_assets(picks, stats_df, model, {})
    assert priced["value"].notna().all()


def test_gm_trades_now_counts_players(stats_df, model, directory):
    from Draft_IQ.systems.draft_value import get_pick_value
    tenures = pd.DataFrame([{"gm_id": "gm-a", "team": "TMA", "start_season": 2021, "end_season": 2021,
                             "decision_weight": 1.0}])
    from Market_IQ.systems.trade_grades import market_price
    no_contracts = pd.DataFrame(columns=["player_name", "team", "position", "signed_year", "cap_pct"])
    out = gm_trades(tenures, _trade(pfr_id="StarRe00", pfr_name="Star Receiver"), stats_df, model, {}, directory,
                    history_df=no_contracts)
    # TMA gave the player (model worth 1234, 27.05 on the trade date) and got the #32 pick.
    # Phase 15.2: the player counts at his market price in picks, not the model's raw points.
    assert out.iloc[0]["net_value"] == pytest.approx(get_pick_value(32) - market_price(1234.0, 27.05, "WR"))
