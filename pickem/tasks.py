"""
pickem/tasks.py — scheduled Pick'em syncs (Celery Beat; schedule in
webapp/settings.py). Same caveat as the other apps' tasks: the bodies
are verified by calling them directly, but Beat dispatch needs a running
broker, which this dev environment doesn't have.
"""

from __future__ import annotations

from celery import shared_task
from django.utils import timezone


@shared_task(name="pickem.sync_schedule")
def sync_schedule() -> dict:
    """Daily: the current season's full schedule (flexed kickoffs, playoff matchups as they're set)."""
    from pickem import scoreboard as sb
    from pickem.services import sync_schedule as sync

    return sync(sb.current_season(timezone.localdate()))


@shared_task(name="pickem.sync_live_scores")
def sync_live_scores() -> dict:
    """Every 10 minutes: scores for games in progress. No network calls when nothing is being played."""
    from pickem.services import sync_live

    return sync_live()
