"""
Fantasy Scoring — Fantasy_IQ/systems/scoring.py

Turns one row of Player_IQ/data/raw/all_stats.csv (a player's real
season box score) into fantasy points under a given scoring format.
This is a deliberately separate concern from Player_IQ.systems.value_model
— that model predicts real market AAV; this predicts fantasy points.
Same underlying stats, two different currencies.

Known data limitation: all_stats.csv has no fumbles_lost column (only
the defensive forced_fumbles stat), so fumble-loss penalties — a
standard part of most real fantasy scoring — are not applied here.
Every format below is otherwise the common industry-standard weighting.

Usage:
    from Fantasy_IQ.systems.scoring import compute_fantasy_points, SCORING_FORMATS
    points = compute_fantasy_points(row, "ppr")
    points = compute_fantasy_points(row, {"reception": 1.0, ...})  # custom
"""

from __future__ import annotations

from typing import Mapping, Union

Scoring = Union[str, Mapping[str, float]]

_BASE_WEIGHTS: dict[str, float] = {
    "pass_yard": 0.04,   # 1 pt / 25 yds
    "pass_td": 4.0,
    "pass_int": -2.0,
    "rush_yard": 0.1,    # 1 pt / 10 yds
    "rush_td": 6.0,
    "rec_yard": 0.1,     # 1 pt / 10 yds
    "rec_td": 6.0,
}

SCORING_FORMATS: dict[str, dict[str, float]] = {
    "standard": {**_BASE_WEIGHTS, "reception": 0.0},
    "half_ppr": {**_BASE_WEIGHTS, "reception": 0.5},
    "ppr": {**_BASE_WEIGHTS, "reception": 1.0},
}

# row column -> weight key
_STAT_MAP: dict[str, str] = {
    "pass_yards": "pass_yard",
    "pass_tds": "pass_td",
    "pass_ints": "pass_int",
    "rush_yards": "rush_yard",
    "rush_tds": "rush_td",
    "rec_yards": "rec_yard",
    "rec_tds": "rec_td",
    "receptions": "reception",
}


def resolve_scoring(scoring: Scoring) -> dict[str, float]:
    """Accepts a preset name ('ppr') or an already-built weight dict."""
    if isinstance(scoring, str):
        if scoring not in SCORING_FORMATS:
            raise ValueError(f"Unknown scoring format '{scoring}'. Choices: {list(SCORING_FORMATS)}")
        return SCORING_FORMATS[scoring]
    return dict(scoring)


def compute_fantasy_points(row: Mapping[str, float], scoring: Scoring) -> float:
    """
    row: a mapping with any subset of _STAT_MAP's keys (missing/NaN
    stats count as 0 — e.g. a WR row has no pass_yards).
    """
    weights = resolve_scoring(scoring)
    total = 0.0
    for col, weight_key in _STAT_MAP.items():
        value = row.get(col)
        if value is None or value != value:  # NaN check without importing numpy/pandas
            continue
        total += float(value) * weights.get(weight_key, 0.0)
    return round(total, 2)
