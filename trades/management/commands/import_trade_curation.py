"""
Load the hand-curated trade files into the trades app (Phase 15.3b):
  Market_IQ/data/raw/famous_trades.csv  -> FamousTrade
  Market_IQ/data/raw/media_grades.csv   -> MediaGrade

update_or_create, like import_gm_tenures: rows added in Django admin are
kept, and the files win for the rows they have. A grade is only shown on
the site once `verified` is True (read on the page itself).

Usage:
    python manage.py import_trade_curation
"""

import datetime as dt
from pathlib import Path

import pandas as pd
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from trades.models import GRADE_POINTS, FamousTrade, MediaGrade

RAW = Path(settings.BASE_DIR) / "Market_IQ" / "data" / "raw"
FAMOUS_CSV = RAW / "famous_trades.csv"
MEDIA_CSV = RAW / "media_grades.csv"


def _bool(v) -> bool:
    return str(v).strip().lower() in ("true", "1", "yes")


def _date(v):
    return dt.date.fromisoformat(v) if v else None


class Command(BaseCommand):
    help = "Import famous trades and media trade grades"

    def handle(self, *args, **options):
        famous = pd.read_csv(FAMOUS_CSV, dtype=str).fillna("")
        made = 0
        for r in famous.itertuples():
            _, new = FamousTrade.objects.update_or_create(
                trade_id=int(r.trade_id),
                defaults={"title": r.title, "sort_order": int(r.sort_order or 0), "source_name": r.source_name,
                          "source_url": r.source_url, "verified": _bool(r.verified)})
            made += new

        media = pd.read_csv(MEDIA_CSV, dtype=str).fillna("")
        added = 0
        for r in media.itertuples():
            if r.grade not in GRADE_POINTS:
                raise CommandError(f"media_grades.csv: trade {r.trade_id} {r.team} {r.outlet}: "
                                   f"grade {r.grade!r} isn't one of {list(GRADE_POINTS)}")
            _, new = MediaGrade.objects.update_or_create(
                trade_id=int(r.trade_id), team=r.team.strip().upper(), url=r.url,
                defaults={"outlet": r.outlet, "writer": r.writer, "published": _date(r.published),
                          "grade": r.grade, "grade_printed": r.grade_printed, "verified": _bool(r.verified),
                          "notes": r.notes})
            added += new
        self.stdout.write(self.style.SUCCESS(
            f"Famous trades: {len(famous)} ({made} new). Media grades: {len(media)} ({added} new, "
            f"{int(media['verified'].map(_bool).sum())} verified)."))
