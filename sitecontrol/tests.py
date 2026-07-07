"""
sitecontrol/tests.py — Admin tier's custom surface: announcements,
activity dashboard, moderation, and the audit trail moderation writes.

Run with:
    python manage.py test sitecontrol
"""

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from rest_framework.test import APIClient

from content.models import Team
from forum import services as forum_services
from forum.models import BuildPost
from rosters import services as roster_services
from sitecontrol.models import AdminActionLog

User = get_user_model()


class SiteControlTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("import_teams")
        call_command("import_contracts")
        cls.kan = Team.objects.get(abbreviation="KAN")

    def setUp(self):
        self.admin = User.objects.create_user(username="admin1", email="admin1@example.com", password="x", is_staff=True)
        self.user = User.objects.create_user(username="user1", email="user1@example.com", password="x")
        self.admin_client = APIClient()
        self.admin_client.force_authenticate(self.admin)
        self.user_client = APIClient()
        self.user_client.force_authenticate(self.user)
        self.anon = APIClient()

    # -----------------------------------------------------------------
    # Announcements
    # -----------------------------------------------------------------

    def test_guest_reads_published_announcements_only(self):
        self.admin_client.post("/api/sitecontrol/announcements/", {"title": "Live", "body": "..."})
        hidden = self.admin_client.post("/api/sitecontrol/announcements/", {"title": "Draft", "body": "..."}).data
        # Unpublish the second one directly (no PATCH endpoint exposed — admin.py covers editing)
        from sitecontrol.models import SiteAnnouncement
        SiteAnnouncement.objects.filter(id=hidden["id"]).update(is_published=False)

        resp = self.anon.get("/api/sitecontrol/announcements/")
        items = resp.data["results"] if "results" in resp.data else resp.data
        titles = {a["title"] for a in items}
        self.assertIn("Live", titles)
        self.assertNotIn("Draft", titles)

    def test_only_admin_can_post_announcements(self):
        resp = self.user_client.post("/api/sitecontrol/announcements/", {"title": "X", "body": "Y"})
        self.assertEqual(resp.status_code, 403)
        resp = self.admin_client.post("/api/sitecontrol/announcements/", {"title": "X", "body": "Y"})
        self.assertEqual(resp.status_code, 201, resp.data)

    # -----------------------------------------------------------------
    # Dashboard / audit log access
    # -----------------------------------------------------------------

    def test_dashboard_is_admin_only(self):
        self.assertIn(self.anon.get("/api/sitecontrol/dashboard/").status_code, (401, 403))
        self.assertEqual(self.user_client.get("/api/sitecontrol/dashboard/").status_code, 403)
        resp = self.admin_client.get("/api/sitecontrol/dashboard/")
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertIn("totals", resp.data)
        self.assertIn("users", resp.data["totals"])

    def test_audit_log_is_admin_only(self):
        self.assertEqual(self.user_client.get("/api/sitecontrol/audit-log/").status_code, 403)
        self.assertEqual(self.admin_client.get("/api/sitecontrol/audit-log/").status_code, 200)

    # -----------------------------------------------------------------
    # Moderation: hide/unhide posts
    # -----------------------------------------------------------------

    def test_hide_post_removes_it_from_public_feed_but_not_for_admin(self):
        build = roster_services.create_build(self.user, self.kan, 2026, "Test Build")
        post = forum_services.publish_build(self.user, build, "Visible Post")

        resp = self.admin_client.post("/api/sitecontrol/moderation/hide-post/", {"post_id": post.id})
        self.assertEqual(resp.status_code, 200, resp.data)

        # Gone from the Guest/User feed
        anon_ids = {p["id"] for p in self.anon.get("/api/forum/posts/").data["results"]}
        self.assertNotIn(post.id, anon_ids)
        self.assertEqual(self.anon.get(f"/api/forum/posts/{post.id}/").status_code, 404)

        # Still visible to an Admin
        admin_ids = {p["id"] for p in self.admin_client.get("/api/forum/posts/").data["results"]}
        self.assertIn(post.id, admin_ids)

        # Audit trail recorded it
        self.assertTrue(AdminActionLog.objects.filter(action_type="hide_post", admin_user=self.admin).exists())

        # Unhide reverses it
        resp = self.admin_client.post("/api/sitecontrol/moderation/unhide-post/", {"post_id": post.id})
        self.assertEqual(resp.status_code, 200)
        anon_ids = {p["id"] for p in self.anon.get("/api/forum/posts/").data["results"]}
        self.assertIn(post.id, anon_ids)

    def test_hide_post_requires_admin(self):
        build = roster_services.create_build(self.user, self.kan, 2026, "Test Build")
        post = forum_services.publish_build(self.user, build, "Post")
        resp = self.user_client.post("/api/sitecontrol/moderation/hide-post/", {"post_id": post.id})
        self.assertEqual(resp.status_code, 403)

    # -----------------------------------------------------------------
    # Moderation: ban/unban users
    # -----------------------------------------------------------------

    def test_ban_user_deactivates_account_and_blocks_login(self):
        resp = self.admin_client.post("/api/sitecontrol/moderation/ban-user/", {"user_id": self.user.id})
        self.assertEqual(resp.status_code, 200, resp.data)

        self.user.refresh_from_db()
        self.assertFalse(self.user.is_active)
        self.assertFalse(self.client.login(username="user1", password="x"))   # Django's own auth now rejects them

        self.assertTrue(AdminActionLog.objects.filter(action_type="ban_user", admin_user=self.admin).exists())

        resp = self.admin_client.post("/api/sitecontrol/moderation/unban-user/", {"user_id": self.user.id})
        self.assertEqual(resp.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_active)

    def test_cannot_ban_self_or_another_admin(self):
        resp = self.admin_client.post("/api/sitecontrol/moderation/ban-user/", {"user_id": self.admin.id})
        self.assertEqual(resp.status_code, 400)

        other_admin = User.objects.create_user(username="admin2", email="admin2@example.com", password="x", is_staff=True)
        resp = self.admin_client.post("/api/sitecontrol/moderation/ban-user/", {"user_id": other_admin.id})
        self.assertEqual(resp.status_code, 400)

    def test_ban_user_requires_admin(self):
        resp = self.user_client.post("/api/sitecontrol/moderation/ban-user/", {"user_id": self.admin.id})
        self.assertEqual(resp.status_code, 403)

    def test_unknown_moderation_action_404s(self):
        resp = self.admin_client.post("/api/sitecontrol/moderation/nonsense/", {"post_id": 1})
        self.assertEqual(resp.status_code, 404)
