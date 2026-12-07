"""
What every deploy runs before the new version takes traffic (Phase 14.1).

    python manage.py release

1. Apply database migrations.
2. Rebuild the football-data tables from the committed data files
   (load_site_data), so pushing refreshed data files is all a data
   update takes.

If either fails the command exits non-zero, and a host with a
pre-deploy step keeps the old version running instead of shipping a
half-updated site.
"""

from django.core.management import call_command
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Deploy step: migrate, then rebuild football data from the repo's files"

    def add_arguments(self, parser):
        parser.add_argument("--skip-data", action="store_true", help="Only migrate")

    def handle(self, *args, **opts):
        call_command("migrate", interactive=False, stdout=self.stdout, stderr=self.stderr)
        if not opts["skip_data"]:
            call_command("load_site_data", stdout=self.stdout, stderr=self.stderr)
        self.stdout.write(self.style.SUCCESS("Release steps finished."))
