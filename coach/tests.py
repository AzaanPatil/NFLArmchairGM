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
