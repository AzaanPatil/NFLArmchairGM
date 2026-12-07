"""
forum/tests.py — end-to-end tests for build sharing/voting, same rigor
as rosters/tests.py (real seeded content data via call_command, DRF's
APIClient, no mocking of the compute layer).

Run with:
    python manage.py test forum
"""

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from rest_framework.test import APIClient

from content.models import Team
from forum.models import BuildPost
from rosters import services as roster_services
from rosters.models import UserRosterBuild

User = get_user_model()


class ForumTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("import_teams")
        call_command("import_contracts")
        cls.kan = Team.objects.get(abbreviation="KAN")

    def setUp(self):
        self.author = User.objects.create_user(username="author", email="author@example.com", password="x")
        self.other = User.objects.create_user(username="other", email="other@example.com", password="x")
        self.client = APIClient()
        self.client.force_authenticate(self.author)
        self.build = roster_services.create_build(self.author, self.kan, 2026, "My Chiefs Build")

    # -----------------------------------------------------------------
    # Guest read-only access
    # -----------------------------------------------------------------

    def test_guest_can_browse_feed_and_read_posts(self):
        post = self._publish()
        anon = APIClient()
        resp = anon.get("/api/forum/posts/")
        self.assertEqual(resp.status_code, 200)
        resp = anon.get(f"/api/forum/posts/{post.id}/")
        self.assertEqual(resp.status_code, 200)

    def test_public_forum_never_shows_emails(self):
        """Phase 13.3 fix: authors appear by display name (or "Fan #id"), never by email."""
        post = self._publish()
        self.client.post(f"/api/forum/posts/{post.id}/comment/", {"body": "Nice"})
        anon = APIClient()
        feed, detail = anon.get("/api/forum/posts/"), anon.get(f"/api/forum/posts/{post.id}/")
        for resp in (feed, detail):
            self.assertNotIn("@", resp.content.decode())
        self.assertEqual(detail.data["author_name"], f"Fan #{self.author.id}")
        self.author.display_name = "Chiefs Kingdom"
        self.author.save()
        self.assertEqual(anon.get(f"/api/forum/posts/{post.id}/").data["comments"][0]["author_name"], "Chiefs Kingdom")

    def test_guest_cannot_publish_comment_or_vote(self):
        post = self._publish()
        anon = APIClient()
        self.assertIn(anon.post("/api/forum/posts/", {"build_id": self.build.id}).status_code, (401, 403))
        self.assertIn(anon.post(f"/api/forum/posts/{post.id}/comment/", {"body": "nice"}).status_code, (401, 403))
        self.assertIn(anon.post(f"/api/forum/posts/{post.id}/vote/", {"value": 1}).status_code, (401, 403))

    # -----------------------------------------------------------------
    # Publish / snapshot immutability
    # -----------------------------------------------------------------

    def test_publish_creates_post_with_real_roster_snapshot(self):
        resp = self.client.post("/api/forum/posts/", {"build_id": self.build.id, "title": "Chiefs Rebuild"})
        self.assertEqual(resp.status_code, 201, resp.data)
        names = {e["player"]["name"] for e in resp.data["snapshot"]["roster"]}
        self.assertIn("Patrick Mahomes", names)
        self.assertIn("weaknesses", resp.data["snapshot"])

    def test_cannot_publish_someone_elses_build(self):
        other_client = APIClient()
        other_client.force_authenticate(self.other)
        resp = other_client.post("/api/forum/posts/", {"build_id": self.build.id, "title": "Not mine"})
        self.assertEqual(resp.status_code, 400)

    def test_snapshot_is_frozen_after_later_build_changes(self):
        """The whole point of snapshotting: votes/comments shouldn't shift under a live-edited build."""
        post = self._publish()
        original_roster_size = len(post.snapshot["roster"])
        self.assertTrue(any(e["player"]["name"] == "Patrick Mahomes" for e in post.snapshot["roster"]))

        # Release Mahomes from the LIVE build after publishing
        roster_services.release_player(self.build, "Patrick Mahomes", post_june_1=True)

        post.refresh_from_db()
        # The published snapshot still shows the roster as it was at publish time
        self.assertEqual(len(post.snapshot["roster"]), original_roster_size)
        self.assertTrue(any(e["player"]["name"] == "Patrick Mahomes" for e in post.snapshot["roster"]))

    # -----------------------------------------------------------------
    # Comments
    # -----------------------------------------------------------------

    def test_comment_appears_in_post_detail(self):
        post = self._publish()
        resp = self.client.post(f"/api/forum/posts/{post.id}/comment/", {"body": "Bold rebuild!"})
        self.assertEqual(resp.status_code, 201, resp.data)

        detail = self.client.get(f"/api/forum/posts/{post.id}/").data
        bodies = [c["body"] for c in detail["comments"]]
        self.assertIn("Bold rebuild!", bodies)

    def test_empty_comment_rejected(self):
        post = self._publish()
        resp = self.client.post(f"/api/forum/posts/{post.id}/comment/", {"body": "   "})
        self.assertEqual(resp.status_code, 400)

    # -----------------------------------------------------------------
    # Voting
    # -----------------------------------------------------------------

    def test_vote_toggle_and_flip(self):
        post = self._publish()
        other_client = APIClient()
        other_client.force_authenticate(self.other)

        resp = other_client.post(f"/api/forum/posts/{post.id}/vote/", {"value": 1})
        self.assertEqual(resp.data, {"score": 1, "my_vote": 1})

        # Same value again -> toggles off
        resp = other_client.post(f"/api/forum/posts/{post.id}/vote/", {"value": 1})
        self.assertEqual(resp.data, {"score": 0, "my_vote": None})

        # Downvote -> flips
        resp = other_client.post(f"/api/forum/posts/{post.id}/vote/", {"value": -1})
        self.assertEqual(resp.data, {"score": -1, "my_vote": -1})

    def test_vote_requires_valid_value(self):
        post = self._publish()
        resp = self.client.post(f"/api/forum/posts/{post.id}/vote/", {"value": 5})
        self.assertEqual(resp.status_code, 400)

    def test_feed_sortable_by_score(self):
        popular = self._publish(title="Popular Build")
        quiet = self._publish(title="Quiet Build")

        other_client = APIClient()
        other_client.force_authenticate(self.other)
        other_client.post(f"/api/forum/posts/{popular.id}/vote/", {"value": 1})

        resp = self.client.get("/api/forum/posts/?sort=score")
        titles = [p["title"] for p in resp.data["results"]] if "results" in resp.data else [p["title"] for p in resp.data]
        self.assertEqual(titles[0], "Popular Build")

    # -----------------------------------------------------------------
    # Delete
    # -----------------------------------------------------------------

    def test_only_author_can_delete_post(self):
        post = self._publish()
        other_client = APIClient()
        other_client.force_authenticate(self.other)
        resp = other_client.delete(f"/api/forum/posts/{post.id}/")
        self.assertEqual(resp.status_code, 403)

        resp = self.client.delete(f"/api/forum/posts/{post.id}/")
        self.assertEqual(resp.status_code, 204)
        self.assertFalse(BuildPost.objects.filter(id=post.id).exists())

    # -----------------------------------------------------------------
    # helpers
    # -----------------------------------------------------------------

    def _publish(self, title: str = "Test Post") -> BuildPost:
        from forum import services
        return services.publish_build(self.author, self.build, title)
