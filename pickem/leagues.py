"""
pickem/leagues.py — Pick'em leagues (Phase 13.4). The rules live here;
standings reuse pickem.services.leaderboard over the members' picks.

- Creating, joining and leaving need an account. Guests can see public
  leagues and preview an invite, so the page can say "sign in to join".
- Private leagues are only reachable by invite code or link, and only
  members can see them. Anyone else gets a 404, so ids can't be probed.
- The owner can rename, switch public/private, remove members, issue a
  new invite code, or delete the league. The owner can't leave (delete
  it instead).
"""

from __future__ import annotations

import re
import secrets

from django.db import transaction
from django.db.models import Count, Q

from pickem.models import League, LeagueMembership
from pickem.services import PickemError

MAX_MEMBERS = 200
MAX_LEAGUES_PER_USER = 20
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"     # no 0/O or 1/I, so codes read aloud cleanly
CODE_LENGTH = 8
NAME_RE = re.compile(r"^[A-Za-z0-9 _.\-'!&]+$")


def new_invite_code() -> str:
    while True:
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
        if not League.objects.filter(invite_code=code).exists():
            return code


def clean_name(raw) -> str:
    name = " ".join(str(raw or "").split())
    if not 3 <= len(name) <= 40:
        raise PickemError("League names are 3 to 40 characters.")
    if not NAME_RE.match(name) or "@" in name:
        raise PickemError("Use letters, numbers, spaces and _ . - ' ! & only.")
    return name


def _require_account(user):
    if not user.is_authenticated:
        raise PickemError("Sign in to create or join leagues.")


def _check_room(league: League, user) -> None:
    if league.memberships.count() >= MAX_MEMBERS:
        raise PickemError(f"{league.name} is full ({MAX_MEMBERS} members).")
    if LeagueMembership.objects.filter(user=user).count() >= MAX_LEAGUES_PER_USER:
        raise PickemError(f"You're in {MAX_LEAGUES_PER_USER} leagues already. Leave one to join another.")


def create_league(user, name, is_public: bool = False) -> League:
    _require_account(user)
    name = clean_name(name)
    with transaction.atomic():
        if LeagueMembership.objects.filter(user=user).count() >= MAX_LEAGUES_PER_USER:
            raise PickemError(f"You're in {MAX_LEAGUES_PER_USER} leagues already. Leave one to start another.")
        league = League.objects.create(name=name, owner=user, is_public=bool(is_public),
                                       invite_code=new_invite_code())
        LeagueMembership.objects.create(league=league, user=user)
    return league


def visible_leagues(user):
    """Leagues this requester may see: every public league, plus private ones they're in."""
    q = Q(is_public=True)
    if user.is_authenticated:
        q |= Q(memberships__user=user)
    return League.objects.filter(q).distinct()


def get_visible(user, league_id) -> League:
    return visible_leagues(user).get(id=league_id)


def get_owned(user, league_id) -> League:
    _require_account(user)
    return League.objects.get(id=league_id, owner=user)


def by_code(code) -> League:
    return League.objects.get(invite_code=str(code or "").strip().upper())


def join(user, league: League) -> League:
    _require_account(user)
    with transaction.atomic():
        if league.memberships.filter(user=user).exists():
            return league
        _check_room(league, user)
        LeagueMembership.objects.create(league=league, user=user)
    return league


def join_public(user, league_id) -> League:
    league = League.objects.get(id=league_id, is_public=True)
    return join(user, league)


def leave(user, league_id) -> None:
    _require_account(user)
    membership = LeagueMembership.objects.select_related("league").get(league_id=league_id, user=user)
    if membership.league.owner_id == user.id:
        raise PickemError("You own this league. Delete it instead of leaving.")
    membership.delete()


def remove_member(owner, league_id, member_id) -> None:
    league = get_owned(owner, league_id)
    if int(member_id) == owner.id:
        raise PickemError("You can't remove yourself from your own league.")
    league.memberships.filter(user_id=member_id).delete()


def update(owner, league_id, name=None, is_public=None) -> League:
    league = get_owned(owner, league_id)
    if name is not None:
        league.name = clean_name(name)
    if is_public is not None:
        league.is_public = bool(is_public)
    league.save()
    return league


def regenerate_code(owner, league_id) -> League:
    league = get_owned(owner, league_id)
    league.invite_code = new_invite_code()
    league.save(update_fields=["invite_code"])
    return league


# ---------------------------------------------------------------------------
# JSON
# ---------------------------------------------------------------------------

def summary_json(league: League, user, member_count: int | None = None) -> dict:
    is_member = user.is_authenticated and league.memberships.filter(user=user).exists()
    return {
        "id": league.id, "name": league.name, "is_public": league.is_public,
        "owner": league.owner.public_name,
        "member_count": member_count if member_count is not None else league.memberships.count(),
        "is_member": is_member, "is_owner": user.is_authenticated and league.owner_id == user.id,
        # Members can invite friends; outsiders never see a private league's code.
        "invite_code": league.invite_code if is_member else None,
    }


def detail_json(league: League, user) -> dict:
    out = summary_json(league, user)
    if out["is_member"]:
        out["members"] = [{"id": m.user_id, "name": m.user.public_name, "is_owner": m.user_id == league.owner_id}
                          for m in league.memberships.select_related("user").order_by("joined_at")]
    return out


def public_list(user, query: str = "", limit: int = 50) -> list[dict]:
    qs = League.objects.filter(is_public=True).select_related("owner").annotate(n=Count("memberships"))
    if query:
        qs = qs.filter(name__icontains=query)
    return [summary_json(lg, user, lg.n) for lg in qs.order_by("-n", "name")[:limit]]


def my_list(user) -> list[dict]:
    if not user.is_authenticated:
        return []
    # Filter through a subquery: filtering on memberships__user and then counting
    # memberships would reuse that join and count only the user's own row.
    mine = LeagueMembership.objects.filter(user=user).values("league_id")
    qs = (League.objects.filter(id__in=mine).select_related("owner")
          .annotate(n=Count("memberships")).order_by("name"))
    return [summary_json(lg, user, lg.n) for lg in qs]
