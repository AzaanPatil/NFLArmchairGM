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

Not imported to a table (yet): the 9,939-row ESPN player-stats cache.
Still served straight from its existing CSV loader inside the relevant
views — call this out as the natural next increment if that endpoint
turns out to need real filtering/pagination beyond what's built here.

ContractHistory (Phase 9.4) closes the other half of that old gap: the
47,968-row OTC contract HISTORY, needed as the free agency value
index's signings source (contract_history has real signed_year + cap_pct
at signing; the flat Contract model above only has current deals).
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


class ContractHistory(models.Model):
    """
    One historical signed deal from OTC's contract-history pages —
    Phase 9.4. Unlike Contract above (current deals only, flat team
    name), this has the real signed_year and cap_pct at signing that
    GM_IQ's free agency value index needs to compare against
    Player_IQ's predicted value. `team` is stored exactly as OTC gives
    it (a nickname like "Bengals", occasionally a "/"-joined multi-team
    string for a player who played for more than one team that year) —
    GM_IQ.systems.fa_index resolves nicknames to PFR abbreviations and
    deliberately skips the "/"-joined ~3% of rows it can't attribute to
    one team confidently, rather than guessing.
    """

    player_name = models.CharField(max_length=128)
    team = models.CharField(max_length=64)
    position = models.CharField(max_length=8)
    signed_year = models.PositiveSmallIntegerField()
    years = models.PositiveSmallIntegerField(default=0)
    total_value = models.FloatField(default=0)   # $M
    guaranteed = models.FloatField(default=0)     # $M
    aav = models.FloatField(default=0)             # $M
    cap_pct = models.FloatField(default=0)         # APY as % of the cap at signing

    class Meta:
        ordering = ["-signed_year"]
        indexes = [
            models.Index(fields=["signed_year"]),
            models.Index(fields=["team"]),
            models.Index(fields=["player_name"]),
        ]

    def __str__(self) -> str:
        return f"{self.player_name} ({self.team}, {self.signed_year}) - {self.cap_pct}% cap"


class Trade(models.Model):
    """
    One asset (player or pick) moved in an NFL trade, 2002-present —
    Phase 9. Sourced from nflverse's trades release (see
    Market_IQ.data_scraping.scrape_trades), which republishes PFR's
    trade data as a clean CSV. A trade with N assets moving between two
    teams produces N rows sharing the same trade_id; asset_type is
    derived at import time (PICK if pick_number is present, else
    PLAYER) since the source CSV doesn't carry that flag explicitly —
    it's not a real ambiguity, just an unlabeled column pair.
    """

    PLAYER = "PLAYER"
    PICK = "PICK"
    ASSET_TYPE_CHOICES = [(PLAYER, "Player"), (PICK, "Pick")]

    trade_id = models.PositiveIntegerField()
    season = models.PositiveSmallIntegerField()
    trade_date = models.DateField(null=True, blank=True)
    gave_team = models.CharField(max_length=3)
    received_team = models.CharField(max_length=3)
    asset_type = models.CharField(max_length=8, choices=ASSET_TYPE_CHOICES)
    player_name = models.CharField(max_length=128, blank=True)
    pfr_id = models.CharField(max_length=32, blank=True)
    pick_season = models.PositiveSmallIntegerField(null=True, blank=True)
    pick_round = models.PositiveSmallIntegerField(null=True, blank=True)
    pick_number = models.PositiveSmallIntegerField(null=True, blank=True)
    conditional = models.BooleanField(default=False)

    class Meta:
        ordering = ["-season", "trade_id"]
        indexes = [
            models.Index(fields=["trade_id"]),
            models.Index(fields=["season"]),
            models.Index(fields=["gave_team"]),
            models.Index(fields=["received_team"]),
        ]

    def __str__(self) -> str:
        asset = self.player_name or f"Rd{self.pick_round} Pk{self.pick_number} ({self.pick_season})"
        return f"{self.season}: {self.gave_team} -> {self.received_team}: {asset}"


class Transaction(models.Model):
    """
    One roster move (sign/release/waive/claim/etc) from ESPN's daily
    transactions feed — Phase 9.4. Unlike DraftPick/ContractHistory/
    Trade, there is NO historical backfill here: Market_IQ's scraper
    (Core.transaction.classify_transaction) only started caching daily
    as of this project's Phase 8/9 work, so this table only ever grows
    forward from whenever it was first imported. GM_IQ's free agency
    index uses CLAIMED rows as its waiver-claim signal — thin/near-empty
    for older GMs, richer for current ones as this accumulates, per the
    user's confirmed scope for how to handle that gap.
    """

    date = models.DateField()
    team = models.CharField(max_length=8)
    player_name = models.CharField(max_length=128)
    position = models.CharField(max_length=8, blank=True)
    transaction_type = models.CharField(max_length=16)  # see Core.transaction._TYPE_PATTERNS
    description = models.TextField(blank=True)
    from_team = models.CharField(max_length=8, blank=True)
    to_team = models.CharField(max_length=8, blank=True)
    source = models.CharField(max_length=16, default="ESPN")

    class Meta:
        ordering = ["-date"]
        constraints = [
            models.UniqueConstraint(
                fields=["date", "team", "player_name", "transaction_type"],
                name="unique_transaction_event",
            ),
        ]
        indexes = [
            models.Index(fields=["date"]),
            models.Index(fields=["transaction_type"]),
            models.Index(fields=["team"]),
        ]

    def __str__(self) -> str:
        return f"{self.date}: {self.team} {self.transaction_type} {self.player_name}"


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
