"""
Mock draft engine — Draft_IQ/systems/mock_draft.py  (Phase 12.4)

Pure Python, no Django. Inputs come from the other Phase 12 pieces:
  board  — ESPN prospect board (scrape_espn_board.load_board / mockdraft.Prospect)
  order  — draft order slots (draft_order.py / mockdraft.DraftOrderSlot)
  needs  — {team: {position_group: 0-100}} (team_needs.py / mockdraft.TeamNeed)

How an AI team picks
--------------------
Every available prospect gets a score, and the team takes the highest:

    score = -ln(rank x position_factor)            board value
          + NEED_WEIGHT x (need - 50) / 50          team need, -0.35 .. +0.35
          + gauss(0, chaos x NOISE_SCALE)           unpredictability

It works in log-rank space, so the terms read naturally: a team with a
maximum need at a position will take a player ranked about 1.4x lower
(e^0.35) than the best available, and a position factor of 1.25 means
that position is drafted as if it were ranked 25% lower.

POSITION_FACTORS were measured, not guessed: the median of
ln(actual pick / ESPN rank) for every top-100-ranked prospect on ESPN's
2021-2025 boards (calibrate_position_factors). 2026 was held out for the
backtest. Two guards on top:
  * Reach limit: prospects ranked worse than 1.5 x pick + 10 aren't
    considered while better options remain.
  * Need decay: drafting a position lowers that team's need there, so the
    AI doesn't take three QBs.

Every AI pick uses its own random.Random seeded with (seed, overall pick),
so a draft is reproducible from its seed plus the user's moves.

Trades
------
Valued with the Jimmy Johnson chart (draft_value.get_pick_value). A
future pick is valued as the middle of the next round (a future 1st is
worth pick 48), the usual convention. The AI accepts when what it
receives is worth at least TRADE_PREMIUM more than what it gives.

Grades
------
Each pick: value vs. slot, ln(pick / rank) clipped to +/-1, plus a smaller
need term. A draft grade is the JJ-weighted average of its picks (early
picks count more) plus a bonus for JJ value won in trades.
"""

from __future__ import annotations

import math
import random
from collections import Counter
from dataclasses import asdict, dataclass, field

import numpy as np
import pandas as pd

from Draft_IQ.systems.draft_value import get_pick_value
from Draft_IQ.systems.team_needs import STARTERS

# Median ln(actual pick / ESPN rank) per position, ESPN boards 2021-2025,
# prospects ranked in the top 100 (undrafted counted as pick 300). K/P are
# never ranked that high, so their factor comes from all ranked kickers
# and punters (see calibrate_position_factors). Below 1 because ESPN
# already ranks them about where they go. Recompute with
# `manage.py backtest_mock_draft --calibrate` when new drafts are added.
POSITION_FACTORS: dict[str, float] = {
    "OL": 0.979, "QB": 1.000, "DL": 1.012, "EDGE": 1.051, "WR": 1.059,
    "RB": 1.136, "CB": 1.158, "S": 1.160, "LB": 1.249, "TE": 1.279, "K/P": 0.878,
}

NEED_WEIGHT = 0.35
NOISE_SCALE = 0.5
DEFAULT_CHAOS = 0.25
NEUTRAL_NEED = 50.0
REACH_MULTIPLIER = 1.5
REACH_ALLOWANCE = 10
MIN_CANDIDATES = 5
TRADE_PREMIUM = 0.05


# ---------------------------------------------------------------------------
# Calibration
# ---------------------------------------------------------------------------

def calibrate_position_factors(
    boards: dict[int, pd.DataFrame],
    orders: dict[int, pd.DataFrame],
    max_rank: int = 100,
    undrafted_pick: int = 300,
) -> dict[str, float]:
    """
    exp(median(ln(actual pick / ESPN rank))) per position group, over every
    prospect ranked <= max_rank. Position groups with fewer than 10 such
    prospects (K/P) fall back to every ranked prospect at that position.
    """
    rows = []
    for year, board in boards.items():
        picked = {r.espn_id: r.overall for r in orders[year].itertuples() if r.espn_id}
        ranked = board[board["overall_rank"].notna()].copy()
        ranked["actual"] = ranked["espn_id"].map(picked).fillna(undrafted_pick)
        rows.append(ranked)
    d = pd.concat(rows)
    d["log_ratio"] = np.log(d["actual"].astype(float) / d["overall_rank"].astype(float))

    factors = {}
    for pos, group in d.groupby("position_group"):
        top = group[group["overall_rank"] <= max_rank]
        sample = top if len(top) >= 10 else group
        factors[pos] = round(float(np.exp(sample["log_ratio"].median())), 3)
    return factors


# ---------------------------------------------------------------------------
# Records
# ---------------------------------------------------------------------------

@dataclass
class Pick:
    overall: int
    round: int
    pick_in_round: int
    team: str
    espn_id: str
    name: str
    position_group: str
    rank: int
    by_user: bool
    need_at_pick: float


@dataclass
class Trade:
    user_team: str
    partner: str
    give: list[int]                   # overall picks in this draft
    receive: list[int]
    give_future: list[int] = field(default_factory=list)      # next year's rounds
    receive_future: list[int] = field(default_factory=list)
    value_given: float = 0.0
    value_received: float = 0.0
    accepted: bool = False
    reason: str = ""


def future_pick_value(round_number: int) -> float:
    """A future pick is worth the middle of the next round (future 1st = pick 48)."""
    return get_pick_value(32 * round_number + 16)


# ---------------------------------------------------------------------------
# The draft
# ---------------------------------------------------------------------------

class MockDraft:
    def __init__(
        self,
        board: pd.DataFrame,
        order: pd.DataFrame,
        needs: dict[str, dict[str, float]] | None = None,
        *,
        rounds: int | None = None,
        user_teams=(),
        chaos: float = DEFAULT_CHAOS,
        seed: int = 0,
        need_weight: float = NEED_WEIGHT,
        position_factors: dict[str, float] | None = None,
    ):
        order = order.sort_values("overall")
        if rounds is not None:
            order = order[order["round"] <= rounds]
        self.slots = [
            {"overall": int(r.overall), "round": int(r.round), "pick_in_round": int(r.pick_in_round),
             "team": r.current_team}
            for r in order.itertuples()
        ]
        self.user_teams = set(user_teams)
        self.chaos = chaos
        self.seed = seed
        self.need_weight = need_weight
        self.position_factors = position_factors or POSITION_FACTORS
        self.initial_needs = {t: dict(n) for t, n in (needs or {}).items()}
        self._needs = {t: dict(n) for t, n in self.initial_needs.items()}

        # Unranked prospects sit behind every ranked one, in board order.
        board = board.copy()
        max_rank = int(board["overall_rank"].max()) if board["overall_rank"].notna().any() else 0
        unranked = board["overall_rank"].isna()
        board.loc[unranked, "overall_rank"] = range(max_rank + 1, max_rank + 1 + int(unranked.sum()))
        board["overall_rank"] = board["overall_rank"].astype(int)
        self.board = board.set_index("espn_id", drop=False).sort_values("overall_rank")
        self._available = list(self.board.index)

        teams = {s["team"] for s in self.slots}
        # Next year's picks each team owns, counted per round: a Counter, not a
        # set, so a team that trades for a 1st while keeping its own holds two.
        self.future_picks = {t: Counter(range(1, 8)) for t in teams}
        self.picks: list[Pick] = []
        self.trades: list[Trade] = []
        # Every pick and accepted trade, in order: what a saved draft stores.
        self.events: list[dict] = []

    # --- state ---------------------------------------------------------

    @property
    def current(self) -> dict | None:
        return self.slots[len(self.picks)] if len(self.picks) < len(self.slots) else None

    @property
    def is_complete(self) -> bool:
        return self.current is None

    @property
    def is_user_turn(self) -> bool:
        return self.current is not None and self.current["team"] in self.user_teams

    def available(self, position_group: str | None = None) -> pd.DataFrame:
        df = self.board.loc[self._available]
        return df[df["position_group"] == position_group] if position_group else df

    def need(self, team: str, position_group: str) -> float:
        return self._needs.get(team, {}).get(position_group, NEUTRAL_NEED)

    # --- picking -------------------------------------------------------

    def _ai_choice(self, team: str, overall: int) -> str:
        avail = self.board.loc[self._available]
        limit = REACH_MULTIPLIER * overall + REACH_ALLOWANCE
        candidates = avail[avail["overall_rank"] <= limit]
        if len(candidates) < MIN_CANDIDATES:
            candidates = avail.head(max(MIN_CANDIDATES, len(candidates)))

        rng = random.Random(f"{self.seed}:{overall}")
        best_id, best_score = None, -math.inf
        for pid, rank, pos in zip(candidates.index, candidates["overall_rank"], candidates["position_group"]):
            score = -math.log(rank * self.position_factors.get(pos, 1.0))
            score += self.need_weight * (self.need(team, pos) - NEUTRAL_NEED) / NEUTRAL_NEED
            score += rng.gauss(0.0, self.chaos * NOISE_SCALE) if self.chaos else 0.0
            if score > best_score:
                best_id, best_score = pid, score
        return best_id

    def make_pick(self, espn_id: str | None = None) -> Pick:
        """Make the current pick: the given prospect, or the AI's choice when espn_id is None."""
        slot = self.current
        if slot is None:
            raise ValueError("The draft is complete")
        espn_id = str(espn_id) if espn_id is not None else self._ai_choice(slot["team"], slot["overall"])
        if espn_id not in self._available:
            raise ValueError(f"Prospect {espn_id} isn't available")

        p = self.board.loc[espn_id]
        pos = p["position_group"]
        pick = Pick(
            overall=slot["overall"], round=slot["round"], pick_in_round=slot["pick_in_round"],
            team=slot["team"], espn_id=espn_id, name=p["name"], position_group=pos,
            rank=int(p["overall_rank"]), by_user=slot["team"] in self.user_teams,
            need_at_pick=self.need(slot["team"], pos),
        )
        self._available.remove(espn_id)
        self._decay_need(slot["team"], pos)
        self.picks.append(pick)
        self.events.append({"type": "pick", "espn_id": espn_id})
        return pick

    def _decay_need(self, team: str, pos: str) -> None:
        decay = 0.1 if pos == "K/P" else (0.3 if STARTERS.get(pos, 1) == 1 else 0.55)
        self._needs.setdefault(team, {})[pos] = self.need(team, pos) * decay

    def advance(self) -> list[Pick]:
        """AI picks until it's a user team's turn or the draft ends."""
        made = []
        while not self.is_complete and not self.is_user_turn:
            made.append(self.make_pick())
        return made

    def sim_to_end(self) -> list[Pick]:
        """Every remaining pick, user teams included, by the AI."""
        made = []
        while not self.is_complete:
            made.append(self.make_pick())
        return made

    # --- trades ----------------------------------------------------------

    def _slot(self, overall: int) -> dict | None:
        return next((s for s in self.slots if s["overall"] == overall), None)

    def propose_trade(self, user_team: str, partner: str, give=(), receive=(),
                      give_future=(), receive_future=()) -> Trade:
        trade = Trade(user_team, partner, sorted(give), sorted(receive), sorted(give_future), sorted(receive_future))
        made = {p.overall for p in self.picks}

        def owns(team, overalls, future):
            for o in overalls:
                s = self._slot(o)
                if s is None or s["team"] != team or o in made:
                    return f"{team} doesn't hold an unused pick #{o}"
            missing = Counter(future) - self.future_picks.get(team, Counter())
            return f"{team} doesn't own next year's round {sorted(missing.elements())} pick" if missing else ""

        problem = (("Pick at least one asset each way" if not (give or give_future) or not (receive or receive_future) else "")
                   or (f"{user_team} isn't a user team" if user_team not in self.user_teams else "")
                   or owns(user_team, give, give_future) or owns(partner, receive, receive_future))
        if problem:
            trade.reason = problem
            return trade

        trade.value_given = sum(map(get_pick_value, give)) + sum(map(future_pick_value, give_future))
        trade.value_received = sum(map(get_pick_value, receive)) + sum(map(future_pick_value, receive_future))
        # The partner AI accepts when it gets at least TRADE_PREMIUM more than it gives.
        if trade.value_given >= trade.value_received * (1 + TRADE_PREMIUM):
            trade.accepted = True
            trade.reason = f"{partner} accepts."
            for o in give:
                self._slot(o)["team"] = partner
            for o in receive:
                self._slot(o)["team"] = user_team
            self.future_picks[user_team] = self.future_picks[user_team] - Counter(give_future) + Counter(receive_future)
            self.future_picks[partner] = self.future_picks[partner] - Counter(receive_future) + Counter(give_future)
            self.events.append({"type": "trade", "user_team": user_team, "partner": partner,
                                "give": trade.give, "receive": trade.receive,
                                "give_future": trade.give_future, "receive_future": trade.receive_future})
        else:
            needed = trade.value_received * (1 + TRADE_PREMIUM) - trade.value_given
            trade.reason = f"{partner} declines: add about {needed:.0f} more JJ points."
        self.trades.append(trade)
        return trade

    # --- grading -------------------------------------------------------

    def grade(self, team: str) -> dict:
        picks = [p for p in self.picks if p.team == team]
        graded = [grade_pick(p) for p in picks]
        weights = [max(get_pick_value(p.overall), 20.0) for p in picks]
        pick_score = (sum(g["score"] * w for g, w in zip(graded, weights)) / sum(weights)) if picks else 0.0

        accepted = [t for t in self.trades if t.accepted and team in (t.user_team, t.partner)]
        net = sum((t.value_received - t.value_given) if t.user_team == team else (t.value_given - t.value_received)
                  for t in accepted)
        start_capital = sum(get_pick_value(s["overall"]) for s in self.slots if s["team"] == team) or 1.0
        trade_bonus = max(-0.3, min(0.3, net / start_capital))

        total = pick_score + trade_bonus
        return {
            "team": team,
            "grade": letter_grade(total),
            "score": round(total, 3),
            "pick_score": round(pick_score, 3),
            "trade_bonus": round(trade_bonus, 3),
            "trade_net_jj": round(net, 1),
            "picks": [{**asdict(p), **g} for p, g in zip(picks, graded)],
        }

    def apply_events(self, events: list[dict]) -> None:
        """
        Rebuild a saved draft: replay its recorded events (self.events) in
        order on a fresh MockDraft built with the same inputs and seed.
        """
        for e in events:
            if e["type"] == "pick":
                self.make_pick(e["espn_id"])
            elif e["type"] == "trade":
                t = self.propose_trade(e["user_team"], e["partner"], e["give"], e["receive"],
                                       e["give_future"], e["receive_future"])
                if not t.accepted:
                    raise ValueError(f"Saved trade no longer valid: {t.reason}")
            else:
                raise ValueError(f"Unknown event type {e['type']!r}")


# ---------------------------------------------------------------------------
# Grading helpers
# ---------------------------------------------------------------------------

# Calibrated 2026-12-06 on 320 AI team drafts (2026 board, 10 seeds): AI
# median score 0.024 lands at B-. A user always taking the best player
# available scored 0.131 (B+), and one reaching ~60 spots every pick
# scored -0.85 (F).
_GRADE_SCALE = [
    (0.40, "A+"), (0.28, "A"), (0.18, "A-"), (0.10, "B+"), (0.03, "B"), (-0.03, "B-"),
    (-0.09, "C+"), (-0.16, "C"), (-0.24, "C-"), (-0.36, "D"),
]


def letter_grade(score: float) -> str:
    for cutoff, letter in _GRADE_SCALE:
        if score >= cutoff:
            return letter
    return "F"


def grade_pick(p: Pick) -> dict:
    value = max(-1.0, min(1.0, math.log(p.overall / p.rank)))
    need_term = 0.3 * (p.need_at_pick - NEUTRAL_NEED) / 100
    if value >= 0.4:
        label = "Steal"
    elif value >= 0.1:
        label = "Good value"
    elif value > -0.2:
        label = "Fair"
    elif value > -0.5:
        label = "Reach"
    else:
        label = "Big reach"
    reason = f"#{p.rank}-ranked {p.position_group} at pick {p.overall}"
    if p.need_at_pick >= 70:
        reason += ", fills a top need"
    elif p.need_at_pick <= 25:
        reason += ", not a need"
    return {"score": round(value + need_term, 3), "label": label, "reason": reason}


# ---------------------------------------------------------------------------
# Backtest
# ---------------------------------------------------------------------------

def accuracy_vs_actual(picks: list[Pick], actual_order: pd.DataFrame, board: pd.DataFrame | None = None) -> dict:
    """
    Score a simulated draft against the real one. Uses the same accuracy
    measures as the Time Capsule (time_capsule.accuracy_stats) plus
    round-1-specific ones. With the board, also position_match: how often
    the AI took the same position group the real team took at that pick
    (what team needs are meant to improve).
    """
    from Draft_IQ.systems.time_capsule import accuracy_stats

    actual = {r.espn_id: (int(r.overall), r.current_team) for r in actual_order.itertuples() if r.espn_id}
    rows = [{"player": p.name, "mock_pick": p.overall, "actual_pick": actual[p.espn_id][0],
             "mock_team": p.team, "actual_team": actual[p.espn_id][1], "position_group": p.position_group}
            for p in picks if p.espn_id in actual]
    df = pd.DataFrame(rows)
    df["pick_delta"] = df["actual_pick"] - df["mock_pick"]
    df["abs_error"] = df["pick_delta"].abs()
    df["fell"] = df["pick_delta"] > 0
    df["rose"] = df["pick_delta"] < 0

    r1 = [p for p in picks if p.round == 1]
    actual_r1_players = {pid for pid, (o, _) in actual.items() if o <= len(r1)}
    by_slot = {int(r.overall): r.espn_id for r in actual_order.itertuples()}
    result = {
        **accuracy_stats(df),
        "round1_exact_player": sum(by_slot.get(p.overall) == p.espn_id for p in r1),
        "round1_players_in_real_round1": sum(p.espn_id in actual_r1_players for p in r1),
        "round1_mean_abs_error": round(float(df[df["mock_pick"] <= len(r1)]["abs_error"].mean()), 1),
    }
    if board is not None:
        group = dict(zip(board["espn_id"], board["position_group"]))

        def match_rate(subset):
            pairs = [(p.position_group, group.get(by_slot.get(p.overall))) for p in subset]
            pairs = [(a, b) for a, b in pairs if b is not None]
            return round(sum(a == b for a, b in pairs) / len(pairs), 3) if pairs else None

        result["round1_position_match"] = match_rate(r1)
        result["position_match"] = match_rate(picks)
    return result
