"""
Load the OTC contract-history cache into content.ContractHistory.

Reuses Market_IQ.data_scraping.scrape_contract_history.load_history_cache()
unchanged — same ETL pattern as import_draft_history.py: the scraper/
download logic doesn't change, only the write target does.

Usage:
    python manage.py import_contract_history
"""

import math

from django.core.management.base import BaseCommand
from django.db import transaction

from Market_IQ.data_scraping.scrape_contract_history import load_history_cache
from content.models import ContractHistory


def _clean(val):
    if val is None:
        return None
    if isinstance(val, float) and math.isnan(val):
        return None
    return val


class Command(BaseCommand):
    help = "Import the OTC contract-history cache into content.ContractHistory"

    def handle(self, *args, **options):
        df = load_history_cache()

        objs = [
            ContractHistory(
                player_name=str(row.player_name),
                team=str(row.team),
                position=str(_clean(row.position) or ""),
                signed_year=int(row.signed_year),
                years=int(_clean(row.years) or 0),
                total_value=float(_clean(row.total_value) or 0),
                guaranteed=float(_clean(row.guaranteed) or 0),
                aav=float(_clean(row.aav) or 0),
                cap_pct=float(_clean(row.cap_pct) or 0),
            )
            for row in df.itertuples()
        ]

        with transaction.atomic():
            ContractHistory.objects.all().delete()
            ContractHistory.objects.bulk_create(objs, batch_size=1000)

        self.stdout.write(self.style.SUCCESS(
            f"Contract history imported: {len(objs)} "
            f"({int(df.signed_year.min())}-{int(df.signed_year.max())})."
        ))
