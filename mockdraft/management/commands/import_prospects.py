"""
Load one draft year's ESPN prospect board into mockdraft.Prospect.

Delete + recreate for that year only (same pattern as
coach/management/commands/sync_coach_records.py). Nothing here is
curated, so there's no review state to preserve, and other years' boards
are left alone so past boards stay available for backtesting.

Usage:
    python manage.py import_prospects                 # upcoming draft year
    python manage.py import_prospects --year 2026
    python manage.py import_prospects --year 2027 --force   # bypass the 7-day cache
"""

import pandas as pd
from django.core.management.base import BaseCommand
from django.db import transaction

from Draft_IQ.data_scraping.scrape_espn_board import download_board, upcoming_draft_year
from mockdraft.models import Prospect


def _opt(value):
    """pandas NA/NaN/'' -> None, for nullable model fields.

    pd.isna must come first: comparing pd.NA with == returns NA, which
    raises "boolean value of NA is ambiguous" when Python tests it as
    true/false (caught by mockdraft.tests on an unranked prospect).
    """
    if value is None or pd.isna(value) or value == "":
        return None
    return value


class Command(BaseCommand):
    help = "Import ESPN's draft prospect board for one draft year into mockdraft.Prospect"

    def add_arguments(self, parser):
        parser.add_argument("--year", type=int, default=None, help="Draft year (default: upcoming draft)")
        parser.add_argument("--force", action="store_true", help="Re-download even if the cache is fresh")

    def handle(self, *args, **options):
        year = options["year"] or upcoming_draft_year()
        board = download_board(year, force=options["force"])

        with transaction.atomic():
            Prospect.objects.filter(year=year).delete()
            Prospect.objects.bulk_create([
                Prospect(
                    year=year,
                    espn_id=str(row.espn_id),
                    name=row.name,
                    position=row.position,
                    position_group=row.position_group,
                    college=_opt(row.college) or "",
                    height_in=_opt(row.height_in),
                    weight_lb=_opt(row.weight_lb),
                    overall_rank=int(row.overall_rank) if _opt(row.overall_rank) is not None else None,
                    position_rank=int(row.position_rank) if _opt(row.position_rank) is not None else None,
                    grade=_opt(row.grade),
                    espn_url=_opt(row.espn_url) or "",
                )
                for row in board.itertuples(index=False)
            ], batch_size=1000)

        ranked = Prospect.objects.filter(year=year, overall_rank__isnull=False).count()
        self.stdout.write(self.style.SUCCESS(
            f"{year} board imported: {len(board)} prospects ({ranked} ranked). Source: ESPN."
        ))
