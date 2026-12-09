"""
Load Market_IQ/data/raw/trade_outcome_reviews.csv (hand-written calls on
"Did they get their guy?") into trades.OutcomeReview.

update_or_create keyed on (trade_id, team), like import_gm_tenures: rows
added in Django admin and not in the file are kept, and the file wins
for the rows it has.

Usage:
    python manage.py import_trade_outcome_reviews
"""

from pathlib import Path

import pandas as pd
from django.conf import settings
from django.core.management.base import BaseCommand

from trades.models import OutcomeReview

REVIEWS_CSV = Path(settings.BASE_DIR) / "Market_IQ" / "data" / "raw" / "trade_outcome_reviews.csv"


def _bool(v) -> bool:
    return str(v).strip().lower() in ("true", "1", "yes")


class Command(BaseCommand):
    help = "Import hand-written trade outcome reviews into trades.OutcomeReview"

    def handle(self, *args, **options):
        df = pd.read_csv(REVIEWS_CSV, dtype=str).fillna("")
        valid = {v for v, _ in OutcomeReview.VERDICTS}
        created = updated = 0
        for row in df.itertuples():
            if row.verdict not in valid:
                raise ValueError(f"trade {row.trade_id} {row.team}: verdict must be one of {sorted(valid)}")
            _, new = OutcomeReview.objects.update_or_create(
                trade_id=int(row.trade_id), team=row.team.strip().upper(),
                defaults={"verdict": row.verdict, "player": row.player, "qb": _bool(row.qb),
                          "note": row.note, "source_notes": row.source_notes, "verified": _bool(row.verified)},
            )
            created += new
            updated += not new
        self.stdout.write(self.style.SUCCESS(f"Outcome reviews: {created} created, {updated} updated."))
