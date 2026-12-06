"""
Draft order — Draft_IQ/systems/draft_order.py  (Phase 12.2)

Works out who picks where in an upcoming draft, from two sources:

  1. ESPN's official order (scrape_espn_board.fetch_espn_order) once it
     is published. It already includes traded and compensatory picks, so
     it always wins when it is available.
  2. Until then, a PROJECTED order built here from nflverse results
     (Coach_IQ games.csv) for the season before the draft, with traded
     picks applied from nflverse trades.csv.

Projected order rules (the real NFL rules, simplified where noted):
  * Picks 1-18 go to non-playoff teams, worst record first.
  * Picks 19-32 go to playoff teams by the round they lost in
    (Wild Card losers first, Super Bowl champion last), then record.
  * Ties on record are broken by strength of schedule (lower SOS picks
    earlier), then by team code. The NFL's later tiebreakers
    (division/conference rules, coin flip) are NOT modeled.
  * Before the playoffs start, the playoff field is PROJECTED: each
    division's leader plus the 3 best other records per conference.
    A division or wild-card tie goes to the team with the tougher
    schedule (higher SOS), then team code. That's not the NFL's
    head-to-head rules, so a close race can come out differently.
  * Rounds 2-7 repeat the round 1 order. (The real draft rotates
    teams with identical records between rounds; not modeled.)
  * No compensatory picks (announced in March) and no forfeited picks;
    ESPN's official order covers both once published.

Traded future picks: nflverse trades.csv says which team GAVE a pick in
a given round to which team RECEIVED it, but not whose original pick
it was. So pick ownership is replayed in date order. When the giving
team holds more than one pick in that round, the match is a guess:
it prefers the team's own pick and flags the slot as "ambiguous". A
trade the replay can't place is reported back rather than dropped
silently.

All team codes are Core.franchise.CURRENT_TEAM_CODES (nflverse style).
"""

from __future__ import annotations

import logging

import pandas as pd

from Core.franchise import CURRENT_TEAM_CODES, current_team_code, current_team_info

logger = logging.getLogger(__name__)

ROUNDS = 7
_POSTSEASON_ROUNDS = {"WC": 1, "DIV": 2, "CON": 3, "SB": 4}
_SB_WINNER_TIER = 5
_PLAYOFF_SPOTS_PER_CONF = 7
_WILD_CARDS_PER_CONF = 3


# ---------------------------------------------------------------------------
# Standings
# ---------------------------------------------------------------------------

def team_records(games: pd.DataFrame, season: int) -> pd.DataFrame:
    """
    Regular-season record + strength of schedule for all 32 teams.

    SOS = the combined win% of every opponent on the FULL regular-season
    schedule (played or not), using those opponents' records so far.
    Division opponents count twice, as in the NFL's own calculation.
    """
    reg = games[(games["season"] == season) & (games["game_type"] == "REG")].copy()
    reg["home_team"] = reg["home_team"].map(current_team_code)
    reg["away_team"] = reg["away_team"].map(current_team_code)

    played = reg.dropna(subset=["home_score", "away_score"])
    rows = []
    for g in played.itertuples():
        diff = g.home_score - g.away_score
        rows.append((g.home_team, int(diff > 0), int(diff < 0), int(diff == 0)))
        rows.append((g.away_team, int(diff < 0), int(diff > 0), int(diff == 0)))
    results = pd.DataFrame(rows, columns=["team", "wins", "losses", "ties"])

    rec = results.groupby("team")[["wins", "losses", "ties"]].sum()
    rec = rec.reindex(CURRENT_TEAM_CODES, fill_value=0)
    rec["games"] = rec["wins"] + rec["losses"] + rec["ties"]
    rec["win_pct"] = ((rec["wins"] + 0.5 * rec["ties"]) / rec["games"].where(rec["games"] > 0)).fillna(0.0)

    opponents: dict[str, list[str]] = {t: [] for t in CURRENT_TEAM_CODES}
    for g in reg.itertuples():
        opponents[g.home_team].append(g.away_team)
        opponents[g.away_team].append(g.home_team)

    def sos(team: str) -> float:
        opp = rec.loc[opponents[team]]
        played_games = opp["games"].sum()
        return float((opp["wins"] + 0.5 * opp["ties"]).sum() / played_games) if played_games else 0.0

    rec["sos"] = [sos(t) for t in rec.index]
    rec.index.name = "team"
    return rec.reset_index()


# ---------------------------------------------------------------------------
# Playoff picture
# ---------------------------------------------------------------------------

def _projected_playoff_field(records: pd.DataFrame) -> set[str]:
    """Division leaders + 3 wild cards per conference, from records so far."""
    rec = records.copy()
    rec["conference"] = rec["team"].map(lambda t: current_team_info(t).conference)
    rec["division"] = rec["team"].map(lambda t: current_team_info(t).division)
    # "Better" = higher win%, then HIGHER sos (a tougher schedule), then code.
    rec = rec.sort_values(["win_pct", "sos", "team"], ascending=[False, False, True])

    field: set[str] = set()
    for _, conf in rec.groupby("conference", sort=False):
        leaders = conf.groupby("division", sort=False).head(1)
        field |= set(leaders["team"])
        others = conf[~conf["team"].isin(leaders["team"])]
        field |= set(others["team"].head(_WILD_CARDS_PER_CONF))
    return field


def playoff_tiers(games: pd.DataFrame, season: int, records: pd.DataFrame) -> tuple[dict[str, float], bool]:
    """
    team -> draft tier: 0 = missed the playoffs (picks 1-18);
    1-4 = lost in WC/DIV/CON/SB; 5 = Super Bowl champion. A team still
    alive sits half a tier above the round it's currently in.

    Returns (tiers, projected). projected=True means no postseason games
    are scheduled yet, so the playoff field is a projection.
    """
    post = games[(games["season"] == season) & (games["game_type"].isin(list(_POSTSEASON_ROUNDS)))].copy()
    if post.empty:
        return {t: (1.0 if t in _projected_playoff_field(records) else 0.0) for t in CURRENT_TEAM_CODES}, True

    post["home_team"] = post["home_team"].map(current_team_code)
    post["away_team"] = post["away_team"].map(current_team_code)
    tiers = {t: 0.0 for t in CURRENT_TEAM_CODES}
    for g in post.sort_values("week").itertuples():
        rnd = _POSTSEASON_ROUNDS[g.game_type]
        for team in (g.home_team, g.away_team):
            tiers[team] = max(tiers[team], rnd + 0.5)       # alive in this round
        if pd.notna(g.home_score) and pd.notna(g.away_score):
            winner, loser = ((g.home_team, g.away_team) if g.home_score > g.away_score
                             else (g.away_team, g.home_team))
            tiers[loser] = float(rnd)
            if g.game_type == "SB":
                tiers[winner] = float(_SB_WINNER_TIER)
    return tiers, False


# ---------------------------------------------------------------------------
# Round order + slots
# ---------------------------------------------------------------------------

def projected_round_order(games: pd.DataFrame, season: int) -> pd.DataFrame:
    """The 32-team round-1 order for the draft after `season`, worst team first."""
    records = team_records(games, season)
    tiers, projected = playoff_tiers(games, season, records)
    records["playoff_tier"] = records["team"].map(tiers)
    records["playoffs_projected"] = projected
    order = records.sort_values(["playoff_tier", "win_pct", "sos", "team"]).reset_index(drop=True)
    order["slot"] = order.index + 1
    return order


def build_slots(round_order: list[str], rounds: int = ROUNDS) -> pd.DataFrame:
    """Expand a 32-team order into every pick: rounds 2-7 repeat round 1."""
    n = len(round_order)
    columns = ["overall", "round", "pick_in_round", "original_team", "current_team",
               "is_traded", "is_conditional", "note"]
    rows = [{
        "overall": (rnd - 1) * n + i + 1,
        "round": rnd,
        "pick_in_round": i + 1,
        "original_team": team,
        "current_team": team,
        "is_traded": False,
        "is_conditional": False,
        "note": "",
    } for rnd in range(1, rounds + 1) for i, team in enumerate(round_order)]
    return pd.DataFrame(rows, columns=columns)   # columns kept even when empty


# ---------------------------------------------------------------------------
# Traded picks
# ---------------------------------------------------------------------------

def apply_pick_trades(slots: pd.DataFrame, trades: pd.DataFrame, year: int) -> tuple[pd.DataFrame, list[str]]:
    """
    Replay every traded pick for `year`'s draft, oldest trade first.
    Returns (slots with current_team updated, list of trades that
    couldn't be placed).
    """
    out = slots.copy()
    picks = trades[(trades["pick_season"] == year) & trades["pick_round"].notna()].copy()
    picks = picks.sort_values(["trade_date", "trade_id"])

    owner = {(r.round, r.original_team): r.current_team for r in out.itertuples()}
    conditional: set[tuple[int, str]] = set()
    ambiguous: set[tuple[int, str]] = set()
    unplaced: list[str] = []

    for t in picks.itertuples():
        rnd = int(t.pick_round)
        try:
            gave, received = current_team_code(t.gave), current_team_code(t.received)
        except KeyError as e:
            unplaced.append(f"trade {t.trade_id}: {e}")
            continue

        # Match by round only. pick_number (set for draft-day trades) is
        # deliberately ignored: projected slots have no compensatory picks,
        # so from round 3 on their overall numbers don't line up with the
        # real draft's.
        candidates = sorted(k for k, held_by in owner.items() if k[0] == rnd and held_by == gave)

        if not candidates:
            unplaced.append(
                f"trade {t.trade_id} ({t.trade_date}): {gave} -> {received}, {year} round {rnd}: "
                f"{gave} holds no round-{rnd} pick at that point")
            continue

        own = (rnd, gave)
        key = own if own in candidates else candidates[0]
        if len(candidates) > 1:
            ambiguous.add(key)
        owner[key] = received
        if t.conditional == 1:
            conditional.add(key)

    out["current_team"] = [owner[(r.round, r.original_team)] for r in out.itertuples()]
    out["is_traded"] = out["current_team"] != out["original_team"]
    out["is_conditional"] = [(r.round, r.original_team) in conditional for r in out.itertuples()]
    notes = []
    for r in out.itertuples():
        parts = []
        if r.is_traded:
            parts.append(f"From {r.original_team}")
        if (r.round, r.original_team) in ambiguous:
            parts.append("ownership ambiguous in trade data")
        if r.is_conditional:
            parts.append("conditional")
        notes.append("; ".join(parts))
    out["note"] = notes
    return out, unplaced


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def projected_draft_order(games: pd.DataFrame, trades: pd.DataFrame, year: int) -> tuple[pd.DataFrame, list[str]]:
    """Full projected order for draft `year` (built from season year-1)."""
    round_order = projected_round_order(games, year - 1)["team"].tolist()
    return apply_pick_trades(build_slots(round_order), trades, year)


def draft_order(
    year: int,
    games: pd.DataFrame,
    trades: pd.DataFrame,
    espn_order: pd.DataFrame | None = None,
    source: str = "auto",
) -> tuple[pd.DataFrame, str, list[str]]:
    """
    Returns (slots, source, warnings). source is "espn" or "projected".
    "auto" uses ESPN's official order whenever its full first round is
    published.
    """
    has_espn = (espn_order is not None and "round" in espn_order
                and (espn_order["round"] == 1).sum() >= len(CURRENT_TEAM_CODES))
    if source == "espn" or (source == "auto" and has_espn):
        if not has_espn:
            raise ValueError(f"ESPN hasn't published a full {year} draft order yet")
        return espn_order.copy(), "espn", []
    slots, unplaced = projected_draft_order(games, trades, year)
    return slots, "projected", unplaced
