from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase

from gm.models import GeneralManager, GMDraftIndex, GMFreeAgencyIndex, GMPositionHitRate, GMTenure


class ImportGmTenuresTests(TestCase):
    """
    Runs the real import command against the real curated dataset
    (GM_IQ/data/raw/gm_tenures.csv, all 32 franchises as of Phase 9.6),
    same "reimport real data into the isolated test DB" rigor as
    content/rosters' tests, rather than a synthetic fixture — the CSV
    is small enough that this stays fast.
    """

    @classmethod
    def setUpTestData(cls):
        call_command("import_gm_tenures")

    def test_all_32_franchises_have_at_least_one_tenure(self):
        from Core.franchise import canonical_franchise_id
        teams = set(GMTenure.objects.values_list("team", flat=True))
        franchises = {canonical_franchise_id(t) for t in teams}
        self.assertEqual(len(franchises), 32)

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


class ComputeGmIndicesTests(TestCase):
    """
    Runs the real compute command against the real pilot tenures + the
    real draft_history/contract_history/trades/stats caches and the
    real trained Player_IQ model -- same "real data, not a mock" rigor
    as ImportGmTenuresTests. Checks structural correctness (every
    tenured GM gets scored, values are internally consistent) rather
    than exact numbers, since those are already covered by GM_IQ's own
    unit tests (tests/test_draft_index.py, tests/test_fa_index.py)
    against hand-built fixtures; this test is about the ORM<->DataFrame
    wiring, not the scoring math itself. Both legs share one
    setUpTestData run since `compute_gm_indices` always computes both.
    """

    @classmethod
    def setUpTestData(cls):
        call_command("import_gm_tenures")
        call_command("compute_gm_indices")
        cls.admin = get_user_model().objects.create_user(
            username="admin-gm-tests", email="admin-gm-tests@example.com", password="x", is_staff=True,
        )

    def test_every_gm_with_scoreable_picks_gets_a_draft_index_row(self):
        self.assertGreater(GMDraftIndex.objects.count(), 0)
        # Every scored GM must correspond to a real, imported GeneralManager.
        for row in GMDraftIndex.objects.all():
            self.assertTrue(GeneralManager.objects.filter(pk=row.gm_id).exists())

    def test_hit_rate_is_internally_consistent_with_hits_and_total_picks(self):
        for row in GMDraftIndex.objects.all():
            self.assertGreater(row.total_picks, 0)
            self.assertAlmostEqual(row.hit_rate, row.hits / row.total_picks, places=6)

    def test_every_gm_with_scoreable_signings_or_trades_gets_an_fa_index_row(self):
        self.assertGreater(GMFreeAgencyIndex.objects.count(), 0)
        for row in GMFreeAgencyIndex.objects.all():
            self.assertTrue(GeneralManager.objects.filter(pk=row.gm_id).exists())

    def test_fa_hit_rates_are_valid_fractions(self):
        for row in GMFreeAgencyIndex.objects.all():
            self.assertGreaterEqual(row.signings_hit_rate, 0.0)
            self.assertLessEqual(row.signings_hit_rate, 1.0)
            self.assertGreaterEqual(row.trades_hit_rate, 0.0)
            self.assertLessEqual(row.trades_hit_rate, 1.0)

    def test_real_2012_rg3_trade_favors_rams_gm_over_washington_gm(self):
        # The real spot check this project uses for the trade leg: the
        # Rams are widely regarded as having won this trade decisively.
        #
        # Checks the RAW trade record directly (GM_IQ.systems.trades),
        # not GMFreeAgencyIndex.composite_index -- composite_index is a
        # z-score BLENDED ACROSS THE WHOLE ELIGIBLE POOL, so it moves
        # every time any other GM's data changes (e.g. a real bug fix:
        # Core.franchise's nflverse-code aliases, added in Phase 10.1,
        # gave Les Snead many more real post-2020 "LA"-coded trades that
        # were previously silently dropped -- objectively more correct,
        # but it dilutes this one trade's outsized share of his
        # composite and can flip a close pool-relative comparison like
        # this one). The RG3 trade's own sign is a fixed historical
        # fact and should never depend on what ELSE happened to other
        # GMs' data -- so verify that fact directly instead.
        from GM_IQ.systems.fa_index import gm_fa_index
        from GM_IQ.systems.tenure_resolver import load_gm_tenures
        from Market_IQ.data_scraping.scrape_contract_history import load_history_cache
        from Market_IQ.data_scraping.scrape_contracts import load_contracts_cache
        from Market_IQ.data_scraping.scrape_trades import load_trades
        from Market_IQ.systems.market_value import build_benchmarks
        from Player_IQ.data_scraping.scrape_player_stats import load_stats_cache
        from Player_IQ.systems.value_model import PlayerValueModel
        from GM_IQ.systems.trades import gm_trades

        tenures_df = load_gm_tenures()
        trades_df = load_trades()
        stats_df = load_stats_cache()
        model = PlayerValueModel.load()
        contracts_df = load_contracts_cache()
        benchmarks = build_benchmarks(contracts_df)

        trades = gm_trades(tenures_df, trades_df, stats_df, model, benchmarks)
        rg3_trade = trades[trades["trade_id"] == 503]
        les_snead_net = rg3_trade[rg3_trade["gm_id"] == "les-snead"]["net_value"].iloc[0]
        bruce_allen_net = rg3_trade[rg3_trade["gm_id"] == "bruce-allen-1"]["net_value"].iloc[0]
        self.assertGreater(les_snead_net, 0)
        self.assertLess(bruce_allen_net, 0)
        self.assertGreater(les_snead_net, bruce_allen_net)

        # Both GMs still have SOME trade activity recorded in the ORM
        # (a weaker, pool-independent sanity check than composite_index).
        les_snead = GMFreeAgencyIndex.objects.get(gm__gm_id="les-snead")
        self.assertGreater(les_snead.total_trades, 0)

    def test_recompute_is_idempotent(self):
        draft_count_before = GMDraftIndex.objects.count()
        fa_count_before = GMFreeAgencyIndex.objects.count()
        call_command("compute_gm_indices")
        self.assertEqual(GMDraftIndex.objects.count(), draft_count_before)
        self.assertEqual(GMFreeAgencyIndex.objects.count(), fa_count_before)

    def test_ineligible_gms_have_no_percentile_and_are_never_specialists(self):
        ineligible = GMDraftIndex.objects.exclude(ineligible_reason="")
        self.assertGreater(ineligible.count(), 0)  # the pilot dataset has some thin tenures (single-year GMs)
        for row in ineligible:
            self.assertIsNone(row.percentile)
            self.assertFalse(row.is_specialist)

    def test_specialist_tag_requires_top_decile_percentile(self):
        for row in GMDraftIndex.objects.filter(is_specialist=True):
            self.assertGreaterEqual(row.percentile, 90.0)
        for row in GMFreeAgencyIndex.objects.filter(is_specialist=True):
            self.assertGreaterEqual(row.percentile, 90.0)

    def test_real_ozzie_newsome_ravens_draft_niche_matches_known_reputation(self):
        # A well-documented real narrative: the Ravens under Ozzie
        # Newsome built through the trenches (OL/DL) and famously
        # struggled to draft/develop wide receivers.
        niches = {
            r.position_group: r.avg_surplus
            for r in GMPositionHitRate.objects.filter(gm__gm_id="ozzie-newsome", domain="DRAFT")
        }
        self.assertIn("WR", niches)
        self.assertIn("OL", niches)
        self.assertLess(niches["WR"], niches["OL"])

    def test_position_hit_rate_rows_meet_the_minimum_sample_floor(self):
        from GM_IQ.systems.positions import POSITION_MIN_N
        for row in GMPositionHitRate.objects.all():
            self.assertGreaterEqual(row.n, POSITION_MIN_N)

    # --- API layer (Phase 9.7) -------------------------------------------
    # Added as methods on this class, not a separate TestCase, so the
    # ~35-minute real-model-inference setUpTestData above only runs once
    # for both the compute-pipeline assertions and these endpoint checks.
    #
    # IsAdminUser (Phase 10 beta-gating, see gm/views.py's module
    # docstring): every API call below logs in as the admin user created
    # in setUpTestData first.

    def setUp(self):
        self.client.force_login(self.admin)

    def test_leaderboard_endpoint_requires_admin(self):
        self.client.logout()
        resp = self.client.get("/api/gm/leaderboard/?index=draft")
        self.assertIn(resp.status_code, (401, 403))

    def test_leaderboard_endpoint_returns_sorted_specialists(self):
        resp = self.client.get("/api/gm/leaderboard/?index=draft&specialists_only=true")
        self.assertEqual(resp.status_code, 200)
        rows = resp.json()
        self.assertGreater(len(rows), 0)
        self.assertTrue(all(r["is_specialist"] for r in rows))
        surpluses = [r["surplus_per_pick"] for r in rows]
        self.assertEqual(surpluses, sorted(surpluses, reverse=True))

    def test_leaderboard_endpoint_rejects_unknown_index(self):
        resp = self.client.get("/api/gm/leaderboard/?index=bogus")
        self.assertEqual(resp.status_code, 400)

    def test_gm_detail_endpoint_includes_tenures_and_both_indices(self):
        resp = self.client.get("/api/gm/ozzie-newsome/")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["gm_id"], "ozzie-newsome")
        self.assertEqual(len(data["tenures"]), 1)
        self.assertEqual(data["tenures"][0]["team"], "BAL")
        self.assertIsNotNone(data["draft_index"])
        self.assertIsNotNone(data["fa_index"])

    def test_gm_detail_endpoint_unknown_gm_id_404s(self):
        resp = self.client.get("/api/gm/not-a-real-gm/")
        self.assertEqual(resp.status_code, 404)

    def test_gm_list_endpoint_handles_gm_with_no_fa_index_gracefully(self):
        # A GM with a draft index but no FA index row at all (zero
        # scoreable signings/trades) must render as a clean JSON null,
        # not a 500 -- constructed directly rather than relying on one
        # existing naturally in the current dataset (a real GM used to
        # have no FA row here, but Phase 10.1's franchise-alias fix
        # gave every currently-tenured GM at least some real trade
        # data, which is a correctness improvement, not something this
        # edge-case test should depend on holding by chance).
        no_fa = GeneralManager.objects.create(gm_id="test-gm-no-fa-index", name="Test GM No FA")
        self.addCleanup(no_fa.delete)
        self.assertFalse(GMFreeAgencyIndex.objects.filter(gm=no_fa).exists())

        resp = self.client.get(f"/api/gm/{no_fa.gm_id}/")
        self.assertEqual(resp.status_code, 200)
        self.assertIsNone(resp.json()["fa_index"])

    def test_position_breakdown_endpoint_matches_known_ozzie_newsome_narrative(self):
        resp = self.client.get("/api/gm/ozzie-newsome/positions/?domain=draft")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        top_groups = [r["position_group"] for r in data["top5"]]
        bottom_groups = [r["position_group"] for r in data["bottom5"]]
        self.assertIn("OL", top_groups)
        self.assertIn("WR", bottom_groups)

    def test_tenures_qa_queue_filters_by_verified(self):
        resp = self.client.get("/api/gm/tenures/?verified=false")
        self.assertEqual(resp.status_code, 200)
        rows = resp.json()["results"]
        self.assertGreater(len(rows), 0)
        self.assertTrue(all(r["verified"] is False for r in rows))
