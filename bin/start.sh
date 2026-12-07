#!/usr/bin/env bash
# Start the production web server (Phase 14.1). Settings: gunicorn.conf.py.
# Run `python manage.py release` before this on each deploy (the host's
# pre-deploy / release step).
set -euo pipefail
exec gunicorn webapp.wsgi
