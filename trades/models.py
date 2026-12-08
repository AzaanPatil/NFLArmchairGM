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
Plus the outcome lens ("Did they get their guy?"): whether anything a
team got became a multi-season starter for them, so a trade one team
"won" on value can still read "Both teams got their starting QB".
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
    outcome_summary = models.CharField(max_length=64, blank=True)  # "Both teams got their starting QB"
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
    outcome = models.TextField(blank=True)
    got_their_guy = models.BooleanField(null=True)            # None = too soon / can't tell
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
