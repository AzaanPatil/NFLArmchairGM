"""
Fantasy Rankings & Projections — Fantasy_IQ/systems/rankings.py

Two entry points over Player_IQ/data/raw/all_stats.csv:
  season_rankings()        — how players actually scored in a real season
  next_season_projection() — a simple heuristic projection forward

Scope is QB/RB/WR/TE only — see Fantasy_IQ/systems/scoring.py's
docstring and the Phase 11 plan for why K/DST aren't covered (the
underlying stats scrape never collected kicking or team-defense data).

next_season_projection() is a transparent heuristic, not a trained
model: recency-weighted points-per-game from a player's last 1-2
seasons.

We do NOT apply an age-curve trend adjustment here, despite
Player_IQ.systems.age_curves.production_factor existing for exactly
that purpose elsewhere in this codebase (PlayerValueModel takes age as
an explicit caller-supplied argument for the same reason) --
Player_IQ/data/raw/all_stats.csv's `age` column is NaN for every row
in the dataset (confirmed directly, not assumed: 9939/9939 rows).
PlayerSeason.age was apparently never actually populated by the ESPN
scraper. Fixing that is a Player_IQ scraper change, out of scope here
-- so this projects on recency-weighted trailing production alone.

Usage:
    from Fantasy_IQ.systems.rankings import season_rankings, next_season_projection
    ranked = season_rankings(stats_df, season=2023, scoring="ppr", position="WR")
    proj = next_season_projection(stats_df, scoring="ppr", position="RB")
"""

from __future__ import annotations

import pandas as pd

from Fantasy_IQ.systems.scoring import Scoring, compute_fantasy_points

FANTASY_POSITIONS = ("QB", "RB", "WR", "TE")

_ASSUMED_GAMES = 16.5
_RECENCY_WEIGHTS = (0.65, 0.35)  # most-recent season, season before that


def _with_fantasy_points(df: pd.DataFrame, scoring: Scoring) -> pd.DataFrame:
    out = df.copy()
    out["fantasy_points"] = out.apply(lambda row: compute_fantasy_points(row, scoring), axis=1)
    out["points_per_game"] = (out["fantasy_points"] / out["games"].replace(0, pd.NA)).round(2)
    return out


def season_rankings(
    stats_df: pd.DataFrame,
    season: int,
    scoring: Scoring,
    position: str | None = None,
) -> pd.DataFrame:
    """One row per player for a real season: fantasy_points, points_per_game, rank, position_rank."""
    df = stats_df[(stats_df["season"] == season) & (stats_df["position"].isin(FANTASY_POSITIONS))]
    if position:
        df = df[df["position"] == position.upper()]
    if df.empty:
        return df.assign(fantasy_points=[], points_per_game=[], rank=[], position_rank=[])

    df = _with_fantasy_points(df, scoring)
    df = df.sort_values("fantasy_points", ascending=False).reset_index(drop=True)
    df["rank"] = df.index + 1
    df["position_rank"] = df.groupby("position")["fantasy_points"].rank(ascending=False, method="min").astype(int)

    cols = [
        "rank", "position_rank", "player_name", "team", "position", "season",
        "age", "games", "fantasy_points", "points_per_game",
    ]
    return df[cols]


def next_season_projection(
    stats_df: pd.DataFrame,
    scoring: Scoring,
    position: str | None = None,
) -> pd.DataFrame:
    """One row per player still active as of the dataset's most recent season, projecting the next one."""
    df = stats_df[stats_df["position"].isin(FANTASY_POSITIONS)].copy()
    if position:
        df = df[df["position"] == position.upper()]
    if df.empty:
        return df.assign(
            projected_points=[], projected_ppg=[], basis_seasons=[],
        )

    df = _with_fantasy_points(df, scoring)
    latest_season = int(stats_df["season"].max())

    rows = []
    for espn_id, group in df.groupby("espn_id"):
        recent = group.sort_values("season", ascending=False)
        if int(recent.iloc[0]["season"]) < latest_season - 1:
            continue  # not active recently enough to project forward

        seasons_used = recent.head(2)
        ppgs = seasons_used["points_per_game"].fillna(0).tolist()
        weights = _RECENCY_WEIGHTS[: len(ppgs)]
        weight_total = sum(weights)
        trailing_ppg = sum(p * w for p, w in zip(ppgs, weights)) / weight_total

        latest = recent.iloc[0]
        projected_ppg = round(trailing_ppg, 2)
        projected_points = round(projected_ppg * _ASSUMED_GAMES, 2)

        rows.append({
            "player_name": latest["player_name"],
            "team": latest["team"],
            "position": latest["position"],
            "basis_seasons": seasons_used["season"].tolist(),
            "projected_points": projected_points,
            "projected_ppg": projected_ppg,
        })

    out = pd.DataFrame(rows).sort_values("projected_points", ascending=False).reset_index(drop=True)
    out["rank"] = out.index + 1
    out["position_rank"] = out.groupby("position")["projected_points"].rank(ascending=False, method="min").astype(int)
    cols = [
        "rank", "position_rank", "player_name", "team", "position",
        "basis_seasons", "projected_points", "projected_ppg",
    ]
    return out[cols]
