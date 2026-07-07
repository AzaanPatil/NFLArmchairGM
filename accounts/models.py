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


class User(AbstractUser):
    """
    Swaps in for django.contrib.auth.User (see AUTH_USER_MODEL in
    settings). No extra fields yet — this exists so later phases can
    extend it (e.g. a display name, avatar, notification prefs) without
    a disruptive mid-project user-model migration.
    """

    class Meta(AbstractUser.Meta):
        pass

    @property
    def tier(self) -> str:
        """Guest is implicit (no User instance); this covers User vs Admin."""
        return "admin" if self.is_staff else "user"
