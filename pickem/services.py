"""
pickem/services.py — the rules behind Pick'em (Phase 13). Views and tasks
stay thin. 13.1: syncing games from ESPN and the season beta switch.
13.2: picks (locks, Guest ownership and claiming), scoring, weeks.
"""

from __future__ import annotations

import secrets
from datetime import timedelta
from typing import Callable

from django.core.cache import cache
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone

from pickem import scoreboard as sb
from pickem import scoring
from pickem.models import Game, PickemSeason, Pick

# How far back the live sync looks for games that started but aren't final
# yet. ESPN normally marks a game final within minutes; this just caps the
# work if a game never gets marked (e.g. suspended).
LIVE_WINDOW = timedelta(days=2)
GUEST_TOKEN_KEY = "pickem_guest"
MAX_SCORE_GUESS = 99

Fetch = Callable[[int, str, int], list[dict]]


class PickemError(Exception):
    """A request that breaks a Pick'em rule (shown to the user as a 400)."""


class BetaSeasonError(Exception):
    """A non-admin asked for a season that's still in beta (a 403)."""


# ---------------------------------------------------------------------------
# Beta switch
# ---------------------------------------------------------------------------

def is_public(season: int) -> bool:
    return PickemSeason.objects.filter(year=season, is_public=True).exists()


def require_season_access(user, season: int) -> None:
    if not (getattr(user, "is_staff", False) or is_public(season)):
        raise BetaSeasonError(f"The {season} Pick'em is in beta and not open yet.")


def set_season_visibility(admin_user, season: int, public: bool) -> PickemSeason:
    from sitecontrol.services import _log

    row, _ = PickemSeason.objects.update_or_create(year=season, defaults={"is_public": public})
    _log(admin_user, "pickem_season", f"{season} Pick'em -> {'public' if public else 'beta'}",
         {"season": season, "is_public": public})
    return row


# ---------------------------------------------------------------------------
# Syncing games from ESPN
# ---------------------------------------------------------------------------

def upsert_games(rows: list[dict]) -> dict:
    """
    Insert or update games by ESPN id. A moved kickoff or a new score just
    updates the row. Only games that actually changed are saved, and any
    of those that are now final get their picks scored, so the daily full
    sync doesn't re-score the whole season.
    """
    existing = {g.espn_id: g for g in Game.objects.filter(espn_id__in=[r["espn_id"] for r in rows])}
    created = updated = unchanged = 0
    changed_ids = []
    for row in rows:
        game = existing.get(row["espn_id"])
        if game is None:
            game = Game.objects.create(**row)
            created += 1
        elif any(getattr(game, k) != v for k, v in row.items()):
            for k, v in row.items():
                setattr(game, k, v)
            game.save()
            updated += 1
        else:
            unchanged += 1
            continue
        changed_ids.append(game.id)
    score_games(changed_ids)
    return {"created": created, "updated": updated, "unchanged": unchanged}


def sync_schedule(season: int, fetch: Fetch = sb.fetch_week, weeks=None) -> dict:
    """
    Every week of a season (daily job). Catches flexed kickoffs and
    playoff matchups as the bracket fills in. A week that fails to load
    is reported and skipped, so one bad response doesn't stop the rest.
    """
    totals = {"created": 0, "updated": 0, "unchanged": 0, "weeks": 0, "errors": []}
    for season_type, week in weeks or sb.schedule_weeks():
        try:
            rows = fetch(season, season_type, week)
        except Exception as e:                     # network or ESPN format problem
            totals["errors"].append(f"{season_type} week {week}: {e}")
            continue
        for key, n in upsert_games(rows).items():
            totals[key] += n
        totals["weeks"] += 1
    return totals


def games_needing_scores(now=None):
    """Games that have kicked off but aren't settled yet (final, postponed or canceled)."""
    now = now or timezone.now()
    return Game.objects.filter(status__in=[sb.SCHEDULED, sb.IN_PROGRESS],
                               kickoff__lte=now, kickoff__gte=now - LIVE_WINDOW)


def sync_live(now=None, fetch: Fetch = sb.fetch_week) -> dict:
    """
    Every 10 minutes. Calls ESPN only when some game has kicked off and
    isn't final, and then only for those games' weeks. On a quiet
    Tuesday this does no network calls at all.
    """
    weeks = sorted(set(games_needing_scores(now).values_list("season", "season_type", "week")))
    totals = {"created": 0, "updated": 0, "unchanged": 0, "weeks": 0, "errors": []}
    for season, season_type, week in weeks:
        result = sync_schedule(season, fetch, weeks=[(season_type, week)])
        for key in ("created", "updated", "unchanged", "weeks"):
            totals[key] += result[key]
        totals["errors"] += result["errors"]
    return totals


# ---------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------

def score_games(game_ids) -> int:
    """
    (Re)score every pick on these games. Final games get result/points;
    anything else is cleared, in case ESPN ever walks back a final.
    Returns how many picks were written.
    """
    now = timezone.now()
    changed = []
    for game in Game.objects.filter(id__in=list(game_ids)).prefetch_related("picks"):
        for pick in game.picks.all():
            if game.status == sb.FINAL and game.home_score is not None and game.away_score is not None:
                s = scoring.score_pick(pick.picked_team, game.home_team, game.away_team,
                                       game.home_score, game.away_score,
                                       pick.guess_home, pick.guess_away, playoff=game.is_playoff)
                pick.result, pick.points, pick.bonus, pick.scored_at = s["result"], s["points"], s["bonus"], now
            else:
                pick.result, pick.points, pick.bonus, pick.scored_at = "", 0, 0, None
            changed.append(pick)
    Pick.objects.bulk_update(changed, ["result", "points", "bonus", "scored_at"], batch_size=1000)
    # The Super Bowl going final ends the season: crown the champion.
    for season in set(Game.objects.filter(id__in=list(game_ids), round="SB", status=sb.FINAL)
                      .values_list("season", flat=True)):
        crown_champions(season)
    return len(changed)


# ---------------------------------------------------------------------------
# Leaderboards, champions, badges (13.3)
# ---------------------------------------------------------------------------

BADGE_CACHE_KEY = "pickem:reigning_champions"


def standings(picks) -> list[dict]:
    """
    Signed-in fans ranked by points, then wins. Equal on both = the same
    rank. Guests never appear (they keep a spot by signing in), and
    neither do banned accounts.
    """
    rows = list(picks.filter(owner__isnull=False, owner__is_active=True).values("owner_id").annotate(
        points=Sum("points"), bonus=Sum("bonus"), picks=Count("id"),
        wins=Count("id", filter=Q(result=scoring.WIN)), losses=Count("id", filter=Q(result=scoring.LOSS)),
        pushes=Count("id", filter=Q(result=scoring.PUSH)),
    ).order_by("-points", "-wins", "owner_id"))
    rank, previous = 0, None
    for i, row in enumerate(rows):
        key = (row["points"], row["wins"])
        if key != previous:
            rank, previous = i + 1, key
        row["rank"] = rank
    return rows


def _season_picks(season: int, season_type: str | None = None, week: int | None = None):
    picks = Pick.objects.filter(game__season=season)
    if week is not None:
        picks = picks.filter(game__season_type=season_type or sb.REGULAR, game__week=week)
    return picks


def leaderboard(request, season: int, season_type: str | None = None, week: int | None = None,
                limit: int = 50, offset: int = 0, user_ids=None) -> dict:
    """
    One page of the season board (or one week's, with week=). `me` is the
    requester's own line. For a Guest it's where they WOULD rank, the
    "sign in to keep your spot" hook. user_ids narrows the board to a
    league's members (13.4).
    """
    from accounts.models import User

    picks = _season_picks(season, season_type, week)
    if user_ids is not None:
        picks = picks.filter(owner_id__in=list(user_ids))
    rows = standings(picks)

    me = None
    if request.user.is_authenticated:
        claim_guest_picks(request)
        me = next((r for r in rows if r["owner_id"] == request.user.id), None)
    else:
        token = _guest_token(request)
        guest = (_season_picks(season, season_type, week).filter(guest_token=token)
                 if token else Pick.objects.none())
        totals = record(guest)
        if totals["wins"] + totals["losses"] + totals["pushes"] + totals["pending"]:
            ahead = sum(1 for r in rows if (r["points"], r["wins"]) > (totals["points"], totals["wins"]))
            me = {**totals, "rank": ahead + 1, "guest": True}

    page = rows[offset:offset + limit]
    ids = [r["owner_id"] for r in page] + ([me["owner_id"]] if me and "owner_id" in me else [])
    users = User.objects.in_bulk(ids)
    badges = badges_for(ids)

    def line(r):
        u = users.get(r["owner_id"])
        return {"rank": r["rank"], "name": u.public_name if u else "Fan", "badges": badges.get(r["owner_id"], []),
                "points": round(r["points"] or 0, 1), "bonus": round(r["bonus"] or 0, 1),
                "wins": r["wins"], "losses": r["losses"], "pushes": r["pushes"],
                "is_me": request.user.is_authenticated and r["owner_id"] == request.user.id}

    if me and not me.get("guest"):
        me_json = line(me)
    elif me:
        me_json = {"rank": me["rank"], "name": "You (Guest)", "badges": [], "points": round(me["points"], 1),
                   "bonus": round(me["bonus"], 1), "wins": me["wins"], "losses": me["losses"],
                   "pushes": me["pushes"], "is_me": True, "guest": True}
    else:
        me_json = None
    return {
        "season": season, "season_type": season_type if week is not None else None, "week": week,
        "label": week_label(season_type or sb.REGULAR, week) if week is not None else f"{season} season",
        "total": len(rows), "rows": [line(r) for r in page], "me": me_json,
    }


def crown_champions(season: int) -> list[int] | None:
    """
    After the Super Bowl: most points wins. Tiebreakers: more correct
    picks, then the closest Super Bowl score guess (a missed winner or no
    guess loses that tiebreak). Still tied = co-champions. Only public
    seasons crown anyone (a beta season was a test). Safe to re-run,
    e.g. if ESPN corrects a score.
    """
    season_row = PickemSeason.objects.filter(year=season, is_public=True).first()
    super_bowl = Game.objects.filter(season=season, round="SB", status=sb.FINAL).first()
    if season_row is None or super_bowl is None:
        return None
    rows = standings(_season_picks(season))
    top = [r["owner_id"] for r in rows if r["rank"] == 1]
    if len(top) > 1:
        sb_picks = {p.owner_id: p for p in Pick.objects.filter(game=super_bowl, owner_id__in=top)}

        def miss(uid):
            p = sb_picks.get(uid)
            if p is None or p.result != scoring.WIN or p.guess_home is None:
                return float("inf")
            return scoring.combined_miss(p.guess_home, p.guess_away, super_bowl.home_score, super_bowl.away_score)

        best = min(miss(uid) for uid in top)
        top = [uid for uid in top if miss(uid) == best]
    season_row.champions.set(top)
    season_row.crowned_at = timezone.now()
    season_row.save(update_fields=["crowned_at", "updated_at"])
    cache.delete(BADGE_CACHE_KEY)
    return top


def reigning_champions() -> tuple[int | None, set[int]]:
    """The most recently crowned public season and its champion(s): they wear the Lombardi badge."""
    cached = cache.get(BADGE_CACHE_KEY)
    if cached is None:
        row = (PickemSeason.objects.filter(is_public=True, crowned_at__isnull=False)
               .order_by("-year").prefetch_related("champions").first())
        cached = (row.year, {u.id for u in row.champions.all()}) if row else (None, set())
        cache.set(BADGE_CACHE_KEY, cached, 300)
    return cached


def badges_for(user_ids) -> dict[int, list[dict]]:
    season, champions = reigning_champions()
    return {uid: [{"type": "lombardi", "season": season}] for uid in set(user_ids) if uid in champions}


# ---------------------------------------------------------------------------
# Weeks
# ---------------------------------------------------------------------------

def week_label(season_type: str, week: int) -> str:
    if season_type == sb.POSTSEASON:
        return sb.ROUND_NAMES.get(sb.POSTSEASON_ROUNDS.get(week, ""), f"Postseason week {week}")
    return f"Week {week}"


def season_weeks(season: int) -> list[dict]:
    """Every week of a season that has games, in order."""
    rows = (Game.objects.filter(season=season).values_list("season_type", "week").distinct()
            .order_by("season_type", "week"))
    weeks = sorted(set(rows), key=lambda r: (r[0] != sb.REGULAR, r[1]))      # REG before POST
    return [{"season_type": t, "week": w, "label": week_label(t, w)} for t, w in weeks]


def current_week(season: int) -> dict | None:
    """The first week with a game still to be settled; after the Super Bowl, the last week."""
    open_game = (Game.objects.filter(season=season).exclude(status__in=[sb.FINAL, sb.CANCELED])
                 .order_by("kickoff").first())
    game = open_game or Game.objects.filter(season=season).order_by("-kickoff").first()
    if game is None:
        return None
    return {"season_type": game.season_type, "week": game.week, "label": week_label(game.season_type, game.week)}


# ---------------------------------------------------------------------------
# Picks: ownership (accounts by user, Guests by a session token)
# ---------------------------------------------------------------------------

def _guest_token(request, create: bool = False) -> str:
    token = request.session.get(GUEST_TOKEN_KEY, "")
    if not token and create:
        token = secrets.token_hex(16)
        request.session[GUEST_TOKEN_KEY] = token
    return token


def claim_guest_picks(request) -> int:
    """
    On a signed-in request, move the session's Guest picks to the account.
    Everything carries over (decided 2026-12-07). If the account already
    has a pick on the same game, the account's pick wins.
    """
    token = _guest_token(request)
    if not (token and request.user.is_authenticated):
        return 0
    with transaction.atomic():
        taken = set(Pick.objects.filter(owner=request.user).values_list("game_id", flat=True))
        guest = Pick.objects.filter(guest_token=token)
        guest.filter(game_id__in=taken).delete()
        moved = guest.update(owner=request.user, guest_token="")
    del request.session[GUEST_TOKEN_KEY]
    return moved


def owned_picks(request):
    if request.user.is_authenticated:
        claim_guest_picks(request)
        return Pick.objects.filter(owner=request.user)
    token = _guest_token(request)
    return Pick.objects.filter(guest_token=token) if token else Pick.objects.none()


def _parse_guess(value, side: str) -> int | None:
    if value is None or value == "":
        return None
    try:
        n = int(value)
    except (TypeError, ValueError):
        raise PickemError(f"The {side} score guess must be a whole number.")
    if not 0 <= n <= MAX_SCORE_GUESS:
        raise PickemError(f"Score guesses go from 0 to {MAX_SCORE_GUESS}.")
    return n


def make_pick(request, game_id, team, guess_home=None, guess_away=None, now=None) -> Pick:
    """Create or change the requester's pick on a game, until kickoff."""
    game = Game.objects.get(id=game_id)
    require_season_access(request.user, game.season)
    if game.is_locked(now):
        raise PickemError("Picks for this game are locked.")
    team = str(team or "").upper()
    if team not in (game.home_team, game.away_team):
        raise PickemError(f"Pick {game.away_team} or {game.home_team}.")

    gh, ga = _parse_guess(guess_home, "home"), _parse_guess(guess_away, "away")
    if (gh is None) != (ga is None):
        raise PickemError("Give both scores, or leave the score guess empty.")
    if gh is not None:
        if gh == ga:
            raise PickemError("Your score guess can't be a tie: pick who wins it.")
        if (game.home_team if gh > ga else game.away_team) != team:
            raise PickemError(f"Your score guess has the other team winning. You picked {team}.")

    if request.user.is_authenticated:
        claim_guest_picks(request)
        who = {"owner": request.user}
    else:
        who = {"guest_token": _guest_token(request, create=True)}
    pick, _ = Pick.objects.update_or_create(game=game, **who, defaults={
        "picked_team": team, "guess_home": gh, "guess_away": ga})
    return pick


def clear_pick(request, game_id, now=None) -> None:
    pick = owned_picks(request).select_related("game").get(game_id=game_id)
    if pick.game.is_locked(now):
        raise PickemError("Picks for this game are locked.")
    pick.delete()


# ---------------------------------------------------------------------------
# JSON
# ---------------------------------------------------------------------------

def pick_json(pick: Pick | None) -> dict | None:
    if pick is None:
        return None
    return {"team": pick.picked_team, "guess_home": pick.guess_home, "guess_away": pick.guess_away,
            "result": pick.result or None, "points": pick.points, "bonus": pick.bonus}


def game_json(game: Game, pick: Pick | None = None, now=None) -> dict:
    return {
        "id": game.id, "season": game.season, "season_type": game.season_type, "week": game.week,
        "round": game.round, "kickoff": game.kickoff.isoformat(), "kickoff_tbd": game.kickoff_tbd,
        "away_team": game.away_team, "home_team": game.home_team,
        "away_score": game.away_score, "home_score": game.home_score,
        "status": game.status, "locked": game.is_locked(now), "playoff": game.is_playoff,
        "my_pick": pick_json(pick),
    }


def week_json(request, season: int, season_type: str, week: int) -> dict:
    games = list(Game.objects.filter(season=season, season_type=season_type, week=week))
    mine = {p.game_id: p for p in owned_picks(request).filter(game__in=games)}
    now = timezone.now()
    return {
        "season": season, "season_type": season_type, "week": week, "label": week_label(season_type, week),
        "games": [game_json(g, mine.get(g.id), now) for g in games],
    }


def record(picks) -> dict:
    """Season totals for a set of picks: record, points, bonus, and how many are still to be decided."""
    agg = picks.aggregate(
        wins=Count("id", filter=Q(result=scoring.WIN)), losses=Count("id", filter=Q(result=scoring.LOSS)),
        pushes=Count("id", filter=Q(result=scoring.PUSH)), pending=Count("id", filter=Q(result="")),
        points=Sum("points"), bonus=Sum("bonus"))
    agg["points"], agg["bonus"] = agg["points"] or 0, agg["bonus"] or 0
    return agg
