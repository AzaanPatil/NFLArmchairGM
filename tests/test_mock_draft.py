"""Tests for Draft_IQ.systems.mock_draft (Phase 12.4) — synthetic boards, no network."""

import pandas as pd
import pytest

from Draft_IQ.systems import mock_draft as md
from Draft_IQ.systems.draft_value import get_pick_value

NEUTRAL = {p: 1.0 for p in md.POSITION_FACTORS}


def _board(positions):
    """positions[i] is the position group of the prospect ranked i+1."""
    return pd.DataFrame([{"espn_id": str(i + 1), "name": f"P{i + 1}", "position_group": pos,
                          "overall_rank": i + 1} for i, pos in enumerate(positions)])


def _order(teams, rounds=1):
    n = len(teams)
    return pd.DataFrame([{"overall": (r - 1) * n + i + 1, "round": r, "pick_in_round": i + 1,
                          "current_team": t} for r in range(1, rounds + 1) for i, t in enumerate(teams)])


def _draft(board, order, needs=None, **kw):
    kw.setdefault("chaos", 0.0)
    kw.setdefault("position_factors", NEUTRAL)
    return md.MockDraft(board, order, needs, **kw)


# --- AI picking ---------------------------------------------------------------

def test_no_needs_no_chaos_follows_the_board():
    d = _draft(_board(["QB", "WR", "CB", "OL", "TE"]), _order(["A", "B", "C"]))
    d.sim_to_end()
    assert [p.rank for p in d.picks] == [1, 2, 3]


def test_maximum_need_beats_a_slightly_better_player_but_not_a_much_better_one():
    needs = {"A": {"TE": 100.0}}
    # ln(2/1) = 0.69 > 0.35 need bonus: a TE ranked 2nd loses to the #1 player...
    d = _draft(_board(["QB", "TE"]), _order(["A"]), needs)
    assert d.make_pick().position_group == "QB"
    # ...but a TE ranked 11th beats the #10 player (ln(11/10) = 0.10 < 0.35).
    board = _board(["QB"] * 9 + ["WR", "TE"])
    # Nine DIFFERENT teams first: one team picking nine times would see its own
    # QB need decay after its first QB (intended) and leave QBs on the board.
    d = _draft(board, _order([f"X{i}" for i in range(9)] + ["A"]), needs)
    d.sim_to_end()
    assert d.picks[-1].team == "A" and d.picks[-1].position_group == "TE"


def test_reach_limit_blocks_far_lower_ranked_players():
    needs = {"A": {"K/P": 100.0}}
    board = _board(["QB"] * 20 + ["K/P"])         # kicker ranked 21st; limit at pick 1 is 11.5
    d = _draft(board, _order(["A"]), needs, need_weight=10.0)   # absurd need weight
    assert d.make_pick().position_group == "QB"


def test_position_factor_pushes_a_position_down():
    d = _draft(_board(["TE", "WR"]), _order(["A"]), position_factors={**NEUTRAL, "TE": 2.5})
    assert d.make_pick().position_group == "WR"


def test_drafting_a_position_lowers_that_need_and_steers_the_next_pick():
    needs = {"A": {"QB": 100.0}}
    # QB ranked 2 vs WR ranked 3: neutral board value favors the QB by ln(3/2) = 0.41.
    d = _draft(_board(["QB", "QB", "WR"]), _order(["A"], rounds=2), needs)
    assert d.make_pick().position_group == "QB"
    assert d.need("A", "QB") == pytest.approx(30.0)            # 100 x 0.3 (single-starter position)
    # A second QB now carries a -0.14 need penalty: still less than 0.41, so the
    # QB stays ahead here. Push need weight up to show the penalty steering the pick.
    d2 = _draft(_board(["QB", "QB", "WR"]), _order(["A"], rounds=2), needs, need_weight=2.0)
    d2.make_pick()
    assert d2.make_pick().position_group == "WR"


def test_unranked_prospects_go_after_every_ranked_one():
    board = pd.DataFrame([
        {"espn_id": "u", "name": "Unranked", "position_group": "QB", "overall_rank": None},
        {"espn_id": "r", "name": "Ranked", "position_group": "QB", "overall_rank": 3},
    ])
    d = _draft(board, _order(["A"]))
    assert d.available().index.tolist() == ["r", "u"]
    assert d.board.loc["u", "overall_rank"] == 4


def test_same_seed_same_draft_different_seed_differs():
    board, order = _board(["QB", "WR", "CB", "OL", "TE", "S", "LB", "DL"] * 4), _order(list("ABCDEFGH") * 2)
    runs = []
    for seed in (1, 1, 2):
        d = md.MockDraft(board, order, chaos=1.0, seed=seed)
        d.sim_to_end()
        runs.append([p.espn_id for p in d.picks])
    assert runs[0] == runs[1]
    assert runs[0] != runs[2]


# --- user turns -------------------------------------------------------------------

def test_advance_stops_on_user_turn_and_validates_picks():
    d = _draft(_board(["QB", "WR", "CB", "OL"]), _order(["A", "ME", "B"]), user_teams={"ME"})
    made = d.advance()
    assert [p.team for p in made] == ["A"] and d.is_user_turn
    with pytest.raises(ValueError):
        d.make_pick("1")                      # already taken by A
    pick = d.make_pick("4")
    assert pick.by_user and pick.team == "ME" and pick.rank == 4
    d.advance()
    assert d.is_complete
    with pytest.raises(ValueError):
        d.make_pick()


# --- trades -----------------------------------------------------------------------

def test_trade_accepted_with_premium_moves_picks():
    d = _draft(_board(["QB"] * 40), _order(list("ABCDEFGHIJKLMNOPQRSTUVWXYZ") + ["ME"] * 6), user_teams={"ME"})
    # ME gives picks 27 + 28 (680 + 660 = 1340) for B's pick 2 (2600)? Not enough:
    t = d.propose_trade("ME", "B", give=[27, 28], receive=[2])
    assert not t.accepted and "declines" in t.reason
    # Pick 12 (1200) for picks 27 + 28 (1340): B gets 1340 >= 1200 x 1.05 = 1260.
    t = d.propose_trade("ME", "L", give=[27, 28], receive=[12])
    assert t.accepted
    assert d._slot(12)["team"] == "ME" and d._slot(27)["team"] == "L"
    assert d.events[-1]["type"] == "trade"


def test_future_picks_count_at_next_round_middle():
    assert md.future_pick_value(1) == get_pick_value(48)
    d = _draft(_board(["QB"] * 40), _order(["A", "ME"]), user_teams={"ME"})
    t = d.propose_trade("ME", "A", give=[2], give_future=[1], receive=[1])
    # A receives 2600 + 420 = 3020 for 3000: below the 5% premium (3150).
    assert not t.accepted
    t = d.propose_trade("ME", "A", give=[2], give_future=[1, 2], receive=[1])
    # + future 2nd (pick 80 = 190) -> 3210 >= 3150.
    assert t.accepted
    assert sorted(d.future_picks["ME"].elements()) == [3, 4, 5, 6, 7]
    # A keeps its own 1st and 2nd and adds ME's: two of each.
    assert sorted(d.future_picks["A"].elements()) == [1, 1, 2, 2, 3, 4, 5, 6, 7]


def test_a_team_can_hold_and_trade_two_future_firsts():
    d = _draft(_board(["QB"] * 40), _order(["A", "B", "ME"]), user_teams={"ME"})
    # ME's pick 3 (2200) for A's future 1st (420): A happily accepts.
    assert d.propose_trade("ME", "A", give=[3], receive_future=[1]).accepted
    assert d.future_picks["ME"][1] == 2 and d.future_picks["A"][1] == 0
    # Both 1sts can go back out in one deal; a third can't.
    assert "doesn't own" in d.propose_trade("ME", "B", give_future=[1, 1, 1], receive=[2]).reason
    t = d.propose_trade("ME", "B", give_future=[1, 1, 2, 3], receive_future=[1])
    assert t.accepted and d.future_picks["ME"][1] == 1 and d.future_picks["B"][1] == 2


def test_trade_validation():
    d = _draft(_board(["QB"] * 10), _order(["A", "B", "ME"]), user_teams={"ME"})
    assert "doesn't hold" in d.propose_trade("ME", "A", give=[2], receive=[1]).reason
    assert "isn't a user team" in d.propose_trade("A", "B", give=[1], receive=[2]).reason
    assert "at least one" in d.propose_trade("ME", "A", give=[3]).reason
    d.make_pick()                                   # pick 1 is used
    assert "doesn't hold" in d.propose_trade("ME", "A", give=[3], receive=[1]).reason


def test_events_replay_rebuilds_the_same_draft():
    board, order = _board(["QB", "WR", "CB", "OL", "TE", "S"] * 3), _order(["A", "ME", "B"], rounds=3)
    d = md.MockDraft(board, order, user_teams={"ME"}, chaos=0.8, seed=11)
    d.advance()
    d.propose_trade("ME", "B", give=[2, 5], receive=[3])
    d.make_pick(d.available().index[2])
    d.advance()
    while not d.is_complete:
        d.make_pick(d.available().index[0])
        d.advance()

    replay = md.MockDraft(board, order, user_teams={"ME"}, chaos=0.8, seed=11)
    replay.apply_events(d.events)
    assert [(p.overall, p.team, p.espn_id) for p in replay.picks] == [(p.overall, p.team, p.espn_id) for p in d.picks]


# --- grading -------------------------------------------------------------------

def _pick(overall, rank, need=50.0):
    return md.Pick(overall=overall, round=1, pick_in_round=overall, team="A", espn_id="x", name="X",
                   position_group="QB", rank=rank, by_user=True, need_at_pick=need)


@pytest.mark.parametrize("overall, rank, label", [
    (20, 5, "Steal"), (20, 16, "Good value"), (20, 20, "Fair"), (20, 30, "Reach"), (20, 60, "Big reach"),
])
def test_pick_labels(overall, rank, label):
    assert md.grade_pick(_pick(overall, rank))["label"] == label


def test_pick_reason_mentions_need():
    assert "fills a top need" in md.grade_pick(_pick(10, 10, need=90))["reason"]
    assert "not a need" in md.grade_pick(_pick(10, 10, need=10))["reason"]


@pytest.mark.parametrize("score, letter", [(0.5, "A+"), (0.2, "A-"), (0.05, "B"), (0.0, "B-"),
                                           (-0.1, "C"), (-0.3, "D"), (-1.0, "F")])
def test_letter_grade(score, letter):
    assert md.letter_grade(score) == letter


def test_trade_win_adds_to_the_grade():
    d = _draft(_board(["QB"] * 40), _order(["A"] * 31 + ["ME"]), user_teams={"ME"})
    before = d.grade("ME")["trade_bonus"]
    # Overpay on purpose: ME gives pick 32 + future 1st for... A's pick 31. ME loses value.
    assert d.propose_trade("ME", "A", give=[32], give_future=[1], receive=[31]).accepted
    after = d.grade("ME")
    assert before == 0 and after["trade_bonus"] < 0 and after["trade_net_jj"] < 0


# --- calibration + backtest scoring ---------------------------------------------------

def test_calibrate_position_factors():
    board = pd.DataFrame([{"espn_id": str(i), "position_group": pos, "overall_rank": i}
                          for i, pos in [(1, "QB"), (2, "TE"), (3, "QB"), (4, "TE")] + [(10 + i, "OL") for i in range(10)]])
    # QBs go exactly at rank; TEs go at double their rank; OL all go at rank.
    order = pd.DataFrame([{"overall": o, "espn_id": pid} for pid, o in
                          [("1", 1), ("2", 4), ("3", 3), ("4", 8)] + [(str(10 + i), 10 + i) for i in range(10)]])
    factors = md.calibrate_position_factors({2025: board}, {2025: order})
    assert factors["QB"] == pytest.approx(1.0)
    assert factors["TE"] == pytest.approx(2.0)
    assert factors["OL"] == pytest.approx(1.0)


def test_accuracy_vs_actual():
    board = _board(["QB", "WR", "CB"])
    actual = pd.DataFrame([{"overall": 1, "round": 1, "current_team": "A", "espn_id": "2"},
                           {"overall": 2, "round": 1, "current_team": "B", "espn_id": "1"},
                           {"overall": 3, "round": 1, "current_team": "C", "espn_id": "3"}])
    d = _draft(board, _order(["A", "B", "C"]))
    d.sim_to_end()                                 # picks 1, 2, 3 in board order
    m = md.accuracy_vs_actual(d.picks, actual, board)
    assert m["round1_exact_player"] == 1           # only pick 3 matches
    assert m["round1_players_in_real_round1"] == 3
    assert m["mean_abs_error"] == pytest.approx(2 / 3, abs=0.05)
    assert m["round1_position_match"] == pytest.approx(1 / 3, abs=0.01)
