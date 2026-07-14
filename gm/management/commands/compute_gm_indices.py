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

Phase 9.5 scope: full pipeline — draft leg, FA leg, eligibility floors,
percentile ranks, "[Department] Specialist" tagging, and per-position
hit rates for both domains.

Usage:
    python manage.py compute_gm_indices
"""

import pandas as pd
from django.core.management.base import BaseCommand

from Draft_IQ.data_scraping.scrape_draft_history import load_draft_history
from GM_IQ.systems.draft_index import gm_draft_index, gm_draft_picks
from GM_IQ.systems.fa_index import gm_fa_index, gm_signings
from GM_IQ.systems.percentiles import (
    DRAFT_MIN_PICKS,
    DRAFT_MIN_SEASONS,
    FA_MIN_SEASONS,
    FA_MIN_SIGNINGS,
    add_eligibility,
    percentile_rank,
    tag_specialists,
)
from GM_IQ.systems.positions import all_gm_position_breakdowns
from Market_IQ.data_scraping.scrape_contract_history import load_history_cache
from Market_IQ.data_scraping.scrape_contracts import load_contracts_cache
from Market_IQ.data_scraping.scrape_trades import load_trades
from Market_IQ.systems.market_value import build_benchmarks
from Player_IQ.data_scraping.scrape_player_stats import load_stats_cache
from Player_IQ.systems.value_model import PlayerValueModel
from gm.models import GeneralManager, GMDraftIndex, GMFreeAgencyIndex, GMPositionHitRate, GMTenure


class Command(BaseCommand):
    help = "Compute GM draft/FA value indices, percentiles, specialist tags, and position niches into cached gm.* tables"

    def handle(self, *args, **options):
        tenures_df = self._tenures_df()
        draft_df = load_draft_history()
        history_df = load_history_cache()
        trades_df = load_trades()
        stats_df = load_stats_cache()
        contracts_df = load_contracts_cache()
        benchmarks = build_benchmarks(contracts_df)
        model = PlayerValueModel.load()

        self._compute_draft_index(tenures_df, draft_df)
        self._compute_fa_index(tenures_df, history_df, trades_df, stats_df, model, benchmarks, contracts_df)
        self._compute_position_hit_rates(tenures_df, draft_df, history_df, stats_df, model, contracts_df)

    def _compute_draft_index(self, tenures_df: pd.DataFrame, draft_df: pd.DataFrame) -> None:
        draft_index = gm_draft_index(tenures_df, draft_df)
        draft_index = add_eligibility(
            draft_index, tenures_df, "total_picks", "picks", DRAFT_MIN_SEASONS, DRAFT_MIN_PICKS,
        )
        draft_index["percentile"] = percentile_rank(draft_index, "surplus_per_pick")
        draft_index["is_specialist"] = tag_specialists(draft_index, "percentile")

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
                    "percentile": None if pd.isna(row.percentile) else float(row.percentile),
                    "is_specialist": bool(row.is_specialist),
                    "ineligible_reason": row.ineligible_reason,
                },
            )
            created += was_created
            updated += not was_created

        self.stdout.write(self.style.SUCCESS(
            f"Draft index: {created} created, {updated} updated "
            f"({len(draft_index)} GMs scored, {int(draft_index['eligible'].sum())} eligible, "
            f"{int(draft_index['is_specialist'].sum())} specialists)."
        ))

    def _compute_fa_index(self, tenures_df, history_df, trades_df, stats_df, model, benchmarks, contracts_df) -> None:
        fa_index = gm_fa_index(tenures_df, history_df, trades_df, stats_df, model, benchmarks, contracts_df)
        fa_index = add_eligibility(
            fa_index, tenures_df, "total_signings", "signings", FA_MIN_SEASONS, FA_MIN_SIGNINGS,
        )
        fa_index["percentile"] = percentile_rank(fa_index, "composite_index")
        fa_index["is_specialist"] = tag_specialists(fa_index, "percentile")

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
                    "percentile": None if pd.isna(row.percentile) else float(row.percentile),
                    "is_specialist": bool(row.is_specialist),
                    "ineligible_reason": row.ineligible_reason,
                },
            )
            created += was_created
            updated += not was_created

        self.stdout.write(self.style.SUCCESS(
            f"FA index: {created} created, {updated} updated "
            f"({len(fa_index)} GMs scored, {int(fa_index['eligible'].sum())} eligible, "
            f"{int(fa_index['is_specialist'].sum())} specialists)."
        ))

    def _compute_position_hit_rates(self, tenures_df, draft_df, history_df, stats_df, model, contracts_df) -> None:
        draft_picks = gm_draft_picks(tenures_df, draft_df)
        signings = gm_signings(tenures_df, history_df, stats_df, model, contracts_df)

        draft_breakdowns = all_gm_position_breakdowns(draft_picks)
        fa_breakdowns = all_gm_position_breakdowns(signings)

        created = updated = 0
        for domain, breakdowns in ((GMPositionHitRate.DRAFT, draft_breakdowns), (GMPositionHitRate.FA, fa_breakdowns)):
            for gm_id, breakdown in breakdowns.items():
                gm = GeneralManager.objects.get(gm_id=gm_id)
                all_rows = breakdown["top5"] + [
                    r for r in breakdown["bottom5"]
                    if r["position_group"] not in {t["position_group"] for t in breakdown["top5"]}
                ]
                for r in all_rows:
                    _, was_created = GMPositionHitRate.objects.update_or_create(
                        gm=gm, domain=domain, position_group=r["position_group"],
                        defaults={"n": int(r["n"]), "hit_rate": float(r["hit_rate"]), "avg_surplus": float(r["avg_surplus"])},
                    )
                    created += was_created
                    updated += not was_created

        self.stdout.write(self.style.SUCCESS(f"Position hit rates: {created} created, {updated} updated."))

    @staticmethod
    def _tenures_df():
        """gm.GMTenure rows, in the same shape GM_IQ.systems.* expects."""
        rows = list(GMTenure.objects.select_related("gm").values(
            "gm__gm_id", "team", "start_season", "end_season", "decision_weight",
        ))
        return pd.DataFrame(rows).rename(columns={"gm__gm_id": "gm_id"})
