"""Tests for display names (Phase 13.3): the only name other fans ever see."""

from django.test import TestCase, override_settings

from accounts.models import User
from accounts.services import DisplayNameError, clean_display_name


def _providers(google=None, apple=None):
    return {
        "google": {"APP": {"client_id": "", "secret": "", **(google or {})}},
        "apple": {"APP": {"client_id": "", "secret": "", "key": "", **(apple or {})},
                  "settings": {"certificate_key": (apple or {}).get("certificate_key", "")}},
    }


class SignInButtonTests(TestCase):
    """Phase 14.1: a sign-in button only shows once its provider's keys are all set."""

    def providers(self):
        return self.client.get("/api/accounts/me/").json()["login_providers"]

    def test_no_keys_no_buttons(self):
        with override_settings(SOCIALACCOUNT_PROVIDERS=_providers()):
            self.assertEqual(self.providers(), [])

    def test_google_once_configured_and_apple_needs_every_key(self):
        google = {"client_id": "id.apps.googleusercontent.com", "secret": "s"}
        half_apple = {"client_id": "com.example.web", "secret": "s"}          # no key id / private key
        with override_settings(SOCIALACCOUNT_PROVIDERS=_providers(google, half_apple)):
            self.assertEqual(self.providers(), ["google"])
        full_apple = {**half_apple, "key": "KEYID", "certificate_key": "-----BEGIN PRIVATE KEY-----"}
        with override_settings(SOCIALACCOUNT_PROVIDERS=_providers(google, full_apple)):
            self.assertEqual(self.providers(), ["google", "apple"])


class DisplayNameTests(TestCase):
    def setUp(self):
        self.fan = User.objects.create_user("fan", email="fan@example.com")
        self.client.force_login(self.fan)

    def patch(self, name):
        return self.client.patch("/api/accounts/me/", {"display_name": name}, content_type="application/json")

    def test_cleaning_rules(self):
        self.assertEqual(clean_display_name("  Keep   Pounding  "), "Keep Pounding")
        for bad in ["ab", "x" * 25, "fan@example.com", "Admin", "...", "<script>"]:
            with self.assertRaises(DisplayNameError, msg=bad):
                clean_display_name(bad)

    def test_set_and_show_name(self):
        me = self.client.get("/api/accounts/me/").json()["user"]
        self.assertEqual((me["display_name"], me["public_name"]), ("", f"Fan #{self.fan.id}"))
        r = self.patch("Keep Pounding")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["user"]["public_name"], "Keep Pounding")

    def test_names_are_unique_ignoring_case(self):
        User.objects.create_user("other", display_name="Keep Pounding")
        r = self.patch("keep pounding")
        self.assertEqual(r.status_code, 400)
        self.assertIn("taken", r.json()["detail"])

    def test_guests_cannot_set_a_name(self):
        self.client.logout()
        self.assertIn(self.patch("Sneaky").status_code, (401, 403))
