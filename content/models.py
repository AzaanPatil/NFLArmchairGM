"""
content app — read-only surface over Draft_IQ/Market_IQ/Player_IQ data.

Team (Phase 0) proved the "existing scraper/compute module -> Postgres
table" import pattern. DraftPick and Contract (Phase 2) follow it for
the two data sources large/query-heavy enough to be worth a real table
instead of reading a CSV into pandas per request.

Contract here is deliberately the FLAT aggregate shape Market_IQ's
current-contracts scraper already produces (mirrors Core.contract.Contract)
— a Guest-browsing read model, not the per-year cap-hit/dead-money
schema Phase 3's `cap` app will introduce. They're separate tables for
separate purposes; Phase 3 doesn't migrate or depend on this one.

Not imported to a table (yet): the 47,968-row OTC contract HISTORY and
the 9,939-row ESPN player-stats cache. Both are still served straight
from their existing CSV loaders inside the relevant views — call this
out as the natural next increment if those endpoints turn out to need
real filtering/pagination beyond what's built here.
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


class DraftPick(models.Model):
    """One pick from the nflverse draft_picks dataset, 1980-present."""

    season = models.PositiveSmallIntegerField()
    round = models.PositiveSmallIntegerField()
    pick = models.PositiveSmallIntegerField()
    team = models.CharField(max_length=3)
    player_name = models.CharField(max_length=128)
    position = models.CharField(max_length=8, blank=True)
    college = models.CharField(max_length=128, blank=True)
    hof = models.BooleanField(default=False)
    age = models.FloatField(null=True, blank=True)
    allpro = models.PositiveSmallIntegerField(default=0)
    probowls = models.PositiveSmallIntegerField(default=0)
    weighted_av = models.FloatField(null=True, blank=True)   # w_av
    career_av = models.FloatField(null=True, blank=True)     # car_av
    games = models.PositiveSmallIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["season", "pick"]
        constraints = [
            models.UniqueConstraint(fields=["season", "pick"], name="unique_season_pick"),
        ]
        indexes = [
            models.Index(fields=["season"]),
            models.Index(fields=["position"]),
        ]

    def __str__(self) -> str:
        return f"{self.season} Rd{self.round} Pk{self.pick}: {self.player_name}"


class Contract(models.Model):
    """Current active OTC contract — flat/aggregate, mirrors Core.contract.Contract."""

    player_name = models.CharField(max_length=128)
    team = models.CharField(max_length=64)
    position = models.CharField(max_length=8)
    age = models.PositiveSmallIntegerField(null=True, blank=True)
    years = models.PositiveSmallIntegerField(default=0)
    years_remaining = models.PositiveSmallIntegerField(default=0)
    total_value = models.FloatField(default=0)      # $M
    guaranteed = models.FloatField(default=0)        # $M
    aav = models.FloatField(default=0)                # $M
    signed_year = models.PositiveSmallIntegerField(null=True, blank=True)
    contract_type = models.CharField(max_length=32, blank=True)

    class Meta:
        ordering = ["-aav"]
        indexes = [
            models.Index(fields=["position"]),
            models.Index(fields=["player_name"]),
        ]

    def __str__(self) -> str:
        return f"{self.player_name} ({self.position}) - ${self.aav}M AAV"


class PlayerValueModelVersion(models.Model):
    """
    Registry row for one Player_IQ training run — Phase 8. Complements,
    doesn't replace, the flat value_model.joblib/meta.json files
    Player_IQ's CLI/API already read (see
    Player_IQ.systems.value_model.PlayerValueModel.save(), which writes
    both the flat "latest" files AND an immutable versioned copy under
    Player_IQ/data/models/versions/). This table is populated by
    scanning that directory — `manage.py sync_model_registry` — and
    `is_active` marks whichever version is currently live in the flat
    files; `manage.py rollback_model <id>` flips it back.
    """

    file_path = models.CharField(max_length=255, unique=True)   # relative to Player_IQ/data/models/versions/
    trained_at = models.DateTimeField()
    n_samples = models.PositiveIntegerField()
    cv_mae = models.FloatField()
    cap_now = models.FloatField()
    is_active = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-trained_at"]

    def __str__(self) -> str:
        flag = " (active)" if self.is_active else ""
        return f"{self.trained_at:%Y-%m-%d %H:%M} — {self.n_samples} samples, MAE {self.cv_mae}%{flag}"
