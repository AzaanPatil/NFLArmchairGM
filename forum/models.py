"""
forum app — PuckPedia-style build sharing: save, publish, comment, vote.

BuildPost.snapshot freezes a UserRosterBuild at the moment of
publishing (roster, cap sheet, pick inventory, move history, and the
Phase 5 weakness panel — see forum.services.publish_build) rather than
linking to the live build. This is deliberate: a User can keep editing
their build after publishing without votes/comments shifting under a
changing target. source_build is kept as a reference (SET_NULL on
delete) but nothing here ever reads live data back off it after
publish time.
"""

from __future__ import annotations

from django.conf import settings
from django.db import models


class BuildPost(models.Model):
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="build_posts")
    source_build = models.ForeignKey(
        "rosters.UserRosterBuild", null=True, blank=True, on_delete=models.SET_NULL, related_name="posts",
    )
    team = models.ForeignKey("content.Team", on_delete=models.PROTECT, related_name="+")
    league_year = models.PositiveSmallIntegerField()
    title = models.CharField(max_length=200)
    snapshot = models.JSONField()   # frozen build state at publish time — see module docstring
    is_hidden = models.BooleanField(default=False)   # Phase 7 moderation — see sitecontrol.services
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.title} ({self.team.abbreviation}) by {self.author}"


class Comment(models.Model):
    post = models.ForeignKey(BuildPost, on_delete=models.CASCADE, related_name="comments")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    body = models.CharField(max_length=2000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"Comment by {self.author} on {self.post_id}"


class Vote(models.Model):
    post = models.ForeignKey(BuildPost, on_delete=models.CASCADE, related_name="votes")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    value = models.SmallIntegerField(choices=[(1, "Up"), (-1, "Down")])
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["post", "user"], name="one_vote_per_user_per_post"),
        ]

    def __str__(self) -> str:
        return f"{self.user} voted {self.value} on {self.post_id}"
