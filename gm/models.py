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


# GMDraftIndex, GMFreeAgencyIndex, GMPositionHitRate land in later Phase 9
# increments (9.3/9.4/9.5), once the compute code that populates them exists.
