"""
mockdraft app — Mock Draft Simulator (Phase 12).

Plan: docs/ideas/mock-draft-simulator.md.

Prospect is fully DERIVED from ESPN's draft board
(Draft_IQ.data_scraping.scrape_espn_board via manage.py import_prospects).
Nothing is curated, so it has no verified/source_notes fields; each
import replaces that year's rows. Rows are scoped by draft year, so past
boards stay available for backtesting (Phase 12.4).

Access (decided 2026-12-06): anyone can play the simulator, including
Guests. While a draft year is in beta, it's gated behind an admin-
controlled switch (Phase 12.5), so making it public needs no code change.
"""

from django.db import models
from django.db.models import F


class Prospect(models.Model):
    """One draft prospect on ESPN's board for one draft year — factual fields only."""

    year = models.PositiveSmallIntegerField()
    espn_id = models.CharField(max_length=16)
    name = models.CharField(max_length=128)
    position = models.CharField(max_length=8)          # ESPN's code: OT, EDGE, PK, ...
    position_group = models.CharField(max_length=8)    # canonical: OL, EDGE, K/P, ...
    college = models.CharField(max_length=128, blank=True)
    height_in = models.FloatField(null=True, blank=True)
    weight_lb = models.FloatField(null=True, blank=True)
    overall_rank = models.PositiveIntegerField(null=True, blank=True)
    position_rank = models.PositiveIntegerField(null=True, blank=True)
    grade = models.FloatField(null=True, blank=True)
    espn_url = models.URLField(blank=True)
    imported_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["year", F("overall_rank").asc(nulls_last=True), "name"]
        constraints = [
            models.UniqueConstraint(fields=["year", "espn_id"], name="unique_prospect_per_year"),
        ]
        indexes = [models.Index(fields=["year", "position_group"])]

    def __str__(self) -> str:
        rank = f"#{self.overall_rank}" if self.overall_rank else "unranked"
        return f"{self.year} {rank} {self.name} ({self.position}, {self.college})"
