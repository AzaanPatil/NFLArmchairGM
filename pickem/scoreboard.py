"""
pickem/scoreboard.py — NFL schedule and scores from ESPN's public
scoreboard JSON (Phase 13.1). Pure Python, no Django, so it's easy to test.

    https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard
        ?seasontype=2&week=14&dates=2026     (regular season, week 14)
        ?seasontype=3&week=1&dates=2026      (Wild Card round)

Why ESPN rather than nflverse's games.csv: picks lock at kickoff and
score as soon as games end, so we need exact kickoff times (flexed games
move) and live status. ESPN has both; nflverse updates in batches.
nflverse stays the fallback (its `espn` column is this feed's event id).

Only facts are kept: teams, kickoff, status and score. Credit shown on
the site: "Scores and schedule: ESPN".
"""

from __future__ import annotations

from datetime import date, datetime

import requests

from Core.franchise import current_team_code

SOURCE_NAME = "ESPN"
SCOREBOARD_URL = "https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard"

REGULAR, POSTSEASON = "REG", "POST"
SEASON_TYPE_IDS = {REGULAR: 2, POSTSEASON: 3}
REGULAR_WEEKS = 18
# ESPN's postseason week numbers. Week 4 is the Pro Bowl, which isn't picked.
POSTSEASON_ROUNDS = {1: "WC", 2: "DIV", 3: "CON", 5: "SB"}
ROUND_NAMES = {"WC": "Wild Card", "DIV": "Divisional", "CON": "Conference Championships", "SB": "Super Bowl"}

SCHEDULED, IN_PROGRESS, FINAL, POSTPONED, CANCELED = "scheduled", "in_progress", "final", "postponed", "canceled"


def current_season(today: date) -> int:
    """The NFL season a date belongs to: January and February games are the previous year's season."""
    return today.year if today.month >= 3 else today.year - 1


def schedule_weeks() -> list[tuple[str, int]]:
    """Every (season type, ESPN week) that has pickable games."""
    return [(REGULAR, w) for w in range(1, REGULAR_WEEKS + 1)] + [(POSTSEASON, w) for w in POSTSEASON_ROUNDS]


def _status(status: dict) -> str:
    kind = status.get("type", {})
    name = str(kind.get("name", "")).upper()
    if "POSTPONED" in name:
        return POSTPONED
    if "CANCEL" in name:
        return CANCELED
    if kind.get("completed"):
        return FINAL
    return IN_PROGRESS if kind.get("state") == "in" else SCHEDULED


def _score(competitor: dict) -> int | None:
    try:
        return int(competitor.get("score"))
    except (TypeError, ValueError):
        return None


def parse_event(event: dict, season: int, season_type: str, week: int) -> dict | None:
    """
    One ESPN event -> a game row, or None when it isn't pickable yet:
    a playoff slot still showing TBD teams, or an all-star game.
    """
    comp = (event.get("competitions") or [{}])[0]
    if (comp.get("type") or {}).get("abbreviation") == "ALLSTAR":
        return None
    sides = {c.get("homeAway"): c for c in comp.get("competitors", [])}
    if set(sides) != {"home", "away"}:
        return None
    try:
        home = current_team_code(sides["home"]["team"]["abbreviation"])
        away = current_team_code(sides["away"]["team"]["abbreviation"])
    except KeyError:
        return None                       # "TBD" until the playoff bracket is set

    status = _status(event.get("status", {}))
    started = status in (IN_PROGRESS, FINAL)
    return {
        "espn_id": str(event["id"]),
        "season": season,
        "season_type": season_type,
        "week": week,
        "round": POSTSEASON_ROUNDS.get(week, "") if season_type == POSTSEASON else "",
        # ESPN gives UTC like "2026-12-11T01:15Z".
        "kickoff": datetime.fromisoformat(event["date"].replace("Z", "+00:00")),
        # Late-season times are set only a week or two ahead. Until then ESPN
        # sends timeValid=false and midnight Eastern on game day: the earliest
        # the game could start, so it's still a safe lock until the real time arrives.
        "kickoff_tbd": comp.get("timeValid") is False,
        "home_team": home,
        "away_team": away,
        "status": status,
        # ESPN shows 0-0 before kickoff; keep scores empty until the game starts.
        "home_score": _score(sides["home"]) if started else None,
        "away_score": _score(sides["away"]) if started else None,
    }


def fetch_week(season: int, season_type: str, week: int, session=None) -> list[dict]:
    """Every pickable game in one week. Raises on HTTP errors so a failed sync never looks like an empty week."""
    http = session or requests
    r = http.get(SCOREBOARD_URL, params={"seasontype": SEASON_TYPE_IDS[season_type], "week": week, "dates": season},
                 timeout=30)
    r.raise_for_status()
    rows = (parse_event(e, season, season_type, week) for e in r.json().get("events", []))
    return [row for row in rows if row is not None]
