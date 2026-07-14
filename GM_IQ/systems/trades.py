"""
GM_IQ/systems/trades.py — trade value index per GM tenure.

Every trade in nflverse's dataset (Market_IQ.data_scraping.scrape_trades)
is one row per asset (player or pick) moving from `gave` to `received`.
For each GM's team, every asset moving OUT is a cost and every asset
moving IN is a gain; net = value_received - value_given, one row per
trade per GM whose tenure covers that trade's season.

Pricing:
  - Picks: Draft_IQ.systems.draft_value.get_pick_value(pick_number).
    Unresolved future/conditional picks (round known, exact number not
    yet determined — ~7% of pick-asset rows) fall back to that round's
    mid-round pick value, a documented estimate consistent with this
    project's existing style of flagged approximations (e.g.
    class_quality's maturity-share estimate).
  - Players: Player_IQ.systems.value_model.PlayerValueModel.value_report
    ()['current_jj'], which already expresses player value in the same
    JJ-chart points picks are priced in. Needs the player's position and
    age at the time of the trade, which trades.csv doesn't carry —
    resolved here from the ESPN stats cache (whichever season on record
    is closest to, but not after, the trade). A player with no stats-
    cache record at all (common for older trades, or a player who never
    had a meaningful NFL season) can't be priced and is dropped from
    that trade's valuation — a real, honest coverage gap, not a bug.
"""

from __future__ import annotations

import re

import pandas as pd

from Draft_IQ.systems.draft_value import get_pick_value
from GM_IQ.systems.tenure_resolver import tenure_rows

# Representative "middle of the round" overall pick, used only for
# unresolved future/conditional picks with no exact number yet.
_ROUND_MIDPOINT_PICK = {r: (r - 1) * 32 + 16 for r in range(1, 8)}


def _normalise_name(name: str) -> str:
    n = re.sub(r"[^a-z ]", "", str(name).lower().strip())
    return re.sub(r"\s+(jr|sr|ii|iii|iv|v)$", "", n).strip()


def _pick_asset_value(row) -> float:
    if pd.notna(row.pick_number):
        return get_pick_value(int(row.pick_number))
    round_ = int(row.pick_round) if pd.notna(row.pick_round) else 7
    return get_pick_value(_ROUND_MIDPOINT_PICK.get(round_, 224))


def _resolve_player_at_trade(pfr_name: str, season: int, stats_df: pd.DataFrame):
    """Nearest stats-cache season at/before the trade -> (position, age_at_trade), or None."""
    norm = _normalise_name(pfr_name)
    matches = stats_df[
        (stats_df["player_name"].apply(_normalise_name) == norm)
        & (stats_df["season"] <= season)
        & stats_df["age"].notna()
    ]
    if matches.empty:
        return None
    row = matches.sort_values("season").iloc[-1]
    age_at_trade = float(row["age"]) + (season - int(row["season"]))
    return str(row["position"]), age_at_trade


def _asset_value(row, stats_df: pd.DataFrame, model, benchmarks: dict) -> float | None:
    """None means unpriceable (a player with no resolvable stats record) — caller should skip the whole trade leg for that asset rather than treat it as worth zero."""
    if pd.notna(row.pick_round) or pd.notna(row.pick_number):
        return _pick_asset_value(row)

    player_name = row.pfr_name
    if not player_name or pd.isna(player_name):
        return None
    resolved = _resolve_player_at_trade(player_name, int(row.season), stats_df)
    if resolved is None:
        return None
    position, age = resolved
    report = model.value_report(player_name, position, age, stats_df, benchmarks, current_year=int(row.season))
    return float(report["current_jj"])


def gm_trades(
    tenures_df: pd.DataFrame,
    trades_df: pd.DataFrame,
    stats_df: pd.DataFrame,
    model,
    benchmarks: dict,
) -> pd.DataFrame:
    """
    Per (gm_id, trade_id): net JJ value gained/given and hit (net > 0).
    A trade with unpriceable assets on either side is still scored using
    whatever assets DID price — an all-unpriceable trade is dropped.
    """
    tagged = tenure_rows(tenures_df, trades_df, team_col="gave", season_col="season")
    if tagged.empty:
        return pd.DataFrame(columns=["gm_id", "decision_weight", "trade_id", "season", "net_value", "hit"])

    rows = []
    for (gm_id, trade_id), grp in tagged.groupby(["gm_id", "trade_id"]):
        decision_weight = float(grp["decision_weight"].iloc[0])
        season = int(grp["season"].iloc[0])
        gm_team_rows = trades_df[(trades_df["trade_id"] == trade_id)]

        gave_value = sum(
            v for v in (
                _asset_value(r, stats_df, model, benchmarks)
                for r in gm_team_rows[gm_team_rows["gave"].isin(grp["gave"].unique())].itertuples()
            ) if v is not None
        )
        received_value = sum(
            v for v in (
                _asset_value(r, stats_df, model, benchmarks)
                for r in gm_team_rows[gm_team_rows["received"].isin(grp["gave"].unique())].itertuples()
            ) if v is not None
        )
        net = received_value - gave_value
        rows.append({
            "gm_id": gm_id,
            "decision_weight": decision_weight,
            "trade_id": trade_id,
            "season": season,
            "net_value": net,
            "hit": net > 0,
        })
    return pd.DataFrame(rows)


def gm_trades_index(
    tenures_df: pd.DataFrame,
    trades_df: pd.DataFrame,
    stats_df: pd.DataFrame,
    model,
    benchmarks: dict,
) -> pd.DataFrame:
    """Per gm_id: total_trades, hits, trades_hit_rate, trades_net_value_per_trade."""
    trades = gm_trades(tenures_df, trades_df, stats_df, model, benchmarks)
    if trades.empty:
        return pd.DataFrame(columns=["gm_id", "total_trades", "hits", "trades_hit_rate", "trades_net_value_per_trade"])

    trades = trades.assign(weighted_net=trades["decision_weight"] * trades["net_value"])
    grouped = trades.groupby("gm_id").agg(
        total_trades=("trade_id", "count"),
        hits=("hit", "sum"),
        trades_net_value_per_trade=("weighted_net", "mean"),
    ).reset_index()
    grouped["trades_hit_rate"] = grouped["hits"] / grouped["total_trades"]
    return grouped[["gm_id", "total_trades", "hits", "trades_hit_rate", "trades_net_value_per_trade"]]
