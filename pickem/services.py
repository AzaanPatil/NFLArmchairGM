"""
pickem/services.py — the rules behind Pick'em (Phase 13). Views and tasks
stay thin; 13.1 covers syncing games from ESPN and the season beta switch.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Callable

from django.utils import timezone

from pickem import scoreboard as sb
from pickem.models import Game, PickemSeason

# How far back the live sync looks for games that started but aren't final
# yet. ESPN normally marks a game final within minutes; this just caps the
# work if a game never gets marked (e.g. suspended).
LIVE_WINDOW = timedelta(days=2)

Fetch = Callable[[int, str, int], list[dict]]


class BetaSeasonError(Exception):
    """A non-admin asked for a season that's still in beta (a 403)."""


# ---------------------------------------------------------------------------
# Beta switch
# ---------------------------------------------------------------------------

def is_public(season: int) -> bool:
    return PickemSeason.objects.filter(year=season, is_public=True).exists()


def require_season_access(user, season: int) -> None:
    if not (getattr(user, "is_staff", False) or is_public(season)):
        raise BetaSeasonError(f"The {season} Pick'em is in beta and not open yet.")


def set_season_visibility(admin_user, season: int, public: bool) -> PickemSeason:
    from sitecontrol.services import _log

    row, _ = PickemSeason.objects.update_or_create(year=season, defaults={"is_public": public})
    _log(admin_user, "pickem_season", f"{season} Pick'em -> {'public' if public else 'beta'}",
         {"season": season, "is_public": public})
    return row


# ---------------------------------------------------------------------------
# Syncing games from ESPN
# ---------------------------------------------------------------------------

def upsert_games(rows: list[dict]) -> dict:
    """
    Insert or update games by ESPN id. A moved kickoff or a new score just
    updates the row. Only games that actually changed are saved, and any
    of those that are now final get their picks scored, so the daily full
    sync doesn't re-score the whole season.
    """
    existing = {g.espn_id: g for g in Game.objects.filter(espn_id__in=[r["espn_id"] for r in rows])}
    created = updated = unchanged = 0
    changed_ids = []
    for row in rows:
        game = existing.get(row["espn_id"])
        if game is None:
            game = Game.objects.create(**row)
            created += 1
        elif any(getattr(game, k) != v for k, v in row.items()):
            for k, v in row.items():
                setattr(game, k, v)
            game.save()
            updated += 1
        else:
            unchanged += 1
            continue
        changed_ids.append(game.id)
    score_games(changed_ids)
    return {"created": created, "updated": updated, "unchanged": unchanged}


def sync_schedule(season: int, fetch: Fetch = sb.fetch_week, weeks=None) -> dict:
    """
    Every week of a season (daily job). Catches flexed kickoffs and
    playoff matchups as the bracket fills in. A week that fails to load
    is reported and skipped, so one bad response doesn't stop the rest.
    """
    totals = {"created": 0, "updated": 0, "unchanged": 0, "weeks": 0, "errors": []}
    for season_type, week in weeks or sb.schedule_weeks():
        try:
            rows = fetch(season, season_type, week)
        except Exception as e:                     # network or ESPN format problem
            totals["errors"].append(f"{season_type} week {week}: {e}")
            continue
        for key, n in upsert_games(rows).items():
            totals[key] += n
        totals["weeks"] += 1
    return totals


def games_needing_scores(now=None):
    """Games that have kicked off but aren't settled yet (final, postponed or canceled)."""
    now = now or timezone.now()
    return Game.objects.filter(status__in=[sb.SCHEDULED, sb.IN_PROGRESS],
                               kickoff__lte=now, kickoff__gte=now - LIVE_WINDOW)


def sync_live(now=None, fetch: Fetch = sb.fetch_week) -> dict:
    """
    Every 10 minutes. Calls ESPN only when some game has kicked off and
    isn't final, and then only for those games' weeks. On a quiet
    Tuesday this does no network calls at all.
    """
    weeks = sorted(set(games_needing_scores(now).values_list("season", "season_type", "week")))
    totals = {"created": 0, "updated": 0, "weeks": 0, "errors": []}
    for season, season_type, week in weeks:
        result = sync_schedule(season, fetch, weeks=[(season_type, week)])
        for key in ("created", "updated", "weeks"):
            totals[key] += result[key]
        totals["errors"] += result["errors"]
    return totals
