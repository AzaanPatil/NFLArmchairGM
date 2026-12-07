"""
accounts app — the three access tiers.

Guest has no account at all (unauthenticated requests, AllowAny
endpoints). User and Admin are both real accounts distinguished by
Django's built-in staff flag rather than a separate role field/table:
  - User  = authenticated, is_staff=False
  - Admin = authenticated, is_staff=True (or is_superuser for full
    Django-admin access)

This keeps the tier model exactly as complex as it needs to be right
now. If distinct admin sub-roles show up later (e.g. "content admin"
vs "user moderator"), add django.contrib.auth Groups/permissions to
this User rather than inventing a parallel role system.
"""

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower


class User(AbstractUser):
    """
    Swaps in for django.contrib.auth.User (see AUTH_USER_MODEL in
    settings), so later phases can extend it without a disruptive
    user-model migration.

    display_name (Phase 13.3) is the ONLY name shown publicly
    (leaderboards, forum). Never show email or username in public:
    sign-in is by email, so the username can be derived from it.
    Without a display name, a user shows as "Fan #<id>".
    """

    display_name = models.CharField(max_length=24, blank=True)

    class Meta(AbstractUser.Meta):
        constraints = [
            models.UniqueConstraint(Lower("display_name"), condition=~Q(display_name=""),
                                    name="unique_display_name_ci"),
        ]

    @property
    def public_name(self) -> str:
        return self.display_name or f"Fan #{self.pk}"

    @property
    def tier(self) -> str:
        """Guest is implicit (no User instance); this covers User vs Admin."""
        return "admin" if self.is_staff else "user"
