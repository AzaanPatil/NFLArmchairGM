"""
sitecontrol app — the Admin tier's custom surface: whatever stock
django.contrib.admin doesn't cover (every phase's models are already
registered there — see each app's admin.py). Two things: site-wide
announcements, and a lightweight audit trail for moderation actions.

AdminActionLog is a deliberately small, custom audit log rather than
adding django-simple-history as a new dependency — the plan called out
either as acceptable, and a handful of moderation/announcement actions
don't need per-field history tracking on every model, just "who did
what, when."
"""

from __future__ import annotations

from django.conf import settings
from django.db import models


class SiteAnnouncement(models.Model):
    title = models.CharField(max_length=200)
    body = models.TextField()
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    is_published = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.title


class AdminActionLog(models.Model):
    ACTION_TYPES = [
        ("hide_post", "Hide post"),
        ("unhide_post", "Unhide post"),
        ("ban_user", "Ban user"),
        ("unban_user", "Unban user"),
        ("announcement", "Post announcement"),
        ("mockdraft_year", "Change mock draft year visibility"),   # Phase 12.5 beta switch
        ("pickem_season", "Change Pick'em season visibility"),     # Phase 13.1 beta switch
    ]

    admin_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    action_type = models.CharField(max_length=32, choices=ACTION_TYPES)
    target_description = models.CharField(max_length=255)
    detail = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.action_type} by {self.admin_user}: {self.target_description}"


class SiteDataLoad(models.Model):
    """One successful `load_site_data` run (Phase 14.1).

    The fingerprint covers the data files and the code that turns them
    into tables, so a deploy that changes neither skips the rebuild.
    """

    fingerprint = models.CharField(max_length=64)
    seconds = models.FloatField()
    loaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-loaded_at"]

    def __str__(self) -> str:
        return f"{self.loaded_at:%Y-%m-%d %H:%M} ({self.fingerprint[:8]})"
