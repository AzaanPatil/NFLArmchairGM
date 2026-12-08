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
      - Age matters as much as talent: each year past 27 cuts the price
        by about a third (a trade buys the years a player has left). Old
        veterans really do go for 3rd-round picks. Younger players count
        as 27: good young players are rarely traded, so there's no data
        to price a youth premium.
      - Fit: reduced major axis on the log scale (it allows for the
        model's own error), alternating with the age slope until both
        settle. It prices those trades to a median of 18 points.
      - Salary was tested and left out: neither worth minus contract nor
        a penalty for overpay fit the prices teams paid.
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
  - A big contract dumped on another team counts in full (Jared Goff in
    the Stafford trade), since salary doesn't enter the price.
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
# positive price): exp(MARKET_LOG_C + MARKET_K * ln(worth) + MARKET_AGE_SLOPE * (age - 27)), capped.
MARKET_LOG_C = -11.250
MARKET_K = 2.613
MARKET_AGE_SLOPE = -0.440    # per year past 27: x0.64
MARKET_AGE_RANGE = (27.0, 35.0)  # younger counts as 27 (few good young players are ever traded, so no data), older as 35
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


def market_price(worth: float, age: float | None) -> float:
    """What teams pay in picks (JJ points) for a player of this worth (value model scale) and age."""
    lo, hi = MARKET_AGE_RANGE
    age = 27.0 if age is None or pd.isna(age) else min(hi, max(lo, float(age)))
    log_price = MARKET_LOG_C + MARKET_K * math.log(max(float(worth), 1.0)) + MARKET_AGE_SLOPE * (age - 27.0)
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
        return {"worth_then": float(row.value), "cost_then": cost,
                "value_then": market_price(float(row.value), row.age), "then_basis": THEN_MODEL}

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
                memo) -> dict:
    """Hindsight: the market price of what he showed for the team that got him, times playing time."""
    season = int(row.season)
    if season > inputs.last_stats_season:
        return {"now_basis": NOW_TOO_SOON}
    franchise = canonical_franchise_id(row.received)
    mine = prepared_stats[(prepared_stats["_norm"] == _normalise_name(row.stats_name))
                          & prepared_stats["season"].between(season, season + HINDSIGHT_SEASONS - 1)]
    shares = mine["team"].map(lambda t: _team_share(t, franchise)) if not mine.empty else pd.Series(dtype=float)
    games = float((pd.to_numeric(mine["games"], errors="coerce").fillna(0) * shares).sum()) if not mine.empty else 0.0
    if games <= 0:
        return {"value_now": 0.0, "now_basis": NOW_NO_GAMES, "games_for_them": 0.0}

    last = int(mine.loc[shares > 0, "season"].max())
    age = age_on(row.birth_date, date(last, 12, 31)) if isinstance(row.birth_date, str) else None
    if age is None:
        age = float(row.age) + (last - season)
    report = inputs.model.value_report(row.stats_name, row.position, age, stats_for_model, inputs.benchmarks,
                                       current_year=last + 1, stats_index=stats_index, memo=memo)
    worth = float(report["current_jj_value"])
    playing_time = min(1.0, games / FULL_CREDIT_GAMES)
    return {"worth_now": worth, "games_for_them": games,
            "value_now": market_price(worth, row.age) * playing_time, "now_basis": NOW_PRODUCTION}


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

def value_assets(trades_df: pd.DataFrame, inputs: GradeInputs) -> pd.DataFrame:
    """
    One row per asset: label, value_then/then_basis, value_now/now_basis
    (surplus JJ points), plus worth/cost for players the model valued.
    """
    from GM_IQ.systems.trades import _prepare_stats
    from Player_IQ.systems.features import prepare_stats_for_inference

    priced = price_trade_assets(trades_df, inputs.stats_df, inputs.model, inputs.benchmarks, inputs.directory)
    contracts = _Contracts(inputs)
    prepared_stats = _prepare_stats(inputs.stats_df)
    stats_for_model, stats_index = prepare_stats_for_inference(inputs.stats_df)
    memo: dict = {}
    redrafts = _Redrafts(inputs.draft_df)

    flips = _pick_flips(priced)

    rows = []
    for r in priced.itertuples():
        out = {"label": asset_label(r)}
        if r.asset_kind == "pick":
            then, then_basis = _pick_then(r)
            flipped = flips.get((r.pick_season, r.pick_number, r.received, r.trade_id))
            now, now_basis = (_pick_then(flipped)[0], NOW_FLIPPED) if flipped is not None else _pick_now(r, then, redrafts)
            out.update(value_then=then, then_basis=then_basis, value_now=now, now_basis=now_basis)
        else:
            person = inputs.directory.find(pfr_id=getattr(r, "pfr_id", None))
            out.update(_player_then(r, person, contracts))
            if out["then_basis"] == THEN_MODEL:
                out.update(_player_now(r, inputs, prepared_stats, stats_for_model, stats_index, memo))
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
