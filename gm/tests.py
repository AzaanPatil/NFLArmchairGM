from django.core.management import call_command
from django.test import TestCase

from gm.models import GeneralManager, GMTenure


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
