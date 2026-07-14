"""
Load GM_IQ/data/raw/gm_tenures.csv (hand-curated) into
gm.GeneralManager / gm.GMTenure.

Uses update_or_create keyed on (gm, team, start_season) rather than the
delete-all+bulk_create pattern content/import_draft_history.py uses:
the tenure CSV is hand-curated and incrementally corrected row-by-row
as more teams/eras get researched, so a full wipe on every import would
discard verified-review state (the `verified` flag) mid-curation.

Usage:
    python manage.py import_gm_tenures
"""

import pandas as pd
from django.core.management.base import BaseCommand

from GM_IQ.systems.tenure_resolver import load_gm_tenures
from gm.models import GeneralManager, GMTenure


def _clean(val):
    """NA/NaN (float NaN or pandas' nullable Int64 pd.NA) -> None."""
    if val is None or pd.isna(val):
        return None
    return val


class Command(BaseCommand):
    help = "Import GM_IQ/data/raw/gm_tenures.csv into gm.GeneralManager / gm.GMTenure"

    def handle(self, *args, **options):
        df = load_gm_tenures()

        gm_created = gm_updated = tenure_created = tenure_updated = 0
        for row in df.itertuples():
            gm, created = GeneralManager.objects.update_or_create(
                gm_id=row.gm_id,
                defaults={"name": row.gm_name},
            )
            gm_created += created
            gm_updated += not created

            end_season = _clean(row.end_season)
            last_updated = _clean(row.last_updated)
            source_notes = _clean(row.source_notes) or ""
            _, created = GMTenure.objects.update_or_create(
                gm=gm,
                team=row.team,
                start_season=int(row.start_season),
                defaults={
                    "end_season": int(end_season) if end_season is not None else None,
                    "role": row.role,
                    "decision_weight": float(row.decision_weight),
                    "source_notes": source_notes,
                    "verified": bool(row.verified),
                    "last_updated": last_updated,
                },
            )
            tenure_created += created
            tenure_updated += not created

        self.stdout.write(self.style.SUCCESS(
            f"GMs: {gm_created} created, {gm_updated} updated. "
            f"Tenures: {tenure_created} created, {tenure_updated} updated."
        ))
