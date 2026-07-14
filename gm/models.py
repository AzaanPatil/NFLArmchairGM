"""
gm app — GM track-record models (Phase 9).

GeneralManager/GMTenure are seeded from GM_IQ/data/raw/gm_tenures.csv,
a hand-curated dataset (no scraper exists for GM front-office history
anywhere — see GM_IQ/data/raw/gm_tenures.csv's own header comment for
sourcing/verification process). GMDraftIndex/GMFreeAgencyIndex/
GMPositionHitRate are NOT computed live on request like every other
compute-backed endpoint in this project — percentiles are inherently a
cross-GM batch computation (scoring one GM requires scoring every
eligible GM anyway), so `manage.py compute_gm_indices` computes from
source and upserts these tables, mirroring the Phase 8 model-registry
precedent (compute once, serve reads from a cache table).
"""

from django.db import models


class GeneralManager(models.Model):
    gm_id = models.SlugField(max_length=64, unique=True)
    name = models.CharField(max_length=128)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class GMTenure(models.Model):
    GM = "GM"
    INTERIM_GM = "INTERIM_GM"
    CO_GM = "CO_GM"
    HC_GM = "HC_GM"
    OWNER_GM = "OWNER_GM"
    ROLE_CHOICES = [
        (GM, "General Manager"),
        (INTERIM_GM, "Interim GM"),
        (CO_GM, "Co-GM"),
        (HC_GM, "Head Coach w/ personnel authority"),
        (OWNER_GM, "Owner acting as GM"),
    ]

    gm = models.ForeignKey(GeneralManager, on_delete=models.CASCADE, related_name="tenures")
    team = models.CharField(max_length=3)  # any convenient abbreviation; Core.franchise resolves eras
    start_season = models.PositiveSmallIntegerField()
    end_season = models.PositiveSmallIntegerField(null=True, blank=True)  # null = still active
    role = models.CharField(max_length=16, choices=ROLE_CHOICES, default=GM)
    decision_weight = models.FloatField(default=1.0)  # fractional credit for split-authority seasons
    source_notes = models.TextField(blank=True)
    verified = models.BooleanField(default=False)
    last_updated = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["team", "start_season"]
        constraints = [
            models.UniqueConstraint(fields=["gm", "team", "start_season"], name="unique_gm_team_start"),
        ]
        indexes = [
            models.Index(fields=["team"]),
            models.Index(fields=["verified"]),
        ]

    def __str__(self) -> str:
        end = self.end_season or "present"
        return f"{self.gm.name} — {self.team} ({self.start_season}-{end})"


class GMDraftIndex(models.Model):
    """
    One row per GM, computed by `manage.py compute_gm_indices` from
    GM_IQ.systems.draft_index.gm_draft_index() (which itself scores
    every pick during that GM's tenure via Draft_IQ.systems.class_quality
    .pick_value_vs_expectation(project_to_maturity=True) — see that
    module for why the maturity projection matters: without it, every
    recent GM scores near the bottom purely from recency, not drafting
    quality, which a real spot-check against actual data caught).
    percentile/is_specialist are populated once GM_IQ.systems.percentiles
    lands (Phase 9.5) — until then they stay null/False for every row.
    """

    gm = models.OneToOneField(GeneralManager, on_delete=models.CASCADE, related_name="draft_index")
    total_picks = models.PositiveIntegerField()
    hits = models.PositiveIntegerField()
    hit_rate = models.FloatField()
    surplus_per_pick = models.FloatField()
    percentile = models.FloatField(null=True, blank=True)
    is_specialist = models.BooleanField(default=False)
    ineligible_reason = models.CharField(max_length=128, blank=True)
    computed_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"{self.gm.name}: draft surplus {self.surplus_per_pick:.2f}/pick, hit rate {self.hit_rate:.0%}"


class GMFreeAgencyIndex(models.Model):
    """
    One row per GM, computed by `manage.py compute_gm_indices` from
    GM_IQ.systems.fa_index.gm_fa_index() — a composite of the signings
    leg (contract_history surplus vs. Player_IQ's predicted value,
    including re-signings per the user's confirmed scope) and the
    trades leg (net JJ-chart value via GM_IQ.systems.trades), blended
    60/40 by z-score since they're in different units. total_waiver_claims
    stays 0 until content.Transaction accumulates real history (no
    backfill exists — see that model's docstring).
    percentile/is_specialist are populated once GM_IQ.systems.percentiles
    lands (Phase 9.5) — until then they stay null/False for every row.
    """

    gm = models.OneToOneField(GeneralManager, on_delete=models.CASCADE, related_name="fa_index")
    total_signings = models.PositiveIntegerField()
    total_trades = models.PositiveIntegerField()
    total_waiver_claims = models.PositiveIntegerField(default=0)
    signings_hit_rate = models.FloatField()
    trades_hit_rate = models.FloatField()
    composite_index = models.FloatField()
    percentile = models.FloatField(null=True, blank=True)
    is_specialist = models.BooleanField(default=False)
    ineligible_reason = models.CharField(max_length=128, blank=True)
    computed_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"{self.gm.name}: FA composite {self.composite_index:.2f}"


class GMPositionHitRate(models.Model):
    """
    One row per (GM, domain, position group) with a big-enough sample
    to be worth showing — computed from GM_IQ.systems.positions.
    position_breakdown(). domain is DRAFT or FA so the same GM's
    draft-niche and FA-niche positions don't collide; both use the
    canonical 10-group scheme (Draft_IQ.systems.class_quality.
    canonical_position_group) so they're directly comparable.
    Position groups below GM_IQ.systems.positions.POSITION_MIN_N simply
    don't get a row here (surfaced as 'insufficient_sample' in the API,
    not silently absent — see gm/views.py).
    """

    DRAFT = "DRAFT"
    FA = "FA"
    DOMAIN_CHOICES = [(DRAFT, "Draft"), (FA, "Free Agency")]

    gm = models.ForeignKey(GeneralManager, on_delete=models.CASCADE, related_name="position_hit_rates")
    domain = models.CharField(max_length=5, choices=DOMAIN_CHOICES)
    position_group = models.CharField(max_length=8)
    n = models.PositiveIntegerField()
    hit_rate = models.FloatField()
    avg_surplus = models.FloatField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["gm", "domain", "position_group"], name="unique_gm_domain_posgroup"),
        ]

    def __str__(self) -> str:
        return f"{self.gm.name} {self.domain} {self.position_group}: {self.hit_rate:.0%} ({self.n})"
