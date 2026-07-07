"""
rosters app — Armchair GM: a logged-in User picks a real team and
simulates roster moves against Phase 3's cap engine.

A `UserRosterBuild` is one User's sandboxed "what if I ran this team"
session — seeded from that team's real current contracts (content.Contract)
and an illustrative draft-pick set, then reshaped move by move. Moves
are an ORDERED EVENT LOG (RosterMove), not in-place roster mutation,
so a build's history is always replayable and auditable — matches the
Phase 4 plan's explicit design note.

Per-year contract structure (Core.cap_engine.ContractYear/PlayerContract)
doesn't map cleanly onto Django's relational fields — it's a variable-
length, dataclass-shaped thing — so RosterEntry.contract stores it as
JSON via rosters.cap_adapter's serialize/deserialize functions rather
than a rigid FK/child-table structure. This keeps Core.cap_engine
completely un-coupled from Django, consistent with Phase 3's framing
of it as a standalone engine.
"""

from __future__ import annotations

from django.conf import settings
from django.db import models


class Player(models.Model):
    """
    Canonical player identity, independent of any one build or contract.
    Deliberately minimal — real per-season stats/value live in Player_IQ,
    not duplicated here.
    """

    name = models.CharField(max_length=128)
    position = models.CharField(max_length=8)
    real_team = models.CharField(max_length=64, blank=True)   # their actual current team, at seed time
    age = models.PositiveSmallIntegerField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["name"])]

    def __str__(self) -> str:
        return f"{self.name} ({self.position})"


class UserRosterBuild(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="roster_builds")
    team = models.ForeignKey("content.Team", on_delete=models.PROTECT, related_name="+")
    league_year = models.PositiveSmallIntegerField()
    label = models.CharField(max_length=128, default="My Build")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self) -> str:
        return f"{self.label} ({self.team.abbreviation}, {self.league_year}) — {self.user}"


class RosterEntry(models.Model):
    """One player currently on a build's roster, with their contract terms WITHIN this build."""

    build = models.ForeignKey(UserRosterBuild, on_delete=models.CASCADE, related_name="roster_entries")
    player = models.ForeignKey(Player, on_delete=models.PROTECT, related_name="+")
    contract = models.JSONField()          # serialized Core.cap_engine.PlayerContract
    is_active = models.BooleanField(default=True)
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["build", "player"],
                condition=models.Q(is_active=True),
                name="one_active_roster_entry_per_player_per_build",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.player.name} on {self.build}"


class DeadMoneyEntry(models.Model):
    """A dead-money charge landed on a build's cap by a past release/trade, broken out by the year it hits."""

    build = models.ForeignKey(UserRosterBuild, on_delete=models.CASCADE, related_name="dead_money_entries")
    player_name = models.CharField(max_length=128)
    year = models.PositiveSmallIntegerField()
    amount = models.FloatField()
    reason = models.CharField(max_length=16, choices=[("release", "Release"), ("trade", "Trade")])
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"{self.player_name}: ${self.amount}M dead money in {self.year} ({self.reason})"


class DraftPickInventory(models.Model):
    """
    Which draft picks a team owns WITHIN a build. Seeded with one
    illustrative pick per round (see rosters.services._seed_picks for
    why the overall pick numbers are placeholders, not real draft
    order — that isn't knowable until a season plays out).
    """

    build = models.ForeignKey(UserRosterBuild, on_delete=models.CASCADE, related_name="pick_inventory")
    year = models.PositiveSmallIntegerField()
    round = models.PositiveSmallIntegerField()
    original_team = models.CharField(max_length=3)
    current_team = models.CharField(max_length=3)
    approx_overall_pick = models.PositiveSmallIntegerField(null=True, blank=True)
    is_traded_away = models.BooleanField(default=False)

    class Meta:
        ordering = ["year", "round"]

    def __str__(self) -> str:
        return f"{self.year} Rd{self.round} (orig. {self.original_team}, owned by {self.current_team})"


class RosterMove(models.Model):
    MOVE_TYPES = [
        ("SIGN", "Sign"),
        ("RELEASE", "Release"),
        ("TRADE", "Trade"),
        ("RESTRUCTURE", "Restructure"),
    ]

    build = models.ForeignKey(UserRosterBuild, on_delete=models.CASCADE, related_name="moves")
    sequence = models.PositiveIntegerField()
    move_type = models.CharField(max_length=16, choices=MOVE_TYPES)
    summary = models.CharField(max_length=255)
    detail = models.JSONField(default=dict)   # structured before/after cap numbers, dead money, etc.
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["sequence"]
        constraints = [
            models.UniqueConstraint(fields=["build", "sequence"], name="unique_sequence_per_build"),
        ]

    def __str__(self) -> str:
        return f"[{self.sequence}] {self.move_type}: {self.summary}"
