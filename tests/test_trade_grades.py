"""
Phase 15.2: "Who Won the Trade?" grades (Market_IQ.systems.trade_grades)
and the redraft ranks they use for hindsight (Draft_IQ class_quality).

Fixture tests pin the rules; one real-data test checks trades with a clear
public verdict (it reads the real caches, about 10 s).
"""

from datetime import date

import numpy as np
import pandas as pd
import pytest

import Market_IQ.systems.trade_grades as tg
from Draft_IQ.systems.class_quality import redraft_ranks
from Draft_IQ.systems.draft_value import get_pick_value


# --- grades and prices -------------------------------------------------------

def test_grade_bands_are_symmetric_and_even_is_b():
    assert tg.grade_for(0) == "B"
    assert tg.grade_for(149) == "B" and tg.grade_for(-149) == "B"
    assert (tg.grade_for(150), tg.grade_for(-150)) == ("B+", "B-")
    assert (tg.grade_for(350), tg.grade_for(-350)) == ("A-", "C")
    assert (tg.grade_for(700), tg.grade_for(-700)) == ("A", "D")
    assert (tg.grade_for(5000), tg.grade_for(-5000)) == ("A+", "F")
    assert tg.grade_for(None) is None and tg.grade_for(float("nan")) is None


def test_market_price_rises_with_worth_falls_past_prime_and_is_capped():
    assert tg.market_price(1500, 27, "WR") > tg.market_price(1000, 27, "WR") > tg.market_price(500, 27, "WR")
    # Prime is the position's peak age + 1: WR 27, QB 31.
    assert tg.market_price(1500, 27, "WR") > tg.market_price(1500, 30, "WR") > tg.market_price(1500, 33, "WR")
    assert tg.market_price(1500, 22, "WR") == tg.market_price(1500, 27, "WR")   # no youth premium
    assert tg.market_price(1500, 31, "QB") == tg.market_price(1500, 25, "QB")   # a 31-year-old QB is in his prime
    assert tg.market_price(1500, 33, "QB") > tg.market_price(1500, 33, "WR")
    assert tg.market_price(1500, 50, "WR") == tg.market_price(1500, 40, "WR")   # capped years past prime
    assert tg.market_price(1500, None, "WR") == tg.market_price(1500, 20, "WR")
    assert tg.market_price(10_000, 27, "QB") == tg.MARKET_PRICE_CAP


def test_a_bad_contract_is_a_liability():
    # Osweiler-like: paid ~1,824 a year on the model's scale, worth ~368, 3 years left -> 2 years count.
    assert tg.liability(1824.0, 368.0, 3) == pytest.approx(tg.LIABILITY_RATE * (1824.0 - 368.0) * 2)
    assert tg.liability(1824.0, 368.0, 1) == pytest.approx(tg.LIABILITY_RATE * (1824.0 - 368.0))
    assert tg.liability(300.0, 900.0, 3) == 0.0          # underpaid: no liability
    assert tg.liability(None, 900.0, 3) == 0.0           # no contract on file
    assert tg.contract_years_left(pd.Series({"signed_year": 2016, "years": 4}), 2017) == 3
    assert tg.contract_years_left(None, 2017) is None


def _pick(**kw):
    base = {"trade_id": 1, "season": 2018, "trade_date": "2018-09-01", "gave": "CHI", "received": "OAK",
            "pick_season": 2019, "pick_round": 1, "pick_number": 24, "pfr_name": None, "asset_kind": "pick"}
    return pd.Series({**base, **kw})


def test_future_picks_are_round_estimates_at_the_time():
    future = _pick()                                     # 2019 pick traded in Sept 2018: slot unknown then
    assert tg._pick_then(future) == (get_pick_value(16), tg.THEN_ROUND)
    known = _pick(trade_date="2019-04-25", season=2019)  # draft-day trade: the slot is known
    assert tg._pick_then(known) == (get_pick_value(24), tg.THEN_SLOT)


def test_a_pick_traded_away_again_is_found():
    rows = pd.DataFrame([
        {**_pick(trade_id=1, trade_date="2018-09-01"), "asset_kind": "pick"},                       # CHI -> OAK
        {**_pick(trade_id=2, trade_date="2019-04-25", season=2019, gave="OAK", received="NYG"), "asset_kind": "pick"},
    ])
    flips = tg._pick_flips(rows)
    later = flips[(2019, 24, "OAK", 1)]
    assert later.trade_id == 2
    assert (2019, 24, "NYG", 2) not in flips                                                      # NYG kept it


def test_duplicated_pick_numbers_are_fixed_from_the_draft():
    # nflverse wrote PHI's #16 and #19 to New Orleans both as #19
    trades = pd.DataFrame([
        {"trade_id": 1, "gave": "PHI", "received": "NO", "pick_season": 2022.0, "pick_round": 1.0,
         "pick_number": 19.0, "pfr_id": "DotsJa00"},
        {"trade_id": 1, "gave": "PHI", "received": "NO", "pick_season": 2022.0, "pick_round": 1.0,
         "pick_number": 19.0, "pfr_id": "PennTr00"},
        {"trade_id": 1, "gave": "NO", "received": "PHI", "pick_season": 2022.0, "pick_round": 1.0,
         "pick_number": 18.0, "pfr_id": "BurkTr00"},
    ])
    draft = pd.DataFrame([{"season": 2022, "round": 1, "pick": 16, "pfr_player_id": "DotsJa00"},
                          {"season": 2022, "round": 1, "pick": 19, "pfr_player_id": "PennTr00"}])
    fixed = tg.fix_pick_numbers(trades, draft)
    assert fixed["pick_number"].tolist() == [16.0, 19.0, 18.0]
    assert trades["pick_number"].tolist() == [19.0, 19.0, 18.0]      # input untouched


def test_team_share_splits_multi_team_seasons():
    assert tg._team_share("PIT", "PIT") == 1.0
    assert tg._team_share("MIA/PIT", "PIT") == 0.5
    assert tg._team_share("LAR", tg.canonical_franchise_id("LA")) == 1.0   # ESPN vs nflverse codes
    assert tg._team_share("NYJ", "PIT") == 0.0


# --- contracts -----------------------------------------------------------------

def _inputs(history):
    return tg.GradeInputs(stats_df=pd.DataFrame(), model=None, benchmarks={"QB": {"top5_avg": 55.0}},
                          directory=None, draft_df=pd.DataFrame(), history_df=history,
                          last_stats_season=2025, cap_now=300.0)


def test_contract_lookup_skips_the_new_teams_extension():
    history = pd.DataFrame([
        {"player_name": "Khalil Mack", "team": "Raiders", "position": "ED", "signed_year": 2014, "cap_pct": 3.0},
        {"player_name": "Khalil Mack", "team": "Bears", "position": "ED", "signed_year": 2018, "cap_pct": 13.2},
    ])
    contracts = tg._Contracts(_inputs(history))
    # Traded by Oakland in 2018: the Bears' 2018 extension came after the trade.
    assert int(contracts.latest(["Khalil Mack"], "LB", 2018, team="OAK")["signed_year"]) == 2014
    # Looking back from 2019 (hindsight), the extension counts.
    assert int(contracts.latest(["Khalil Mack"], "LB", 2019)["signed_year"]) == 2018
    assert contracts.latest(["Nobody"], "QB", 2018) is None


def test_unvalued_players_are_depth_players_or_block_the_grade():
    history = pd.DataFrame([
        {"player_name": "Backup Guard", "team": "Bears", "position": "G", "signed_year": 2019, "cap_pct": 0.8},
        {"player_name": "Star Tackle", "team": "Bears", "position": "LT", "signed_year": 2019, "cap_pct": 9.0},
    ])
    contracts = tg._Contracts(_inputs(history))
    row = lambda name: pd.Series({"season": 2020, "gave": "CHI", "pfr_name": name, "stats_name": None,
                                  "position": None, "value": np.nan, "age": np.nan})
    vet = {"draft_year": "2012", "draft_round": "1", "position": "G"}
    assert tg._player_then(row("Backup Guard"), vet, contracts)["then_basis"] == tg.THEN_DEPTH
    assert tg._player_then(row("Star Tackle"), {**vet, "position": "T"}, contracts)["value_then"] is None
    late_rookie = {"draft_year": "2019", "draft_round": "6", "position": "C"}
    assert tg._player_then(row("Rookie Center"), late_rookie, contracts)["value_then"] == 0.0
    early_rookie = {"draft_year": "2019", "draft_round": "1", "position": "T"}
    assert tg._player_then(row("Rookie Tackle"), early_rookie, contracts)["value_then"] is None


# --- grading sides ---------------------------------------------------------------

def _asset(team_from, team_to, then, now, label, kind="pick", basis=tg.THEN_SLOT, trade_id=9):
    return {"trade_id": trade_id, "season": 2020, "trade_date": "2020-03-01", "gave": team_from,
            "received": team_to, "label": label, "asset_kind": kind, "value_then": then, "value_now": now,
            "then_basis": basis, "now_basis": tg.NOW_REDRAFT}


def test_sides_net_and_grades_for_both_views():
    assets = pd.DataFrame([_asset("AAA", "BBB", 1000, 200, "2020 1st (#16)"),
                           _asset("BBB", "AAA", 300, 1500, "2020 2nd (#50)")])
    sides = tg.grade_sides(assets).set_index("team")
    assert sides.loc["BBB", "net_then"] == 700 and sides.loc["BBB", "grade_then"] == "A"
    assert sides.loc["AAA", "grade_then"] == "D"
    assert sides.loc["AAA", "net_now"] == 1300 and sides.loc["AAA", "grade_now"] == "A+"
    assert tg.verdict(sides.reset_index(), "then") == "BBB won"
    assert tg.verdict(sides.reset_index(), "now") == "AAA won"


def test_small_and_unvalued_trades_are_not_graded():
    small = pd.DataFrame([_asset("AAA", "BBB", 30, 30, "2020 6th"), _asset("BBB", "AAA", 20, 20, "2020 7th")])
    s = tg.grade_sides(small)
    assert s["grade_then"].isna().all() and tg.verdict(s) == "Too small to grade"

    blocked = pd.DataFrame([_asset("AAA", "BBB", 1000, 1000, "2020 1st (#16)"),
                            _asset("BBB", "AAA", None, None, "Star Tackle", kind="player", basis=None)])
    s = tg.grade_sides(blocked)
    assert s["grade_then"].isna().all() and tg.verdict(s) == "Not graded yet"
    assert s["not_graded_reason"].iloc[0] == "We can't value Star Tackle yet"


# --- redraft ranks -----------------------------------------------------------------

def test_redraft_ranks_reorder_a_class_by_what_players_became():
    draft = pd.DataFrame([
        {"season": 2017, "pick": 1, "round": 1, "pfr_player_name": "Bust", "position": "QB", "w_av": 5, "allpro": 0,
         "probowls": 0, "hof": False, "to": 2019},
        {"season": 2017, "pick": 10, "round": 1, "pfr_player_name": "Star", "position": "QB", "w_av": 100, "allpro": 2,
         "probowls": 5, "hof": False, "to": 2025},
        {"season": 2017, "pick": 250, "round": 7, "pfr_player_name": "Gem", "position": "TE", "w_av": 60, "allpro": 0,
         "probowls": 1, "hof": False, "to": 2025},
    ])
    ranks = redraft_ranks(draft, 2017).set_index("player_name")
    assert ranks.loc["Star", "redraft_slot"] == 1
    assert ranks.loc["Gem", "redraft_slot"] == 2          # comp picks past #224 are kept
    assert ranks.loc["Bust", "redraft_slot"] == 3
    assert set(ranks["status"]) == {"FINAL"}
    assert redraft_ranks(draft, 1999).empty


# --- real data -------------------------------------------------------------------------

@pytest.fixture(scope="module")
def graded():
    from Market_IQ.data_scraping.scrape_trades import load_trades
    trades = load_trades()
    # RG3, Russell Wilson, Deshaun Watson, Osweiler, Bryce Young
    picked = trades[trades["trade_id"].isin([503, 1630, 1639, 1192, 1724])]
    inputs = tg.load_grade_inputs()
    assets, sides = tg.grade_trades(picked, inputs)
    return assets, sides, tg.team_outcomes(assets, inputs)


@pytest.mark.parametrize("trade_id, view, expected", [
    (503, "now", "STL won"),     # RG3: the Rams' haul
    (1630, "now", "SEA won"),    # Russell Wilson to Denver
    (1639, "now", "HOU won"),    # Deshaun Watson to Cleveland
    (1192, "now", "CLE won"),    # Houston gave Cleveland a 2nd-round pick to take Brock Osweiler's contract
])
def test_real_trades_match_their_public_verdicts(graded, trade_id, view, expected):
    _, sides, _ = graded
    assert tg.verdict(sides[sides["trade_id"] == trade_id], view) == expected


def test_one_team_can_win_on_value_while_both_get_their_qb(graded):
    # Carolina gave Chicago a haul for #1 (Bryce Young), and Chicago used the
    # Panthers' 2024 1st on Caleb Williams: a lopsided trade on value, but
    # both teams got their starting QB out of it.
    _, sides, outcomes = graded
    bryce = sides[sides["trade_id"] == 1724]
    assert tg.verdict(bryce, "now") == "CHI won"
    got = outcomes[outcomes["trade_id"] == 1724].set_index("team")
    assert tg.outcome_summary(outcomes[outcomes["trade_id"] == 1724]) == "Both teams got their starting QB"
    assert got.loc["CAR", "outcome_player"] == "Bryce Young"
    assert got.loc["CHI", "outcome_player"] == "Caleb Williams"


def test_a_short_stint_is_not_getting_your_guy(graded):
    # Russell Wilson started two seasons in Denver, then was released.
    _, _, outcomes = graded
    wilson = outcomes[outcomes["trade_id"] == 1630].set_index("team")
    assert wilson.loc["DEN", "got_their_guy"] == False  # noqa: E712
    assert "Russell Wilson" in wilson.loc["DEN", "outcome"]
    assert wilson.loc["SEA", "got_their_guy"] == True  # noqa: E712
    assert tg.outcome_summary(outcomes[outcomes["trade_id"] == 1630]) == "SEA got their guy"


def test_outcome_summary_wording():
    def o(*rows):
        return pd.DataFrame(rows, columns=["team", "got_their_guy", "outcome_qb"])
    assert tg.outcome_summary(o(("CAR", True, True), ("CHI", True, True))) == "Both teams got their starting QB"
    assert tg.outcome_summary(o(("CAR", True, True), ("CHI", True, False))) == "Both teams got their guy"
    assert tg.outcome_summary(o(("CAR", True, False), ("CHI", False, False))) == "CAR got their guy"
    assert tg.outcome_summary(o(("CAR", None, False), ("CHI", False, False))) is None
