"""Phase 14.1 (hosting): the React page at /, health check, privacy/terms, production settings, data loading."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.core.management import call_command, get_commands
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase, override_settings

from sitecontrol.management.commands import load_site_data


class SiteViewTests(TestCase):
    def test_react_page_is_served_at_root_with_a_csrf_cookie_and_no_caching(self):
        with tempfile.TemporaryDirectory() as dist:
            Path(dist, "index.html").write_text("<div id=root></div>", encoding="utf-8")
            with override_settings(FRONTEND_DIST=Path(dist)):
                r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertIn(b"<div id=root>", r.content)
        self.assertIn("csrftoken", r.cookies)                      # signed-in actions need it
        self.assertIn("no-cache", r["Cache-Control"])              # a new deploy shows up at once

    def test_unbuilt_react_page_explains_itself(self):
        with tempfile.TemporaryDirectory() as dist, override_settings(FRONTEND_DIST=Path(dist)):
            r = self.client.get("/")
        self.assertEqual(r.status_code, 503)
        self.assertIn(b"npm run build", r.content)

    def test_health_check(self):
        r = self.client.get("/healthz/")
        self.assertEqual((r.status_code, r.json()), (200, {"ok": True}))

    def test_privacy_and_terms_pages(self):
        for url, phrase in (("/privacy/", "never shown publicly"), ("/terms/", "Just for fun")):
            r = self.client.get(url)
            self.assertEqual(r.status_code, 200, url)
            self.assertContains(r, phrase)
        with override_settings(CONTACT_EMAIL="hello@example.com"):
            self.assertContains(self.client.get("/privacy/"), "mailto:hello@example.com")

    def test_sign_in_lands_back_on_the_site(self):
        self.assertEqual(settings.LOGIN_REDIRECT_URL, "/")


class LoadSiteDataTests(SimpleTestCase):
    def test_every_step_is_a_real_command(self):
        known = get_commands()
        for name, _args, _required in load_site_data.steps():
            self.assertIn(name, known)

    def test_optional_failures_warn_but_required_failures_stop_the_deploy(self):
        def fake(name, *args, **kwargs):
            if name in ("import_transactions", "import_teams"):
                raise RuntimeError("boom")

        with mock.patch.object(load_site_data, "call_command", fake):
            call_command("load_site_data", "--only", "import_transactions", "compute_team_needs",
                         stdout=open(os.devnull, "w"), stderr=open(os.devnull, "w"))      # optional one: fine
            with self.assertRaisesMessage(CommandError, "import_teams"):
                call_command("load_site_data", "--only", "import_teams",
                             stdout=open(os.devnull, "w"), stderr=open(os.devnull, "w"))


class LoadSiteDataSkipTests(TestCase):
    def test_skips_when_nothing_changed_and_rebuilds_when_it_did(self):
        ran = []
        quiet = {"stdout": open(os.devnull, "w"), "stderr": open(os.devnull, "w")}
        prints = {"value": "fp-1"}
        with mock.patch.object(load_site_data, "call_command", lambda name, *a, **k: ran.append(name)), \
             mock.patch.object(load_site_data, "fingerprint", lambda: prints["value"]):
            call_command("load_site_data", **quiet)
            first = len(ran)
            self.assertEqual(first, len(load_site_data.steps()))
            call_command("load_site_data", **quiet)                 # same inputs: skipped
            self.assertEqual(len(ran), first)
            call_command("load_site_data", "--force", **quiet)      # forced: runs
            self.assertEqual(len(ran), 2 * first)
            prints["value"] = "fp-2"                                 # data or code changed: runs
            call_command("load_site_data", **quiet)
            self.assertEqual(len(ran), 3 * first)

    def test_fingerprint_changes_when_a_data_file_changes(self):
        with tempfile.TemporaryDirectory() as base:
            Path(base, "Draft_IQ", "data").mkdir(parents=True)
            board = Path(base, "Draft_IQ", "data", "board.csv")
            board.write_text("a,b\n1,2\n")
            with override_settings(BASE_DIR=Path(base)):
                before = load_site_data.fingerprint()
                self.assertEqual(before, load_site_data.fingerprint())
                board.write_text("a,b\n1,3\n")
                self.assertNotEqual(before, load_site_data.fingerprint())


class ProductionSettingsTests(SimpleTestCase):
    """Load settings in a fresh process the way a server would (DEBUG off)."""

    PROBE = ("import django, json, os; os.environ['DJANGO_SETTINGS_MODULE']='webapp.settings'; "
             "from django.conf import settings as s; "
             "print(json.dumps({'redirect': getattr(s, 'SECURE_SSL_REDIRECT', False), "
             "'cookie': s.SESSION_COOKIE_SECURE, 'hsts': s.SECURE_HSTS_SECONDS, "
             "'storage': s.STORAGES['staticfiles']['BACKEND']}))")

    def run_settings(self, **env):
        base = {k: v for k, v in os.environ.items() if k not in ("SECRET_KEY", "DEBUG", "HTTPS")}
        return subprocess.run([sys.executable, "-c", self.PROBE], cwd=settings.BASE_DIR,
                              env={**base, **env}, capture_output=True, text=True, timeout=120)

    def test_refuses_to_run_without_a_real_secret_key(self):
        r = self.run_settings(DEBUG="False")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Set SECRET_KEY", r.stderr)

    def test_production_turns_on_https_and_hashed_static_files(self):
        r = self.run_settings(DEBUG="False", SECRET_KEY="x" * 60)
        self.assertEqual(r.returncode, 0, r.stderr)
        got = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual((got["redirect"], got["cookie"], got["hsts"]), (True, True, 3600))
        self.assertIn("whitenoise", got["storage"])
