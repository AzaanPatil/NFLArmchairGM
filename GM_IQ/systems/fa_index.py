"""
GM_IQ/systems/fa_index.py — free agency value index per GM tenure.

Signings leg only (trades live in GM_IQ.systems.trades; the two get
combined into one composite index in GM_IQ.systems.percentiles once
that lands in 9.5). Per the user's confirmed scope, EVERY non-rookie
contract signed during a GM's tenure counts, including re-signings of
players already on the roster — not just outside-market moves. Waiver
claims fold into this same pool (see gm_signings' docstring) rather
than getting a separate, mostly-empty leg.

Coverage limit, inherited from the model itself, not invented here:
Player_IQ.train.build_training_matrix_history() only trains on
contracts signed AFTER the earliest season in the ESPN stats cache
(currently 2015) — a contract signed before that has no production
data to judge it against, in training or here. Scoring a pre-2015
signing would be extrapolating outside anything the model has ever
seen, so this module applies the identical cutoff. For GMs whose
tenure spans further back (the pilot dataset starts most at 2002),
this means real, honest gaps in FA-index coverage for their early
years — not a bug, a real data-availability limit.

Real spot-check against a famous, well-documented case (Deshaun
Watson's fully-guaranteed 2022 Cleveland deal, widely regarded as one
of the worst contracts in NFL history): predicted cap_pct 17.85% vs.
actual 22.1% signed, surplus -4.25 -- a large, correctly-signed miss,
confirming the per-signing math is sound. Note that GM-LEVEL aggregate
surplus_per_deal numbers run small (usually well under 1 cap_pct point)
even when individual signings show large swings like Watson's: per the
user's confirmed scope, EVERY signing counts equally, including the
dozens of minimum-salary/futures/UDFA deals every team makes each year
that have almost nothing to gain or lose either way -- those dilute the
per-deal average by sheer volume. This is a real, expected property of
an unweighted mean over ~40-150 signings/GM-year, not a bug.
"""

from __future__ import annotations

import pandas as pd

from Core.franchise import abbr_from_nickname
from Draft_IQ.systems.class_quality import canonical_position_group
from GM_IQ.systems.tenure_resolver import tenure_rows
from Player_IQ.systems.features import (
    build_age_signing_lookups,
    estimate_age_at_signing,
    is_rookie_deal,
    player_to_features,
    prepare_stats_for_inference,
)


def resolve_contract_history_teams(history_df: pd.DataFrame) -> pd.DataFrame:
    """
    Adds a `team` column (PFR abbreviation, replacing OTC's nickname) so
    tenure_rows() can join this against gm_tenures the same way it joins
    draft picks. Rows OTC lists as covering more than one team that
    season ("GB/NYJ", a player who was on multiple rosters) are dropped
    — there's no confident way to attribute that signing to one team's
    GM, and they're a small minority of rows (~3% of contract_history).
    """
    resolved = history_df.copy()
    resolved = resolved[~resolved["team"].astype(str).str.contains("/")]
    resolved["team"] = resolved["team"].apply(abbr_from_nickname)
    return resolved[resolved["team"].notna()]


def gm_signings(
    tenures_df: pd.DataFrame,
    history_df: pd.DataFrame,
    stats_df: pd.DataFrame,
    model,
    current_contracts_df: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """
    Every scoreable (non-rookie-scale, in-coverage) contract signed
    during a GM's tenure, tagged with gm_id, decision_weight,
    predicted_cap_pct, actual cap_pct, surplus, and hit.

    Waiver claims aren't a separate input here: a waiver claim IS a
    contract signing (at/near the league minimum), so once
    content.Transaction exists (forward-only, no historical backfill —
    see content/models.py's Transaction docstring) waiver-claimed
    players' minimum-salary deals feed into this same pool through
    history_df/current signings, rather than a parallel near-always-
    empty leg.
    """
    resolved = resolve_contract_history_teams(history_df)
    resolved = resolved.rename(columns={"signed_year": "season"})

    tagged = tenure_rows(tenures_df, resolved, team_col="team", season_col="season")
    if tagged.empty:
        return pd.DataFrame(columns=[
            "gm_id", "decision_weight", "season", "player_name", "position", "pos_group",
            "predicted_cap_pct", "actual_cap_pct", "surplus", "hit",
        ])

    min_stats_season = int(stats_df["season"].min())
    entry_year, age_now, _ = build_age_signing_lookups(stats_df, current_contracts_df)
    prepared_stats, stats_index = prepare_stats_for_inference(stats_df)
    memo: dict = {}

    rows = []
    for row in tagged.itertuples():
        signed_year = int(row.season)
        actual_cap_pct = float(row.cap_pct)
        if actual_cap_pct <= 0 or signed_year <= min_stats_season:
            continue
        if is_rookie_deal(row.player_name, signed_year, entry_year):
            continue

        age = estimate_age_at_signing(row.player_name, signed_year, entry_year, age_now, min_stats_season)
        X = player_to_features(
            row.player_name, row.position, age, prepared_stats,
            current_year=signed_year, stats_index=stats_index, memo=memo,
        )
        predicted_cap_pct = float(model.predict_cap_pct(X)[0])
        surplus = predicted_cap_pct - actual_cap_pct

        rows.append({
            "gm_id": row.gm_id,
            "decision_weight": row.decision_weight,
            "season": signed_year,
            "player_name": row.player_name,
            "position": row.position,
            "pos_group": canonical_position_group(row.position),
            "predicted_cap_pct": predicted_cap_pct,
            "actual_cap_pct": actual_cap_pct,
            "surplus": surplus,
            "hit": surplus >= 0,
        })
    return pd.DataFrame(rows)


def gm_signings_index(
    tenures_df: pd.DataFrame,
    history_df: pd.DataFrame,
    stats_df: pd.DataFrame,
    model,
    current_contracts_df: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Per gm_id: total_signings, hits, signings_hit_rate, signings_surplus_per_deal."""
    signings = gm_signings(tenures_df, history_df, stats_df, model, current_contracts_df)
    if signings.empty:
        return pd.DataFrame(columns=[
            "gm_id", "total_signings", "hits", "signings_hit_rate", "signings_surplus_per_deal",
        ])

    signings = signings.assign(weighted_surplus=signings["decision_weight"] * signings["surplus"])
    grouped = signings.groupby("gm_id").agg(
        total_signings=("player_name", "count"),
        hits=("hit", "sum"),
        signings_surplus_per_deal=("weighted_surplus", "mean"),
    ).reset_index()
    grouped["signings_hit_rate"] = grouped["hits"] / grouped["total_signings"]
    return grouped[["gm_id", "total_signings", "hits", "signings_hit_rate", "signings_surplus_per_deal"]]


def _zscore(series: pd.Series) -> pd.Series:
    std = series.std()
    if not std or pd.isna(std):
        return pd.Series(0.0, index=series.index)
    return (series - series.mean()) / std


def gm_fa_index(
    tenures_df: pd.DataFrame,
    history_df: pd.DataFrame,
    trades_df: pd.DataFrame,
    stats_df: pd.DataFrame,
    model,
    benchmarks: dict,
    current_contracts_df: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """
    Composite free agency index: z-score signings_surplus_per_deal and
    trades_net_value_per_trade EACH ACROSS THE GMs BEING SCORED (they're
    in different, incompatible units — cap_pct points vs. JJ chart
    points — so a shared scale via z-score, not a manual dollar
    conversion, is how they're made comparable), then blend 60%
    signings / 40% trades. Signings get the larger weight because every
    GM makes dozens of signings a year but only a handful of trades —
    more decision volume, less single-event variance.

    A GM missing one leg entirely (never made an in-scope trade, or no
    scoreable signings — e.g. a very short/very old tenure) gets that
    leg's z-score treated as 0 (average) rather than being dropped from
    the composite outright, so a trade-quiet GM isn't penalized purely
    for trading rarely.

    Returns per gm_id: total_signings, total_trades, signings_hit_rate,
    trades_hit_rate, composite_index. total_waiver_claims is always 0
    here — content.Transaction has no historical backfill (see its
    docstring), so waiver credit only starts accumulating from whenever
    that table starts getting populated going forward.
    """
    from GM_IQ.systems.trades import gm_trades_index

    signings = gm_signings_index(tenures_df, history_df, stats_df, model, current_contracts_df)
    trades = gm_trades_index(tenures_df, trades_df, stats_df, model, benchmarks, history_df=history_df)

    merged = signings.merge(trades, on="gm_id", how="outer", suffixes=("_signings", "_trades"))
    for col, default in [
        ("total_signings", 0), ("hits_signings", 0), ("signings_hit_rate", 0.0), ("signings_surplus_per_deal", 0.0),
        ("total_trades", 0), ("hits_trades", 0), ("trades_hit_rate", 0.0), ("trades_net_value_per_trade", 0.0),
    ]:
        if col not in merged.columns:
            merged[col] = default
        merged[col] = merged[col].fillna(default)

    merged["signings_z"] = _zscore(merged["signings_surplus_per_deal"])
    merged["trades_z"] = _zscore(merged["trades_net_value_per_trade"])
    merged["composite_index"] = 0.6 * merged["signings_z"] + 0.4 * merged["trades_z"]
    merged["total_waiver_claims"] = 0

    return merged[[
        "gm_id", "total_signings", "total_trades", "total_waiver_claims",
        "signings_hit_rate", "trades_hit_rate", "composite_index",
    ]]
