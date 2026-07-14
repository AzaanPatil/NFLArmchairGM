"""
compute_gm_indices — the one ORM<->DataFrame boundary for the GM
track-record feature. GM_IQ.systems.* functions never touch Django;
this command pulls tenures + source tables into DataFrames, calls
those pure functions, and upserts the cached GMDraftIndex /
GMFreeAgencyIndex / GMPositionHitRate result tables.

Why a command instead of computing live on request (like every other
compute-backed endpoint in this project): percentiles are inherently a
cross-GM batch computation — scoring one GM's percentile requires
scoring every eligible GM anyway — so "don't cache, recompute per
request" buys nothing here but latency. Mirrors the Phase 8 model-
registry precedent (compute once, serve reads from a cache table).

Phase 9.3 scope: draft leg only. FA leg (9.4) and percentiles/position
niches (9.5) extend this same command as they land.

Usage:
    python manage.py compute_gm_indices
"""

import pandas as pd
from django.core.management.base import BaseCommand

from Draft_IQ.data_scraping.scrape_draft_history import load_draft_history
from GM_IQ.systems.draft_index import gm_draft_index
from gm.models import GeneralManager, GMDraftIndex, GMTenure


class Command(BaseCommand):
    help = "Compute GM draft/FA value indices from source data into cached gm.* tables"

    def handle(self, *args, **options):
        tenures_df = self._tenures_df()
        draft_df = load_draft_history()

        draft_index = gm_draft_index(tenures_df, draft_df)
        created = updated = 0
        for row in draft_index.itertuples():
            gm = GeneralManager.objects.get(gm_id=row.gm_id)
            _, was_created = GMDraftIndex.objects.update_or_create(
                gm=gm,
                defaults={
                    "total_picks": int(row.total_picks),
                    "hits": int(row.hits),
                    "hit_rate": float(row.hit_rate),
                    "surplus_per_pick": float(row.surplus_per_pick),
                },
            )
            created += was_created
            updated += not was_created

        self.stdout.write(self.style.SUCCESS(
            f"Draft index: {created} created, {updated} updated ({len(draft_index)} GMs scored)."
        ))

    @staticmethod
    def _tenures_df():
        """gm.GMTenure rows, in the same shape GM_IQ.systems.* expects."""
        rows = list(GMTenure.objects.select_related("gm").values(
            "gm__gm_id", "team", "start_season", "end_season", "decision_weight",
        ))
        return pd.DataFrame(rows).rename(columns={"gm__gm_id": "gm_id"})
