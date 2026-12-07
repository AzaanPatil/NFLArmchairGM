"""
pickem app — Weekly Pick'em (Phase 13). Plan: docs/ideas/pick-em.md.

13.1 adds the games (schedule, kickoff, live status and scores from ESPN's
scoreboard via pickem.scoreboard) and the per-season beta switch. Picks,
leaderboards and leagues come in 13.2–13.4.

Game rows are fully DERIVED from ESPN and re-synced in place (keyed on
ESPN's event id), so a flexed kickoff or a final score just updates the
row. Nothing here is curated.
"""

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from pickem import scoreboard as sb
from pickem import scoring


class PickemSeason(models.Model):
    """
    The beta switch for one season. A season with no row, or with
    is_public=False, is beta: only admins can see or play it. Every flip
    is written to sitecontrol.AdminActionLog (see pickem.services).
    """

    year = models.PositiveSmallIntegerField(unique=True)
    is_public = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)
    # Set automatically once the Super Bowl is final (pickem.services.crown_champions).
    # Usually one fan; co-champions only if they tie on points, wins AND Super Bowl guess.
    champions = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="pickem_titles")
    crowned_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-year"]

    def __str__(self) -> str:
        return f"{self.year} Pick'em ({'public' if self.is_public else 'beta'})"


class Game(models.Model):
    SEASON_TYPES = [(sb.REGULAR, "Regular season"), (sb.POSTSEASON, "Postseason")]
    ROUNDS = [("", "—")] + [(code, name) for code, name in sb.ROUND_NAMES.items()]
    STATUSES = [(sb.SCHEDULED, "Scheduled"), (sb.IN_PROGRESS, "In progress"), (sb.FINAL, "Final"),
                (sb.POSTPONED, "Postponed"), (sb.CANCELED, "Canceled")]

    espn_id = models.CharField(max_length=16, unique=True)
    season = models.PositiveSmallIntegerField()
    season_type = models.CharField(max_length=4, choices=SEASON_TYPES)
    week = models.PositiveSmallIntegerField()                 # ESPN's week: 1-18, or 1/2/3/5 in the postseason
    round = models.CharField(max_length=4, choices=ROUNDS, blank=True)
    kickoff = models.DateTimeField()                          # UTC; picks lock here
    # True while the NFL hasn't set the time: kickoff is then midnight Eastern
    # on game day (ESPN's placeholder), which locks picks early rather than late.
    kickoff_tbd = models.BooleanField(default=False)
    away_team = models.CharField(max_length=4)                # Core.franchise.CURRENT_TEAM_CODES
    home_team = models.CharField(max_length=4)
    away_score = models.PositiveSmallIntegerField(null=True, blank=True)
    home_score = models.PositiveSmallIntegerField(null=True, blank=True)
    status = models.CharField(max_length=12, choices=STATUSES, default=sb.SCHEDULED)
    synced_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["kickoff", "espn_id"]
        indexes = [models.Index(fields=["season", "season_type", "week"])]

    def __str__(self) -> str:
        label = self.get_round_display() if self.round else f"Week {self.week}"
        return f"{self.season} {label}: {self.away_team} @ {self.home_team}"

    @property
    def is_playoff(self) -> bool:
        return self.season_type == sb.POSTSEASON

    def is_locked(self, now=None) -> bool:
        """Picks close at kickoff, and stay closed for anything that has started or won't be played as scheduled."""
        return self.status != sb.SCHEDULED or (now or timezone.now()) >= self.kickoff

    @property
    def winner(self) -> str | None:
        """The winning team code, 'TIE', or None until the game is final."""
        if self.status != sb.FINAL or self.home_score is None or self.away_score is None:
            return None
        if self.home_score == self.away_score:
            return "TIE"
        return self.home_team if self.home_score > self.away_score else self.away_team


class League(models.Model):
    """
    A group of fans comparing the same picks (Phase 13.4). One set of
    picks per fan counts everywhere, so a league is just a member list
    plus standings over the site-wide picks.

    Leagues carry over from season to season (same friends, new year).
    Standings are per season, so past seasons are the league's archive.

    Private: joined only by invite code/link, visible only to members.
    Public: listed for anyone to browse and join. The owner manages it.
    """

    name = models.CharField(max_length=40)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="owned_leagues")
    is_public = models.BooleanField(default=False)
    invite_code = models.CharField(max_length=12, unique=True)
    members = models.ManyToManyField(settings.AUTH_USER_MODEL, through="LeagueMembership",
                                     related_name="pickem_leagues")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.name} ({'public' if self.is_public else 'private'})"


class LeagueMembership(models.Model):
    league = models.ForeignKey(League, on_delete=models.CASCADE, related_name="memberships")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="league_memberships")
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["league", "user"], name="one_membership_per_league")]


class Pick(models.Model):
    """
    One fan's pick on one game (Phase 13.2): a team, plus an optional
    score guess that has to agree with that team.

    Ownership works like the mock draft: a signed-in user owns picks
    through `owner`. A Guest owns them through a random token kept in
    their browser session. Django keeps session data on sign-in, so
    every Guest pick moves to the account then (decided 2026-12-07:
    everything carries over).

    result/points/bonus are filled in when the game goes final (see
    pickem.services.score_games), so leaderboards are plain sums.
    """

    RESULTS = [(scoring.WIN, "Win"), (scoring.LOSS, "Loss"), (scoring.PUSH, "Push")]

    game = models.ForeignKey(Game, on_delete=models.CASCADE, related_name="picks")
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                              on_delete=models.CASCADE, related_name="pickem_picks")
    guest_token = models.CharField(max_length=32, blank=True, db_index=True)
    picked_team = models.CharField(max_length=4)
    guess_home = models.PositiveSmallIntegerField(null=True, blank=True)
    guess_away = models.PositiveSmallIntegerField(null=True, blank=True)

    result = models.CharField(max_length=4, choices=RESULTS, blank=True)   # blank until the game is final
    points = models.FloatField(default=0)                                 # includes the bonus and playoff 1.5x
    bonus = models.FloatField(default=0)
    scored_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["game__kickoff"]
        constraints = [
            models.UniqueConstraint(fields=["game", "owner"], condition=Q(owner__isnull=False),
                                    name="one_pick_per_user_per_game"),
            models.UniqueConstraint(fields=["game", "guest_token"], condition=~Q(guest_token=""),
                                    name="one_pick_per_guest_per_game"),
            models.CheckConstraint(condition=Q(owner__isnull=False) | ~Q(guest_token=""),
                                   name="pick_has_an_owner_or_guest"),
        ]

    def __str__(self) -> str:
        who = self.owner or f"guest {self.guest_token[:6]}"
        return f"{who}: {self.picked_team} in {self.game}"
