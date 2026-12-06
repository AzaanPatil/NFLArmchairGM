"""
Delete Guest mock drafts nobody has touched in a while (Phase 12.5).

Guest drafts belong to a browser session, so once that session is gone
nobody can open them again. Signed-in users' drafts are never deleted
here.

Usage:
    python manage.py cleanup_mock_drafts              # older than 14 days
    python manage.py cleanup_mock_drafts --days 30
"""

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from mockdraft.models import MockDraftSession


class Command(BaseCommand):
    help = "Delete Guest mock drafts not updated in --days days (default 14)"

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=14)

    def handle(self, *args, **options):
        cutoff = timezone.now() - timedelta(days=options["days"])
        deleted, _ = MockDraftSession.objects.filter(owner__isnull=True, updated_at__lt=cutoff).delete()
        self.stdout.write(self.style.SUCCESS(f"Deleted {deleted} guest mock drafts older than {options['days']} days."))
