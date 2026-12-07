"""
accounts/services.py — display names (Phase 13.3).

A display name is what other fans see on leaderboards and the forum. It
has to be safe to show publicly, so it can't look like an email address.
Admins can clear an offensive one in the Django admin.
"""

from __future__ import annotations

import re

from accounts.models import User

MIN_LEN, MAX_LEN = 3, 24
ALLOWED = re.compile(r"^[A-Za-z0-9 _.\-']+$")
RESERVED = {"admin", "administrator", "moderator", "mod", "staff", "nflarmchairgm", "armchairgm", "support"}


class DisplayNameError(ValueError):
    pass


def clean_display_name(raw) -> str:
    name = " ".join(str(raw or "").split())          # trim and collapse spaces
    if not MIN_LEN <= len(name) <= MAX_LEN:
        raise DisplayNameError(f"Display names are {MIN_LEN} to {MAX_LEN} characters.")
    if not ALLOWED.match(name) or not re.search(r"[A-Za-z0-9]", name):
        raise DisplayNameError("Use letters, numbers, spaces and _ . - ' only.")
    if name.lower().replace(" ", "") in RESERVED or name.lower().startswith("fan #"):
        raise DisplayNameError("That name is reserved. Try another.")
    return name


def set_display_name(user: User, raw) -> User:
    name = clean_display_name(raw)
    if User.objects.filter(display_name__iexact=name).exclude(pk=user.pk).exists():
        raise DisplayNameError("That name is taken. Try another.")
    user.display_name = name
    user.save(update_fields=["display_name"])
    return user
