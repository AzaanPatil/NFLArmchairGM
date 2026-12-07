"""
Site-level pages that aren't part of any one app (Phase 14.1, hosting).

- spa_index: the built React page at /. In production Django serves it
  (with the CSRF cookie the page's API calls need); in dev Vite does.
- healthz: what the host pings to know the site is up.
- privacy / terms: plain server-rendered pages, so they work without
  JavaScript (Google's sign-in review reads the privacy policy).
"""

from django.conf import settings
from django.db import connection
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie

_NOT_BUILT = """<!DOCTYPE html><html><head><meta charset="utf-8"><title>NFLArmchairGM</title></head>
<body style="font-family:system-ui;max-width:36rem;margin:3rem auto;padding:0 1rem;color:#0f172a">
<h1>The site's page isn't built yet</h1>
<p>In development, open the Vite dev server at <a href="http://localhost:5173">localhost:5173</a>.
For production, run <code>npm run build</code> in <code>frontend/</code> (bin/build.sh does this).</p>
</body></html>"""


@never_cache
@ensure_csrf_cookie
def spa_index(request):
    index = settings.FRONTEND_DIST / "index.html"
    if not index.exists():
        return HttpResponse(_NOT_BUILT, status=503)
    return HttpResponse(index.read_bytes(), content_type="text/html; charset=utf-8")


@never_cache
def healthz(request):
    try:
        with connection.cursor() as cur:
            cur.execute("SELECT 1")
    except Exception:
        return JsonResponse({"ok": False, "database": "unreachable"}, status=503)
    return JsonResponse({"ok": True})


def privacy(request):
    return render(request, "privacy.html", {"contact_email": settings.CONTACT_EMAIL})


def terms(request):
    return render(request, "terms.html", {"contact_email": settings.CONTACT_EMAIL})
