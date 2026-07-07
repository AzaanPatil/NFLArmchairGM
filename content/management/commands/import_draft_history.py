"""
Load the nflverse draft_picks dataset into content.DraftPick.

Reuses Draft_IQ.data_scraping.scrape_draft_history.load_draft_history()
unchanged — same ETL pattern as import_teams.py: the scraper/download
logic doesn't change, only the write target does.

Usage:
    python manage.py import_draft_history
"""

import math

from django.core.management.base import BaseCommand
from django.db import transaction

from Draft_IQ.data_scraping.scrape_draft_history import load_draft_history
from content.models import DraftPick


def _clean(val):
    """NaN -> None; pandas gives back NaN for missing numeric cells."""
    if val is None:
        return None
    if isinstance(val, float) and math.isnan(val):
        return None
    return val


class Command(BaseCommand):
    help = "Import the nflverse draft_picks dataset into content.DraftPick"

    def handle(self, *args, **options):
        df = load_draft_history()

        objs = [
            DraftPick(
                season=int(row.season),
                round=int(row.round),
                pick=int(row.pick),
                team=str(row.team),
                player_name=str(row.pfr_player_name),
                position=str(_clean(row.position) or ""),
                college=str(_clean(row.college) or ""),
                hof=bool(row.hof) if _clean(row.hof) is not None else False,
                age=_clean(row.age),
                allpro=int(_clean(row.allpro) or 0),
                probowls=int(_clean(row.probowls) or 0),
                weighted_av=_clean(row.w_av),
                career_av=_clean(row.car_av),
                games=int(_clean(row.games)) if _clean(row.games) is not None else None,
            )
            for row in df.itertuples()
        ]

        with transaction.atomic():
            DraftPick.objects.all().delete()
            DraftPick.objects.bulk_create(objs, batch_size=1000)

        self.stdout.write(self.style.SUCCESS(
            f"Draft picks imported: {len(objs)} ({int(df.season.min())}-{int(df.season.max())})."
        ))
