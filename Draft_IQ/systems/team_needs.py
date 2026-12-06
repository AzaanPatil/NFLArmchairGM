"""
Draft needs — Draft_IQ/systems/team_needs.py  (Phase 12.3)

How badly each real team needs to draft each position group, for the
mock draft's AI teams and the needs panel.

Why this isn't rosters/depth_chart.py's weakness_score: that score is
built for Armchair GM ("what did your cuts break?"). On real offseason
rosters (~90 players) its depth signal never fires and its average-value
signal rarely does, so in practice only the aging flag moved it. Measured
2026-12-06 across all 32 teams: scores were only ever 0, 12, 15 or 30.
Draft needs instead hinge on how good your STARTERS are compared with
the rest of the league.

Need score (0-100, higher = bigger need) for each team and position group:
  70%  starter quality: the team's starters' average player value
       (Player_IQ value model, the same numbers the depth chart uses),
       ranked against the other 31 teams. Worst in the league = full 70.
  15%  aging: the share of starters 3+ years past their position's peak age
  15%  expiring: the share of starters in the final year of their contract

Positional importance (a QB need outweighs a RB need) is deliberately NOT
in this score; the draft AI applies it separately (Phase 12.4), so this
stays a plain "how thin is this spot" number.
"""

from __future__ import annotations

import pandas as pd

from Player_IQ.systems.age_curves import peak_age_for

# Starters per position group in a typical base lineup.
STARTERS: dict[str, int] = {
    "QB": 1, "RB": 1, "WR": 3, "TE": 1, "OL": 5,
    "DL": 2, "EDGE": 2, "LB": 2, "CB": 3, "S": 2, "K/P": 2,
}

QUALITY_WEIGHT = 0.70
AGING_WEIGHT = 0.15
EXPIRING_WEIGHT = 0.15
AGING_YEARS_PAST_PEAK = 3        # same threshold as rosters/depth_chart.py


def _starters(group: pd.DataFrame, position: str) -> pd.DataFrame:
    return group.sort_values("value", ascending=False).head(STARTERS[position])


def compute_team_needs(players: pd.DataFrame) -> pd.DataFrame:
    """
    players: one row per rostered player with columns
      team, position_group, name, age, value ($M of model value), years_remaining.
    Returns one row per (team, position group in STARTERS) with need_score,
    need_rank (1 = that team's biggest need), starter_value, league_rank
    (1 = best starters in the league), and the starter / aging / expiring
    name lists plus readable notes.
    """
    teams = sorted(players["team"].unique())
    rows = []
    for team in teams:
        roster = players[players["team"] == team]
        for position, n_starters in STARTERS.items():
            starters = _starters(roster[roster["position_group"] == position], position)
            # A missing starter counts as zero value, so a thin spot reads as a need.
            starter_value = starters["value"].sum() / n_starters
            peak = peak_age_for(position)
            aging = starters[starters["age"].fillna(0) >= peak + AGING_YEARS_PAST_PEAK]["name"].tolist()
            expiring = starters[starters["years_remaining"].fillna(99) <= 1]["name"].tolist()
            rows.append({
                "team": team,
                "position_group": position,
                "starter_value": round(float(starter_value), 2),
                "starters": starters["name"].tolist(),
                "missing_starters": n_starters - len(starters),
                "aging": aging,
                "expiring": expiring,
                "aging_share": len(aging) / n_starters,
                "expiring_share": len(expiring) / n_starters,
            })

    needs = pd.DataFrame(rows)
    n_teams = len(teams)
    needs["league_rank"] = (needs.groupby("position_group")["starter_value"]
                            .rank(ascending=False, method="min").astype(int))
    quality_need = (needs["league_rank"] - 1) / max(n_teams - 1, 1)
    needs["need_score"] = (100 * (QUALITY_WEIGHT * quality_need
                                  + AGING_WEIGHT * needs["aging_share"]
                                  + EXPIRING_WEIGHT * needs["expiring_share"])).round(1)
    needs["need_rank"] = (needs.groupby("team")["need_score"]
                          .rank(ascending=False, method="first").astype(int))
    needs["notes"] = [_notes(r, n_teams) for r in needs.itertuples()]
    return needs.sort_values(["team", "need_rank"]).reset_index(drop=True)


def _notes(r, n_teams: int) -> list[str]:
    notes = [f"Starters rank {r.league_rank} of {n_teams} in value."]
    if r.missing_starters:
        notes.append(f"Only {STARTERS[r.position_group] - r.missing_starters} of "
                     f"{STARTERS[r.position_group]} starting spots filled.")
    if r.aging:
        notes.append(f"Past peak age: {', '.join(r.aging)}.")
    if r.expiring:
        notes.append(f"Contract ending: {', '.join(r.expiring)}.")
    return notes
