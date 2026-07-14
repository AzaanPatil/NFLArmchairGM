"""
GM_IQ/systems/percentiles.py — eligibility floors, percentile ranks,
and "[Department] Specialist" tagging.

A GM with only a handful of picks/signings can post an extreme surplus
number purely from small-sample noise (one home-run rookie, one lucky
bargain signing). Eligibility floors keep those GMs out of the ranked
pool entirely rather than letting a tiny sample fake its way to a
"Specialist" tag — they're not silently dropped from the DATA, just
excluded from PERCENTILE RANKING, and the reason is surfaced rather
than hidden (see add_eligibility's ineligible_reason column).

Floors (season count + minimum sample size, both required):
  Draft:  >= 3 seasons of tenure AND >= 20 picks.
    ~6-9 picks/year including comp picks; 3 years / ~20 picks is enough
    that one bust or one steal can't single-handedly swing hit_rate or
    surplus_per_pick.
  FA:     >= 3 seasons of tenure AND >= 15 signings.
    Free agency activity varies more team-to-team than drafting, but
    ~5 signings/year x 3 years is a comparable floor.

Draft and FA eligibility are independent pools — a GM can be Draft-
eligible without being FA-eligible, or vice versa (e.g. a GM who
inherited a cap-strapped team and barely signed anyone, but drafted
for 5 years).

"Top 10 percentile" (the user's own phrasing) is read as "top decile,"
i.e. percentile >= 90 — SPECIALIST_PERCENTILE below.
"""

from __future__ import annotations

from datetime import datetime

import numpy as np
import pandas as pd

DRAFT_MIN_SEASONS = 3
DRAFT_MIN_PICKS = 20
FA_MIN_SEASONS = 3
FA_MIN_SIGNINGS = 15
SPECIALIST_PERCENTILE = 90.0


def tenure_seasons(tenures_df: pd.DataFrame, as_of_year: int | None = None) -> pd.Series:
    """
    Per gm_id: total seasons of tenure summed across every stint (so a
    GM with two separate stints at different times, e.g. Bruce Allen,
    gets credit for both, not just the most recent one).
    """
    as_of_year = as_of_year or datetime.now().year
    spans = tenures_df.assign(end=tenures_df["end_season"].fillna(as_of_year))
    spans = spans.assign(length=spans["end"] - spans["start_season"] + 1)
    return spans.groupby("gm_id")["length"].sum()


def _reason(seasons: float, count: float, min_seasons: int, min_count: int, count_label: str) -> str:
    reasons = []
    if seasons < min_seasons:
        reasons.append(f"only {int(seasons)} season(s) of tenure (need ≥{min_seasons})")
    if count < min_count:
        reasons.append(f"only {int(count)} {count_label} (need ≥{min_count})")
    return "; ".join(reasons)


def add_eligibility(
    index_df: pd.DataFrame,
    tenures_df: pd.DataFrame,
    count_col: str,
    count_label: str,
    min_seasons: int,
    min_count: int,
    as_of_year: int | None = None,
) -> pd.DataFrame:
    """
    Adds 'eligible' (bool) and 'ineligible_reason' (str) columns to a
    GMDraftIndex/GMFreeAgencyIndex-shaped DataFrame (must have a
    'gm_id' column and a count_col, e.g. total_picks/total_signings).
    """
    seasons = tenure_seasons(tenures_df, as_of_year)
    df = index_df.copy()
    df["_seasons"] = df["gm_id"].map(seasons).fillna(0)
    df["eligible"] = (df["_seasons"] >= min_seasons) & (df[count_col] >= min_count)
    df["ineligible_reason"] = [
        "" if elig else _reason(s, c, min_seasons, min_count, count_label)
        for elig, s, c in zip(df["eligible"], df["_seasons"], df[count_col])
    ]
    return df.drop(columns=["_seasons"])


def percentile_rank(df: pd.DataFrame, value_col: str) -> pd.Series:
    """
    Percentile rank (0-100) within the ELIGIBLE subset only (df must
    already have an 'eligible' column, see add_eligibility). Ineligible
    rows get NaN rather than a misleading rank against a pool they
    don't qualify for. Ties share the same percentile.
    """
    result = pd.Series(np.nan, index=df.index)
    eligible = df[df["eligible"]]
    if eligible.empty:
        return result
    result.loc[eligible.index] = eligible[value_col].rank(pct=True) * 100
    return result


def tag_specialists(
    df: pd.DataFrame,
    percentile_col: str,
    threshold: float = SPECIALIST_PERCENTILE,
) -> pd.Series:
    """eligible AND percentile >= threshold. NaN percentiles (ineligible) never qualify."""
    return (df["eligible"] & (df[percentile_col] >= threshold)).fillna(False)
