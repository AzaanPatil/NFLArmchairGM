"""
pickem/scoring.py — how a pick scores (Phase 13.2). Pure Python, no Django.

Rules (decided by the user, 2026-12-07):
- Right winner: 10 points and a win on your record.
- Score bonus, Option B "tiers": exact score 10, off by 3 or less
  combined 7, 7 or less 5, 14 or less 2, more than that 0. It never
  takes points away, so adding a score guess can't hurt you.
- Wrong winner: a loss, and everything is void: no points, no bonus.
- A tied game is a push: no win or loss, but 5 points for having
  picked it, so it still beats not picking (changed by the user,
  2026-12-07: ties are rare and shouldn't hurt like a miss). There's
  no score bonus, since a score guess can't be a tie.
- Playoff games count the same on your record but are worth 1.5x
  points, bonus included, through the Super Bowl.
"""

from __future__ import annotations

WINNER_POINTS = 10
TIE_POINTS = 5
PLAYOFF_MULTIPLIER = 1.5
# (largest combined miss, bonus). Combined miss = |home guess - home score| + |away guess - away score|.
SCORE_BONUS_TIERS = [(0, 10), (3, 7), (7, 5), (14, 2)]

WIN, LOSS, PUSH = "win", "loss", "push"


def combined_miss(guess_home: int, guess_away: int, home_score: int, away_score: int) -> int:
    return abs(guess_home - home_score) + abs(guess_away - away_score)


def score_bonus(miss: int) -> int:
    for limit, bonus in SCORE_BONUS_TIERS:
        if miss <= limit:
            return bonus
    return 0


def score_pick(picked_team: str, home_team: str, away_team: str, home_score: int, away_score: int,
               guess_home: int | None = None, guess_away: int | None = None, playoff: bool = False) -> dict:
    """Score one pick on a final game. Returns result, winner points, bonus and total points."""
    if home_score == away_score:
        result = PUSH
    else:
        winner = home_team if home_score > away_score else away_team
        result = WIN if picked_team == winner else LOSS

    base = bonus = 0
    miss = None
    if guess_home is not None and guess_away is not None:
        miss = combined_miss(guess_home, guess_away, home_score, away_score)
    if result == WIN:
        base = WINNER_POINTS
        bonus = score_bonus(miss) if miss is not None else 0
    elif result == PUSH:
        base = TIE_POINTS

    multiplier = PLAYOFF_MULTIPLIER if playoff else 1.0
    return {
        "result": result,
        "miss": miss,
        "winner_points": base * multiplier,
        "bonus": bonus * multiplier,
        "points": (base + bonus) * multiplier,
    }
