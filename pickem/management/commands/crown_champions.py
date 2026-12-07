"""
Crown a season's Pick'em champion (Phase 13.3).

This normally happens on its own when the Super Bowl goes final (the
live sync scores it, which crowns). Run it by hand to re-check, e.g.
after ESPN corrects a score.

Usage:
    python manage.py crown_champions --season 2026
"""

from django.core.management.base import BaseCommand, CommandError

from pickem.services import crown_champions


class Command(BaseCommand):
    help = "Crown a Pick'em season's champion (needs a final Super Bowl and a public season)"

    def add_arguments(self, parser):
        parser.add_argument("--season", type=int, required=True)

    def handle(self, *args, **opts):
        ids = crown_champions(opts["season"])
        if ids is None:
            raise CommandError(f"Can't crown {opts['season']} yet: the season must be public "
                               "and its Super Bowl final.")
        from accounts.models import User
        names = [u.public_name for u in User.objects.filter(id__in=ids)] or ["nobody (no picks)"]
        self.stdout.write(self.style.SUCCESS(f"{opts['season']} Pick'em champion: {', '.join(names)}"))
