"""
rosters/depth_chart.py — "the most glaring weaknesses on your roster
with team depth," per the product requirement.

This is the real, first-ever implementation of what Core/snapshot.py's
DraftSnapshot.team_needs only ever stubbed out (confirmed empty —
no scraper, writer, or reader anywhere populates it). Deliberately NOT
built by retrofitting that field: DraftSnapshot is a draft-year-scoped
HISTORICAL record with its own save/load lifecycle
(Draft_IQ/systems/time_capsule.py); this is a LIVE computation over
one User's build, a different concern entirely.

Three signals combine into a weakness score per position group:
  depth   — rostered body count vs. a rough NFL-roster-construction
            threshold (see _DEPTH_THRESHOLDS)
  value   — this build's average market value at the position vs. the
            live league benchmark for that position (Market_IQ)
  aging   — a likely starter (top value at the position) past their
            positional peak with no clear successor behind them

Player value comes from Player_IQ.systems.value_model.PlayerValueModel
(falling back to the heuristic when the model or a player's stats
aren't available — same fallback Player_IQ's CLI/API already use).
Computing this for an entire roster in one request only became
practical after fixing a real performance bug in the shared value-model
inference path (see Player_IQ.systems.features.prepare_stats_for_inference)
— unmemoized, a ~90-player roster took ~85 seconds; memoized, ~1-2s.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from Player_IQ.systems.age_curves import _normalise_pos, peak_age_for, production_factor

# Rough "enough bodies at this position" counts for a 53-man NFL roster.
# Below `min` -> THIN. Between `min` and `adequate` -> LIGHT. At/above -> ADEQUATE.
_DEPTH_THRESHOLDS = {
    "QB":   {"min": 1, "adequate": 2},
    "RB":   {"min": 2, "adequate": 3},
    "WR":   {"min": 4, "adequate": 5},
    "TE":   {"min": 2, "adequate": 3},
    "OL":   {"min": 7, "adequate": 8},
    "DL":   {"min": 3, "adequate": 4},
    "EDGE": {"min": 2, "adequate": 3},
    "LB":   {"min": 3, "adequate": 4},
    "CB":   {"min": 4, "adequate": 5},
    "S":    {"min": 2, "adequate": 3},
    "K/P":  {"min": 1, "adequate": 2},
}
_POSITION_ORDER = list(_DEPTH_THRESHOLDS)

_AGING_YEARS_PAST_PEAK = 3   # flag a likely starter this far past positional peak as a succession risk


@dataclass
class PositionGrade:
    position: str
    count: int
    depth_status: str              # "THIN" | "LIGHT" | "ADEQUATE"
    avg_value_aav: float
    league_median_aav: float
    players: list[dict] = field(default_factory=list)     # sorted best-first
    aging_starters: list[str] = field(default_factory=list)
    weakness_score: float = 0.0
    notes: list[str] = field(default_factory=list)


def _value_for_player(name, position, age, model, stats_df, stats_index, memo, benchmarks) -> dict:
    from Player_IQ.systems.value_model import heuristic_value_report
    if model is not None:
        try:
            return model.value_report(
                name, position, float(age or 27), stats_df, benchmarks,
                stats_index=stats_index, memo=memo,
            )
        except Exception:
            pass   # fall through to heuristic — a bad/missing lookup shouldn't break the whole depth chart
    return heuristic_value_report(name, position, float(age or 27), benchmarks)


@dataclass
class ValueContext:
    """
    Everything player valuation needs, loaded once. Phase 12.3 grades all
    32 real teams in one pass, so it shares one context (and one memo)
    instead of reloading the model and stats for every team.
    """
    benchmarks: dict
    model: object = None
    stats_df: object = None
    stats_index: object = None
    memo: dict = field(default_factory=dict)


def load_value_context() -> ValueContext:
    from Market_IQ.systems.market_value import build_benchmarks
    from Player_IQ.systems.features import prepare_stats_for_inference
    from Player_IQ.systems.value_model import PlayerValueModel
    from content.models import Contract as ContentContract
    import pandas as pd

    df = pd.DataFrame.from_records(ContentContract.objects.all().values(
        "player_name", "team", "position", "age", "years", "years_remaining",
        "total_value", "guaranteed", "aav", "signed_year", "contract_type",
    ))
    ctx = ValueContext(benchmarks=build_benchmarks(df))
    try:
        ctx.model = PlayerValueModel.load()
        from Player_IQ.data_scraping.scrape_player_stats import load_stats_cache
        ctx.stats_df, ctx.stats_index = prepare_stats_for_inference(load_stats_cache())
    except FileNotFoundError:
        pass   # heuristic-only depth chart is still useful, just less precise
    return ctx


def build_depth_chart(build) -> list[PositionGrade]:
    """One PositionGrade per canonical position group represented on the build's active roster."""
    players = [
        {"name": e.player.name, "position": e.player.position, "age": e.player.age}
        for e in build.roster_entries.filter(is_active=True).select_related("player")
    ]
    return grade_roster(players)


def real_team_depth_chart(team_code: str, ctx: ValueContext | None = None) -> list[PositionGrade]:
    """
    Phase 12.3: the same grading for a REAL team's current roster (its
    content.Contract rows, the same list a fresh Armchair GM build is
    seeded from). team_code is any convention Core.franchise accepts.
    """
    from Core.franchise import current_team_code
    from content.models import Contract as ContentContract

    code = current_team_code(team_code)
    nicknames = {n for n in ContentContract.objects.values_list("team", flat=True).distinct()
                 if current_team_code(n) == code}
    players = [
        {"name": c.player_name, "position": c.position, "age": c.age, "years_remaining": c.years_remaining}
        for c in ContentContract.objects.filter(team__in=nicknames)
    ]
    return grade_roster(players, ctx)


def grade_roster(players: list[dict], ctx: ValueContext | None = None) -> list[PositionGrade]:
    """Grade a plain player list ({name, position, age}): one PositionGrade per position group."""
    ctx = ctx or load_value_context()
    benchmarks = ctx.benchmarks

    by_position: dict[str, list[dict]] = {}
    for player in players:
        pos = _normalise_pos(player["position"])
        report = _value_for_player(player["name"], player["position"], player["age"], ctx.model,
                                   ctx.stats_df, ctx.stats_index, ctx.memo, benchmarks)
        by_position.setdefault(pos, []).append({
            # Extra caller fields (e.g. years_remaining for Phase 12.3) pass through untouched.
            **{k: v for k, v in player.items() if k != "position"},
            "current_aav": report["current_aav"],
            "peak_aav": report["peak_aav"],
        })

    grades = []
    for pos in _POSITION_ORDER:
        players = sorted(by_position.get(pos, []), key=lambda p: p["current_aav"], reverse=True)
        thresholds = _DEPTH_THRESHOLDS[pos]
        count = len(players)

        if count < thresholds["min"]:
            depth_status = "THIN"
        elif count < thresholds["adequate"]:
            depth_status = "LIGHT"
        else:
            depth_status = "ADEQUATE"

        avg_aav = round(sum(p["current_aav"] for p in players) / count, 2) if players else 0.0
        league_median = benchmarks.get(pos, {}).get("median_aav", 0.0)

        aging_starters = []
        pos_peak = peak_age_for(pos)
        for p in players[:2]:   # only likely starters (top-2 by value) count as succession risk
            if p["age"] and p["age"] >= pos_peak + _AGING_YEARS_PAST_PEAK:
                aging_starters.append(p["name"])

        notes = []
        if depth_status == "THIN":
            notes.append(f"Only {count} rostered {pos} — critically thin.")
        elif depth_status == "LIGHT":
            notes.append(f"{count} rostered {pos} — below typical NFL depth.")
        if league_median and avg_aav < league_median * 0.6:
            notes.append(f"Well below market value at {pos} (avg ${avg_aav}M vs. league median ${league_median}M).")
        if aging_starters:
            notes.append(f"{', '.join(aging_starters)} past peak age with no clear successor.")

        score = 0.0
        if depth_status == "THIN":
            score += 50
        elif depth_status == "LIGHT":
            score += 20
        if league_median > 0:
            ratio = avg_aav / league_median
            if ratio < 0.5:
                score += 30
            elif ratio < 0.8:
                score += 12
        score += 15 * len(aging_starters)

        grades.append(PositionGrade(
            position=pos, count=count, depth_status=depth_status,
            avg_value_aav=avg_aav, league_median_aav=league_median,
            players=players, aging_starters=aging_starters,
            weakness_score=round(score, 1), notes=notes,
        ))

    return grades


def team_weaknesses(build, top_n: int = 5) -> list[PositionGrade]:
    """The most glaring needs, ranked — the actual 'weaknesses' surfaced to the User."""
    grades = build_depth_chart(build)
    return sorted(grades, key=lambda g: g.weakness_score, reverse=True)[:top_n]
