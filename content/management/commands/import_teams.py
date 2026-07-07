"""
Load Core.team.PFR_TEAM_MAP into the content.Team table.

This is the reference implementation of the "existing compute module ->
Postgres" ETL pattern described in the Phase 0 roadmap: reuse the
existing, already-correct data (here, a static dict; for contracts/
stats/draft-history in Phase 2 it'll be a scraper's DataFrame) and only
change the write target, not the source logic.

Usage:
    python manage.py import_teams
"""

from django.core.management.base import BaseCommand

from Core.team import PFR_TEAM_MAP
from content.models import Team


class Command(BaseCommand):
    help = "Import all 32 current + historical NFL franchises from Core.team.PFR_TEAM_MAP"

    def handle(self, *args, **options):
        created, updated = 0, 0
        for abbr, team in PFR_TEAM_MAP.items():
            _, was_created = Team.objects.update_or_create(
                abbreviation=abbr,
                defaults={
                    "name": team.name,
                    "city": team.city,
                    "conference": team.conference,
                    "division": team.division,
                },
            )
            created += was_created
            updated += not was_created

        self.stdout.write(self.style.SUCCESS(
            f"Teams imported: {created} created, {updated} updated "
            f"({len(PFR_TEAM_MAP)} total)."
        ))
