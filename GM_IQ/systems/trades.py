"""
GM_IQ/systems/trades.py — trade value index per GM tenure.

Every trade in nflverse's dataset (Market_IQ.data_scraping.scrape_trades)
is one row per asset (player or pick) moving from `gave` to `received`.
For each GM's team, every asset moving OUT is a cost and every asset
moving IN is a gain; net = value_received - value_given, one row per
trade per GM whose tenure covers that trade's season.

Pricing (price_trade_assets, shared with the Phase 15 trade grader):
  - Picks: Draft_IQ.systems.draft_value.get_pick_value(pick_number).
    Unresolved future/conditional picks (round known, exact number not
    yet determined — ~7% of pick-asset rows) fall back to that round's
    mid-round pick value, a documented estimate consistent with this
    project's existing style of flagged approximations (e.g.
    class_quality's maturity-share estimate).
  - Players: Player_IQ.systems.value_model.PlayerValueModel.value_report
    ()['current_jj_value'], which already expresses player value in the same
    JJ-chart points picks are priced in. Needs the player's position,
    stats and age at the time of the trade, which trades.csv doesn't
    carry:
      - Position and stats come from the ESPN stats cache (the latest
        season on record at or before the trade). The player is found
        by ESPN id (the trade's PFR id -> Core.players -> ESPN id),
        falling back to the name.
      - Age comes from the birth date in Core.players, on the trade
        date. Phase 15.1: before this, age came from the stats cache,
        whose `age` column the ESPN scrape never filled, so every player
        was skipped and only picks counted.
    A player with no stats-cache record at or before the trade can't be
    priced and is dropped from that trade's valuation. The stats cache
    starts in 2015, so this is common for older trades: a real, honest
    coverage gap (each asset's `unpriced_reason` says why), not a bug.
"""

from __future__ import annotations

import re
from datetime import date

import pandas as pd

from Core.players import age_on, clean_id, load_player_directory
from Draft_IQ.systems.draft_value import get_pick_value
from GM_IQ.systems.tenure_resolver import tenure_rows

# Representative "middle of the round" overall pick, used only for
# unresolved future/conditional picks with no exact number yet.
_ROUND_MIDPOINT_PICK = {r: (r - 1) * 32 + 16 for r in range(1, 8)}

NO_STATS = "no stats on record before the trade"
NO_AGE = "no birth date on record"
NO_NAME = "no player name"


def _normalise_name(name: str) -> str:
    n = re.sub(r"[^a-z ]", "", str(name).lower().strip())
    return re.sub(r"\s+(jr|sr|ii|iii|iv|v)$", "", n).strip()


def _pick_asset_value(row) -> float:
    if pd.notna(row.pick_number):
        return get_pick_value(int(row.pick_number))
    round_ = int(row.pick_round) if pd.notna(row.pick_round) else 7
    return get_pick_value(_ROUND_MIDPOINT_PICK.get(round_, 224))


def _is_pick(row) -> bool:
    return pd.notna(row.pick_round) or pd.notna(row.pick_number)


def trade_day(row) -> date:
    """The trade's date; when it's missing, Sept 1 of its season (roughly when ages matter)."""
    raw = getattr(row, "trade_date", None)
    if raw is not None and pd.notna(raw):
        try:
            return pd.Timestamp(raw).date()
        except (ValueError, TypeError):
            pass
    return date(int(row.season), 9, 1)


def _prepare_stats(stats_df: pd.DataFrame) -> pd.DataFrame:
    prepared = stats_df.copy()
    prepared["_norm"] = prepared["player_name"].apply(_normalise_name) if len(prepared) else pd.Series(dtype=str)
    if "espn_id" in prepared.columns:
        prepared["_espn"] = prepared["espn_id"].map(clean_id)
    else:
        prepared["_espn"] = None
    return prepared


def _resolve_player_at_trade(row, stats_df: pd.DataFrame, directory) -> tuple[tuple | None, str | None]:
    """
    -> ((stats_name, position, age_at_trade, birth_date), None) or (None, reason).
    stats_df must come from _prepare_stats.
    """
    season = int(row.season)
    before = stats_df[stats_df["season"] <= season]
    person = directory.find(pfr_id=getattr(row, "pfr_id", None)) if directory else None

    matches = pd.DataFrame()
    if person and person.get("espn_id"):
        matches = before[before["_espn"] == person["espn_id"]]
    if matches.empty:
        name = getattr(row, "pfr_name", None)
        if not name or pd.isna(name):
            return None, NO_NAME
        matches = before[before["_norm"] == _normalise_name(name)]
    if matches.empty:
        return None, NO_STATS

    latest = matches.sort_values("season").iloc[-1]
    if person is None and directory is not None:   # found by name: the stats row's ESPN id gives the birth date
        person = directory.find(espn_id=latest["_espn"])

    age = age_on(person.get("birth_date"), trade_day(row)) if person else None
    if age is None and pd.notna(latest.get("age")):  # old fixtures / a future stats scrape that fills age
        age = float(latest["age"]) + (season - int(latest["season"]))
    if age is None:
        return None, NO_AGE
    birth_date = person.get("birth_date") if person else None
    return (str(latest["player_name"]), str(latest["position"]), age, birth_date), None


def price_trade_assets(trades_df: pd.DataFrame, stats_df: pd.DataFrame, model, benchmarks: dict,
                       directory=None) -> pd.DataFrame:
    """
    A copy of trades_df with each asset priced once, adding:
      value           JJ-chart points, NaN when the asset can't be priced
      asset_kind      "pick" or "player"
      position, age   for a priced player
      stats_name      his name in the stats cache, birth_date (when known)
      unpriced_reason why a player couldn't be priced (else None)
    The player directory loads only if there's a player asset to price.
    """
    from Player_IQ.systems.features import prepare_stats_for_inference

    out = trades_df.copy()
    out["asset_kind"] = ["pick" if _is_pick(r) else "player" for r in out.itertuples()]
    out["value"] = float("nan")
    out["position"] = None
    out["age"] = float("nan")
    out["stats_name"] = None
    out["birth_date"] = None
    out["unpriced_reason"] = None

    picks = out["asset_kind"] == "pick"
    out.loc[picks, "value"] = [_pick_asset_value(r) for r in out[picks].itertuples()]
    if not (~picks).any():
        return out

    if directory is None:
        directory = load_player_directory()
    prepared = _prepare_stats(stats_df)
    stats_for_model, stats_index = prepare_stats_for_inference(stats_df)
    memo: dict = {}

    for idx, r in zip(out.index[~picks], out[~picks].itertuples()):
        resolved, reason = _resolve_player_at_trade(r, prepared, directory)
        if resolved is None:
            out.at[idx, "unpriced_reason"] = reason
            continue
        stats_name, position, age, birth_date = resolved
        report = model.value_report(stats_name, position, age, stats_for_model, benchmarks,
                                    current_year=int(r.season), stats_index=stats_index, memo=memo)
        out.at[idx, "value"] = float(report["current_jj_value"])
        out.at[idx, "position"] = position
        out.at[idx, "age"] = age
        out.at[idx, "stats_name"] = stats_name
        out.at[idx, "birth_date"] = birth_date
    return out


def gm_trades(
    tenures_df: pd.DataFrame,
    trades_df: pd.DataFrame,
    stats_df: pd.DataFrame,
    model,
    benchmarks: dict,
    directory=None,
    history_df: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """
    Per (gm_id, trade_id): net JJ value gained/given and hit (net > 0).

    Phase 15.2: assets are valued "at the time" by the trade grader
    (Market_IQ.systems.trade_grades): future picks at their round's
    middle, players at the price teams really pay in picks. Before, players
    were counted at the value model's raw points, which run several times
    that price and favored GMs who traded for players.

    A trade with unvalued assets on either side is still scored using
    whatever assets DID price (an unvalued depth player counts as 0).
    history_df: OTC contract history (loaded if a trade has a player and
    it isn't given).
    """
    from Market_IQ.systems.trade_grades import grade_inputs, value_assets

    tagged = tenure_rows(tenures_df, trades_df, team_col="gave", season_col="season")
    if tagged.empty:
        return pd.DataFrame(columns=["gm_id", "decision_weight", "trade_id", "season", "net_value", "hit"])

    subset = trades_df[trades_df["trade_id"].isin(tagged["trade_id"].unique())]
    has_players = bool((subset["pick_round"].isna() & subset["pick_number"].isna()).any())
    if history_df is None and not has_players:
        history_df = pd.DataFrame(columns=["player_name", "team", "position", "signed_year", "cap_pct"])
    inputs = grade_inputs(stats_df, model, benchmarks, directory=directory, history_df=history_df)
    priced = value_assets(subset, inputs, hindsight=False).rename(columns={"value_then": "value"})

    rows = []
    for (gm_id, trade_id), grp in tagged.groupby(["gm_id", "trade_id"]):
        teams = grp["gave"].unique()
        assets = priced[priced["trade_id"] == trade_id]
        gave_value = assets.loc[assets["gave"].isin(teams), "value"].sum()          # NaN (unpriced) skipped
        received_value = assets.loc[assets["received"].isin(teams), "value"].sum()
        net = float(received_value - gave_value)
        rows.append({
            "gm_id": gm_id,
            "decision_weight": float(grp["decision_weight"].iloc[0]),
            "trade_id": trade_id,
            "season": int(grp["season"].iloc[0]),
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
    directory=None,
    history_df: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Per gm_id: total_trades, hits, trades_hit_rate, trades_net_value_per_trade."""
    trades = gm_trades(tenures_df, trades_df, stats_df, model, benchmarks, directory, history_df)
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
