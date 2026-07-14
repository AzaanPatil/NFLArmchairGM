"""
GM_IQ/systems/draft_index.py — draft value index per GM tenure.

Reuses Draft_IQ.systems.class_quality.pick_value_vs_expectation()
unmodified for the per-pick score-vs-slot-expectation math; this module
only owns joining that to GM tenures and aggregating.

Note on "drafting AND developing": player_score (and therefore
contribution/hit here) is a CAREER value metric inherited from
class_quality — there's no per-team-season split of a player's value
anywhere in this repo, so a GM who drafts a star and immediately trades
him away still gets full career credit. This is a known, documented
limitation, not a bug: no data exists to split it further.

Every pick is scored with project_to_maturity=True: slot_expectation is
built from fully-realized, decades-mature careers, so comparing a
recent GM's not-yet-accrued picks against that baseline unscaled would
make every current GM look terrible regardless of pick quality — this
was caught empirically (a real end-to-end run against the pilot dataset
showed every GM whose tenure started 2020+ clustered at the bottom,
which was the projection-scale bug, not a reflection of their drafting).
Picks with zero elapsed seasons (this year's draft class) have nothing
to project from and are excluded, same as class_quality's own
"NO DATA" treatment.
"""

from __future__ import annotations

import pandas as pd

from Draft_IQ.systems.class_quality import _expectation_curve, _prepare, pick_value_vs_expectation
from GM_IQ.systems.tenure_resolver import tenure_rows


def gm_draft_picks(tenures_df: pd.DataFrame, draft_df: pd.DataFrame) -> pd.DataFrame:
    """
    Every scoreable pick made during any GM's tenure, tagged with gm_id,
    decision_weight, pos_group, slot_expectation, contribution, and hit.
    Deceased-exempt picks are dropped (same treatment as class_quality).

    A pick made during an overlapping co-GM/interim season can appear
    more than once — once per tenure whose window covers that season —
    which is intentional: decision_weight is how split authority is
    represented, not deduplicated away.
    """
    tagged = tenure_rows(tenures_df, draft_df, team_col="team", season_col="season")
    if tagged.empty:
        return pd.DataFrame(columns=[
            "gm_id", "decision_weight", "season", "pick", "player_name",
            "pos_group", "slot_expectation", "contribution", "surplus", "hit",
        ])

    prepared = _prepare(draft_df)
    rows = []
    for season, season_picks in tagged.groupby("season"):
        season = int(season)
        expected = _expectation_curve(prepared, center_year=season)
        for row in season_picks.itertuples():
            result = pick_value_vs_expectation(
                draft_df, season, int(row.pick), project_to_maturity=True,
                _prepared=prepared, _expected=expected,
            )
            if result is None:
                continue
            rows.append({
                "gm_id": row.gm_id,
                "decision_weight": row.decision_weight,
                "season": season,
                "pick": int(row.pick),
                "player_name": result["player_name"],
                "pos_group": result["pos_group"],
                "slot_expectation": result["slot_expectation"],
                "contribution": result["contribution"],
                "surplus": result["contribution"] - result["slot_expectation"],
                "hit": result["hit"],
            })
    return pd.DataFrame(rows)


def gm_draft_index(tenures_df: pd.DataFrame, draft_df: pd.DataFrame) -> pd.DataFrame:
    """
    Per gm_id: total_picks, hits, hit_rate, surplus_per_pick.
    surplus_per_pick is the decision_weight-weighted mean of
    (contribution - slot_expectation) across every scored pick.
    """
    picks = gm_draft_picks(tenures_df, draft_df)
    if picks.empty:
        return pd.DataFrame(columns=["gm_id", "total_picks", "hits", "hit_rate", "surplus_per_pick"])

    picks = picks.assign(weighted_surplus=picks["decision_weight"] * picks["surplus"])
    grouped = picks.groupby("gm_id").agg(
        total_picks=("pick", "count"),
        hits=("hit", "sum"),
        surplus_per_pick=("weighted_surplus", "mean"),
    ).reset_index()
    grouped["hit_rate"] = grouped["hits"] / grouped["total_picks"]
    return grouped[["gm_id", "total_picks", "hits", "hit_rate", "surplus_per_pick"]]
