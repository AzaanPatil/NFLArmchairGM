"""
gunicorn settings for production (Phase 14.1). gunicorn reads this file
automatically when started from the repo root:

    gunicorn webapp.wsgi

One process with a few threads: a process peaks around 225 MB once the
player-value model loads, so this fits a 512 MB server. On a bigger
server, raise WEB_CONCURRENCY (about one process per 250 MB of spare RAM).
"""

import os

bind = f"0.0.0.0:{os.environ.get('PORT', '8000')}"
workers = int(os.environ.get("WEB_CONCURRENCY", "1"))
threads = int(os.environ.get("WEB_THREADS", "4"))
# Generous: a page can occasionally refresh a public nflverse CSV when its
# copy is weeks old, which takes a few seconds.
timeout = 120
accesslog = "-"          # request log to the console, where the host shows it
errorlog = "-"
