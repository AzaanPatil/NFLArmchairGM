"""
Sync NFL games for Pick'em from ESPN's scoreboard (Phase 13.1).

Usage:
    python manage.py sync_games                    # the current season, every week
    python manage.py sync_games --season 2026 --week 14
    python manage.py sync_games --season 2026 --week 1 --postseason
    python manage.py sync_games --live             # just games in progress (what the 10-minute job runs)
"""

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from pickem import scoreboard as sb
from pickem.services import sync_live, sync_schedule


class Command(BaseCommand):
    help = "Sync Pick'em games (schedule, kickoffs, scores) from ESPN"

    def add_arguments(self, parser):
        parser.add_argument("--season", type=int, help="Season year (default: the current season)")
        parser.add_argument("--week", type=int, help="Only this week (ESPN numbering)")
        parser.add_argument("--postseason", action="store_true", help="With --week: a postseason week")
        parser.add_argument("--live", action="store_true", help="Only games that have kicked off and aren't final")

    def handle(self, *args, **opts):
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

        for err in result["errors"]:
            self.stderr.write(self.style.WARNING(f"Skipped {err}"))
        self.stdout.write(self.style.SUCCESS(
            f"Games synced from {sb.SOURCE_NAME}: {result['created']} new, {result['updated']} updated "
            f"across {result['weeks']} week(s)."))
