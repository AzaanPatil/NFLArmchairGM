from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from coach.models import Coach, CoachingTreeEdge, CoachingTreeIndex, CoachRecord, CoachStint


class SyncCoachRecordsTests(TestCase):
    """
    Runs the real command against the real games.csv cache -- same
    "real data, not a mock" rigor as gm.tests.ImportGmTenuresTests.
    Nothing here is curated, so there's no verified-state-preservation
    concern the way gm's import commands have; just correctness and
    idempotency.
    """

    @classmethod
    def setUpTestData(cls):
        call_command("sync_coach_records")

    def test_creates_coaches_stints_and_records(self):
        self.assertGreater(Coach.objects.count(), 0)
        self.assertGreater(CoachStint.objects.count(), 0)
        self.assertGreater(CoachRecord.objects.count(), 0)

    def test_real_2010_vikings_midseason_firing_splits_into_two_stints(self):
        stints = CoachStint.objects.filter(team="MIN", start_season__lte=2010, end_season__gte=2010)
        coach_names = sorted(s.coach.name for s in stints)
        self.assertEqual(coach_names, ["Brad Childress", "Leslie Frazier"])

    def test_real_belichick_record_matches_known_history(self):
        record = CoachRecord.objects.get(coach__coach_id="bill-belichick")
        self.assertEqual(record.championships, 6)   # 6 Super Bowl wins with New England
        self.assertGreater(record.win_pct, 0.65)     # well-known elite career win rate

    def test_resync_is_idempotent(self):
        coach_count = Coach.objects.count()
        call_command("sync_coach_records")
        self.assertEqual(Coach.objects.count(), coach_count)


class ImportCoachingTreesTests(TestCase):
    """Depends on Coach rows existing first (the real run-order dependency)."""

    @classmethod
    def setUpTestData(cls):
        call_command("sync_coach_records")
        call_command("import_coaching_trees")

    def test_creates_edges_for_the_real_pilot_trees(self):
        self.assertGreater(CoachingTreeEdge.objects.count(), 0)
        mentors = set(CoachingTreeEdge.objects.values_list("mentor__coach_id", flat=True))
        assert {"bill-parcells", "mike-shanahan", "bill-belichick", "tony-dungy", "andy-reid"} <= mentors

    def test_real_multi_generational_shanahan_chain_present(self):
        # Mike Shanahan -> Kyle Shanahan -> Sean McVay is a real,
        # documented 3-generation chain (see Phase 10.2's commit).
        self.assertTrue(CoachingTreeEdge.objects.filter(
            protege__coach_id="kyle-shanahan", mentor__coach_id="mike-shanahan").exists())
        self.assertTrue(CoachingTreeEdge.objects.filter(
            protege__coach_id="sean-mcvay", mentor__coach_id="kyle-shanahan").exists())

    def test_leslie_frazier_has_two_different_mentors_across_his_career(self):
        mentors = set(CoachingTreeEdge.objects.filter(
            protege__coach_id="leslie-frazier").values_list("mentor__coach_id", flat=True))
        self.assertEqual(mentors, {"andy-reid", "tony-dungy"})

    def test_hard_fails_on_an_unresolvable_curated_name(self):
        # Simulates the real Charlie-Weis/Herman-Edwards mistakes caught
        # during Phase 10.2 curation -- a name that doesn't resolve to
        # any Coach row must raise, not silently skip. Patched where the
        # command module bound the name at import time, not the source
        # module (patching the source after the fact wouldn't affect an
        # already-bound `from ... import load_coaching_trees`).
        from unittest.mock import patch

        import pandas as pd

        fake_edges = pd.DataFrame([{
            "protege_name": "Totally Fake Coach", "mentor_name": "Bill Parcells",
            "team": "NYG", "start_season": 2000, "end_season": 2001, "role": "ASSISTANT",
            "source_notes": "", "verified": False, "last_updated": None,
            "protege_id": "totally-fake-coach", "mentor_id": "bill-parcells",
        }])
        with patch("coach.management.commands.import_coaching_trees.load_coaching_trees", return_value=fake_edges):
            with self.assertRaises(CommandError):
                call_command("import_coaching_trees")

    def test_reimport_is_idempotent_and_preserves_verified_state(self):
        edge = CoachingTreeEdge.objects.filter(verified=True).first()
        self.assertIsNotNone(edge)
        edge_count = CoachingTreeEdge.objects.count()
        call_command("import_coaching_trees")
        self.assertEqual(CoachingTreeEdge.objects.count(), edge_count)
        edge.refresh_from_db()
        self.assertTrue(edge.verified)


class ComputeCoachTreeIndexTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("sync_coach_records")
        call_command("import_coaching_trees")
        call_command("compute_coach_tree_index")
        cls.admin = get_user_model().objects.create_user(
            username="admin-coach-tests", email="admin-coach-tests@example.com", password="x", is_staff=True,
        )

    def setUp(self):
        self.client.force_login(self.admin)

    def test_every_mentor_gets_an_index_row(self):
        self.assertGreater(CoachingTreeIndex.objects.count(), 0)
        for row in CoachingTreeIndex.objects.all():
            self.assertTrue(Coach.objects.filter(pk=row.coach_id).exists())

    def test_real_belichick_tree_ranks_dead_last_matching_known_reputation(self):
        # The specific real-world contrast this feature was built to
        # test: Belichick's coaching tree is "notoriously sterile."
        all_composites = list(CoachingTreeIndex.objects.order_by("composite_index"))
        worst = all_composites[0]
        self.assertEqual(worst.coach.coach_id, "bill-belichick")

    def test_real_parcells_tree_outranks_belichick_tree(self):
        parcells = CoachingTreeIndex.objects.get(coach__coach_id="bill-parcells")
        belichick = CoachingTreeIndex.objects.get(coach__coach_id="bill-belichick")
        self.assertGreater(parcells.composite_index, belichick.composite_index)
        self.assertGreater(parcells.disciples_weighted_win_pct, belichick.disciples_weighted_win_pct)

    def test_elite_tag_requires_top_decile_percentile(self):
        for row in CoachingTreeIndex.objects.filter(is_elite=True):
            self.assertGreaterEqual(row.percentile, 90.0)

    def test_recompute_is_idempotent(self):
        count = CoachingTreeIndex.objects.count()
        call_command("compute_coach_tree_index")
        self.assertEqual(CoachingTreeIndex.objects.count(), count)

    # --- API layer (Phase 10.4) --------------------------------------
    # IsAdminUser (beta-gating, see coach/views.py's module docstring):
    # self.setUp() above logs in as the admin user for every test below.

    def test_tree_leaderboard_requires_admin(self):
        self.client.logout()
        resp = self.client.get("/api/coach/tree-leaderboard/")
        self.assertIn(resp.status_code, (401, 403))

    def test_tree_leaderboard_sorted_best_first(self):
        resp = self.client.get("/api/coach/tree-leaderboard/")
        self.assertEqual(resp.status_code, 200)
        rows = resp.json()
        self.assertGreater(len(rows), 0)
        self.assertEqual(rows[0]["coach_id"], "bill-parcells")
        composites = [r["composite_index"] for r in rows]
        self.assertEqual(composites, sorted(composites, reverse=True))

    def test_coach_detail_includes_stints_record_and_tree_index(self):
        resp = self.client.get("/api/coach/bill-belichick/")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["coach_id"], "bill-belichick")
        self.assertGreater(len(data["stints"]), 0)
        self.assertIsNotNone(data["record"])
        self.assertEqual(data["record"]["championships"], 6)
        self.assertIsNotNone(data["tree_index"])

    def test_coach_detail_unknown_id_404s(self):
        resp = self.client.get("/api/coach/not-a-real-coach/")
        self.assertEqual(resp.status_code, 404)

    def test_coach_list_handles_coach_with_no_tree_index_gracefully(self):
        # Most coaches never appear as a mentor -- tree_index must be a
        # clean null for them, not a 500.
        no_tree = Coach.objects.filter(tree_index__isnull=True).first()
        self.assertIsNotNone(no_tree)
        resp = self.client.get(f"/api/coach/{no_tree.coach_id}/")
        self.assertEqual(resp.status_code, 200)
        self.assertIsNone(resp.json()["tree_index"])

    def test_tree_detail_shows_multi_generational_shanahan_chain(self):
        resp = self.client.get("/api/coach/mike-shanahan/tree/")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        by_id = {d["coach_id"]: d for d in data["disciples"]}

        self.assertEqual(by_id["kyle-shanahan"]["generation"], 1)
        self.assertEqual(by_id["kyle-shanahan"]["mentor_id"], "mike-shanahan")
        self.assertEqual(by_id["sean-mcvay"]["generation"], 2)
        self.assertEqual(by_id["sean-mcvay"]["mentor_id"], "kyle-shanahan")
        # Zac Taylor is McVay's own disciple -- 3 generations from Mike Shanahan.
        self.assertEqual(by_id["zac-taylor"]["generation"], 3)
        self.assertEqual(by_id["zac-taylor"]["mentor_id"], "sean-mcvay")

    def test_tree_edges_qa_queue_filters_by_verified(self):
        resp = self.client.get("/api/coach/tree-edges/?verified=false")
        self.assertEqual(resp.status_code, 200)
        rows = resp.json()["results"]
        self.assertGreater(len(rows), 0)
        self.assertTrue(all(r["verified"] is False for r in rows))
