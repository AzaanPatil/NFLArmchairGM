"""
rosters/tests.py — end-to-end tests for the Armchair GM API, run via
Django's test client / DRF's APIClient against the real seeded data
(content.Contract), the same rigor Phase 2's content app tests used.

Run with:
    python manage.py test rosters
"""

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from rest_framework.test import APIClient

from content.models import Contract, Team
from rosters.models import DraftPickInventory, RosterEntry, UserRosterBuild

User = get_user_model()


class ArmchairGMTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        # Django's test runner uses an isolated, empty test database — the
        # real Team/Contract rows imported into the dev DB aren't there.
        # Re-run the same import commands (reading from the already-cached
        # CSVs on disk, no network) so these tests exercise real data the
        # same way Phase 2's endpoint tests did, not synthetic fixtures.
        call_command("import_teams")
        call_command("import_contracts")
        cls.kan = Team.objects.get(abbreviation="KAN")
        cls.dal = Team.objects.get(abbreviation="DAL")

    def setUp(self):
        self.user = User.objects.create_user(username="gm1", email="gm1@example.com", password="x")
        self.other_user = User.objects.create_user(username="gm2", email="gm2@example.com", password="x")
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    # -----------------------------------------------------------------
    # Build creation / seeding
    # -----------------------------------------------------------------

    def test_guest_cannot_access_builds(self):
        anon = APIClient()
        resp = anon.get("/api/rosters/builds/")
        self.assertIn(resp.status_code, (401, 403))

    def test_create_build_seeds_real_roster_and_picks(self):
        resp = self.client.post("/api/rosters/builds/", {"team": self.kan.id, "league_year": 2026})
        self.assertEqual(resp.status_code, 201, resp.data)
        data = resp.data

        self.assertEqual(data["team_abbreviation"], "KAN")
        names = {e["player"]["name"] for e in data["roster"]}
        self.assertIn("Patrick Mahomes", names)   # real current KAN contract, seeded

        self.assertEqual(len(data["pick_inventory"]), 7)   # one per round
        self.assertEqual(data["cap_sheet"]["league_cap"], 303.0)
        # Mahomes alone should already be a meaningful chunk of a 51-man cap number
        self.assertGreater(data["cap_sheet"]["top51_number"], 60.0)

    def test_build_ownership_is_enforced(self):
        build = UserRosterBuild.objects.create(user=self.other_user, team=self.kan, league_year=2026)
        resp = self.client.get(f"/api/rosters/builds/{build.id}/")
        self.assertEqual(resp.status_code, 404)   # scoped queryset — looks nonexistent, not just forbidden

    # -----------------------------------------------------------------
    # Sign
    # -----------------------------------------------------------------

    def test_sign_free_agent_within_cap_space(self):
        # A freshly-seeded build's flat-AAV approximation of a real ~89-
        # contract roster routinely starts well over the cap (see
        # cap_adapter.synth_contract_from_aggregate's docstring — real
        # per-year cap hits are typically lower than full-deal AAV for
        # backloaded veteran contracts, which this simplification can't
        # capture). That's a realistic GM problem, not a bug — covered by
        # test_sign_rejected_when_over_cap. This test isolates just "does
        # signing succeed and get recorded when cap space genuinely
        # exists," so it clears the roster directly via the ORM rather
        # than depending on exactly how much space a real release opens
        # up against live, changing contract data.
        build = self._make_build()
        RosterEntry.objects.filter(build=build).update(is_active=False)

        resp = self.client.post(f"/api/rosters/builds/{build.id}/sign/", {
            "player_name": "Synthetic Backup QB", "position": "QB", "age": 28,
            "aav": 2.5, "years": 2,
        }, format="json")
        self.assertEqual(resp.status_code, 200, resp.data)
        names = {e["player"]["name"] for e in resp.data["build"]["roster"]}
        self.assertIn("Synthetic Backup QB", names)

    def test_sign_rejected_when_over_cap(self):
        build = self._make_build()
        resp = self.client.post(f"/api/rosters/builds/{build.id}/sign/", {
            "player_name": "Absurd Contract Guy", "position": "WR", "age": 27,
            "aav": 500.0, "years": 1,   # deliberately larger than any real cap space
        }, format="json")
        self.assertEqual(resp.status_code, 400)
        self.assertIn("cap space", resp.data["detail"])

    def test_sign_duplicate_player_rejected(self):
        build = self._make_build()
        resp = self.client.post(f"/api/rosters/builds/{build.id}/sign/", {
            "player_name": "Patrick Mahomes", "position": "QB", "age": 30, "aav": 1.0, "years": 1,
        }, format="json")
        self.assertEqual(resp.status_code, 400)   # already on the roster from seeding

    # -----------------------------------------------------------------
    # Release
    # -----------------------------------------------------------------

    def test_release_creates_dead_money_and_deactivates_entry(self):
        build = self._make_build()
        cap_before = self.client.get(f"/api/rosters/builds/{build.id}/").data["cap_sheet"]["cap_space_offseason"]

        resp = self.client.post(f"/api/rosters/builds/{build.id}/release/", {
            "player_name": "Patrick Mahomes", "post_june_1": False,
        }, format="json")
        self.assertEqual(resp.status_code, 200, resp.data)

        entry = RosterEntry.objects.get(build=build, player__name="Patrick Mahomes")
        self.assertFalse(entry.is_active)

        detail = resp.data["move"]["detail"]
        self.assertGreater(sum(detail["dead_money"].values()), 100.0)   # Mahomes' real guarantees are enormous
        self.assertLess(detail["cap_savings"], 0)   # cutting him costs more than it saves, pre-June-1

        cap_after = resp.data["build"]["cap_sheet"]["cap_space_offseason"]
        self.assertLess(cap_after, cap_before)   # confirms the dead money actually hurt the cap

    def test_release_nonexistent_player_rejected(self):
        build = self._make_build()
        resp = self.client.post(f"/api/rosters/builds/{build.id}/release/", {"player_name": "Nobody Here"}, format="json")
        self.assertEqual(resp.status_code, 400)

    # -----------------------------------------------------------------
    # Restructure
    # -----------------------------------------------------------------

    def test_restructure_lowers_current_year_cap_hit(self):
        build = self._make_build()
        before = self.client.get(f"/api/rosters/builds/{build.id}/").data["cap_sheet"]["cap_space_offseason"]

        resp = self.client.post(f"/api/rosters/builds/{build.id}/restructure/", {
            "player_name": "Patrick Mahomes", "amount": 10.0,
        }, format="json")
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertLess(resp.data["move"]["detail"]["new_cap_hit"], resp.data["move"]["detail"]["old_cap_hit"])

        after = resp.data["build"]["cap_sheet"]["cap_space_offseason"]
        self.assertGreater(after, before)   # restructuring should free up cap space this year

    def test_restructure_over_base_salary_rejected(self):
        build = self._make_build()
        resp = self.client.post(f"/api/rosters/builds/{build.id}/restructure/", {
            "player_name": "Patrick Mahomes", "amount": 999.0,
        }, format="json")
        self.assertEqual(resp.status_code, 400)

    # -----------------------------------------------------------------
    # Trade
    # -----------------------------------------------------------------

    def test_trade_moves_players_and_picks_and_validates_cap(self):
        # Same cap-space caveat as test_sign_free_agent_within_cap_space:
        # clear the roster first so this test isolates trade MECHANICS
        # (ownership transfer of players/picks, fairness read-out) from
        # whether a real, currently-over-cap-under-our-approximation
        # roster happens to have room for a $34M CeeDee Lamb contract —
        # that scenario is exactly what test_sign_rejected_when_over_cap
        # already covers for the simpler sign case.
        build = self._make_build()
        RosterEntry.objects.filter(build=build).update(is_active=False)
        detail = self.client.get(f"/api/rosters/builds/{build.id}/").data
        round1_pick = next(p for p in detail["pick_inventory"] if p["round"] == 1)

        resp = self.client.post(f"/api/rosters/builds/{build.id}/trade/", {
            "give_players": [],
            "give_pick_ids": [round1_pick["id"]],
            "receive_players": [{"name": "CeeDee Lamb", "position": "WR", "age": 27}],
            "receive_pick_rounds": [],
        }, format="json")
        self.assertEqual(resp.status_code, 200, resp.data)

        # Received a real player, seeded from his actual Cowboys contract terms
        names = {e["player"]["name"] for e in resp.data["build"]["roster"]}
        self.assertIn("CeeDee Lamb", names)

        # The given-away first-round pick is no longer in our tradeable inventory
        pick = DraftPickInventory.objects.get(id=round1_pick["id"])
        self.assertTrue(pick.is_traded_away)

        # Trade fairness read-out is present and informational (not blocking)
        self.assertIn("fairness_evaluation", resp.data["move"]["detail"])

    def test_trade_giving_unowned_pick_rejected(self):
        build = self._make_build()
        resp = self.client.post(f"/api/rosters/builds/{build.id}/trade/", {
            "give_players": [], "give_pick_ids": [999999],
            "receive_players": [], "receive_pick_rounds": [],
        }, format="json")
        self.assertEqual(resp.status_code, 400)

    # -----------------------------------------------------------------
    # Depth chart / weaknesses
    # -----------------------------------------------------------------

    def test_depth_chart_covers_every_position_group(self):
        from rosters.depth_chart import _POSITION_ORDER
        build = self._make_build()
        resp = self.client.get(f"/api/rosters/builds/{build.id}/depth-chart/")
        self.assertEqual(resp.status_code, 200, resp.data)
        positions = {g["position"] for g in resp.data["depth_chart"]}
        self.assertEqual(positions, set(_POSITION_ORDER))

    def test_weaknesses_are_ranked_worst_first(self):
        build = self._make_build()
        resp = self.client.get(f"/api/rosters/builds/{build.id}/weaknesses/?top_n=5")
        self.assertEqual(resp.status_code, 200, resp.data)
        scores = [w["weakness_score"] for w in resp.data["weaknesses"]]
        self.assertEqual(len(scores), 5)
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_thin_position_flagged_after_cuts(self):
        # Real KAN QB depth (4 rostered) doesn't trigger a THIN/LIGHT
        # flag on its own — force the scenario by cutting down to one,
        # same boundary this depth_chart._DEPTH_THRESHOLDS["QB"] draws
        # the LIGHT line at (min=1, adequate=2).
        build = self._make_build()
        qbs = list(build.roster_entries.filter(is_active=True, player__position="QB"))
        for entry in qbs[1:]:
            entry.is_active = False
            entry.save(update_fields=["is_active"])

        resp = self.client.get(f"/api/rosters/builds/{build.id}/weaknesses/?top_n=11")
        qb_grade = next(w for w in resp.data["weaknesses"] if w["position"] == "QB")
        self.assertEqual(qb_grade["count"], 1)
        self.assertEqual(qb_grade["depth_status"], "LIGHT")
        self.assertTrue(any("below typical NFL depth" in n for n in qb_grade["notes"]))

    def test_aging_starter_flagged_with_no_successor(self):
        # Travis Kelce (real KAN contract) is well past a TE's positional
        # peak age — should surface as a succession-risk note.
        build = self._make_build()
        resp = self.client.get(f"/api/rosters/builds/{build.id}/depth-chart/")
        te_grade = next(g for g in resp.data["depth_chart"] if g["position"] == "TE")
        self.assertIn("Travis Kelce", te_grade["aging_starters"])

    def test_weaknesses_guest_forbidden(self):
        build = self._make_build()
        anon = APIClient()
        resp = anon.get(f"/api/rosters/builds/{build.id}/weaknesses/")
        self.assertIn(resp.status_code, (401, 403))

    # -----------------------------------------------------------------
    # helpers
    # -----------------------------------------------------------------

    def _make_build(self) -> UserRosterBuild:
        resp = self.client.post("/api/rosters/builds/", {"team": self.kan.id, "league_year": 2026})
        return UserRosterBuild.objects.get(id=resp.data["id"])
