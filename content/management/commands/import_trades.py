"""
Load the nflverse trades dataset into content.Trade.

Reuses Market_IQ.data_scraping.scrape_trades.load_trades() unchanged —
same ETL pattern as import_draft_history.py: the scraper/download logic
doesn't change, only the write target does. asset_type is derived here
(PICK if pick_number is present, else PLAYER) since the source CSV
doesn't carry that flag explicitly.

Usage:
    python manage.py import_trades
"""

import math

from django.core.management.base import BaseCommand
from django.db import transaction

from Market_IQ.data_scraping.scrape_trades import load_trades
from content.models import Trade


def _clean(val):
    """NaN -> None; pandas gives back NaN for missing numeric cells."""
    if val is None:
        return None
    if isinstance(val, float) and math.isnan(val):
        return None
    return val


class Command(BaseCommand):
    help = "Import the nflverse trades dataset into content.Trade"

    def handle(self, *args, **options):
        df = load_trades()

        objs = []
        for row in df.itertuples():
            pick_number = _clean(row.pick_number)
            asset_type = Trade.PICK if pick_number is not None else Trade.PLAYER
            objs.append(Trade(
                trade_id=int(row.trade_id),
                season=int(row.season),
                trade_date=_clean(row.trade_date),
                gave_team=str(row.gave),
                received_team=str(row.received),
                asset_type=asset_type,
                player_name=str(_clean(row.pfr_name) or ""),
                pfr_id=str(_clean(row.pfr_id) or ""),
                pick_season=int(_clean(row.pick_season)) if _clean(row.pick_season) is not None else None,
                pick_round=int(_clean(row.pick_round)) if _clean(row.pick_round) is not None else None,
                pick_number=int(pick_number) if pick_number is not None else None,
                conditional=bool(_clean(row.conditional)) if _clean(row.conditional) is not None else False,
            ))

        with transaction.atomic():
            Trade.objects.all().delete()
            Trade.objects.bulk_create(objs, batch_size=1000)

        self.stdout.write(self.style.SUCCESS(
            f"Trade assets imported: {len(objs)} ({int(df.season.min())}-{int(df.season.max())})."
        ))
