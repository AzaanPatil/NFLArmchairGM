"""Django tests for the pickem app (Phase 13.1): syncing games and the beta switch. No network."""

from datetime import datetime, timedelta, timezone as dt_tz

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase

from pickem import scoreboard as sb
from pickem import services
from pickem.models import Game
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
        self.assertEqual(result, {"created": 0, "updated": 1})
        self.assertEqual(Game.objects.get().kickoff, moved)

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
