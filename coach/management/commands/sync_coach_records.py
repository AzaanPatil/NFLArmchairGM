"""
Load games.csv-derived coach identity/tenure/record into Coach/
CoachStint/CoachRecord.

Bulk delete+recreate (mirrors content/management/commands/import_trades.py),
not update_or_create: nothing here is hand-curated or incrementally
corrected, it's arithmetic over real, final game results, so there's
no review state to preserve across reimports.

Must run BEFORE import_coaching_trees (which FKs against Coach rows
created here) and compute_coach_tree_index (which reads CoachRecord).

Usage:
    python manage.py sync_coach_records
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from Coach_IQ.data_scraping.scrape_games import load_games
from Coach_IQ.systems.coach_records import coach_career_records, coach_stints, long_games
from coach.models import Coach, CoachRecord, CoachStint


class Command(BaseCommand):
    help = "Sync Coach/CoachStint/CoachRecord from Coach_IQ's derived games.csv data"

    def handle(self, *args, **options):
        games = load_games()
        long_df = long_games(games)
        stints_df = coach_stints(long_df)
        records_df = coach_career_records(long_df)

        with transaction.atomic():
            Coach.objects.all().delete()   # cascades to CoachStint/CoachRecord

            coaches = {
                coach_id: Coach.objects.create(coach_id=coach_id, name=name)
                for coach_id, name in records_df[["coach_id", "coach"]].itertuples(index=False)
            }

            CoachStint.objects.bulk_create([
                CoachStint(
                    coach=coaches[row.coach_id],
                    team=row.team,
                    start_season=int(row.start_season),
                    end_season=int(row.end_season),
                    games_coached=int(row.games_coached),
                    wins=int(row.wins),
                    losses=int(row.losses),
                    ties=int(row.ties),
                )
                for row in stints_df.itertuples()
            ], batch_size=1000)

            CoachRecord.objects.bulk_create([
                CoachRecord(
                    coach=coaches[row.coach_id],
                    games_coached=int(row.games_coached),
                    wins=int(row.wins),
                    losses=int(row.losses),
                    ties=int(row.ties),
                    win_pct=float(row.win_pct),
                    playoff_wins=int(row.playoff_wins),
                    playoff_losses=int(row.playoff_losses),
                    championships=int(row.championships),
                    first_season=int(row.first_season),
                    last_season=int(row.last_season),
                )
                for row in records_df.itertuples()
            ], batch_size=1000)

        self.stdout.write(self.style.SUCCESS(
            f"Coaches synced: {len(coaches)} coaches, {len(stints_df)} stints, {len(records_df)} career records."
        ))
