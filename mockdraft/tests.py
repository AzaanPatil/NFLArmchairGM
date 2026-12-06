from unittest.mock import patch

import pandas as pd
from django.core.management import call_command
from django.test import TestCase

from Core.franchise import CURRENT_TEAM_CODES
from Draft_IQ.data_scraping.scrape_espn_board import BOARD_COLUMNS, ORDER_COLUMNS
from Draft_IQ.systems.draft_order import build_slots
from mockdraft.models import DraftOrderSlot, Prospect, TeamNeed


def _board(year, rows):
    df = pd.DataFrame(rows, columns=BOARD_COLUMNS)
    df["year"] = year
    df["overall_rank"] = df["overall_rank"].astype("Int64")
    df["position_rank"] = df["position_rank"].astype("Int64")
    return df


_ROW = dict(espn_id="1", name="First Guy", position="QB", position_group="QB", college="Texas",
            height_in=75.0, weight_lb=220.0, overall_rank=1, position_rank=1, grade=94.0,
            espn_url="https://www.espn.com/college-football/player/_/id/1/x")


class ImportProspectsTests(TestCase):
    """
    The command is tested against a stubbed board so the suite doesn't
    depend on ESPN being up. The live end-to-end run is done by hand
    (see the Phase 12.1 commit message).
    """

    def _run(self, year, rows):
        with patch("mockdraft.management.commands.import_prospects.download_board",
                   return_value=_board(year, rows)):
            call_command("import_prospects", year=year)

    def test_imports_board_with_nullable_ranks(self):
        self._run(2027, [
            _ROW,
            {**_ROW, "espn_id": "2", "name": "Unranked Guy", "position": "PK", "position_group": "K/P",
             "overall_rank": pd.NA, "position_rank": pd.NA, "grade": float("nan"), "college": ""},
        ])
        self.assertEqual(Prospect.objects.filter(year=2027).count(), 2)
        unranked = Prospect.objects.get(espn_id="2")
        self.assertIsNone(unranked.overall_rank)
        self.assertIsNone(unranked.grade)
        self.assertEqual(unranked.position_group, "K/P")

    def test_ordering_puts_unranked_prospects_last(self):
        self._run(2027, [
            {**_ROW, "espn_id": "9", "name": "Aaron Unranked", "overall_rank": pd.NA},
            {**_ROW, "espn_id": "2", "name": "Zed Second", "overall_rank": 2},
            _ROW,
        ])
        names = list(Prospect.objects.filter(year=2027).values_list("name", flat=True))
        self.assertEqual(names, ["First Guy", "Zed Second", "Aaron Unranked"])

    def test_reimport_replaces_only_that_year(self):
        self._run(2026, [_ROW])
        self._run(2027, [_ROW, {**_ROW, "espn_id": "2", "name": "Second", "overall_rank": 2}])
        self._run(2027, [_ROW])   # board changed between weekly refreshes
        self.assertEqual(Prospect.objects.filter(year=2027).count(), 1)
        self.assertEqual(Prospect.objects.filter(year=2026).count(), 1)


_CMD = "mockdraft.management.commands.compute_draft_order"


class ComputeDraftOrderTests(TestCase):
    """
    Uses the real cached nflverse games/trades (same real-data approach as
    coach.tests); only ESPN is stubbed so the suite never depends on ESPN.
    """

    def test_projected_order_when_espn_has_not_published(self):
        empty = pd.DataFrame(columns=ORDER_COLUMNS)   # what ESPN returns before publishing
        with patch(f"{_CMD}.load_espn_order", return_value=empty):
            call_command("compute_draft_order", year=2027)
        slots = DraftOrderSlot.objects.filter(year=2027)
        self.assertEqual(slots.count(), 224)
        self.assertEqual(set(slots.values_list("source", flat=True)), {DraftOrderSlot.PROJECTED})
        round_one = list(slots.filter(round=1).values_list("original_team", flat=True))
        self.assertEqual(sorted(round_one), sorted(CURRENT_TEAM_CODES))   # each team once

    def test_espn_order_wins_once_published(self):
        published = build_slots(list(reversed(CURRENT_TEAM_CODES)), rounds=7)
        with patch(f"{_CMD}.load_espn_order", return_value=published):
            call_command("compute_draft_order", year=2027)
        first = DraftOrderSlot.objects.get(year=2027, overall=1)
        self.assertEqual(first.source, DraftOrderSlot.ESPN)
        self.assertEqual(first.current_team, "WAS")

    def test_espn_outage_falls_back_to_projection(self):
        with patch(f"{_CMD}.load_espn_order", side_effect=ConnectionError("ESPN down")):
            call_command("compute_draft_order", year=2027)
        self.assertEqual(DraftOrderSlot.objects.filter(year=2027, source=DraftOrderSlot.PROJECTED).count(), 224)

    def test_recompute_replaces_only_that_year(self):
        empty = pd.DataFrame(columns=ORDER_COLUMNS)   # what ESPN returns before publishing
        with patch(f"{_CMD}.load_espn_order", return_value=empty):
            call_command("compute_draft_order", year=2027)
            call_command("compute_draft_order", year=2027)
        self.assertEqual(DraftOrderSlot.objects.filter(year=2027).count(), 224)


class ComputeTeamNeedsTests(TestCase):
    """Real data end to end: imports the cached contracts (as rosters.tests does), then scores all 32 teams."""

    @classmethod
    def setUpTestData(cls):
        call_command("import_teams")
        call_command("import_contracts")
        call_command("compute_team_needs")

    def test_every_team_gets_a_ranked_need_for_every_position_group(self):
        from Draft_IQ.systems.team_needs import STARTERS
        self.assertEqual(TeamNeed.objects.values("team").distinct().count(), 32)
        self.assertEqual(TeamNeed.objects.count(), 32 * len(STARTERS))
        ranks = sorted(TeamNeed.objects.filter(team="CAR").values_list("need_rank", flat=True))
        self.assertEqual(ranks, list(range(1, len(STARTERS) + 1)))

    def test_league_ranks_cover_1_to_32_per_position(self):
        qb_ranks = TeamNeed.objects.filter(position_group="QB").values_list("league_rank", flat=True)
        self.assertEqual(min(qb_ranks), 1)
        self.assertEqual(max(qb_ranks), 32)

    def test_scores_actually_separate_teams(self):
        # The old depth-chart weakness score only ever produced 4 distinct values
        # on real rosters (the reason this score exists).
        self.assertGreater(TeamNeed.objects.values("need_score").distinct().count(), 50)


# ---------------------------------------------------------------------------
# Phase 12.5 API
# ---------------------------------------------------------------------------

from django.contrib.auth import get_user_model                     # noqa: E402
from rest_framework.test import APIClient                          # noqa: E402

from mockdraft.models import MockDraftSession, MockDraftYear       # noqa: E402
from sitecontrol.models import AdminActionLog                      # noqa: E402

YEAR = 2099
_POSITIONS = ["QB", "WR", "CB", "OL", "EDGE", "DL", "S", "LB", "TE", "RB"]


def _seed_year(year=YEAR, prospects=80, rounds=2):
    Prospect.objects.bulk_create([
        Prospect(year=year, espn_id=str(i), name=f"Prospect {i}", position=_POSITIONS[i % 10],
                 position_group=_POSITIONS[i % 10], college="State", overall_rank=i)
        for i in range(1, prospects + 1)
    ])
    DraftOrderSlot.objects.bulk_create([
        DraftOrderSlot(year=year, overall=(r - 1) * 32 + i + 1, round=r, pick_in_round=i + 1,
                       original_team=t, current_team=t, source=DraftOrderSlot.PROJECTED)
        for r in range(1, rounds + 1) for i, t in enumerate(CURRENT_TEAM_CODES)
    ])


class MockDraftApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        _seed_year()
        User = get_user_model()
        cls.admin = User.objects.create_user(username="admin", email="a@example.com", password="x", is_staff=True)
        cls.fan = User.objects.create_user(username="fan", email="f@example.com", password="x")

    def setUp(self):
        self.guest = APIClient()

    def _public(self, public=True):
        MockDraftYear.objects.update_or_create(year=YEAR, defaults={"is_public": public})

    def _start(self, client=None, **body):
        body = {"year": YEAR, "teams": ["CAR"], "rounds": 1, "seed": 5, **body}
        return (client or self.guest).post("/api/mockdraft/drafts/", body, format="json")

    # --- beta switch -----------------------------------------------------------------

    def test_beta_year_hidden_from_guests_and_users_but_not_admins(self):
        self.assertEqual(self.guest.get("/api/mockdraft/years/").json(), [])
        self.assertEqual(self.guest.get(f"/api/mockdraft/board/?year={YEAR}").status_code, 403)
        self.assertEqual(self._start().status_code, 403)
        admin = APIClient(); admin.force_authenticate(self.admin)
        years = admin.get("/api/mockdraft/years/").json()
        self.assertEqual([(y["year"], y["is_public"], y["max_rounds"]) for y in years], [(YEAR, False, 2)])
        self.assertEqual(admin.get(f"/api/mockdraft/board/?year={YEAR}").status_code, 200)

    def test_only_admins_flip_the_switch_and_flips_are_audit_logged(self):
        fan = APIClient(); fan.force_authenticate(self.fan)
        self.assertEqual(fan.patch(f"/api/mockdraft/years/{YEAR}/", {"is_public": True}, format="json").status_code, 403)
        admin = APIClient(); admin.force_authenticate(self.admin)
        r = admin.patch(f"/api/mockdraft/years/{YEAR}/", {"is_public": True}, format="json")
        self.assertEqual(r.json(), {"year": YEAR, "is_public": True})
        self.assertEqual(self.guest.get(f"/api/mockdraft/board/?year={YEAR}").status_code, 200)
        log = AdminActionLog.objects.get(action_type="mockdraft_year")
        self.assertEqual(log.admin_user, self.admin)
        self.assertEqual(log.detail, {"year": YEAR, "is_public": True})

    # --- playing as a guest ---------------------------------------------------------------

    def test_guest_starts_a_draft_and_ai_picks_up_to_their_turn(self):
        self._public()
        r = self._start()
        self.assertEqual(r.status_code, 201)
        state = r.json()
        car_pick = CURRENT_TEAM_CODES.index("CAR") + 1
        self.assertEqual(len(state["picks"]), car_pick - 1)
        self.assertEqual(state["current"]["team"], "CAR")
        self.assertTrue(state["current"]["is_user_turn"])
        self.assertEqual(state["needs"], {"CAR": {}})          # no TeamNeed rows in this test DB

    def test_pick_then_finish_and_grade(self):
        self._public()
        state = self._start().json()
        draft_id = state["id"]
        board = self.guest.get(f"/api/mockdraft/drafts/{draft_id}/board/").json()
        best = next(p for p in board["prospects"] if p["available"])
        self.assertIn("ESPN", board["credit"])

        r = self.guest.post(f"/api/mockdraft/drafts/{draft_id}/pick/", {"espn_id": best["espn_id"]}, format="json")
        self.assertEqual(r.status_code, 200)
        state = r.json()
        self.assertEqual(state["status"], "complete")                  # one round, CAR picks once
        mine = [p for p in state["picks"] if p["by_user"]]
        self.assertEqual([p["espn_id"] for p in mine], [best["espn_id"]])

        grade = self.guest.get(f"/api/mockdraft/drafts/{draft_id}/grade/").json()["CAR"]
        self.assertIn(grade["grade"][0], "ABCDF")
        self.assertEqual(grade["picks"][0]["label"], "Fair")            # best available at its own slot

    def test_bad_picks_are_rejected(self):
        self._public()
        state = self._start().json()
        taken = state["picks"][0]["espn_id"]
        url = f"/api/mockdraft/drafts/{state['id']}/pick/"
        self.assertEqual(self.guest.post(url, {"espn_id": taken}, format="json").status_code, 400)
        self.assertEqual(self.guest.post(url, {"espn_id": "nope"}, format="json").status_code, 400)
        self.assertEqual(self.guest.post(url, {}, format="json").status_code, 400)

    def test_auto_pick_and_sim_to_end(self):
        self._public()
        state = self._start(rounds=2).json()
        url = f"/api/mockdraft/drafts/{state['id']}/advance/"
        state = self.guest.post(url, {"auto_pick": True}, format="json").json()
        self.assertEqual(state["current"]["team"], "CAR")                # back on the clock in round 2
        self.assertEqual(state["current"]["round"], 2)
        state = self.guest.post(url, {"to_end": True}, format="json").json()
        self.assertEqual(state["status"], "complete")
        self.assertEqual(len(state["picks"]), 64)

    def test_state_is_identical_across_requests(self):
        self._public()
        state = self._start(chaos=1.0).json()
        again = self.guest.get(f"/api/mockdraft/drafts/{state['id']}/").json()
        self.assertEqual(state["picks"], again["picks"])

    def test_trade_down_then_pick_from_the_new_slot(self):
        self._public()
        state = self._start(rounds=2).json()
        car = CURRENT_TEAM_CODES.index("CAR") + 1                      # pick 5 in this synthetic order
        partner = CURRENT_TEAM_CODES[car]                              # NYG-style neighbor at pick 6
        url = f"/api/mockdraft/drafts/{state['id']}/trade/"
        # Pick 5 (1700) for picks 6 + 38 (1600 + 520): the AI wants >= 5% more than it gives.
        declined = self.guest.post(url, {"user_team": "CAR", "partner": partner,
                                         "give": [car], "receive": [car + 1, car + 33]}, format="json").json()
        self.assertFalse(declined["trade"]["accepted"])
        self.assertIn("declines", declined["trade"]["reason"])
        # Pick 5 + a future 7th (1700 + 1) for pick 6 (1600 x 1.05 = 1680): accepted.
        accepted = self.guest.post(url, {"user_team": "CAR", "partner": partner, "give": [car],
                                         "give_future": [7], "receive": [car + 1]}, format="json").json()
        self.assertTrue(accepted["trade"]["accepted"])
        state = accepted["state"]
        self.assertEqual(state["picks"][-1]["team"], partner)          # partner used pick 5 right away
        self.assertEqual(state["current"]["overall"], car + 1)
        self.assertEqual(state["current"]["team"], "CAR")
        self.assertEqual(state["future_picks"]["CAR"], [1, 2, 3, 4, 5, 6])
        again = self.guest.get(f"/api/mockdraft/drafts/{state['id']}/").json()   # survives replay
        self.assertEqual(again["picks"], state["picks"])
        self.assertEqual(again["current"]["team"], "CAR")

    def test_validation(self):
        self._public()
        self.assertEqual(self._start(rounds=3).status_code, 400)        # board only fills 2
        self.assertEqual(self._start(teams=["XYZ"]).status_code, 400)
        self.assertEqual(self._start(chaos=2).status_code, 400)
        self.assertEqual(self._start(teams=[]).status_code, 400)
        self.assertEqual(self.guest.post("/api/mockdraft/drafts/", {}, format="json").status_code, 400)

    # --- ownership ----------------------------------------------------------------------

    def test_other_people_cannot_see_or_touch_your_draft(self):
        self._public()
        draft_id = self._start().json()["id"]
        stranger = APIClient()
        self.assertEqual(stranger.get(f"/api/mockdraft/drafts/{draft_id}/").status_code, 404)
        self.assertEqual(stranger.post(f"/api/mockdraft/drafts/{draft_id}/advance/", {}, format="json").status_code, 404)
        self.assertEqual(stranger.delete(f"/api/mockdraft/drafts/{draft_id}/").status_code, 404)
        self.assertEqual(stranger.get("/api/mockdraft/drafts/").json(), [])
        self.assertEqual(len(self.guest.get("/api/mockdraft/drafts/").json()), 1)

    def test_guest_drafts_move_to_the_account_after_login(self):
        self._public()
        draft_id = self._start().json()["id"]
        self.guest.force_login(self.fan)                                # Django keeps session data on login
        mine = self.guest.get("/api/mockdraft/drafts/").json()
        self.assertEqual([d["id"] for d in mine], [draft_id])
        self.assertEqual(MockDraftSession.objects.get(id=draft_id).owner, self.fan)

    def test_year_going_back_to_beta_locks_existing_drafts(self):
        self._public()
        draft_id = self._start().json()["id"]
        self._public(False)
        self.assertEqual(self.guest.get(f"/api/mockdraft/drafts/{draft_id}/").status_code, 403)

    def test_active_draft_cap(self):
        from mockdraft import services
        self._public()
        with patch.object(services, "MAX_ACTIVE_DRAFTS", 2):
            self.assertEqual(self._start().status_code, 201)
            self.assertEqual(self._start().status_code, 201)
            self.assertEqual(self._start().status_code, 400)

    # --- sharing + cleanup ---------------------------------------------------------------------

    def test_shared_link_only_for_finished_drafts(self):
        self._public()
        state = self._start().json()
        stranger = APIClient()
        self.assertEqual(stranger.get(f"/api/mockdraft/shared/{state['id']}/").status_code, 404)
        self.guest.post(f"/api/mockdraft/drafts/{state['id']}/advance/", {"to_end": True}, format="json")
        shared = stranger.get(f"/api/mockdraft/shared/{state['id']}/").json()
        self.assertEqual(shared["status"], "complete")
        self.assertIn("CAR", shared["grades"])
        self.assertIn("ESPN", shared["credit"]["prospects"])

    def test_cleanup_deletes_only_old_guest_drafts(self):
        from datetime import timedelta
        from django.utils import timezone
        self._public()
        old_guest = self._start().json()["id"]
        fan = APIClient(); fan.force_authenticate(self.fan)
        old_user = self._start(client=fan).json()["id"]
        MockDraftSession.objects.update(updated_at=timezone.now() - timedelta(days=30))
        call_command("cleanup_mock_drafts")
        self.assertFalse(MockDraftSession.objects.filter(id=old_guest).exists())
        self.assertTrue(MockDraftSession.objects.filter(id=old_user).exists())


class YearListTests(TestCase):
    def test_years_without_an_order_are_not_listed(self):
        Prospect.objects.create(year=2098, espn_id="1", name="Board Only", position="QB", position_group="QB")
        _seed_year()
        admin = get_user_model().objects.create_user(username="adm", email="adm@example.com", password="x", is_staff=True)
        client = APIClient(); client.force_authenticate(admin)
        self.assertEqual([y["year"] for y in client.get("/api/mockdraft/years/").json()], [YEAR])
