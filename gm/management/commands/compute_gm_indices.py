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

Phase 9.4 scope: draft leg + FA leg (signings + trades). Percentiles/
position niches (9.5) extend this same command once GM_IQ.systems.
percentiles/positions land.

Usage:
    python manage.py compute_gm_indices
"""

import pandas as pd
from django.core.management.base import BaseCommand

from Draft_IQ.data_scraping.scrape_draft_history import load_draft_history
from GM_IQ.systems.draft_index import gm_draft_index
from GM_IQ.systems.fa_index import gm_fa_index
from Market_IQ.data_scraping.scrape_contract_history import load_history_cache
from Market_IQ.data_scraping.scrape_contracts import load_contracts_cache
from Market_IQ.data_scraping.scrape_trades import load_trades
from Market_IQ.systems.market_value import build_benchmarks
from Player_IQ.data_scraping.scrape_player_stats import load_stats_cache
from Player_IQ.systems.value_model import PlayerValueModel
from gm.models import GeneralManager, GMDraftIndex, GMFreeAgencyIndex, GMTenure


class Command(BaseCommand):
    help = "Compute GM draft/FA value indices from source data into cached gm.* tables"

    def handle(self, *args, **options):
        tenures_df = self._tenures_df()

        self._compute_draft_index(tenures_df)
        self._compute_fa_index(tenures_df)

    def _compute_draft_index(self, tenures_df: pd.DataFrame) -> None:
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

    def _compute_fa_index(self, tenures_df: pd.DataFrame) -> None:
        history_df = load_history_cache()
        trades_df = load_trades()
        stats_df = load_stats_cache()
        contracts_df = load_contracts_cache()
        benchmarks = build_benchmarks(contracts_df)
        model = PlayerValueModel.load()

        fa_index = gm_fa_index(tenures_df, history_df, trades_df, stats_df, model, benchmarks, contracts_df)

        created = updated = 0
        for row in fa_index.itertuples():
            gm = GeneralManager.objects.get(gm_id=row.gm_id)
            _, was_created = GMFreeAgencyIndex.objects.update_or_create(
                gm=gm,
                defaults={
                    "total_signings": int(row.total_signings),
                    "total_trades": int(row.total_trades),
                    "total_waiver_claims": int(row.total_waiver_claims),
                    "signings_hit_rate": float(row.signings_hit_rate),
                    "trades_hit_rate": float(row.trades_hit_rate),
                    "composite_index": float(row.composite_index),
                },
            )
            created += was_created
            updated += not was_created

        self.stdout.write(self.style.SUCCESS(
            f"FA index: {created} created, {updated} updated ({len(fa_index)} GMs scored)."
        ))

    @staticmethod
    def _tenures_df():
        """gm.GMTenure rows, in the same shape GM_IQ.systems.* expects."""
        rows = list(GMTenure.objects.select_related("gm").values(
            "gm__gm_id", "team", "start_season", "end_season", "decision_weight",
        ))
        return pd.DataFrame(rows).rename(columns={"gm__gm_id": "gm_id"})
