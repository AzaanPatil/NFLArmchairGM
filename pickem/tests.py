"""Django tests for the pickem app (Phase 13.1): syncing games and the beta switch. No network."""

from datetime import datetime, timedelta, timezone as dt_tz

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase

from pickem import scoreboard as sb
from pickem import services
from pickem.models import Game, Pick
from sitecontrol.models import AdminActionLog

KICKOFF = datetime(2026, 12, 13, 18, 0, tzinfo=dt_tz.utc)


def _row(espn_id="1", week=14, status=sb.SCHEDULED, kickoff=KICKOFF, home=None, away=None,
         season_type=sb.REGULAR):
    return {"espn_id": espn_id, "season": 2026, "season_type": season_type, "week": week,
            "round": "", "kickoff": kickoff, "kickoff_tbd": False, "home_team": "CAR", "away_team": "NO",
            "status": status, "home_score": home, "away_score": away}


class FakeFetch:
    """Stands in for scoreboard.fetch_week and records which weeks were asked for."""

    def __init__(self, weeks):
        self.weeks, self.calls = weeks, []

    def __call__(self, season, season_type, week):
        self.calls.append((season, season_type, week))
        if (season_type, week) == ("REG", 99):
            raise RuntimeError("ESPN down")
        return self.weeks.get((season_type, week), [])


class SyncTests(TestCase):
    def test_upsert_creates_then_updates_in_place(self):
        services.upsert_games([_row()])
        moved = KICKOFF + timedelta(hours=7, minutes=20)            # flexed to Sunday night
        result = services.upsert_games([_row(kickoff=moved)])
        self.assertEqual(result, {"created": 0, "updated": 1, "unchanged": 0})
        self.assertEqual(Game.objects.get().kickoff, moved)
        self.assertEqual(services.upsert_games([_row(kickoff=moved)])["unchanged"], 1)   # no-op resync saves nothing

    def test_failed_week_is_reported_not_fatal(self):
        fetch = FakeFetch({("REG", 14): [_row()]})
        result = services.sync_schedule(2026, fetch, weeks=[("REG", 99), ("REG", 14)])
        self.assertEqual((result["created"], result["weeks"]), (1, 1))
        self.assertIn("REG week 99", result["errors"][0])

    def test_live_sync_only_calls_espn_while_a_game_is_on(self):
        services.upsert_games([_row("1", week=14), _row("2", week=15, kickoff=KICKOFF + timedelta(days=7))])
        fetch = FakeFetch({("REG", 14): [_row("1", status=sb.IN_PROGRESS, home=7, away=3)]})

        quiet = services.sync_live(now=KICKOFF - timedelta(hours=1), fetch=fetch)
        self.assertEqual((quiet["weeks"], fetch.calls), (0, []))      # nothing kicked off yet

        services.sync_live(now=KICKOFF + timedelta(hours=1), fetch=fetch)
        self.assertEqual(fetch.calls, [(2026, "REG", 14)])           # only the week being played
        self.assertEqual(Game.objects.get(espn_id="1").home_score, 7)

        Game.objects.filter(espn_id="1").update(status=sb.FINAL)
        fetch.calls.clear()
        services.sync_live(now=KICKOFF + timedelta(hours=4), fetch=fetch)
        self.assertEqual(fetch.calls, [])                             # final games aren't re-fetched

    def test_locks_and_winner(self):
        services.upsert_games([_row()])
        game = Game.objects.get()
        self.assertFalse(game.is_locked(KICKOFF - timedelta(seconds=1)))
        self.assertTrue(game.is_locked(KICKOFF))
        game.status = sb.POSTPONED
        self.assertTrue(game.is_locked(KICKOFF - timedelta(days=1)))   # no picks on a game that won't be played as scheduled
        self.assertIsNone(game.winner)
        game.status, game.home_score, game.away_score = sb.FINAL, 20, 20
        self.assertEqual(game.winner, "TIE")
        game.home_score = 24
        self.assertEqual(game.winner, "CAR")

    def test_command_rejects_the_pro_bowl_week(self):
        from django.core.management.base import CommandError
        with self.assertRaises(CommandError):
            call_command("sync_games", "--season", "2026", "--week", "4", "--postseason")

    def test_watch_runs_the_schedule_first_then_live_and_survives_failures(self):
        """13.6: --watch stands in for Celery Beat on a machine without Redis."""
        from io import StringIO
        from unittest import mock
        from pickem.management.commands import sync_games as cmd

        empty = {"created": 0, "updated": 0, "weeks": 0, "errors": []}
        calls, naps = [], []
        live_results = iter([RuntimeError("ESPN down"), empty])

        def fake_live():
            calls.append("live")
            nxt = next(live_results)
            if isinstance(nxt, Exception):
                raise nxt
            return nxt

        with mock.patch.object(cmd, "sync_schedule", lambda season: calls.append("schedule") or empty), \
             mock.patch.object(cmd, "sync_live", fake_live), \
             mock.patch.object(cmd.Command, "sleep", staticmethod(naps.append)):
            out, err = StringIO(), StringIO()
            call_command("sync_games", "--watch", "--every", "5", "--rounds", "3", stdout=out, stderr=err)
        self.assertEqual(calls, ["schedule", "live", "live"])
        self.assertEqual(naps, [300, 300])                     # no nap after the last round
        self.assertIn("retrying next round", err.getvalue())


class PickApiTests(TestCase):
    """The 13.2 API, end to end through the test client. Season 2026 is made public unless a test says otherwise."""

    def setUp(self):
        from django.utils import timezone
        User = get_user_model()
        self.admin = User.objects.create_user("admin", is_staff=True)
        self.fan = User.objects.create_user("fan")
        services.set_season_visibility(self.admin, 2026, True)
        soon = timezone.now() + timedelta(days=1)
        services.upsert_games([_row("open", kickoff=soon), _row("started", kickoff=timezone.now() - timedelta(minutes=5))])
        self.open = Game.objects.get(espn_id="open")
        self.started = Game.objects.get(espn_id="started")

    def pick(self, game, team, home=None, away=None):
        return self.client.post("/api/pickem/picks/", {"game": game.id, "team": team,
                                                       "guess_home": home, "guess_away": away},
                                content_type="application/json")

    def test_guest_can_pick_change_and_clear_before_kickoff(self):
        r = self.pick(self.open, "CAR", 24, 17)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["my_pick"], {"team": "CAR", "guess_home": 24, "guess_away": 17,
                                               "result": None, "points": 0, "bonus": 0})
        self.assertEqual(self.pick(self.open, "NO").status_code, 200)            # change of heart, no guess
        self.assertEqual(Pick.objects.count(), 1)
        self.assertEqual(self.client.delete(f"/api/pickem/picks/{self.open.id}/").status_code, 204)
        self.assertEqual(Pick.objects.count(), 0)

    def test_locked_at_kickoff(self):
        r = self.pick(self.started, "CAR")
        self.assertEqual(r.status_code, 400)
        self.assertIn("locked", r.json()["detail"])

    def test_score_guess_rules(self):
        cases = [(("CAR", 17, 24), "other team winning"), (("CAR", 20, 20), "can't be a tie"),
                 (("CAR", 24, None), "both scores"), (("CAR", 120, 3), "0 to 99"), (("KC", None, None), "Pick NO or CAR")]
        for (team, home, away), message in cases:
            r = self.pick(self.open, team, home, away)
            self.assertEqual(r.status_code, 400, (team, home, away))
            self.assertIn(message, r.json()["detail"])

    def test_picks_score_when_the_game_goes_final(self):
        self.pick(self.open, "CAR", 27, 20)
        final = _row("open", status=sb.FINAL, kickoff=self.open.kickoff, home=24, away=17)
        services.upsert_games([final])
        p = Pick.objects.get()
        self.assertEqual((p.result, p.points, p.bonus), ("win", 15, 5))            # 10 + tier "within 7"
        me = self.client.get("/api/pickem/me/?season=2026").json()
        self.assertEqual((me["wins"], me["losses"], me["points"], me["signed_in"]), (1, 0, 15, False))

    def test_guest_picks_carry_over_on_sign_in_and_the_accounts_own_pick_wins(self):
        self.pick(self.open, "CAR")
        Game.objects.filter(id=self.started.id).update(kickoff=self.open.kickoff, status=sb.SCHEDULED)
        self.pick(self.started, "NO")
        # The account already picked the second game from another device.
        Pick.objects.create(game=self.started, owner=self.fan, picked_team="CAR")

        self.client.force_login(self.fan)                     # same browser session signs in
        week = self.client.get(f"/api/pickem/week/?season=2026&week=14").json()
        mine = {g["id"]: g["my_pick"]["team"] for g in week["games"]}
        self.assertEqual(mine, {self.open.id: "CAR", self.started.id: "CAR"})
        self.assertEqual(Pick.objects.filter(owner=self.fan).count(), 2)
        self.assertFalse(Pick.objects.exclude(guest_token="").exists())

    def test_beta_season_is_admin_only(self):
        services.set_season_visibility(self.admin, 2026, False)
        self.assertEqual(self.client.get("/api/pickem/week/?season=2026").status_code, 403)
        self.assertEqual(self.pick(self.open, "CAR").status_code, 403)
        self.assertEqual(self.client.get("/api/pickem/seasons/").json(), [])
        self.client.force_login(self.admin)
        seasons = self.client.get("/api/pickem/seasons/").json()
        self.assertEqual(seasons[0]["current_week"], {"season_type": "REG", "week": 14, "label": "Week 14"})
        self.assertEqual(self.pick(self.open, "CAR").status_code, 200)

    def test_rules_endpoint_reports_option_b(self):
        rules = self.client.get("/api/pickem/rules/").json()
        self.assertEqual(rules["score_bonus_tiers"][0], {"max_combined_miss": 0, "bonus": 10})
        self.assertEqual(rules["playoff_multiplier"], 1.5)


class LeaderboardTests(TestCase):
    """13.3: public boards (display names only), the Guest hook, champions and the Lombardi badge."""

    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        User = get_user_model()
        self.admin = User.objects.create_user("admin", is_staff=True)
        services.set_season_visibility(self.admin, 2026, True)
        self.ann = User.objects.create_user("ann", email="ann@example.com", display_name="Keep Pounding")
        self.bob = User.objects.create_user("bob", email="bob@example.com")
        self.cat = User.objects.create_user("cat", email="cat@example.com", display_name="Cat")
        services.upsert_games([_row("w14", week=14), _row("w15", week=15, kickoff=KICKOFF + timedelta(days=7))])
        self.w14, self.w15 = Game.objects.get(espn_id="w14"), Game.objects.get(espn_id="w15")

    def scored(self, user, game, result, points):
        return Pick.objects.create(game=game, owner=user, picked_team="CAR", result=result, points=points)

    def test_ranked_by_points_then_wins_with_shared_ranks(self):
        self.scored(self.ann, self.w14, "win", 15)
        self.scored(self.bob, self.w14, "win", 15)
        self.scored(self.cat, self.w14, "loss", 0)
        self.scored(self.cat, self.w15, "win", 10)
        board = self.client.get("/api/pickem/leaderboard/?season=2026").json()
        self.assertEqual([(r["rank"], r["name"], r["points"]) for r in board["rows"]],
                         [(1, "Keep Pounding", 15), (1, f"Fan #{self.bob.id}", 15), (3, "Cat", 10)])
        self.assertNotIn("@", str(board))                          # never an email on a public board

        week15 = self.client.get("/api/pickem/leaderboard/?season=2026&week=15").json()
        self.assertEqual([r["name"] for r in week15["rows"]], ["Cat"])
        self.assertEqual(week15["label"], "Week 15")

    def test_banned_fans_drop_off(self):
        self.scored(self.ann, self.w14, "win", 10)
        self.ann.is_active = False
        self.ann.save()
        self.assertEqual(self.client.get("/api/pickem/leaderboard/?season=2026").json()["total"], 0)

    def test_guest_sees_where_they_would_rank(self):
        self.scored(self.ann, self.w14, "win", 20)
        self.scored(self.bob, self.w14, "win", 10)
        session = self.client.session
        session[services.GUEST_TOKEN_KEY] = "guesttoken"
        session.save()
        Pick.objects.create(game=self.w15, guest_token="guesttoken", picked_team="CAR", result="win", points=15)
        board = self.client.get("/api/pickem/leaderboard/?season=2026").json()
        self.assertEqual(board["me"]["rank"], 2)
        self.assertTrue(board["me"]["guest"])
        self.assertEqual(board["total"], 2)                         # Guests aren't on the board itself

    def _super_bowl(self, home=31, away=20):
        services.upsert_games([{**_row("sb", week=5, season_type=sb.POSTSEASON, kickoff=KICKOFF + timedelta(days=60)),
                                "round": "SB"}])
        return Game.objects.get(espn_id="sb")

    def test_champion_crowned_when_the_super_bowl_goes_final_with_the_sb_guess_tiebreak(self):
        game = self._super_bowl()
        # Ann (1 off) and Bob (3 off) land in the same +7 bonus tier, so they
        # tie on points AND wins; Ann's closer Super Bowl guess breaks it.
        self.scored(self.ann, self.w14, "win", 10)
        self.scored(self.bob, self.w14, "win", 10)
        Pick.objects.create(game=game, owner=self.ann, picked_team="CAR", guess_home=30, guess_away=20)
        Pick.objects.create(game=game, owner=self.bob, picked_team="CAR", guess_home=32, guess_away=22)

        final = {**_row("sb", week=5, season_type=sb.POSTSEASON, status=sb.FINAL, kickoff=game.kickoff,
                        home=31, away=20), "round": "SB"}
        services.upsert_games([final])                         # the live sync scoring the Super Bowl crowns

        season = services.PickemSeason.objects.get(year=2026)
        self.assertEqual(list(season.champions.all()), [self.ann])
        board = self.client.get("/api/pickem/leaderboard/?season=2026").json()
        self.assertEqual(board["rows"][0]["badges"], [{"type": "lombardi", "season": 2026}])
        self.assertEqual(self.client.get("/api/pickem/seasons/").json()[0]["champions"], ["Keep Pounding"])
        self.client.force_login(self.ann)
        self.assertEqual(self.client.get("/api/accounts/me/").json()["user"]["badges"][0]["type"], "lombardi")

    def test_co_champions_when_everything_ties_and_beta_seasons_never_crown(self):
        game = self._super_bowl()
        self.scored(self.ann, self.w14, "win", 10)
        self.scored(self.bob, self.w14, "win", 10)
        Game.objects.filter(id=game.id).update(status=sb.FINAL, home_score=31, away_score=20)
        self.assertEqual(sorted(services.crown_champions(2026)), sorted([self.ann.id, self.bob.id]))

        services.set_season_visibility(self.admin, 2026, False)
        self.assertIsNone(services.crown_champions(2026))


class LeagueTests(TestCase):
    """13.4: private (invite code) and public leagues, owner powers, limits, standings over the same picks."""

    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_user("admin", is_staff=True)
        services.set_season_visibility(self.admin, 2026, True)
        self.owner = User.objects.create_user("owner", email="owner@example.com", display_name="Keep Pounding")
        self.friend = User.objects.create_user("friend", display_name="Friend")
        self.stranger = User.objects.create_user("stranger", display_name="Stranger")
        services.upsert_games([_row("g1")])
        self.game = Game.objects.get()

    def as_user(self, user):
        from django.test import Client
        c = Client()
        if user:
            c.force_login(user)
        return c

    def create(self, name="Panthers Fam", public=False):
        r = self.as_user(self.owner).post("/api/pickem/leagues/", {"name": name, "is_public": public},
                                          content_type="application/json")
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()

    def test_private_league_by_invite_code_only(self):
        league = self.create()
        code, lid = league["invite_code"], league["id"]
        self.assertEqual(len(code), 8)
        stranger = self.as_user(self.stranger)
        self.assertEqual(stranger.get(f"/api/pickem/leagues/{lid}/").status_code, 404)     # can't probe ids
        self.assertEqual(stranger.post(f"/api/pickem/leagues/{lid}/join/").status_code, 404)

        friend = self.as_user(self.friend)
        preview = friend.get(f"/api/pickem/leagues/invite/?code={code.lower()}").json()   # codes ignore case
        self.assertEqual((preview["name"], preview["is_member"], preview["invite_code"]), ("Panthers Fam", False, None))
        joined = friend.post("/api/pickem/leagues/invite/", {"code": code}, content_type="application/json").json()
        self.assertEqual([m["name"] for m in joined["members"]], ["Keep Pounding", "Friend"])
        self.assertNotIn("@", str(joined))

    def test_guests_can_preview_but_must_sign_in_to_join(self):
        league = self.create()
        guest = self.as_user(None)
        self.assertEqual(guest.get(f"/api/pickem/leagues/invite/?code={league['invite_code']}").status_code, 200)
        r = guest.post("/api/pickem/leagues/invite/", {"code": league["invite_code"]}, content_type="application/json")
        self.assertIn(r.status_code, (401, 403))

    def test_public_league_is_listed_and_joinable(self):
        league = self.create("Open Panthers League", public=True)
        stranger = self.as_user(self.stranger)
        listed = stranger.get("/api/pickem/leagues/?q=open").json()["public"]
        self.assertEqual([(lg["name"], lg["member_count"], lg["invite_code"]) for lg in listed],
                         [("Open Panthers League", 1, None)])
        self.assertTrue(stranger.post(f"/api/pickem/leagues/{league['id']}/join/").json()["is_member"])
        self.assertEqual(len(stranger.get("/api/pickem/leagues/").json()["mine"]), 1)

    def test_your_leagues_list_counts_every_member(self):
        league = self.create()
        for user in (self.friend, self.stranger):
            self.as_user(user).post("/api/pickem/leagues/invite/", {"code": league["invite_code"]},
                                    content_type="application/json")
        mine = self.as_user(self.friend).get("/api/pickem/leagues/").json()["mine"]
        self.assertEqual([(lg["name"], lg["member_count"]) for lg in mine], [("Panthers Fam", 3)])

    def test_standings_use_the_same_site_wide_picks(self):
        league = self.create()
        self.as_user(self.friend).post("/api/pickem/leagues/invite/", {"code": league["invite_code"]},
                                       content_type="application/json")
        for user, pts in ((self.owner, 10), (self.friend, 17), (self.stranger, 20)):
            Pick.objects.create(game=self.game, owner=user, picked_team="CAR", result="win", points=pts)
        board = self.as_user(self.owner).get(f"/api/pickem/leagues/{league['id']}/standings/?season=2026").json()
        self.assertEqual([(r["rank"], r["name"]) for r in board["rows"]], [(1, "Friend"), (2, "Keep Pounding")])
        self.assertEqual(board["me"]["rank"], 2)                       # the stranger isn't in this league

    def test_owner_powers(self):
        league = self.create()
        lid, old_code = league["id"], league["invite_code"]
        friend = self.as_user(self.friend)
        friend.post("/api/pickem/leagues/invite/", {"code": old_code}, content_type="application/json")
        owner = self.as_user(self.owner)

        self.assertEqual(friend.patch(f"/api/pickem/leagues/{lid}/", {"name": "Mine now"},
                                      content_type="application/json").status_code, 404)
        self.assertEqual(owner.patch(f"/api/pickem/leagues/{lid}/", {"name": "Keep Pounding Crew"},
                                     content_type="application/json").json()["name"], "Keep Pounding Crew")
        new_code = owner.post(f"/api/pickem/leagues/{lid}/new-code/").json()["invite_code"]
        self.assertNotEqual(new_code, old_code)
        self.assertEqual(self.as_user(self.stranger).get(f"/api/pickem/leagues/invite/?code={old_code}").status_code, 404)

        after = owner.post(f"/api/pickem/leagues/{lid}/remove/", {"member": self.friend.id},
                           content_type="application/json").json()
        self.assertEqual([m["name"] for m in after["members"]], ["Keep Pounding"])
        r = owner.post(f"/api/pickem/leagues/{lid}/leave/")
        self.assertEqual(r.status_code, 400)
        self.assertIn("Delete it", r.json()["detail"])
        self.assertEqual(owner.delete(f"/api/pickem/leagues/{lid}/").status_code, 204)

    def test_limits_and_name_rules(self):
        from pickem import leagues
        with self.assertRaises(services.PickemError):
            leagues.create_league(self.owner, "x")
        with self.assertRaises(services.PickemError):
            leagues.create_league(self.owner, "email@me.com")
        lg = leagues.create_league(self.owner, "Tiny League")
        original = leagues.MAX_MEMBERS
        leagues.MAX_MEMBERS = 1
        try:
            with self.assertRaises(services.PickemError):
                leagues.join(self.friend, lg)
        finally:
            leagues.MAX_MEMBERS = original


class BetaSwitchTests(TestCase):
    def test_beta_until_an_admin_flips_it_and_the_flip_is_logged(self):
        User = get_user_model()
        admin = User.objects.create_user("admin", is_staff=True)
        fan = User.objects.create_user("fan")
        with self.assertRaises(services.BetaSeasonError):
            services.require_season_access(fan, 2026)
        services.require_season_access(admin, 2026)                    # admins can always test

        services.set_season_visibility(admin, 2026, True)
        services.require_season_access(fan, 2026)
        log = AdminActionLog.objects.get(action_type="pickem_season")
        self.assertEqual(log.detail, {"season": 2026, "is_public": True})
