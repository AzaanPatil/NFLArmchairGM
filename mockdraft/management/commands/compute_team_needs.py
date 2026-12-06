"""
Compute every real team's draft needs into mockdraft.TeamNeed.

Values each team's current roster (content.Contract) with the same
Player_IQ valuation the Armchair GM depth chart uses, loading the model
once for all 32 teams, then scores needs with
Draft_IQ.systems.team_needs. Replaces all rows each run (derived data,
nothing curated). Takes about 40s.

Usage:
    python manage.py compute_team_needs
"""

import time

import pandas as pd
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from Core.franchise import CURRENT_TEAM_CODES
from Draft_IQ.systems.team_needs import compute_team_needs
from mockdraft.models import TeamNeed
from rosters.depth_chart import load_value_context, real_team_depth_chart


def roster_values(ctx=None) -> pd.DataFrame:
    """Every real rostered player with position group, age, model value and years left."""
    ctx = ctx or load_value_context()
    rows = []
    for code in CURRENT_TEAM_CODES:
        for grade in real_team_depth_chart(code, ctx):
            for p in grade.players:
                rows.append({
                    "team": code,
                    "position_group": grade.position,
                    "name": p["name"],
                    "age": p["age"],
                    "value": p["current_aav"],
                    "years_remaining": p.get("years_remaining"),
                })
    return pd.DataFrame(rows)


class Command(BaseCommand):
    help = "Compute each real team's draft needs (Phase 12.3)"

    def handle(self, *args, **options):
        started = time.time()
        players = roster_values()
        if players.empty:
            raise CommandError("No contracts found. Run import_teams and import_contracts first.")
        missing = sorted(set(CURRENT_TEAM_CODES) - set(players["team"]))
        if missing:
            raise CommandError(f"No roster data for: {', '.join(missing)}")

        needs = compute_team_needs(players)
        with transaction.atomic():
            TeamNeed.objects.all().delete()
            TeamNeed.objects.bulk_create([
                TeamNeed(
                    team=r.team, position_group=r.position_group,
                    need_score=float(r.need_score), need_rank=int(r.need_rank),
                    starter_value=float(r.starter_value), league_rank=int(r.league_rank),
                    starters=list(r.starters), aging=list(r.aging), expiring=list(r.expiring),
                    notes=list(r.notes),
                )
                for r in needs.itertuples()
            ])

        top = needs[needs["need_rank"] == 1]["position_group"].value_counts().to_dict()
        self.stdout.write(self.style.SUCCESS(
            f"Team needs computed: {len(needs)} rows for {needs['team'].nunique()} teams "
            f"in {time.time() - started:.0f}s. #1 needs by position: {top}"
        ))
