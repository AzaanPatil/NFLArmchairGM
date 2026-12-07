"""
Sync NFL games for Pick'em from ESPN's scoreboard (Phase 13.1).

Usage:
    python manage.py sync_games                    # the current season, every week
    python manage.py sync_games --season 2026 --week 14
    python manage.py sync_games --season 2026 --week 1 --postseason
    python manage.py sync_games --live             # just games in progress (what the 10-minute job runs)
    python manage.py sync_games --watch            # keep syncing until Ctrl+C (no Redis/Celery needed)

--watch does the two Celery Beat jobs in one terminal (13.6): live scores
every 10 minutes (--every to change) and the full schedule every 6 hours
(kickoff times move, playoff matchups get set). A failed sync (ESPN down,
Wi-Fi drops) is reported and retried next round instead of stopping.
"""

import argparse
import time

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from pickem import scoreboard as sb
from pickem.services import sync_live, sync_schedule

SCHEDULE_EVERY = 6 * 60 * 60


class Command(BaseCommand):
    help = "Sync Pick'em games (schedule, kickoffs, scores) from ESPN"

    # Swapped out in tests so the watch loop doesn't really sleep.
    sleep = staticmethod(time.sleep)
    clock = staticmethod(time.monotonic)

    def add_arguments(self, parser):
        parser.add_argument("--season", type=int, help="Season year (default: the current season)")
        parser.add_argument("--week", type=int, help="Only this week (ESPN numbering)")
        parser.add_argument("--postseason", action="store_true", help="With --week: a postseason week")
        parser.add_argument("--live", action="store_true", help="Only games that have kicked off and aren't final")
        parser.add_argument("--watch", action="store_true",
                            help="Keep syncing until stopped: live scores every --every minutes, schedule every 6 hours")
        parser.add_argument("--every", type=int, default=10, help="With --watch: minutes between live syncs (default 10)")
        parser.add_argument("--rounds", type=int, help=argparse.SUPPRESS)   # tests: stop after this many rounds

    def handle(self, *args, **opts):
        if opts["watch"]:
            return self.watch(opts["every"], opts["rounds"])
        if opts["live"]:
            result = sync_live()
        else:
            season = opts["season"] or sb.current_season(timezone.localdate())
            weeks = None
            if opts["week"]:
                season_type = sb.POSTSEASON if opts["postseason"] else sb.REGULAR
                if season_type == sb.POSTSEASON and opts["week"] not in sb.POSTSEASON_ROUNDS:
                    raise CommandError(f"Postseason weeks are {sorted(sb.POSTSEASON_ROUNDS)} (4 is the Pro Bowl).")
                weeks = [(season_type, opts["week"])]
            result = sync_schedule(season, weeks=weeks)
        self.report(result)

    def report(self, result, label=""):
        for err in result["errors"]:
            self.stderr.write(self.style.WARNING(f"Skipped {err}"))
        self.stdout.write(self.style.SUCCESS(
            f"{label}Games synced from {sb.SOURCE_NAME}: {result['created']} new, {result['updated']} updated "
            f"across {result['weeks']} week(s)."))

    def watch(self, every_minutes, rounds=None):
        if every_minutes < 1:
            raise CommandError("--every must be at least 1 minute.")
        self.stdout.write(f"Watching {sb.SOURCE_NAME}: live scores every {every_minutes} min, "
                          f"schedule every 6 h. Ctrl+C to stop.")
        last_schedule = None
        done = 0
        try:
            while rounds is None or done < rounds:
                stamp = timezone.localtime().strftime("%a %H:%M")
                try:
                    if last_schedule is None or self.clock() - last_schedule >= SCHEDULE_EVERY:
                        season = sb.current_season(timezone.localdate())
                        self.report(sync_schedule(season), f"[{stamp}] schedule: ")
                        last_schedule = self.clock()
                    else:
                        self.report(sync_live(), f"[{stamp}] live: ")
                except Exception as exc:          # keep watching through ESPN/network hiccups
                    self.stderr.write(self.style.WARNING(f"[{stamp}] sync failed, retrying next round: {exc}"))
                done += 1
                if rounds is None or done < rounds:
                    self.sleep(every_minutes * 60)
        except KeyboardInterrupt:
            self.stdout.write("Stopped watching.")
