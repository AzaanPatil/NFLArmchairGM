"""
compute_coach_tree_index — the one ORM<->DataFrame boundary for the
coaching-tree feature (mirrors gm.compute_gm_indices.py exactly): pulls
CoachRecord + CoachingTreeEdge into DataFrames, calls Coach_IQ.systems.
tree.*, upserts CoachingTreeIndex.

Must run AFTER sync_coach_records and import_coaching_trees.

Usage:
    python manage.py compute_coach_tree_index
"""

import pandas as pd
from django.core.management.base import BaseCommand

from Coach_IQ.systems.tree import add_tree_eligibility, composite_score, tree_success_index
from GM_IQ.systems.percentiles import percentile_rank, tag_specialists
from coach.models import Coach, CoachingTreeEdge, CoachingTreeIndex, CoachRecord


class Command(BaseCommand):
    help = "Compute the coaching-tree success index from CoachRecord + CoachingTreeEdge into CoachingTreeIndex"

    def handle(self, *args, **options):
        edges_df = self._edges_df()
        records_df = self._records_df()

        if edges_df.empty:
            self.stdout.write(self.style.WARNING("No coaching tree edges found -- nothing to compute."))
            return

        index_df = tree_success_index(edges_df, records_df)
        index_df = add_tree_eligibility(index_df)
        index_df["composite_index"] = composite_score(index_df)
        index_df["percentile"] = percentile_rank(index_df, "composite_index")
        index_df["is_elite"] = tag_specialists(index_df, "percentile")

        created = updated = 0
        for row in index_df.itertuples():
            coach = Coach.objects.get(coach_id=row.coach_id)
            _, was_created = CoachingTreeIndex.objects.update_or_create(
                coach=coach,
                defaults={
                    "num_disciples": int(row.num_disciples),
                    "disciples_wins": int(row.disciples_wins),
                    "disciples_losses": int(row.disciples_losses),
                    "disciples_ties": int(row.disciples_ties),
                    "disciples_weighted_win_pct": float(row.disciples_weighted_win_pct),
                    "disciples_playoff_wins": int(row.disciples_playoff_wins),
                    "disciples_playoff_losses": int(row.disciples_playoff_losses),
                    "disciples_championships": int(row.disciples_championships),
                    "composite_index": float(row.composite_index),
                    "percentile": None if pd.isna(row.percentile) else float(row.percentile),
                    "is_elite": bool(row.is_elite),
                    "ineligible_reason": row.ineligible_reason,
                },
            )
            created += was_created
            updated += not was_created

        self.stdout.write(self.style.SUCCESS(
            f"Coaching tree index: {created} created, {updated} updated "
            f"({len(index_df)} tree roots scored, {int(index_df['eligible'].sum())} eligible, "
            f"{int(index_df['is_elite'].sum())} elite)."
        ))

    @staticmethod
    def _edges_df() -> pd.DataFrame:
        rows = list(CoachingTreeEdge.objects.select_related("protege", "mentor").values(
            "protege__coach_id", "mentor__coach_id",
        ))
        return pd.DataFrame(rows).rename(
            columns={"protege__coach_id": "protege_id", "mentor__coach_id": "mentor_id"}
        )

    @staticmethod
    def _records_df() -> pd.DataFrame:
        rows = list(CoachRecord.objects.select_related("coach").values(
            "coach__coach_id", "games_coached", "wins", "losses", "ties",
            "playoff_wins", "playoff_losses", "championships",
        ))
        return pd.DataFrame(rows).rename(columns={"coach__coach_id": "coach_id"})
