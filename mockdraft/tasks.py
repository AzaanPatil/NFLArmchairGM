"""
mockdraft/tasks.py — scheduled Phase 12 data refreshes (Celery Beat;
schedule in webapp/settings.py). Same caveat as content/tasks.py: the
task bodies are verified by calling them directly, but Beat dispatch
itself needs a running broker, which this dev environment doesn't have.
"""

from __future__ import annotations

from celery import shared_task


@shared_task(name="mockdraft.refresh_draft_data")
def refresh_draft_data() -> str:
    """Weekly: the upcoming draft's ESPN board and order, then every team's needs."""
    from django.core.management import call_command

    call_command("import_prospects", force=True)
    call_command("compute_draft_order")
    call_command("compute_team_needs")
    return "done"


@shared_task(name="mockdraft.cleanup_guest_drafts")
def cleanup_guest_drafts() -> str:
    from django.core.management import call_command

    call_command("cleanup_mock_drafts")
    return "done"
