"""
sitecontrol/services.py — moderation actions and the activity dashboard
query. Every moderation action writes an AdminActionLog entry so
there's a real audit trail of who did what.
"""

from __future__ import annotations

from django.contrib.auth import get_user_model
from django.utils import timezone

from sitecontrol.models import AdminActionLog

User = get_user_model()


def _log(admin_user, action_type: str, target_description: str, detail: dict | None = None) -> AdminActionLog:
    return AdminActionLog.objects.create(
        admin_user=admin_user, action_type=action_type,
        target_description=target_description, detail=detail or {},
    )


def hide_post(admin_user, post_id: int):
    from forum.models import BuildPost
    post = BuildPost.objects.get(id=post_id)
    post.is_hidden = True
    post.save(update_fields=["is_hidden"])
    _log(admin_user, "hide_post", f"BuildPost #{post.id}: {post.title}")
    return post


def unhide_post(admin_user, post_id: int):
    from forum.models import BuildPost
    post = BuildPost.objects.get(id=post_id)
    post.is_hidden = False
    post.save(update_fields=["is_hidden"])
    _log(admin_user, "unhide_post", f"BuildPost #{post.id}: {post.title}")
    return post


def ban_user(admin_user, user_id: int):
    """
    Django's own is_active flag is the standard, idiomatic way to lock
    an account out — the auth backend already rejects login for
    inactive users, no new field/mechanism needed. Admins can't ban
    themselves or another admin (avoids an easy lockout footgun).
    """
    target = User.objects.get(id=user_id)
    if target.id == admin_user.id:
        raise ValueError("You can't ban yourself.")
    if target.is_staff:
        raise ValueError("Can't ban another admin — remove their admin flag first if that's really the intent.")
    target.is_active = False
    target.save(update_fields=["is_active"])
    _log(admin_user, "ban_user", f"User #{target.id}: {target.email or target.username}")
    return target


def unban_user(admin_user, user_id: int):
    target = User.objects.get(id=user_id)
    target.is_active = True
    target.save(update_fields=["is_active"])
    _log(admin_user, "unban_user", f"User #{target.id}: {target.email or target.username}")
    return target


def post_announcement(admin_user, title: str, body: str):
    from sitecontrol.models import SiteAnnouncement
    ann = SiteAnnouncement.objects.create(title=title, body=body, author=admin_user)
    _log(admin_user, "announcement", title)
    return ann


def activity_dashboard(days: int = 7) -> dict:
    """Aggregate counts + a recent-activity feed — everything an Admin needs at a glance."""
    from forum.models import BuildPost, Comment, Vote
    from rosters.models import UserRosterBuild

    since = timezone.now() - timezone.timedelta(days=days)

    return {
        "totals": {
            "users": User.objects.count(),
            "active_users": User.objects.filter(is_active=True).count(),
            "builds": UserRosterBuild.objects.count(),
            "posts": BuildPost.objects.filter(is_hidden=False).count(),
            "hidden_posts": BuildPost.objects.filter(is_hidden=True).count(),
            "comments": Comment.objects.count(),
            "votes": Vote.objects.count(),
        },
        "recent": {
            "builds": list(
                UserRosterBuild.objects.filter(created_at__gte=since)
                .order_by("-created_at")
                .values("id", "label", "team__abbreviation", "user__email", "created_at")[:20]
            ),
            "posts": list(
                BuildPost.objects.filter(created_at__gte=since)
                .order_by("-created_at")
                .values("id", "title", "author__email", "is_hidden", "created_at")[:20]
            ),
        },
    }
