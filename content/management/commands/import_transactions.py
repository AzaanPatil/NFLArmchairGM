"""
Load the ESPN daily transactions cache into content.Transaction.

Uses update_or_create keyed on (date, team, player_name, transaction_type)
rather than the delete+recreate pattern the historical bulk imports use:
this table has no historical backfill (see content.Transaction's
docstring) and accumulates day by day as Market_IQ's daily scraper runs
— a full wipe on every import would just make the table forget
everything before the most recent `days` window.

Usage:
    python manage.py import_transactions [--days N]
"""

import math

from django.core.management.base import BaseCommand

from Market_IQ.data_scraping.scrape_transactions import load_recent_transactions
from content.models import Transaction


def _clean(val):
    if val is None:
        return None
    if isinstance(val, float) and math.isnan(val):
        return None
    return val


class Command(BaseCommand):
    help = "Import the ESPN daily transactions cache into content.Transaction"

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=30, help="How many recent days to import")

    def handle(self, *args, **options):
        df = load_recent_transactions(days=options["days"])
        if df.empty:
            self.stdout.write(self.style.WARNING("No cached transactions found — nothing to import."))
            return

        created = updated = 0
        for row in df.itertuples():
            _, was_created = Transaction.objects.update_or_create(
                date=row.date,
                team=str(row.team),
                player_name=str(row.player_name),
                transaction_type=str(row.transaction_type),
                defaults={
                    "position": str(_clean(row.position) or ""),
                    "description": str(_clean(row.description) or ""),
                    "from_team": str(_clean(getattr(row, "from_team", None)) or ""),
                    "to_team": str(_clean(getattr(row, "to_team", None)) or ""),
                    "source": str(_clean(row.source) or "ESPN"),
                },
            )
            created += was_created
            updated += not was_created

        self.stdout.write(self.style.SUCCESS(f"Transactions imported: {created} created, {updated} updated."))
