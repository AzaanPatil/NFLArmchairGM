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

import uuid

from django.conf import settings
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


class DraftOrderSlot(models.Model):
    """
    One pick in one draft year's order (Phase 12.2), DERIVED by
    Draft_IQ.systems.draft_order via manage.py compute_draft_order.

    source=espn: ESPN's published order, which includes compensatory
    picks and every trade.
    source=projected: built from the prior season's standings plus
    nflverse trade data. Backtested on the 2026 draft: round 1 order
    32/32 exact; traded-pick tracking reliable in rounds 1-2, rough in
    rounds 3-7 (compensatory picks get traded too, and nflverse doesn't
    say whose pick moved).

    Team codes: Core.franchise.CURRENT_TEAM_CODES (nflverse style: KC, LA, LV ...).
    """

    ESPN = "espn"
    PROJECTED = "projected"
    SOURCE_CHOICES = [(ESPN, "ESPN official order"), (PROJECTED, "Projected from standings")]

    year = models.PositiveSmallIntegerField()
    overall = models.PositiveSmallIntegerField()
    round = models.PositiveSmallIntegerField()
    pick_in_round = models.PositiveSmallIntegerField()
    original_team = models.CharField(max_length=3)
    current_team = models.CharField(max_length=3)
    is_traded = models.BooleanField(default=False)
    is_conditional = models.BooleanField(default=False)
    note = models.CharField(max_length=255, blank=True)
    source = models.CharField(max_length=16, choices=SOURCE_CHOICES)
    computed_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["year", "overall"]
        constraints = [
            models.UniqueConstraint(fields=["year", "overall"], name="unique_slot_per_year"),
        ]
        indexes = [models.Index(fields=["year", "current_team"])]

    def __str__(self) -> str:
        via = f" (from {self.original_team})" if self.is_traded else ""
        return f"{self.year} #{self.overall} R{self.round}.{self.pick_in_round} {self.current_team}{via}"


class TeamNeed(models.Model):
    """
    How badly a real team needs each position group (Phase 12.3), DERIVED
    by Draft_IQ.systems.team_needs from current rosters (content.Contract)
    and Player_IQ values via manage.py compute_team_needs. Cached rather
    than computed per request because the ranking is league-wide (like
    gm.GMDraftIndex) and one pass takes about 40s.

    No draft year: needs describe the roster as it is now. Recompute after
    rosters change (e.g. after contracts are re-imported).
    """

    team = models.CharField(max_length=3)                 # Core.franchise current code
    position_group = models.CharField(max_length=8)
    need_score = models.FloatField()                      # 0-100, higher = bigger need
    need_rank = models.PositiveSmallIntegerField()        # 1 = this team's biggest need
    starter_value = models.FloatField()                   # avg model value of starters, $M
    league_rank = models.PositiveSmallIntegerField()      # 1 = best starters in the league
    starters = models.JSONField(default=list)
    aging = models.JSONField(default=list)
    expiring = models.JSONField(default=list)
    notes = models.JSONField(default=list)
    computed_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["team", "need_rank"]
        constraints = [
            models.UniqueConstraint(fields=["team", "position_group"], name="unique_need_per_team_position"),
        ]

    def __str__(self) -> str:
        return f"{self.team} {self.position_group}: need {self.need_score} (#{self.need_rank})"


class MockDraftYear(models.Model):
    """
    The beta switch for one draft year (Phase 12.5). A year with no row,
    or with is_public=False, is beta: only admins can see it or draft in
    it. Flipping is_public opens it to everyone, Guests included, with no
    code change. Every flip is written to sitecontrol.AdminActionLog.
    """

    year = models.PositiveSmallIntegerField(unique=True)
    is_public = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-year"]

    def __str__(self) -> str:
        return f"{self.year} mock draft ({'public' if self.is_public else 'beta'})"


class MockDraftSession(models.Model):
    """
    One user's mock draft (Phase 12.5).

    Ownership: a signed-in user owns drafts through `owner`. A Guest owns
    them through their browser session, which lists the draft ids it
    created (see mockdraft.services). Django keeps session data when a
    user signs in, so a Guest's drafts are claimed by their account
    after login.

    Reproducibility: `inputs` freezes the board, order and team needs at
    creation, so the weekly data refresh can't break a draft in progress.
    The draft itself is just `seed` + `events` (picks and accepted
    trades), replayed into Draft_IQ.systems.mock_draft.MockDraft on
    every request.
    """

    IN_PROGRESS = "in_progress"
    COMPLETE = "complete"
    STATUS_CHOICES = [(IN_PROGRESS, "In progress"), (COMPLETE, "Complete")]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    year = models.PositiveSmallIntegerField()
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                              on_delete=models.CASCADE, related_name="mock_drafts")
    user_teams = models.JSONField(default=list)
    rounds = models.PositiveSmallIntegerField()
    chaos = models.FloatField()
    seed = models.PositiveIntegerField()
    inputs = models.JSONField()
    events = models.JSONField(default=list)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=IN_PROGRESS)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        indexes = [models.Index(fields=["owner", "-updated_at"])]

    def __str__(self) -> str:
        who = self.owner or "guest"
        return f"{self.year} mock draft {self.id} ({who}, {', '.join(self.user_teams)}, {self.status})"
