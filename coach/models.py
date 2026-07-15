"""
coach app — coaching-tree success index (Phase 10).

Coach/CoachStint/CoachRecord are fully DERIVED from Coach_IQ's games.csv
(manage.py sync_coach_records) — no curation, no verified/source_notes
fields, nothing to review, it's arithmetic over real, final game
results. CoachingTreeEdge is the one genuinely hand-curated table here
(manage.py import_coaching_trees, from Coach_IQ/data/raw/
coaching_trees.csv) and follows gm.GMTenure's QA-queue conventions
exactly. CoachingTreeIndex is cached (manage.py compute_coach_tree_index)
for the same reason gm.GMDraftIndex is: percentiles are a cross-tree
batch computation, so live recompute-per-request buys nothing but
latency.

Run-order dependency, new relative to Phase 9 (GMTenure/GeneralManager
landed together from one CSV): sync_coach_records -> import_coaching_trees
-> compute_coach_tree_index. CoachingTreeEdge FKs against Coach rows
that only exist once games.csv has been ingested.
"""

from django.db import models


class Coach(models.Model):
    coach_id = models.SlugField(max_length=64, unique=True)
    name = models.CharField(max_length=128)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class CoachStint(models.Model):
    """One contiguous (coach, team) run of seasons — fully derived, nothing to verify."""

    coach = models.ForeignKey(Coach, on_delete=models.CASCADE, related_name="stints")
    team = models.CharField(max_length=3)
    start_season = models.PositiveSmallIntegerField()
    end_season = models.PositiveSmallIntegerField()
    games_coached = models.PositiveIntegerField()
    wins = models.PositiveIntegerField()
    losses = models.PositiveIntegerField()
    ties = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["team", "start_season"]
        constraints = [
            models.UniqueConstraint(fields=["coach", "team", "start_season"], name="unique_coach_team_start"),
        ]
        indexes = [models.Index(fields=["team"])]

    def __str__(self) -> str:
        return f"{self.coach.name} — {self.team} ({self.start_season}-{self.end_season})"


class CoachRecord(models.Model):
    """One row per coach, whole-career aggregate across every team — fully derived."""

    coach = models.OneToOneField(Coach, on_delete=models.CASCADE, related_name="record")
    games_coached = models.PositiveIntegerField()
    wins = models.PositiveIntegerField()
    losses = models.PositiveIntegerField()
    ties = models.PositiveIntegerField(default=0)
    win_pct = models.FloatField()
    playoff_wins = models.PositiveIntegerField(default=0)
    playoff_losses = models.PositiveIntegerField(default=0)
    championships = models.PositiveIntegerField(default=0)
    first_season = models.PositiveSmallIntegerField()
    last_season = models.PositiveSmallIntegerField()
    computed_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"{self.coach.name}: {self.wins}-{self.losses}-{self.ties} ({self.win_pct:.0%})"


class CoachingTreeEdge(models.Model):
    """
    One hand-curated mentor/protégé relationship — mirrors gm.GMTenure's
    curated-data conventions (verified flag doubles as a QA-review
    queue) exactly. protege/mentor both FK real Coach rows; import
    hard-fails on a curated name that doesn't resolve to one (a
    correctness-critical integrity check, not a soft QA flag).
    """

    ASSISTANT = "ASSISTANT"
    POSITION_COACH = "POSITION_COACH"
    COORDINATOR = "COORDINATOR"
    ASSOCIATE_HC = "ASSOCIATE_HC"
    ROLE_CHOICES = [
        (ASSISTANT, "Assistant"),
        (POSITION_COACH, "Position Coach"),
        (COORDINATOR, "Coordinator"),
        (ASSOCIATE_HC, "Associate/Assistant Head Coach"),
    ]

    protege = models.ForeignKey(Coach, on_delete=models.CASCADE, related_name="mentor_edges")
    mentor = models.ForeignKey(Coach, on_delete=models.CASCADE, related_name="protege_edges")
    team = models.CharField(max_length=3)
    start_season = models.PositiveSmallIntegerField()
    end_season = models.PositiveSmallIntegerField()
    role = models.CharField(max_length=16, choices=ROLE_CHOICES, default=ASSISTANT)
    source_notes = models.TextField(blank=True)
    verified = models.BooleanField(default=False)
    last_updated = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["mentor", "start_season"]
        constraints = [
            models.UniqueConstraint(fields=["protege", "mentor", "team", "start_season"], name="unique_protege_mentor_stint"),
        ]
        indexes = [models.Index(fields=["verified"])]

    def __str__(self) -> str:
        return f"{self.protege.name} <- {self.mentor.name} ({self.team}, {self.start_season}-{self.end_season})"


class CoachingTreeIndex(models.Model):
    """
    One row per coach who appears as a mentor at least once — mirrors
    gm.GMFreeAgencyIndex's shape: sub-metrics stored alongside the
    composite, not hidden inside it, since football media's own
    reporting on coaching trees already reports win/loss/championship
    counts side by side rather than one blended number.
    """

    coach = models.OneToOneField(Coach, on_delete=models.CASCADE, related_name="tree_index")
    num_disciples = models.PositiveIntegerField()
    disciples_wins = models.PositiveIntegerField()
    disciples_losses = models.PositiveIntegerField()
    disciples_ties = models.PositiveIntegerField(default=0)
    disciples_weighted_win_pct = models.FloatField()
    disciples_playoff_wins = models.PositiveIntegerField(default=0)
    disciples_playoff_losses = models.PositiveIntegerField(default=0)
    disciples_championships = models.PositiveIntegerField(default=0)
    composite_index = models.FloatField()
    percentile = models.FloatField(null=True, blank=True)
    is_elite = models.BooleanField(default=False)
    ineligible_reason = models.CharField(max_length=128, blank=True)
    computed_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"{self.coach.name}: {self.num_disciples} disciples, composite {self.composite_index:.2f}"
