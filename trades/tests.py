from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.test import TestCase
from rest_framework.test import APIClient

from sitecontrol.permissions import reviewer_group
from trades.models import (
    FamousTrade, GradedTrade, GradedTradeAsset, GradedTradeSide, MediaGrade, OutcomeReview, average_grade,
    reviewed_summary,
)


class ComputeTradeGradesTests(TestCase):
    """Real trades file, real model: grades the 2023 season on and checks the wiring."""

    @classmethod
    def setUpTestData(cls):
        call_command("compute_trade_grades", "--since", "2023")
        call_command("import_trade_outcome_reviews")
        call_command("import_trade_curation")
        users = get_user_model().objects
        cls.admin = users.create_user("admin", password="x", is_staff=True)
        cls.fan = users.create_user("fan", password="x")
        cls.reviewer = users.create_user("reviewer", password="x")
        cls.reviewer.groups.add(Group.objects.get(name=reviewer_group("trade grades")))

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(self.admin)

    def test_every_trade_has_sides_and_assets(self):
        self.assertTrue(GradedTrade.objects.exists())
        self.assertFalse(GradedTrade.objects.filter(sides__isnull=True).exists())
        self.assertFalse(GradedTrade.objects.filter(assets__isnull=True).exists())
        self.assertFalse(GradedTrade.objects.filter(season__lt=2023).exists())

    def test_bryce_young_trade(self):
        trade = GradedTrade.objects.get(trade_id=1724)
        self.assertEqual(trade.verdict_now, "CHI won")
        self.assertEqual(trade.suggested_summary, "Both teams got their starting QB")
        car = trade.sides.get(team="CAR")
        self.assertEqual(car.outcome_player, "Bryce Young")
        self.assertTrue(car.suggested_got_their_guy)
        self.assertTrue(car.needs_review)        # "got their guy" but an F with hindsight
        self.assertEqual(trade.assets.filter(kind=GradedTradeAsset.PICK).count(), 5)

    def test_rerun_replaces_rows(self):
        before = (GradedTrade.objects.count(), GradedTradeSide.objects.count())
        call_command("compute_trade_grades", "--since", "2023")
        self.assertEqual((GradedTrade.objects.count(), GradedTradeSide.objects.count()), before)

    def test_private_beta_admins_and_reviewers_only(self):
        fan = APIClient()
        fan.force_authenticate(self.fan)
        self.assertEqual(fan.get("/api/trades/").status_code, 403)
        self.assertEqual(APIClient().get("/api/trades/1724/").status_code, 403)
        self.assertEqual(fan.post("/api/trades/grade/", {}, format="json").status_code, 403)
        reviewer = APIClient()
        reviewer.force_authenticate(self.reviewer)
        self.assertEqual(reviewer.get("/api/trades/").status_code, 200)
        self.assertEqual(reviewer.get("/api/trades/1724/").status_code, 200)
        self.assertEqual(reviewer.post("/api/trades/grade/", {}, format="json").status_code, 400)

    def test_outcome_shown_only_once_a_person_has_reviewed_it(self):
        body = self.client.get("/api/trades/1724/").json()
        self.assertEqual(body["outcome_summary"], "Both teams got their starting QB")
        self.assertEqual({s["team"]: s["got_their_guy"] for s in body["sides"]}, {"CAR": "yes", "CHI": "yes"})
        OutcomeReview.objects.filter(trade_id=1724, team="CAR").update(verified=False)
        body = self.client.get("/api/trades/1724/").json()
        self.assertEqual(body["outcome_summary"], "")
        self.assertIsNone({s["team"]: s for s in body["sides"]}["CAR"]["got_their_guy"])
        self.assertTrue({s["team"]: s for s in body["sides"]}["CAR"]["suggested_got_their_guy"])

    def test_reviewed_summary_wording(self):
        def r(team, verdict, qb=False, verified=True):
            return OutcomeReview(trade_id=1, team=team, verdict=verdict, qb=qb, verified=verified)
        self.assertEqual(reviewed_summary([r("A", "yes", True), r("B", "yes", True)], ["A", "B"]),
                         "Both teams got their starting QB")
        self.assertEqual(reviewed_summary([r("A", "yes", True), r("B", "yes")], ["A", "B"]),
                         "Both teams got their guy")
        self.assertEqual(reviewed_summary([r("A", "yes"), r("B", "no")], ["A", "B"]), "A got their guy")
        self.assertEqual(reviewed_summary([r("A", "no"), r("B", "no")], ["A", "B"]), "Neither team got their guy")
        self.assertEqual(reviewed_summary([r("A", "no")], ["A", "B"]), "")          # B not reviewed
        self.assertEqual(reviewed_summary([r("A", "yes"), r("B", "yes", verified=False)], ["A", "B"]), "")
        self.assertEqual(reviewed_summary([r("A", "mixed"), r("B", "no")], ["A", "B"]), "")

    def test_review_import_keeps_admin_rows_and_is_idempotent(self):
        OutcomeReview.objects.create(trade_id=9999, team="NYJ", verdict="no", verified=True)
        call_command("import_trade_outcome_reviews")
        self.assertTrue(OutcomeReview.objects.filter(trade_id=9999).exists())
        self.assertEqual(OutcomeReview.objects.filter(trade_id=1724).count(), 2)
        self.assertEqual(OutcomeReview.objects.get(trade_id=1639, team="CLE").verdict, "no")

    def test_list_filters(self):
        res = self.client.get("/api/trades/", {"team": "car", "season": 2023}).json()
        ids = [t["trade_id"] for t in res["results"]]
        self.assertIn(1724, ids)
        res = self.client.get("/api/trades/", {"player": "Moore"}).json()
        self.assertIn(1724, [t["trade_id"] for t in res["results"]])
        res = self.client.get("/api/trades/", {"graded": "true"}).json()
        self.assertTrue(all(t["verdict_then"] not in ("Not graded yet", "Too small to grade")
                            for t in res["results"]))

    def test_team_filter_follows_relocations(self):
        # nflverse writes the Rams as LA; asking for LAR finds them.
        la = self.client.get("/api/trades/", {"team": "LA"}).json()["count"]
        self.assertGreater(la, 0)
        self.assertEqual(self.client.get("/api/trades/", {"team": "LAR"}).json()["count"], la)

    def test_detail_has_assets_and_sources(self):
        res = self.client.get("/api/trades/1724/").json()
        self.assertEqual(res["sides"][0]["team"], "CHI")          # winner first
        self.assertEqual(len(res["assets"]), 6)
        self.assertTrue(res["sources"])

    def test_grade_a_hypothetical_trade(self):
        res = self.client.post("/api/trades/grade/", {"date": "2026-03-12", "assets": [
            {"from": "CAR", "to": "CHI", "pick_season": 2026, "pick_round": 1, "pick_number": 1},
            {"from": "CHI", "to": "CAR", "pick_season": 2026, "pick_round": 1, "pick_number": 32},
        ]}, format="json")
        self.assertEqual(res.status_code, 200, res.content)
        body = res.json()
        self.assertEqual(body["verdict"], "CHI won")
        self.assertEqual(body["sides"][0]["team"], "CHI")
        self.assertEqual(body["sides"][0]["grade"], "A+")       # #1 (3000) for #32 (590)

    def test_hypothetical_trade_validation(self):
        bad = [{}, {"assets": []}, {"assets": [{"from": "CAR", "to": "CAR", "player": "X"}]},
               {"assets": [{"from": "CAR", "to": "CHI"}]}, {"date": "soon", "assets": [{"x": 1}]}]
        for body in bad:
            self.assertEqual(self.client.post("/api/trades/grade/", body, format="json").status_code, 400, body)

    # --- 15.3b: famous trades and media grades ---

    def test_curation_import_is_idempotent_and_keeps_admin_rows(self):
        before = (FamousTrade.objects.count(), MediaGrade.objects.count())
        self.assertGreaterEqual(before[0], 20)
        MediaGrade.objects.create(trade_id=1724, team="CAR", outlet="Test", grade="C", url="https://example.com/x")
        call_command("import_trade_curation")
        self.assertEqual(FamousTrade.objects.count(), before[0])
        self.assertEqual(MediaGrade.objects.count(), before[1] + 1)

    def test_every_curated_row_points_at_a_real_trade_and_team(self):
        from Market_IQ.data_scraping.scrape_trades import load_trades
        trades = load_trades()
        teams = {tid: set(g["gave"]) | set(g["received"]) for tid, g in trades.groupby("trade_id")}
        for f in FamousTrade.objects.all():
            self.assertIn(f.trade_id, teams, f)
        for m in MediaGrade.objects.all():
            self.assertIn(m.team, teams[m.trade_id], m)

    def test_only_verified_media_grades_are_shown(self):
        body = self.client.get("/api/trades/1724/").json()
        outlets = {m["outlet"] for m in body["media_grades"]}
        self.assertIn("Sports Illustrated", outlets)
        self.assertNotIn("CBS Sports", outlets)          # read from a summary, not the page: unverified
        self.assertTrue(all(set(m) == {"team", "outlet", "writer", "published", "grade", "grade_printed", "url"}
                            for m in body["media_grades"]))
        sides = {s["team"]: s for s in body["sides"]}
        self.assertEqual(sides["CHI"]["media_grades_count"], 2)
        self.assertEqual(sides["CHI"]["media_grade"], average_grade(["A-", "A+"]))

    def test_famous_list_in_curated_order(self):
        res = self.client.get("/api/trades/famous/")
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body[0]["trade_id"], 1724)             # --since 2023: older ones aren't graded here
        self.assertEqual(body[0]["famous"]["source_name"], "Sports Illustrated")
        fan = APIClient()
        fan.force_authenticate(self.fan)
        self.assertEqual(fan.get("/api/trades/famous/").status_code, 403)

    def test_average_grade(self):
        self.assertEqual(average_grade(["A", "A"]), "A")
        self.assertEqual(average_grade(["A", "F"]), "C")
        self.assertEqual(average_grade(["B+", "B+", "B"]), "B+")
        self.assertIsNone(average_grade([]))

