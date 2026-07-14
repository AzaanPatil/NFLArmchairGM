"""
GM_IQ/systems/positions.py — per-GM top-5/bottom-5 position niche
breakdown ("which position does this GM always seem to hit a home run
on"). Works generically over either domain's per-decision rows —
GM_IQ.systems.draft_index.gm_draft_picks() or GM_IQ.systems.fa_index.
gm_signings() — since both already carry pos_group/surplus/hit columns
on the same canonical 10-group scheme (Draft_IQ.systems.class_quality.
canonical_position_group).

A GM might only draft 2 QBs in a 5-year tenure — position-level counts
are naturally low even for a GM who clears the overall eligibility
floor, so this uses a SMALLER floor than GM_IQ.systems.percentiles'
GM-level one, and lists positions below it explicitly as
'insufficient_sample' rather than silently dropping them (a "not
enough data" position shouldn't read as "this GM is bad here").
"""

from __future__ import annotations

import pandas as pd

POSITION_MIN_N = 3


def position_stats(rows_df: pd.DataFrame, min_n: int = POSITION_MIN_N) -> pd.DataFrame:
    """
    rows_df: one GM's decisions (picks or signings), already carrying
    'pos_group', 'surplus', and 'hit' columns.

    Every position group meeting min_n, as a flat DataFrame (position_group,
    n, hit_rate, avg_surplus) — the row-per-(gm,domain,position_group)
    shape gm.GMPositionHitRate stores. position_breakdown() below slices
    this into the top5/bottom5 view for direct API consumption; storing
    the full table (not just top5/bottom5) lets the API re-slice however
    it wants without recomputing.
    """
    if rows_df.empty:
        return pd.DataFrame(columns=["position_group", "n", "hit_rate", "avg_surplus"])
    grouped = rows_df.groupby("pos_group").agg(
        n=("hit", "count"),
        hit_rate=("hit", "mean"),
        avg_surplus=("surplus", "mean"),
    ).reset_index().rename(columns={"pos_group": "position_group"})
    return grouped[grouped["n"] >= min_n].sort_values("avg_surplus", ascending=False).reset_index(drop=True)


def position_breakdown(rows_df: pd.DataFrame, min_n: int = POSITION_MIN_N) -> dict:
    """
    Returns {'top5': [...], 'bottom5': [...], 'insufficient_sample': [...]},
    where each list entry (except insufficient_sample, which is just
    position_group names) is {'position_group', 'n', 'hit_rate', 'avg_surplus'}.
    top5/bottom5 are ranked by avg_surplus, highest first; bottom5 is
    reversed so the single worst position is listed first. There are
    only 10 canonical position groups total, so with fewer than 10
    meeting min_n, top5 and bottom5 can legitimately overlap (e.g. a
    GM with only 3 sufficient-sample groups shows all 3 in both lists)
    — that's expected, not deduplicated away.
    """
    if rows_df.empty:
        return {"top5": [], "bottom5": [], "insufficient_sample": []}

    all_groups = rows_df["pos_group"].unique().tolist()
    sufficient = position_stats(rows_df, min_n=min_n)
    insufficient = [g for g in all_groups if g not in set(sufficient["position_group"])]

    top5 = sufficient.head(5).to_dict("records")
    bottom5 = sufficient.tail(5).iloc[::-1].to_dict("records")

    return {"top5": top5, "bottom5": bottom5, "insufficient_sample": insufficient}


def all_gm_position_breakdowns(rows_df: pd.DataFrame, min_n: int = POSITION_MIN_N) -> dict[str, dict]:
    """position_breakdown() for every gm_id present in rows_df, keyed by gm_id."""
    if rows_df.empty:
        return {}
    return {
        gm_id: position_breakdown(grp, min_n=min_n)
        for gm_id, grp in rows_df.groupby("gm_id")
    }
