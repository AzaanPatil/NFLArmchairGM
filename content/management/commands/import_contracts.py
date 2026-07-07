"""
Load Market_IQ's current-contracts cache into content.Contract.

Reuses Market_IQ.data_scraping.scrape_contracts.load_contracts_cache()
unchanged. Run `python manage.py` (Market_IQ CLI) `--update` first if
the cache is stale/missing — this command only loads what's already
scraped, it doesn't re-scrape OverTheCap itself.

Usage:
    python manage.py import_contracts
"""

import math

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from Market_IQ.data_scraping.scrape_contracts import load_contracts_cache
from content.models import Contract


def _clean(val):
    if val is None:
        return None
    if isinstance(val, float) and math.isnan(val):
        return None
    return val


class Command(BaseCommand):
    help = "Import Market_IQ's current-contracts cache into content.Contract"

    def handle(self, *args, **options):
        try:
            df = load_contracts_cache()
        except FileNotFoundError as e:
            raise CommandError(
                f"{e}\nRun `python -m Market_IQ.main --update` first to populate the cache."
            )

        objs = [
            Contract(
                player_name=str(row.player_name),
                team=str(row.team),
                position=str(row.position),
                age=int(_clean(row.age)) if _clean(row.age) is not None else None,
                years=int(_clean(row.years) or 0),
                years_remaining=int(_clean(row.years_remaining) or 0),
                total_value=float(_clean(row.total_value) or 0),
                guaranteed=float(_clean(row.guaranteed) or 0),
                aav=float(_clean(row.aav) or 0),
                signed_year=int(_clean(row.signed_year)) if _clean(row.signed_year) is not None else None,
                contract_type=str(_clean(row.contract_type) or ""),
            )
            for row in df.itertuples()
        ]

        with transaction.atomic():
            Contract.objects.all().delete()
            Contract.objects.bulk_create(objs, batch_size=1000)

        self.stdout.write(self.style.SUCCESS(f"Contracts imported: {len(objs)}."))
