#!/usr/bin/env bash
# Build step for a production deploy (Phase 14.1). Run from the repo root.
#   1. Python packages (web + jobs: Celery is imported when Django starts)
#   2. The React page (frontend/dist), which Django then serves at /
#   3. Static files (admin CSS) collected for WhiteNoise
set -euo pipefail

python -m pip install --upgrade pip
python -m pip install ".[web,jobs]"

(cd frontend && npm ci && npm run build)

python manage.py collectstatic --noinput
