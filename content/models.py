"""
content app — read-only surface over Draft_IQ/Market_IQ/Player_IQ data.

Team is the first model here: a direct relational mirror of
Core.team.PFR_TEAM_MAP, proving the "existing scraper/compute module ->
Postgres table" import pattern that later phases (contracts, player
stats, draft history) will follow. See content/management/commands/
import_teams.py for the loader.

The rest of this app's models (Contract, PlayerSeason, DraftPick, ...)
land in Phase 2 alongside the DRF viewsets that expose them.
"""

from django.db import models


class Team(models.Model):
    abbreviation = models.CharField(max_length=3, unique=True)
    name = models.CharField(max_length=64)
    city = models.CharField(max_length=64)
    conference = models.CharField(max_length=3)
    division = models.CharField(max_length=16)

    class Meta:
        ordering = ["conference", "division", "city"]

    def __str__(self) -> str:
        return f"{self.city} {self.name} ({self.abbreviation})"
