"""
Coach_IQ/systems/tree.py — coaching-tree graph traversal and the
success index. The one piece of this feature that genuinely needs
hand-curation (Coach_IQ/data/raw/coaching_trees.csv) feeds in here;
everything else (win/loss/playoff records) comes from
Coach_IQ.systems.coach_records, which is pure arithmetic over
games.csv.

Reuses GM_IQ.systems.percentiles.percentile_rank()/tag_specialists()
directly (cross-package import) rather than re-implementing them —
both are already fully generic over any DataFrame with an 'eligible'
column, no GM-specific coupling.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from Coach_IQ.systems.coach_records import slugify_coach
from GM_IQ.systems.percentiles import percentile_rank, tag_specialists

_TREES_PATH = Path(__file__).parent.parent / "data" / "raw" / "coaching_trees.csv"

MIN_DISCIPLES = 3


def load_coaching_trees() -> pd.DataFrame:
    """
    Loads the curated mentor/protégé edges, tagging each row with
    protege_id/mentor_id via slugify_coach() — the SAME id-derivation
    function Coach_IQ.systems.coach_records uses on games.csv's coach
    names, so a name typed once here and once in games.csv always
    resolve to the same id.
    """
    df = pd.read_csv(_TREES_PATH)
    df["protege_id"] = df["protege_name"].apply(slugify_coach)
    df["mentor_id"] = df["mentor_name"].apply(slugify_coach)
    return df


def all_descendants(root_coach_id: str, edges_df: pd.DataFrame) -> set[str]:
    """
    Every TRANSITIVE protégé of root_coach_id (root excluded) — a BFS
    over protégé->mentor edges. Multi-generational by construction: if
    the CSV has "McVay's mentor is Kyle Shanahan" and "Kyle Shanahan's
    mentor is Mike Shanahan," then all_descendants("mike-shanahan")
    includes McVay automatically, no special-casing for "generation 2."
    Cycle-guarded (defensive; a bad curation row could otherwise loop).
    """
    children: dict[str, list[str]] = edges_df.groupby("mentor_id")["protege_id"].apply(list).to_dict()
    visited: set[str] = set()
    queue = [root_coach_id]
    while queue:
        current = queue.pop()
        for child in children.get(current, []):
            if child == root_coach_id or child in visited:
                continue
            visited.add(child)
            queue.append(child)
    return visited


def tree_success_index(edges_df: pd.DataFrame, records_df: pd.DataFrame) -> pd.DataFrame:
    """
    One row per coach_id who appears as a mentor at least once:
    num_disciples (every transitive protégé in the curated graph —
    "fertility," the user's own "insane vs. sterile" framing), pooled
    disciple win/loss/tie + weighted win_pct (games-coached-weighted,
    not a naive average of each disciple's own pct), pooled playoff
    record, total championships. The ROOT's own personal record is
    deliberately excluded — this is about how disciples fared once
    they left, not the mentor's own career.
    """
    records_by_id = records_df.set_index("coach_id")
    rows = []
    for mentor_id in edges_df["mentor_id"].unique():
        disciples = all_descendants(mentor_id, edges_df)
        disciple_records = records_by_id[records_by_id.index.isin(disciples)]

        games = int(disciple_records["games_coached"].sum())
        wins = int(disciple_records["wins"].sum())
        ties = int(disciple_records["ties"].sum())
        losses = int(disciple_records["losses"].sum())

        rows.append({
            "coach_id": mentor_id,
            "num_disciples": len(disciples),
            "disciples_wins": wins,
            "disciples_losses": losses,
            "disciples_ties": ties,
            "disciples_weighted_win_pct": (wins + 0.5 * ties) / games if games else 0.0,
            "disciples_playoff_wins": int(disciple_records["playoff_wins"].sum()),
            "disciples_playoff_losses": int(disciple_records["playoff_losses"].sum()),
            "disciples_championships": int(disciple_records["championships"].sum()),
        })
    return pd.DataFrame(rows)


def add_tree_eligibility(index_df: pd.DataFrame, min_disciples: int = MIN_DISCIPLES) -> pd.DataFrame:
    """
    Adds 'eligible'/'ineligible_reason' — a tree with fewer than
    min_disciples disciples-who-became-HCs isn't ranked (a 1-2-disciple
    "tree" is too small a sample to call fertile or sterile), but stays
    visible with the reason surfaced, same contract as
    GM_IQ.systems.percentiles.add_eligibility.
    """
    df = index_df.copy()
    df["eligible"] = df["num_disciples"] >= min_disciples
    df["ineligible_reason"] = df.apply(
        lambda r: "" if r["eligible"] else f"only {r['num_disciples']} disciple(s) (need >={min_disciples})",
        axis=1,
    )
    return df


def _zscore(series: pd.Series) -> pd.Series:
    std = series.std()
    if not std or pd.isna(std):
        return pd.Series(0.0, index=series.index)
    return (series - series.mean()) / std


def composite_score(index_df: pd.DataFrame, weights: tuple[float, float, float] = (0.4, 0.3, 0.3)) -> pd.Series:
    """
    z-score blend of (disciples_weighted_win_pct, disciples_championships,
    num_disciples) at the given weights (default 40/30/30), computed
    within the eligible pool only — mirrors GM_IQ.fa_index's blend of
    differently-scaled metrics. Every sub-metric is also stored/exposed
    unblended (see gm.CoachingTreeIndex-equivalent model) since football
    media's own reporting (the brief's own cited Belichick/Parcells
    numbers) reports these side by side rather than as one number.
    """
    eligible = index_df[index_df["eligible"]]
    w_pct_z = _zscore(eligible["disciples_weighted_win_pct"])
    champs_z = _zscore(eligible["disciples_championships"])
    fertility_z = _zscore(eligible["num_disciples"])
    composite = weights[0] * w_pct_z + weights[1] * champs_z + weights[2] * fertility_z

    result = pd.Series(0.0, index=index_df.index)
    result.loc[eligible.index] = composite
    return result
