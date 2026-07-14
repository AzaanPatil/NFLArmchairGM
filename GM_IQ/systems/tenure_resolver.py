"""
GM_IQ/systems/tenure_resolver.py — loads the curated GM-tenure dataset
and resolves a tenure to the source rows (picks/contracts/trades) it
covers.

gm_tenures.csv is hand-curated, not scraped (see its header for the
sourcing/verification process) — this module owns reading it, plus the
franchise-alias + season-window join every other GM_IQ module needs.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from Core.franchise import abbrs_for_franchise, canonical_franchise_id

_TENURES_PATH = Path(__file__).parent.parent / "data" / "raw" / "gm_tenures.csv"


def load_gm_tenures() -> pd.DataFrame:
    """Load the curated GM-tenure CSV as-is (one row per gm/team/stint)."""
    df = pd.read_csv(_TENURES_PATH)
    df["end_season"] = df["end_season"].astype("Int64")
    return df


def tenure_rows(
    tenures_df: pd.DataFrame,
    source_df: pd.DataFrame,
    team_col: str = "team",
    season_col: str = "season",
) -> pd.DataFrame:
    """
    For every tenure row, filter source_df to rows whose team matches
    any abbreviation that tenure's franchise has ever used, and whose
    season falls within [start_season, end_season] (end_season=NaN
    means "still active", i.e. no upper bound). Matched source rows are
    tagged with gm_id and decision_weight from the owning tenure.

    A season can legitimately match more than one tenure row (e.g. a
    co-GM season, or the same team's two overlapping executives) — that
    duplication is intentional, not a bug, since decision_weight is how
    split authority gets represented downstream.
    """
    matched = []
    for tenure in tenures_df.itertuples():
        abbrs = abbrs_for_franchise(canonical_franchise_id(tenure.team))
        end = tenure.end_season if pd.notna(tenure.end_season) else float("inf")
        mask = (
            source_df[team_col].isin(abbrs)
            & (source_df[season_col] >= tenure.start_season)
            & (source_df[season_col] <= end)
        )
        rows = source_df.loc[mask].copy()
        if rows.empty:
            continue
        rows["gm_id"] = tenure.gm_id
        rows["decision_weight"] = tenure.decision_weight
        matched.append(rows)

    if not matched:
        return source_df.iloc[0:0].assign(gm_id=pd.Series(dtype=str), decision_weight=pd.Series(dtype=float))
    return pd.concat(matched, ignore_index=True)
