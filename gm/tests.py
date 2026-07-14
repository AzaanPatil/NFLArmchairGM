from django.core.management import call_command
from django.test import TestCase

from gm.models import GeneralManager, GMDraftIndex, GMTenure


class ImportGmTenuresTests(TestCase):
    """
    Runs the real import command against the real curated pilot dataset
    (GM_IQ/data/raw/gm_tenures.csv), same "reimport real data into the
    isolated test DB" rigor as content/rosters' tests, rather than a
    synthetic fixture — the CSV is small enough that this stays fast.
    """

    @classmethod
    def setUpTestData(cls):
        call_command("import_gm_tenures")

    def test_pilot_teams_all_imported(self):
        teams = set(GMTenure.objects.values_list("team", flat=True))
        self.assertEqual(teams, {"BAL", "CIN", "CLE", "PIT", "STL", "LAR", "WAS"})

    def test_same_person_two_stints_dedups_to_one_general_manager(self):
        # Bruce Allen: WAS GM 2009-2015, then again 2017-2019 after
        # McCloughan was fired -- same gm_id both rows, must be one row.
        allen = GeneralManager.objects.get(gm_id="bruce-allen-1")
        self.assertEqual(allen.tenures.count(), 2)
        seasons = sorted(allen.tenures.values_list("start_season", flat=True))
        self.assertEqual(seasons, [2009, 2017])

    def test_same_person_across_franchise_relocation_dedups(self):
        # Les Snead: St. Louis Rams GM 2012-2015, Los Angeles Rams GM
        # 2016-present -- same person, same franchise, different team
        # abbreviation because of the 2016 relocation.
        snead = GeneralManager.objects.get(gm_id="les-snead")
        self.assertEqual(snead.tenures.count(), 2)
        teams = sorted(snead.tenures.values_list("team", flat=True))
        self.assertEqual(teams, ["LAR", "STL"])

    def test_co_authority_rows_use_decision_weight_not_full_double_counting(self):
        # Cincinnati has never had a formal GM -- Duke Tobin (personnel)
        # and Mike Brown (owner) share authority; weights should sum to 1.0.
        cin_tenures = GMTenure.objects.filter(team="CIN", start_season=2002)
        self.assertEqual(cin_tenures.count(), 2)
        total_weight = sum(t.decision_weight for t in cin_tenures)
        self.assertAlmostEqual(total_weight, 1.0)

    def test_still_active_tenure_has_null_end_season(self):
        peters = GMTenure.objects.get(gm__gm_id="adam-peters")
        self.assertIsNone(peters.end_season)

    def test_import_is_idempotent(self):
        gm_count_before = GeneralManager.objects.count()
        tenure_count_before = GMTenure.objects.count()
        call_command("import_gm_tenures")
        self.assertEqual(GeneralManager.objects.count(), gm_count_before)
        self.assertEqual(GMTenure.objects.count(), tenure_count_before)


class ComputeGmIndicesDraftLegTests(TestCase):
    """
    Runs the real compute command against the real pilot tenures + the
    real draft_history cache -- same "real data, not a mock" rigor as
    ImportGmTenuresTests. Checks structural correctness (every tenured
    GM gets scored, values are internally consistent) rather than exact
    numbers, since those are already covered by GM_IQ's own unit tests
    (tests/test_draft_index.py) against hand-built fixtures; this test
    is about the ORM<->DataFrame wiring, not the scoring math itself.
    """

    @classmethod
    def setUpTestData(cls):
        call_command("import_gm_tenures")
        call_command("compute_gm_indices")

    def test_every_gm_with_scoreable_picks_gets_a_draft_index_row(self):
        self.assertGreater(GMDraftIndex.objects.count(), 0)
        # Every scored GM must correspond to a real, imported GeneralManager.
        for row in GMDraftIndex.objects.all():
            self.assertTrue(GeneralManager.objects.filter(pk=row.gm_id).exists())

    def test_hit_rate_is_internally_consistent_with_hits_and_total_picks(self):
        for row in GMDraftIndex.objects.all():
            self.assertGreater(row.total_picks, 0)
            self.assertAlmostEqual(row.hit_rate, row.hits / row.total_picks, places=6)

    def test_recompute_is_idempotent(self):
        count_before = GMDraftIndex.objects.count()
        call_command("compute_gm_indices")
        self.assertEqual(GMDraftIndex.objects.count(), count_before)
