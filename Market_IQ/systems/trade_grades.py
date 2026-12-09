"""
Market_IQ/systems/trade_grades.py: "Who Won the Trade?" grades (Phase 15.2).

Pure Python, no Django. Every real trade (nflverse, 2002-present) gets two
grades per team, both in Jimmy Johnson chart points, the currency teams
trade picks in.

AT THE TIME: what each side was worth on the day of the trade.
  - A pick in a draft whose order was set by the trade date (pick year
    <= trade year): its real slot on the JJ chart.
  - A pick in a later draft: nobody knew the slot yet, so its round's
    middle pick. (nflverse fills in the final slot afterward; using it
    would grade with hindsight.)
  - A player: his market price in picks, market_price() of the Player_IQ
    value model's worth on his stats up to the trade
    (GM_IQ.systems.trades.price_trade_assets). The price curve was fitted
    on 352 real trades of one player for picks (Phase 15.2):
      - Teams pay for talent; salary barely moves the price (worth minus
        contract didn't track what was paid at all).
      - The price is steep, like the pick chart itself: a star costs far
        more than two good starters.
      - Age matters as much as talent: each year past his prime (his
        position's peak age + 1, from Player_IQ's age curves: QB 30, RB 24,
        WR 26 ...) cuts the price by about 40%, because a trade buys the
        years a player has left. Old veterans really do go for 3rd-round
        picks, and a 33-year-old QB is still in his prime. Younger players
        count as in their prime: good young players are rarely traded, so
        there's no data to price a youth premium.
      - Fit: reduced major axis on the log scale (it allows for the
        model's own error), alternating with the age slope until both
        settle. It prices those trades to a median of 18 points.
      - Salary doesn't move the price of a fairly paid player (neither
        worth minus contract nor an overpay penalty fit the prices). But a
        contract far above his worth is a liability (liability()): the
        user's rule from the Brock Osweiler salary dump, where Houston
        paid a 2nd-round pick to move him. Only 3 such dumps are in the
        data, so it's a stated rule anchored on Osweiler, not a fit. A
        player's value can go negative.
  - A player the model can't value (no stats: mostly offensive linemen,
    kickers, and anyone traded before the 2015 stats start):
      - a depth player counts as 0: a veteran on under DEPTH_CAP_PCT of
        the cap, or a rookie-deal player drafted after round
        DEPTH_DRAFT_ROUND (or undrafted).
      - anyone else means the trade isn't graded. Estimates were tried and
        rejected: contracts and draft slots gave absurd prices for old
        veterans and busts (Favre, Greg Robinson). Since 2015, 80% of
        trades are graded; before 2015, the pick-only ones.

WITH HINDSIGHT: what each side turned out to be.
  - A pick: where the player taken with it goes in a redraft of his
    class (Draft_IQ.systems.class_quality.redraft_ranks), valued at that
    slot. Classes with under 3 seasons played are an early read. A pick
    the team traded away again before using it counts at its chart value
    on the day they traded it.
  - A player: the market price (at his age on the trade date) of the value model's worth on his stats through
    his last season with the team that got him (up to 5 seasons), times
    his share of two full seasons of games for them (a half-season rental
    counts a quarter). Never played for them: 0.
  - Too soon (no completed season since): the "at the time" value
    carries over, labeled as such. A depth player stays at 0.

GRADE: each team's net gain, received - given. Near zero is a B for both
sides. NET_BANDS were set once from the spread of all real trades (see
Phase 15.2 in docs/ideas/who-won-the-trade.md). A trade moving under
MINOR_TOTAL points in all is too small to grade, and one with a player
we can't value isn't graded (not_graded_reason names him).

Known limits:
  - The value model underrates stars, running backs and defensive
    tackles (it regresses toward average; sharpening it is on the
    roadmap), so a trade for one can grade worse than the public verdict.
  - Bad-contract liabilities are a rule anchored on one trade
    (Osweiler), not fitted.
  - A "both teams won" trade (a Super Bowl for one side, a haul for the
    other) still gets one winner: championships aren't counted.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date

import pandas as pd

from Core.franchise import canonical_franchise_id
from Core.players import age_on
from Draft_IQ.systems.class_quality import canonical_position_group, redraft_ranks, _prepare
from Draft_IQ.systems.draft_value import get_pick_value
from GM_IQ.systems.trades import _ROUND_MIDPOINT_PICK, _normalise_name, price_trade_assets, trade_day

# |net gain| in JJ points -> (winner's grade, loser's grade); under the first band is even (B/B).
NET_BANDS: list[tuple[float, str, str]] = [
    (1200.0, "A+", "F"), (700.0, "A", "D"), (350.0, "A-", "C"), (150.0, "B+", "B-"),
]
MINOR_TOTAL = 100.0          # JJ points moved (absolute, both sides); about one mid-3rd-round pick
LEAGUE_MIN_CAP_PCT = 0.4     # league-minimum salary as % of the cap, when no contract is on file
# Market price of a player in JJ points (fit 2026-12-08 on the 284 single-player-for-picks trades with a
# positive price): exp(MARKET_LOG_C + MARKET_K * ln(worth) + MARKET_AGE_SLOPE * years_past_prime), capped.
# years_past_prime = age - (his position's peak age + 1), from Player_IQ's age curves (QB 30, RB 24, WR 26,
# OL 28 ...), kept to 0..MARKET_MAX_YEARS_PAST. Younger than that counts as 0: few good young players are
# ever traded, so there's no data to price a youth premium.
MARKET_LOG_C = -11.170
MARKET_K = 2.596
MARKET_AGE_SLOPE = -0.473    # per year past his prime: x0.62
MARKET_MAX_YEARS_PAST = 8.0
# A contract well above a player's worth is a liability (the user's point, 2026-12-08: Brock Osweiler had
# negative trade value; Houston paid a 2nd-round pick to move him). Only 3 player-for-picks trades are such
# dumps, too few to fit, so this is a stated rule anchored on Osweiler (about 400 points to move ~1,450 a
# year of overpay with years left), not a fit.
LIABILITY_RATE = 0.14
LIABILITY_YEARS = 2          # at most this many years of the overpay count
MARKET_PRICE_CAP = 6000.0    # two #1 overall picks; the curve isn't trusted beyond its data
FULL_CREDIT_GAMES = 34       # two 17-game seasons
HINDSIGHT_SEASONS = 5        # seasons after the trade that count toward a player's hindsight
ROOKIE_DEAL_SEASONS = 4      # years after the draft a player can still be on his rookie deal
DEPTH_CAP_PCT = 1.5          # an unvalued veteran paid under this % of the cap is a depth player (counts 0)
DEPTH_DRAFT_ROUND = 3        # an unvalued rookie-deal player drafted after this round is a depth player

# How a value was reached (shown on the card).
THEN_SLOT, THEN_ROUND, THEN_MODEL, THEN_DEPTH = "pick slot", "round estimate", "value model", "depth player"
NOW_REDRAFT, NOW_REDRAFT_EARLY, NOW_PRODUCTION, NOW_NO_GAMES, NOW_TOO_SOON, NOW_FLIPPED = (
    "redraft", "early redraft", "production", "never played for them", "too soon", "traded again")


def contract_years_left(deal, season: int) -> float | None:
    """Seasons left on a contract from `season` on (its signing year counts as year 1)."""
    if deal is None or pd.isna(deal.get("years")) or pd.isna(deal.get("signed_year")):
        return None
    return float(max(0, int(deal["signed_year"]) + int(deal["years"]) - int(season)))


def liability(cost: float | None, worth: float, years_left: float | None) -> float:
    """
    JJ points a bad contract costs whoever takes it on: LIABILITY_RATE x what he's paid above his worth
    (both on the value model's scale) x up to LIABILITY_YEARS of it. 0 for a fair or cheap deal.
    """
    if cost is None or pd.isna(cost):
        return 0.0
    years = LIABILITY_YEARS if years_left is None else min(LIABILITY_YEARS, max(1.0, years_left))
    return LIABILITY_RATE * max(0.0, float(cost) - float(worth)) * years


def years_past_prime(age: float | None, position: str | None) -> float:
    """Years past his position's peak age + 1 (0 when unknown or younger), capped at MARKET_MAX_YEARS_PAST."""
    from Player_IQ.systems.age_curves import peak_age_for

    if age is None or pd.isna(age):
        return 0.0
    peak = peak_age_for(position if isinstance(position, str) and position else "OTHER")
    return min(MARKET_MAX_YEARS_PAST, max(0.0, float(age) - peak - 1.0))


def market_price(worth: float, age: float | None, position: str | None = None) -> float:
    """What teams pay in picks (JJ points) for a player of this worth (value model scale), age and position."""
    log_price = (MARKET_LOG_C + MARKET_K * math.log(max(float(worth), 1.0))
                 + MARKET_AGE_SLOPE * years_past_prime(age, position))
    return min(MARKET_PRICE_CAP, math.exp(log_price))


def grade_for(net: float | None) -> str | None:
    """A team's grade from its net gain in a trade."""
    if net is None or pd.isna(net):
        return None
    for floor, winner, loser in NET_BANDS:
        if abs(net) >= floor:
            return winner if net > 0 else loser
    return "B"


def _ordinal(n: int) -> str:
    return {1: "1st", 2: "2nd", 3: "3rd"}.get(n, f"{n}th")


def asset_label(row) -> str:
    if row.asset_kind == "pick":
        year = int(row.pick_season) if pd.notna(row.pick_season) else None
        rnd = _ordinal(int(row.pick_round)) if pd.notna(row.pick_round) else "late-round"
        num = f" (#{int(row.pick_number)})" if pd.notna(row.pick_number) else ""
        return f"{year or ''} {rnd}{num}".strip()
    name = row.pfr_name if isinstance(row.pfr_name, str) and row.pfr_name else "Unnamed player"
    return name


@dataclass
class GradeInputs:
    """Everything the grader reads, loaded once (load_grade_inputs) and reused."""
    stats_df: pd.DataFrame
    model: object
    benchmarks: dict
    directory: object
    draft_df: pd.DataFrame
    history_df: pd.DataFrame
    last_stats_season: int
    cap_now: float


def grade_inputs(stats_df: pd.DataFrame, model, benchmarks: dict, directory=None,
                 history_df: pd.DataFrame | None = None, draft_df: pd.DataFrame | None = None) -> GradeInputs:
    """GradeInputs from data a caller already has (the GM index). Contract history loads if not given."""
    meta = getattr(model, "_meta", None)
    if history_df is None:
        from Market_IQ.data_scraping.scrape_contract_history import load_history_cache
        history_df = load_history_cache()
    return GradeInputs(
        stats_df=stats_df, model=model, benchmarks=benchmarks, directory=directory,
        draft_df=draft_df if draft_df is not None else pd.DataFrame(),
        history_df=history_df,
        last_stats_season=int(stats_df["season"].max()) if len(stats_df) else 0,
        cap_now=float(meta.get("cap_now", 300.0)) if isinstance(meta, dict) else 300.0,
    )


def load_grade_inputs() -> GradeInputs:
    from Core.players import load_player_directory
    from Draft_IQ.data_scraping.scrape_draft_history import load_draft_history
    from Market_IQ.data_scraping.scrape_contract_history import load_history_cache
    from Market_IQ.data_scraping.scrape_contracts import load_contracts_cache
    from Market_IQ.systems.market_value import build_benchmarks
    from Player_IQ.data_scraping.scrape_player_stats import load_stats_cache
    from Player_IQ.systems.value_model import PlayerValueModel

    stats = load_stats_cache()
    model = PlayerValueModel.load()
    return GradeInputs(
        stats_df=stats,
        model=model,
        benchmarks=build_benchmarks(load_contracts_cache()),
        directory=load_player_directory(),
        draft_df=load_draft_history(),
        history_df=load_history_cache(),
        last_stats_season=int(stats["season"].max()),
        cap_now=float(getattr(model, "_meta", {}).get("cap_now", 300.0)),
    )


# --- at the time ---------------------------------------------------------

def _pick_then(row) -> tuple[float, str]:
    known = pd.notna(row.pick_number) and (
        pd.isna(row.pick_season) or int(row.pick_season) <= trade_day(row).year)
    if known:
        return get_pick_value(int(row.pick_number)), THEN_SLOT
    rnd = int(row.pick_round) if pd.notna(row.pick_round) else 7
    return get_pick_value(_ROUND_MIDPOINT_PICK.get(rnd, 224)), THEN_ROUND


def _franchise_from_nickname(nickname) -> str | None:
    from Core.franchise import canonical_franchise_id_from_nickname
    return canonical_franchise_id_from_nickname(nickname) if isinstance(nickname, str) else None


class _Contracts:
    """A player's latest contract signed by a given season (OTC history), and its cost in JJ points."""

    def __init__(self, inputs: GradeInputs):
        from Player_IQ.systems.value_model import _jj_from_aav

        self._jj_from_aav = _jj_from_aav
        self._inputs = inputs
        history = inputs.history_df.copy()
        history["_norm"] = history["player_name"].map(_normalise_name)
        history["_group"] = history["position"].map(canonical_position_group)
        history["_franchise"] = history["team"].map(_franchise_from_nickname)
        self._by_name = {k: g.sort_values("signed_year") for k, g in history.groupby("_norm")}

    def latest(self, names, position, season: int, team: str | None = None):
        """
        His latest deal signed before `season`, or during it with `team` (a deal
        signed that year with anyone else came after the trade, like an extension
        from the team that got him).
        """
        franchise = canonical_franchise_id(team) if team else None
        for name in names:
            if not isinstance(name, str) or not name:
                continue
            deals = self._by_name.get(_normalise_name(name))
            if deals is None:
                continue
            earlier = deals["signed_year"] < season
            same_year = deals["signed_year"] == season
            if franchise is not None:
                same_year &= deals["_franchise"] == franchise
            deals = deals[earlier | same_year]
            if position:
                same = deals[deals["_group"] == canonical_position_group(position)]
                deals = same if not same.empty else deals
            if not deals.empty:
                return deals.iloc[-1]
        return None

    def cost(self, deal) -> float:
        """JJ points of a contract's yearly cost, in today's cap dollars (league minimum when unknown)."""
        cap_pct = float(deal["cap_pct"]) if deal is not None and pd.notna(deal["cap_pct"]) else LEAGUE_MIN_CAP_PCT
        return float(self._jj_from_aav(cap_pct / 100.0 * self._inputs.cap_now, self._inputs.benchmarks)[0])


def _draft_info(person) -> tuple[int | None, int | None]:
    """(draft year, draft round) from the player directory; (None, None) when unknown or undrafted."""
    if not person or not person.get("draft_year"):
        return None, None
    rnd = int(float(person["draft_round"])) if person.get("draft_round") else None
    return int(float(person["draft_year"])), rnd


def _player_then(row, person, contracts: _Contracts) -> dict:
    """At-the-time market price for a player; 0 for an unvalued depth player; None when we can't value him."""
    season = int(row.season)
    names = [row.pfr_name, row.stats_name, (person or {}).get("display_name")]
    position = row.position if isinstance(row.position, str) else (person or {}).get("position")
    deal = contracts.latest(names, position, season, team=row.gave)
    cost = contracts.cost(deal) if deal is not None else None

    if pd.notna(row.value):
        worth = float(row.value)
        years_left = contract_years_left(deal, season)
        return {"worth_then": worth, "cost_then": cost, "years_left": years_left,
                "liability_then": liability(cost, worth, years_left),
                "value_then": market_price(worth, row.age, row.position) - liability(cost, worth, years_left),
                "then_basis": THEN_MODEL}

    draft_year, draft_round = _draft_info(person)
    on_rookie_deal = person is not None and (
        draft_year is None and person.get("rookie_season") and season - int(float(person["rookie_season"])) <= 2
        or draft_year is not None and (
            (deal is not None and int(deal["signed_year"]) <= draft_year)
            or (deal is None and season - draft_year <= ROOKIE_DEAL_SEASONS)))
    depth = (
        (on_rookie_deal and (draft_round is None or draft_round > DEPTH_DRAFT_ROUND))
        or (not on_rookie_deal and deal is not None and pd.notna(deal["cap_pct"])
            and float(deal["cap_pct"]) < DEPTH_CAP_PCT))
    if depth:
        return {"cost_then": cost, "value_then": 0.0, "then_basis": THEN_DEPTH}
    return {"cost_then": cost, "value_then": None, "then_basis": None}


# --- with hindsight ------------------------------------------------------

class _Redrafts:
    """redraft_ranks() per class, computed once each."""

    def __init__(self, draft_df: pd.DataFrame):
        self._prepared = _prepare(draft_df, max_pick=None)
        self._by_season: dict[int, dict[int, tuple[int, str]]] = {}

    def slot(self, season: int, pick: int) -> tuple[int, str] | None:
        if season not in self._by_season:
            ranks = redraft_ranks(None, season, _prepared_all=self._prepared)
            self._by_season[season] = {int(r.pick): (int(r.redraft_slot), r.status) for r in ranks.itertuples()}
        return self._by_season[season].get(int(pick))


def _pick_now(row, value_then: float, redrafts: _Redrafts) -> tuple[float, str]:
    if pd.isna(row.pick_season) or pd.isna(row.pick_number):
        return value_then, NOW_TOO_SOON
    found = redrafts.slot(int(row.pick_season), int(row.pick_number))
    if found is None or found[1] == "NO DATA":
        return value_then, NOW_TOO_SOON
    slot, status = found
    return get_pick_value(slot), (NOW_REDRAFT if status == "FINAL" else NOW_REDRAFT_EARLY)


def _team_share(team_field: str, franchise: str) -> float:
    """Share of a stats row's games played for `franchise` ('PIT/MIA' splits evenly)."""
    teams = [t for t in str(team_field).split("/") if t]
    if not teams:
        return 0.0
    hits = sum(1 for t in teams if canonical_franchise_id(t) == franchise)
    return hits / len(teams)


def _player_now(row, inputs: GradeInputs, prepared_stats: pd.DataFrame, stats_for_model, stats_index,
                memo, cost_then: float | None = None, years_left: float | None = None) -> dict:
    """
    Hindsight: the market price of what he showed for the team that got him, times playing time,
    minus the liability of his contract against what he actually gave them (all of it if he never played).
    """
    season = int(row.season)
    if season > inputs.last_stats_season:
        return {"now_basis": NOW_TOO_SOON}
    franchise = canonical_franchise_id(row.received)
    mine = prepared_stats[(prepared_stats["_norm"] == _normalise_name(row.stats_name))
                          & prepared_stats["season"].between(season, season + HINDSIGHT_SEASONS - 1)]
    shares = mine["team"].map(lambda t: _team_share(t, franchise)) if not mine.empty else pd.Series(dtype=float)
    games = float((pd.to_numeric(mine["games"], errors="coerce").fillna(0) * shares).sum()) if not mine.empty else 0.0
    if games <= 0:
        return {"value_now": -liability(cost_then, 0.0, years_left), "now_basis": NOW_NO_GAMES,
                "games_for_them": 0.0}

    last = int(mine.loc[shares > 0, "season"].max())
    age = age_on(row.birth_date, date(last, 12, 31)) if isinstance(row.birth_date, str) else None
    if age is None:
        age = float(row.age) + (last - season)
    report = inputs.model.value_report(row.stats_name, row.position, age, stats_for_model, inputs.benchmarks,
                                       current_year=last + 1, stats_index=stats_index, memo=memo)
    worth = float(report["current_jj_value"])
    playing_time = min(1.0, games / FULL_CREDIT_GAMES)
    return {"worth_now": worth, "games_for_them": games,
            "value_now": market_price(worth, row.age, row.position) * playing_time
            - liability(cost_then, worth * playing_time, years_left),
            "now_basis": NOW_PRODUCTION}


def _pick_flips(priced: pd.DataFrame) -> dict:
    """
    (pick_season, pick_number, team, trade_id) -> the later trade row where that
    team traded the same pick away again (the first one after this trade).
    """
    picks = priced[(priced["asset_kind"] == "pick") & priced["pick_number"].notna() & priced["pick_season"].notna()]
    picks = picks.assign(day=[trade_day(r) for r in picks.itertuples()]).sort_values(["day", "trade_id"])
    gave = {}
    for r in picks.itertuples():
        gave.setdefault((r.pick_season, r.pick_number, r.gave), []).append(r)
    flips = {}
    for r in picks.itertuples():
        for later in gave.get((r.pick_season, r.pick_number, r.received), []):
            if (later.day, later.trade_id) > (r.day, r.trade_id):
                flips[(r.pick_season, r.pick_number, r.received, r.trade_id)] = later
                break
    return flips


# --- grading -------------------------------------------------------------

def fix_pick_numbers(trades_df: pd.DataFrame, draft_df: pd.DataFrame) -> pd.DataFrame:
    """
    The nflverse trades file sometimes lists two different picks under one
    pick number (2022 PHI-NO: #16 and #19 both written as #19). When a
    duplicated row names the player drafted with it, his real slot comes
    from the draft data. Duplicates that name no player are left alone.
    """
    keys = ["trade_id", "gave", "received", "pick_season", "pick_number"]
    picks = trades_df["pick_number"].notna()
    dup = picks & trades_df.duplicated(keys, keep=False) & trades_df["pfr_id"].notna()
    if not dup.any() or draft_df is None or not len(draft_df) or "pfr_player_id" not in draft_df:
        return trades_df
    slot = {(int(r.season), r.pfr_player_id): (int(r.round), int(r.pick))
            for r in draft_df.dropna(subset=["pfr_player_id"]).itertuples()}
    fixed = trades_df.copy()
    for i in fixed.index[dup]:
        found = slot.get((int(fixed.at[i, "pick_season"]), fixed.at[i, "pfr_id"]))
        if found:
            fixed.at[i, "pick_round"], fixed.at[i, "pick_number"] = float(found[0]), float(found[1])
    return fixed


def value_assets(trades_df: pd.DataFrame, inputs: GradeInputs, hindsight: bool = True) -> pd.DataFrame:
    """
    One row per asset: label, value_then/then_basis, value_now/now_basis
    (JJ points), plus worth/cost for players the model valued.
    hindsight=False skips the "with hindsight" values (the GM index judges
    decisions as of the trade).
    """
    from GM_IQ.systems.trades import _prepare_stats
    from Player_IQ.systems.features import prepare_stats_for_inference

    trades_df = fix_pick_numbers(trades_df, inputs.draft_df)
    has_players = bool((trades_df["pick_round"].isna() & trades_df["pick_number"].isna()).any())
    if has_players and inputs.directory is None:
        from Core.players import load_player_directory
        inputs.directory = load_player_directory()
    priced = price_trade_assets(trades_df, inputs.stats_df, inputs.model, inputs.benchmarks, inputs.directory)
    contracts = _Contracts(inputs) if has_players else None
    if has_players and hindsight:
        prepared_stats = _prepare_stats(inputs.stats_df)
        stats_for_model, stats_index = prepare_stats_for_inference(inputs.stats_df)
    memo: dict = {}
    redrafts = _Redrafts(inputs.draft_df) if hindsight else None
    flips = _pick_flips(priced) if hindsight else {}

    rows = []
    for r in priced.itertuples():
        out = {"label": asset_label(r)}
        if r.asset_kind == "pick":
            then, then_basis = _pick_then(r)
            out.update(value_then=then, then_basis=then_basis)
            if hindsight:
                flipped = flips.get((r.pick_season, r.pick_number, r.received, r.trade_id))
                now, now_basis = ((_pick_then(flipped)[0], NOW_FLIPPED) if flipped is not None
                                  else _pick_now(r, then, redrafts))
                out.update(value_now=now, now_basis=now_basis)
        else:
            person = inputs.directory.find(pfr_id=getattr(r, "pfr_id", None))
            out.update(_player_then(r, person, contracts))
            if not hindsight:
                pass
            elif out["then_basis"] == THEN_MODEL:
                out.update(_player_now(r, inputs, prepared_stats, stats_for_model, stats_index, memo,
                                       out.get("cost_then"), out.get("years_left")))
                if out["now_basis"] == NOW_TOO_SOON:
                    out["value_now"] = out["value_then"]
            elif out["then_basis"] == THEN_DEPTH:
                out.update(value_now=0.0, now_basis=THEN_DEPTH)
        rows.append(out)

    extra = pd.DataFrame(rows, index=priced.index)
    return pd.concat([priced.drop(columns=["value"]), extra], axis=1)


def _join(items: list[str]) -> str:
    if not items:
        return "nothing"
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def _side_summary(got: pd.DataFrame, n: int = 3) -> str:
    order = got.assign(v=got["value_then"].abs().fillna(float("inf"))).sort_values("v", ascending=False)
    top = order["label"].tolist()
    if len(top) > n:
        return ", ".join(top[:n]) + f" and {len(top) - n} more"
    return _join(top)


def grade_sides(assets: pd.DataFrame) -> pd.DataFrame:
    """One row per (trade, team): received, given, net and grade for both views."""
    rows = []
    for trade_id, grp in assets.groupby("trade_id", sort=False):
        teams = sorted(set(grp["gave"]) | set(grp["received"]))
        moved = float(grp["value_then"].abs().sum())
        minor = moved < MINOR_TOTAL
        unvalued = grp[grp["value_then"].isna()]
        not_graded = None
        if not unvalued.empty:
            names = sorted(set(unvalued["label"]))
            not_graded = "We can't value " + _join(names) + " yet" + (
                " (no stats before 2015)" if int(grp["season"].iloc[0]) < 2015 else "")
        for team in teams:
            got, gave = grp[grp["received"] == team], grp[grp["gave"] == team]
            side = {"trade_id": int(trade_id), "season": int(grp["season"].iloc[0]),
                    "trade_date": grp["trade_date"].iloc[0], "team": team,
                    "got": _side_summary(got), "gave": _side_summary(gave)}
            for view in ("then", "now"):
                received = float(got[f"value_{view}"].sum())
                given = float(gave[f"value_{view}"].sum())
                net = received - given
                side.update({f"received_{view}": received, f"given_{view}": given, f"net_{view}": net,
                             f"grade_{view}": None if (minor or not_graded) else grade_for(net)})
            involved = pd.concat([got, gave])
            side["not_graded_reason"] = not_graded
            side["estimated"] = int(involved["then_basis"].isin([THEN_ROUND, THEN_DEPTH]).sum())
            side["hindsight_ready"] = bool(involved["now_basis"].isin(
                [NOW_REDRAFT, NOW_PRODUCTION, NOW_NO_GAMES]).any())
            side["minor"] = minor
            rows.append(side)
    return pd.DataFrame(rows)


def verdict(sides: pd.DataFrame, view: str = "then") -> str:
    """'SEA won', 'About even', 'Too small to grade' or 'Not graded yet' for one trade's sides."""
    if sides["not_graded_reason"].notna().any():
        return "Not graded yet"
    if sides["minor"].any():
        return "Too small to grade"
    best = sides.sort_values(f"net_{view}", ascending=False).iloc[0]
    if best[f"grade_{view}"] in ("B", None):
        return "About even"
    return f"{best['team']} won"


def grade_trades(trades_df: pd.DataFrame, inputs: GradeInputs | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(assets, sides) for every trade in trades_df."""
    inputs = inputs or load_grade_inputs()
    assets = value_assets(trades_df, inputs)
    return assets, grade_sides(assets)


# --- outcome: "Did they get their guy?" (Phase 15.3) ------------------------

STARTER_GAMES = 9            # games started in a season to count as that season's starter
OUTCOME_SEASONS = 5          # seasons after the trade (or the draft) that count
OUTCOME_HIT_SEASONS = 3      # starter seasons for "they got their guy" (fewer if fewer have been played)
OUTCOME_MIN_SEASONS = 2      # seasons played since, before we say anything


def _starter_seasons(name: str, franchise: str, first: int, prepared_stats: pd.DataFrame) -> list[int]:
    """Seasons (first .. first+OUTCOME_SEASONS-1) he started STARTER_GAMES+ games for `franchise`."""
    rows = prepared_stats[(prepared_stats["_norm"] == _normalise_name(name))
                          & prepared_stats["season"].between(first, first + OUTCOME_SEASONS - 1)]
    rows = rows.loc[rows["team"].map(lambda t: _team_share(t, franchise) == 1.0).astype(bool)]
    started = pd.to_numeric(rows["games_started"], errors="coerce").fillna(0)
    return sorted(int(s) for s in rows.loc[started >= STARTER_GAMES, "season"].unique())


def _outcome_text(f: dict) -> str:
    n = f["seasons"]
    seasons = f"{n} season{'s' if n != 1 else ''}"
    qb = f["position"] == "QB"
    if f["via"]:
        span = f"{seasons} as a starter in his career" if f["career"] else f"started {seasons} for them"
        if qb:
            span = f"their starting QB, {span}"
        return f"Drafted {f['name']} with the {f['via']}: {span}"
    return f"{f['name']} was their starting QB for {seasons}" if qb else f"{f['name']} started {seasons} for them"


def _seasons_played(first: int, inputs: GradeInputs) -> int:
    """Seasons from `first` that have stats, up to OUTCOME_SEASONS."""
    return max(0, min(OUTCOME_SEASONS, inputs.last_stats_season - first + 1))


def team_outcomes(assets: pd.DataFrame, inputs: GradeInputs) -> pd.DataFrame:
    """
    One row per (trade, team): did anything they got become a multi-season starter for them?
      - a player: his seasons as a starter for them after the trade
      - a pick: the player they drafted with it (if they used it themselves)
    The headline is a QB if they got a starting QB, else whoever started the most seasons.
    Stated as a fact (starter seasons, from games started), not a judgment of how good he was.
    The stats start in 2015; earlier picks use the draft data's career starter seasons.
    """
    from GM_IQ.systems.trades import _prepare_stats

    stats = _prepare_stats(inputs.stats_df) if len(inputs.stats_df) else pd.DataFrame(
        columns=["_norm", "season", "team", "games_started"])
    draft = inputs.draft_df
    draft_by_slot = ({(int(r.season), int(r.pick)): r for r in draft.itertuples()} if len(draft) else {})
    first_stats = int(stats["season"].min()) if len(stats) else 9999

    rows = []
    for (trade_id, team), got in assets.groupby(["trade_id", "received"], sort=False):
        franchise = canonical_franchise_id(team)
        season = int(got["season"].iloc[0])
        found, too_soon = [], False
        for r in got.itertuples():
            if r.asset_kind == "player":
                if season > inputs.last_stats_season:
                    too_soon = True
                    continue
                name = r.stats_name if isinstance(r.stats_name, str) else r.pfr_name
                if not isinstance(name, str) or season + OUTCOME_SEASONS - 1 < first_stats:
                    continue
                if _seasons_played(season, inputs) < OUTCOME_MIN_SEASONS:
                    too_soon = True
                    continue
                seasons = _starter_seasons(name, franchise, season, stats)
                pos = r.position if isinstance(r.position, str) else None
                found.append({"name": name, "position": pos, "seasons": len(seasons), "via": None,
                              "needed": min(OUTCOME_HIT_SEASONS, _seasons_played(season, inputs)),
                              "career": False})
            elif pd.notna(r.pick_season) and pd.notna(r.pick_number):
                pick = draft_by_slot.get((int(r.pick_season), int(r.pick_number)))
                if pick is None:
                    too_soon = too_soon or int(r.pick_season) > inputs.last_stats_season
                    continue
                if canonical_franchise_id(str(pick.team)) != franchise:
                    continue                      # they traded the pick on before using it
                if _seasons_played(int(r.pick_season), inputs) < OUTCOME_MIN_SEASONS:
                    too_soon = True
                    continue
                career = int(r.pick_season) < first_stats
                if career:
                    n = int(pick.seasons_started) if pd.notna(pick.seasons_started) else 0
                else:
                    n = len(_starter_seasons(pick.pfr_player_name, franchise, int(r.pick_season), stats))
                found.append({"name": pick.pfr_player_name, "position": pick.position, "seasons": n,
                              "via": r.label, "career": career,
                              "needed": min(OUTCOME_HIT_SEASONS, _seasons_played(int(r.pick_season), inputs))})
            elif pd.notna(r.pick_season) and int(r.pick_season) > inputs.last_stats_season:
                too_soon = True

        starters = [f for f in found if f["seasons"] >= f["needed"]]
        qbs = [f for f in starters if f["position"] == "QB"]
        best = (max(qbs, key=lambda f: f["seasons"]) if qbs
                else max(starters, key=lambda f: f["seasons"]) if starters else None)
        if best is not None:
            text, hit = _outcome_text(best), True
            if len(starters) > 1:
                more = len(starters) - 1
                text += f" (+{more} more starter{'s' if more > 1 else ''})"
        elif too_soon:
            text, hit = "Too soon to tell", None
        elif any(f["seasons"] for f in found):
            text, hit = _outcome_text(max(found, key=lambda f: f["seasons"])) + ", not a long-term answer", False
        elif found:
            text, hit = "Nobody they got became a regular starter for them", False
        else:
            text, hit = "Nothing we can track (before 2015, or picks they traded on)", None
        rows.append({"trade_id": int(trade_id), "team": team, "outcome": text, "got_their_guy": hit,
                     "outcome_player": best["name"] if best else None,
                     "outcome_qb": bool(best and best["position"] == "QB"),
                     "starters": [f["name"] for f in sorted(starters, key=lambda f: -f["seasons"])]})
    return pd.DataFrame(rows)


def outcome_summary(outcomes: pd.DataFrame) -> str | None:
    """'Both teams got their starting QB', 'Both teams got their guy', 'CAR got their guy', or None."""
    hits = outcomes[outcomes["got_their_guy"] == True]  # noqa: E712 (None means unknown)
    if len(hits) >= 2 and len(hits) == len(outcomes):
        return "Both teams got their starting QB" if hits["outcome_qb"].all() else "Both teams got their guy"
    if len(hits) == 1:
        return f"{hits['team'].iloc[0]} got their guy"
    return None
