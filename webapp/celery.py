"""
webapp/celery.py — Celery application bootstrap for the project.

Replaces Core/startup.py's CLI-invocation-triggered, file-lock +
detached-subprocess auto-refresh (safe for one local process, not for
several app-server processes/machines) with real scheduled background
jobs. Core.league_year's calendar logic (nfl_update_interval_hours,
current_stats_season, etc.) is reused unchanged as the scheduling
POLICY here — only the execution mechanism changes, from "an ad hoc
subprocess someone's CLI happened to spawn" to "a real Celery worker
pool dispatched by Celery Beat."

NOT VERIFIED END-TO-END: this environment has no Redis (or other
broker) installed, so `celery -A webapp worker` / `celery -A webapp
beat` have not actually been run here — only `import webapp.celery`
and Django's own `manage.py check` (which loads this module) have been
confirmed to work. The task FUNCTIONS themselves (content/tasks.py)
were verified directly as plain Python calls, bypassing Celery's
dispatch — see the Phase 8 commit message for exactly what was and
wasn't exercised.

Local dev: install Redis (or point CELERY_BROKER_URL/CELERY_RESULT_BACKEND
at any broker you have — RabbitMQ, SQS, etc.), then run:
    celery -A webapp worker --loglevel=info
    celery -A webapp beat --loglevel=info
"""

import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "webapp.settings")

app = Celery("webapp")
app.config_from_object("django.conf:settings", namespace="CELERY")

# force=True is the load-bearing part here, not the INSTALLED_APPS lambda
# itself: without it, autodiscover_tasks() only registers a lazy "promise"
# that Celery's own worker/beat bootstrap resolves later. In a plain
# script (or gunicorn/wsgi import, or `manage.py check`), nothing ever
# triggers that promise — app.tasks stays empty even after app.finalize()
# — so tasks silently never get imported. Verified: without force=True,
# content.refresh_market_data / content.refresh_player_model never
# appeared in app.tasks; with it, they do, immediately.
from django.conf import settings  # noqa: E402
app.autodiscover_tasks(lambda: settings.INSTALLED_APPS, force=True)
