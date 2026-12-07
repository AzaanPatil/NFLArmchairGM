"""Tests for pickem.scoring (Phase 13.2): the user's rules, Option B score bonus tiers."""

import pytest

from pickem.scoring import LOSS, PUSH, WIN, score_bonus, score_pick

# A 24-17 Panthers home win over the Saints.
FINAL = dict(home_team="CAR", away_team="NO", home_score=24, away_score=17)


@pytest.mark.parametrize("miss,bonus", [(0, 10), (1, 7), (3, 7), (4, 5), (7, 5), (8, 2), (14, 2), (15, 0), (30, 0)])
def test_option_b_tiers(miss, bonus):
    assert score_bonus(miss) == bonus


def test_right_winner_no_guess():
    s = score_pick("CAR", **FINAL)
    assert (s["result"], s["points"], s["bonus"], s["miss"]) == (WIN, 10, 0, None)


def test_right_winner_with_close_guess():
    s = score_pick("CAR", **FINAL, guess_home=27, guess_away=20)      # off by 3 + 3 = 6
    assert (s["result"], s["miss"], s["bonus"], s["points"]) == (WIN, 6, 5, 15)


def test_exact_score():
    assert score_pick("CAR", **FINAL, guess_home=24, guess_away=17)["points"] == 20


def test_a_wild_guess_never_costs_anything():
    # Off by 40 combined: no bonus, but the same 10 as not guessing at all.
    wild = score_pick("CAR", **FINAL, guess_home=50, guess_away=3)
    assert wild["bonus"] == 0 and wild["points"] == score_pick("CAR", **FINAL)["points"] == 10


def test_wrong_winner_voids_everything_even_a_close_score():
    s = score_pick("NO", **FINAL, guess_home=21, guess_away=24)       # miss 3 + 7 = 10, but wrong winner
    assert (s["result"], s["points"], s["bonus"]) == (LOSS, 0, 0)


def test_tie_is_a_push_worth_five_with_no_bonus():
    tie = dict(home_team="CAR", away_team="NO", home_score=20, away_score=20)
    s = score_pick("NO", **tie, guess_home=20, guess_away=21)            # a 1-point miss, but no bonus on a tie
    assert (s["result"], s["points"], s["bonus"]) == (PUSH, 5, 0)
    assert score_pick("CAR", **tie, playoff=True)["points"] == 7.5


def test_playoffs_are_worth_one_and_a_half_times():
    s = score_pick("CAR", **FINAL, guess_home=26, guess_away=17, playoff=True)   # miss 2 -> bonus 7
    assert (s["winner_points"], s["bonus"], s["points"]) == (15, 10.5, 25.5)
    assert score_pick("NO", **FINAL, playoff=True)["points"] == 0
