"""
trades app — graded NFL trades (Phase 15.3, "Who Won the Trade?").

The grading lives in Market_IQ.systems.trade_grades (pure pandas, no
Django). `manage.py compute_trade_grades` runs it over every trade in
the nflverse trades file and stores the result here, like the GM
indices: grading needs the whole stats file and the value model, so
it's computed once and served from these tables.

Values are in Jimmy Johnson draft-chart points. Two views:
  then — what each side was worth on the day of the trade
  now  — with hindsight (redrafted picks, what players did for the team)
Plus the outcome lens ("Did they get their guy?"), so a trade one team
"won" on value can still read "Both teams got their starting QB".

The outcome is a judgment, not a formula. Starter seasons say who
played, not whether the trade worked: Deshaun Watson could start a full
season for Cleveland without the Browns having "got their guy". So the
algorithm only writes the facts and a *suggested* verdict; what fans see
is an OutcomeReview a person signed off on. The reviews live in their
own table (keyed by trade_id, not a foreign key) because
compute_trade_grades rebuilds the graded tables from scratch.
"""

from django.db import models


class GradedTrade(models.Model):
    trade_id = models.PositiveIntegerField(unique=True)   # nflverse trade_id
    season = models.PositiveSmallIntegerField()
    trade_date = models.DateField(null=True, blank=True)
    teams = models.CharField(max_length=32)               # "CAR,CHI"
    verdict_then = models.CharField(max_length=32)        # "CHI won" / "About even" / "Not graded yet" / ...
    verdict_now = models.CharField(max_length=32)
    hindsight_ready = models.BooleanField(default=False)
    minor = models.BooleanField(default=False)
    not_graded_reason = models.TextField(blank=True)
    suggested_summary = models.CharField(max_length=64, blank=True)  # the algorithm's "Both teams got their guy"
    players = models.TextField(blank=True)                # every player name involved, for search
    computed_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-trade_date", "-trade_id"]
        indexes = [models.Index(fields=["season"])]

    def __str__(self) -> str:
        return f"{self.trade_date} {self.teams} (#{self.trade_id})"


class GradedTradeSide(models.Model):
    trade = models.ForeignKey(GradedTrade, on_delete=models.CASCADE, related_name="sides")
    team = models.CharField(max_length=3)
    got = models.TextField()
    gave = models.TextField()
    received_then = models.FloatField()
    given_then = models.FloatField()
    net_then = models.FloatField()
    grade_then = models.CharField(max_length=2, blank=True)
    received_now = models.FloatField()
    given_now = models.FloatField()
    net_now = models.FloatField()
    grade_now = models.CharField(max_length=2, blank=True)
    estimated = models.PositiveSmallIntegerField(default=0)   # assets valued by an estimate
    outcome = models.TextField(blank=True)                    # the facts: who started, for how long
    suggested_got_their_guy = models.BooleanField(null=True)  # the algorithm's guess; None = too soon / can't tell
    needs_review = models.BooleanField(default=False)         # the guess and the hindsight grade disagree
    outcome_player = models.CharField(max_length=128, blank=True)
    starters = models.JSONField(default=list)                 # every starter they got, most seasons first

    class Meta:
        ordering = ["trade", "team"]
        constraints = [models.UniqueConstraint(fields=["trade", "team"], name="unique_trade_side")]
        indexes = [models.Index(fields=["team"])]

    def __str__(self) -> str:
        return f"{self.team} in #{self.trade.trade_id}"


class GradedTradeAsset(models.Model):
    PLAYER = "player"
    PICK = "pick"

    trade = models.ForeignKey(GradedTrade, on_delete=models.CASCADE, related_name="assets")
    gave = models.CharField(max_length=3)
    received = models.CharField(max_length=3)
    kind = models.CharField(max_length=8, choices=[(PLAYER, "Player"), (PICK, "Pick")])
    label = models.CharField(max_length=160)
    pfr_id = models.CharField(max_length=16, blank=True)
    position = models.CharField(max_length=8, blank=True)
    age = models.FloatField(null=True, blank=True)
    pick_season = models.PositiveSmallIntegerField(null=True, blank=True)
    pick_round = models.PositiveSmallIntegerField(null=True, blank=True)
    pick_number = models.PositiveSmallIntegerField(null=True, blank=True)
    conditional = models.BooleanField(default=False)
    value_then = models.FloatField(null=True, blank=True)
    then_basis = models.CharField(max_length=32, blank=True)
    value_now = models.FloatField(null=True, blank=True)
    now_basis = models.CharField(max_length=32, blank=True)
    liability_then = models.FloatField(null=True, blank=True)  # the bad-contract part of value_then
    games_for_them = models.FloatField(null=True, blank=True)
    unpriced_reason = models.TextField(blank=True)

    class Meta:
        ordering = ["trade", "received", "-value_then"]

    def __str__(self) -> str:
        return f"{self.label} ({self.gave} -> {self.received})"


class OutcomeReview(models.Model):
    """
    A person's call on "Did they get their guy?" for one team in one trade.
    Seeded from Market_IQ/data/raw/trade_outcome_reviews.csv
    (`import_trade_outcome_reviews`), and editable here in admin.
    Only verified reviews are shown as the verdict.
    """
    YES, NO, MIXED = "yes", "no", "mixed"
    VERDICTS = [(YES, "Got their guy"), (NO, "Didn't get their guy"), (MIXED, "Mixed")]

    trade_id = models.PositiveIntegerField()
    team = models.CharField(max_length=3)                    # as the trades file writes it (LA, not LAR)
    verdict = models.CharField(max_length=8, choices=VERDICTS)
    player = models.CharField(max_length=128, blank=True)    # who the verdict is about
    qb = models.BooleanField(default=False)                   # he's a QB: "Both teams got their starting QB"
    note = models.TextField(blank=True)                      # the line fans read, e.g. "Their franchise QB"
    source_notes = models.TextField(blank=True)              # why: who judged it, what it's based on
    verified = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["trade_id", "team"]
        constraints = [models.UniqueConstraint(fields=["trade_id", "team"], name="unique_outcome_review")]

    def __str__(self) -> str:
        return f"#{self.trade_id} {self.team}: {self.get_verdict_display()}"


def reviewed_summary(reviews: list["OutcomeReview"], teams: list[str]) -> str:
    """The trade's outcome line from verified reviews only; '' until every team is reviewed."""
    by_team = {r.team: r for r in reviews if r.verified}
    if not teams or any(t not in by_team for t in teams):
        return ""
    yes = [by_team[t] for t in teams if by_team[t].verdict == OutcomeReview.YES]
    if len(yes) == len(teams):
        if len(teams) == 2:
            return "Both teams got their starting QB" if all(r.qb for r in yes) else "Both teams got their guy"
        return "Every team got their guy"
    if len(yes) == 1:
        return f"{yes[0].team} got their guy"
    if not yes and all(by_team[t].verdict == OutcomeReview.NO for t in teams):
        return "Neither team got their guy"
    return ""



# --- Phase 15.3b: famous trades and media grades ---------------------------------------

class FamousTrade(models.Model):
    """
    A hand-picked trade for the "Famous trades" list. Seeded from
    Market_IQ/data/raw/famous_trades.csv (`import_trade_curation`).
    Keyed by trade_id like OutcomeReview, so regrading never erases it.
    """
    trade_id = models.PositiveIntegerField(unique=True)
    title = models.CharField(max_length=120)                  # "The Bryce Young trade"
    sort_order = models.PositiveSmallIntegerField(default=0)
    source_name = models.CharField(max_length=80)             # a report of the trade, for credit
    source_url = models.URLField(max_length=400)
    verified = models.BooleanField(default=False)

    class Meta:
        ordering = ["sort_order", "trade_id"]

    def __str__(self) -> str:
        return self.title


class MediaGrade(models.Model):
    """
    A letter grade a news outlet gave one team in a trade, at the time.
    Only the grade, outlet, writer, date and a link are kept (never the
    article text). A grade is shown only once it's verified: read on the
    page itself, not from a summary or from memory.
    """
    trade_id = models.PositiveIntegerField()
    team = models.CharField(max_length=3)                     # as the trades file writes it
    outlet = models.CharField(max_length=60)
    writer = models.CharField(max_length=120, blank=True)
    published = models.DateField(null=True, blank=True)       # blank when the page prints no date
    grade = models.CharField(max_length=2)                    # normalised: A+ .. F
    grade_printed = models.CharField(max_length=40, blank=True)   # as printed, if different ("A+++")
    url = models.URLField(max_length=400)
    verified = models.BooleanField(default=False)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["trade_id", "team", "outlet"]
        constraints = [models.UniqueConstraint(fields=["trade_id", "team", "url"], name="unique_media_grade")]
        indexes = [models.Index(fields=["trade_id"])]

    def __str__(self) -> str:
        return f"{self.outlet}: {self.team} {self.grade} (#{self.trade_id})"


GRADE_POINTS = {"A+": 4.33, "A": 4.0, "A-": 3.67, "B+": 3.33, "B": 3.0, "B-": 2.67, "C+": 2.33,
                "C": 2.0, "C-": 1.67, "D+": 1.33, "D": 1.0, "D-": 0.67, "F": 0.0}


def average_grade(grades: list[str]) -> str | None:
    """The letter nearest the average of some letter grades (GPA-style), or None."""
    points = [GRADE_POINTS[g] for g in grades if g in GRADE_POINTS]
    if not points:
        return None
    mean = sum(points) / len(points)
    return min(GRADE_POINTS, key=lambda g: abs(GRADE_POINTS[g] - mean))
