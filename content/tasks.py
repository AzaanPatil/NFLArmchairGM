"""
content/tasks.py — Celery tasks Beat dispatches on the schedule in
webapp/settings.py's CELERY_BEAT_SCHEDULE.

Each task calls the SAME underlying functions the CLIs and
Core/startup.py's on-open hook already use — no duplicated logic, only
the trigger mechanism changes (a schedule instead of "someone ran a
command"). Unlike Core.startup._slow_refresh_if_stale, refresh_player_model
does NOT spawn a detached subprocess: a Celery worker process already
IS the background process, so running the (slow, ~20-30 min) work
directly in the task body is simpler and avoids an unnecessary extra
hop.

VERIFIED: each task function was called directly as a plain Python
function (bypassing Celery's .delay()/broker dispatch, since no broker
is available here) and confirmed to do the right thing — see the
Phase 8 commit message. NOT verified: actual Celery Beat scheduling or
distributed task execution, which need a running broker.
"""

from __future__ import annotations

from celery import shared_task


@shared_task(name="content.refresh_market_data")
def refresh_market_data() -> str:
    """Fast tier: Market_IQ contracts + transactions."""
    from Market_IQ.systems.updater import run_update
    changes = run_update()
    return changes.get("summary", "done")


@shared_task(name="content.refresh_player_model")
def refresh_player_model() -> str:
    """Slow tier: ESPN stats scrape + Player_IQ retrain, then sync the version registry."""
    from django.core.management import call_command
    from Player_IQ.refresh import run_full_refresh

    run_full_refresh()
    call_command("sync_model_registry")
    return "done"
