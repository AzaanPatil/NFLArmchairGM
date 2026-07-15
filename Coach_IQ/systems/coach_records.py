"""
Coach_IQ/systems/coach_records.py — coach identity, tenure stints, and
win/loss/playoff records, derived entirely from games.csv. No curation
anywhere in this module: every value here is arithmetic over real,
already-final game results.

Games with no score yet (future-scheduled, e.g. next season's slate
before it's played) are dropped before any of this runs — there's no
result to count, and their coach assignment can still change before
kickoff anyway.
"""

from __future__ import annotations

import re

import pandas as pd


def slugify_coach(name: str) -> str:
    """
    'Bill Belichick' -> 'bill-belichick'. THE canonical id-derivation
    function for this whole feature — both this module and
    Coach_IQ.systems.tree's curated coaching_trees.csv loader call this
    on a coach's name, so a name typed once in games.csv and once in
    the curated tree CSV always resolve to the same id without a
    second hand-assigned id (like GM_IQ's gm_id) to drift out of sync.
    """
    slug = re.sub(r"[^a-z0-9]+", "-", str(name).strip().lower())
    return slug.strip("-")


def _playable_games(games_df: pd.DataFrame) -> pd.DataFrame:
    """Drop future/unplayed games (no score yet) before any record math."""
    return games_df.dropna(subset=["home_score", "away_score"]).copy()


def long_games(games_df: pd.DataFrame) -> pd.DataFrame:
    """
    Reshapes games.csv's one-row-per-game/two-sides shape into one row
    per (coach's) team-side of a played game: game_id, season, week,
    game_type, team, coach, coach_id, won, is_tie.

    A mid-season coaching change shows up as a clean split at the exact
    week the new name starts appearing in the source data — no
    season-level assumption, unlike GM tenure's necessarily coarser
    season granularity.
    """
    df = _playable_games(games_df)
    margin = df["home_score"] - df["away_score"]

    away = pd.DataFrame({
        "game_id": df["game_id"], "season": df["season"], "week": df["week"],
        "game_type": df["game_type"], "team": df["away_team"], "coach": df["away_coach"],
        "won": margin < 0, "is_tie": margin == 0,
    })
    home = pd.DataFrame({
        "game_id": df["game_id"], "season": df["season"], "week": df["week"],
        "game_type": df["game_type"], "team": df["home_team"], "coach": df["home_coach"],
        "won": margin > 0, "is_tie": margin == 0,
    })
    long_df = pd.concat([away, home], ignore_index=True)
    long_df["coach_id"] = long_df["coach"].apply(slugify_coach)
    return long_df


def coach_stints(long_df: pd.DataFrame) -> pd.DataFrame:
    """
    One row per contiguous (coach, team) run: start_season, end_season,
    games_coached, wins, losses, ties. A gap in seasons, or the team
    switching to a different coach and back, starts a new stint rather
    than merging non-contiguous runs together.
    """
    rows = []
    for (coach_id, team), grp in long_df.groupby(["coach_id", "team"]):
        seasons = sorted(grp["season"].unique())
        # split into contiguous runs of seasons
        runs: list[list[int]] = []
        for s in seasons:
            if runs and s == runs[-1][-1] + 1:
                runs[-1].append(s)
            else:
                runs.append([s])
        for run in runs:
            run_games = grp[grp["season"].isin(run)]
            rows.append({
                "coach_id": coach_id,
                "coach": run_games["coach"].iloc[0],
                "team": team,
                "start_season": run[0],
                "end_season": run[-1],
                "games_coached": len(run_games),
                "wins": int((run_games["won"]).sum()),
                "losses": int((~run_games["won"] & ~run_games["is_tie"]).sum()),
                "ties": int(run_games["is_tie"].sum()),
            })
    return pd.DataFrame(rows)


def coach_career_records(long_df: pd.DataFrame) -> pd.DataFrame:
    """
    One row per coach_id, aggregated across their WHOLE career (every
    team pooled together — e.g. Belichick's Browns + Patriots + Raiders
    seasons all count): games_coached, wins, losses, ties, win_pct
    (= (W + 0.5*T) / games), playoff_wins/losses (game_type != REG),
    championships (game_type == 'SB' and won), first_season, last_season.
    """
    rows = []
    for coach_id, grp in long_df.groupby("coach_id"):
        wins = int(grp["won"].sum())
        ties = int(grp["is_tie"].sum())
        losses = int((~grp["won"] & ~grp["is_tie"]).sum())
        games = len(grp)

        playoffs = grp[grp["game_type"] != "REG"]
        playoff_wins = int(playoffs["won"].sum())
        playoff_losses = int((~playoffs["won"] & ~playoffs["is_tie"]).sum())
        championships = int(((playoffs["game_type"] == "SB") & playoffs["won"]).sum())

        rows.append({
            "coach_id": coach_id,
            "coach": grp["coach"].iloc[0],
            "games_coached": games,
            "wins": wins,
            "losses": losses,
            "ties": ties,
            "win_pct": (wins + 0.5 * ties) / games if games else 0.0,
            "playoff_wins": playoff_wins,
            "playoff_losses": playoff_losses,
            "championships": championships,
            "first_season": int(grp["season"].min()),
            "last_season": int(grp["season"].max()),
        })
    return pd.DataFrame(rows)
