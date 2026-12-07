"""
pickem API (Phase 13.2) — thin wrappers over pickem.services.

Access: anyone can play, Guests included (AllowAny). Guest picks live on
a session token and move to the account at sign-in. Each season sits
behind its beta switch (PickemSeason) until an admin makes it public.
Credit: scores and schedule from ESPN.
"""

from __future__ import annotations

from functools import wraps

from django.core.exceptions import ObjectDoesNotExist
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import NotAuthenticated, NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView

from pickem import scoreboard as sb
from pickem import leagues, scoring, services
from pickem.models import Game, PickemSeason

CREDIT = "Scores and schedule: ESPN"


def _rules(view_method):
    """Translate service-layer rule errors into HTTP responses."""
    @wraps(view_method)
    def wrapper(self, request, *args, **kwargs):
        try:
            return view_method(self, request, *args, **kwargs)
        except services.BetaSeasonError as e:
            raise PermissionDenied(str(e))
        except services.PickemError as e:
            raise ValidationError({"detail": str(e)})
        except ObjectDoesNotExist:
            raise NotFound("Not found.")
    return wrapper


def _season(request) -> int:
    raw = request.query_params.get("season")
    if raw is None:
        return sb.current_season(timezone.localdate())
    try:
        return int(raw)
    except ValueError:
        raise ValidationError({"detail": "season must be a year, like 2026."})


class RulesView(APIView):
    """GET /api/pickem/rules/ — the scoring rules, so the page explains them from one source."""
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({
            "winner_points": scoring.WINNER_POINTS,
            "tie_points": scoring.TIE_POINTS,
            "score_bonus_tiers": [{"max_combined_miss": m, "bonus": b} for m, b in scoring.SCORE_BONUS_TIERS],
            "playoff_multiplier": scoring.PLAYOFF_MULTIPLIER,
            "credit": CREDIT,
        })


class SeasonListView(APIView):
    """GET /api/pickem/seasons/ — seasons with games you can play (admins also see beta seasons)."""
    permission_classes = [AllowAny]

    def get(self, request):
        rows = {s.year: s for s in PickemSeason.objects.prefetch_related("champions")}
        out = []
        for year in sorted(set(Game.objects.values_list("season", flat=True)), reverse=True):
            row = rows.get(year)
            public = bool(row and row.is_public)
            if public or request.user.is_staff:
                champions = [u.public_name for u in row.champions.all()] if row and row.crowned_at else []
                out.append({"season": year, "is_public": public, "champions": champions,
                            "current_week": services.current_week(year), "weeks": services.season_weeks(year)})
        return Response(out)


class SeasonVisibilityView(APIView):
    """PATCH /api/pickem/seasons/<year>/ {"is_public": true} — the admin beta switch (audit-logged)."""
    permission_classes = [IsAdminUser]

    def patch(self, request, year):
        if "is_public" not in request.data:
            raise ValidationError({"detail": "Send is_public."})
        row = services.set_season_visibility(request.user, year, bool(request.data["is_public"]))
        return Response({"season": row.year, "is_public": row.is_public})


class WeekView(APIView):
    """GET /api/pickem/week/?season=2026&season_type=REG&week=14 — games plus your picks (default: the current week)."""
    permission_classes = [AllowAny]

    @_rules
    def get(self, request):
        season = _season(request)
        services.require_season_access(request.user, season)
        if request.query_params.get("week"):
            season_type = request.query_params.get("season_type", sb.REGULAR).upper()
            try:
                week = int(request.query_params["week"])
            except ValueError:
                raise ValidationError({"detail": "week must be a number."})
        else:
            current = services.current_week(season)
            if current is None:
                raise NotFound(f"No {season} games yet.")
            season_type, week = current["season_type"], current["week"]
        return Response({**services.week_json(request, season, season_type, week), "credit": CREDIT})


class PickView(APIView):
    """POST /api/pickem/picks/ {game, team, guess_home?, guess_away?} — make or change a pick until kickoff."""
    permission_classes = [AllowAny]

    @_rules
    def post(self, request):
        d = request.data
        if "game" not in d or "team" not in d:
            raise ValidationError({"detail": "Send game and team."})
        pick = services.make_pick(request, d["game"], d["team"], d.get("guess_home"), d.get("guess_away"))
        return Response(services.game_json(pick.game, pick), status=status.HTTP_200_OK)


class PickDetailView(APIView):
    """DELETE /api/pickem/picks/<game_id>/ — take a pick back before kickoff."""
    permission_classes = [AllowAny]

    @_rules
    def delete(self, request, game_id):
        services.clear_pick(request, game_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class LeaderboardView(APIView):
    """
    GET /api/pickem/leaderboard/?season=2026[&season_type=REG&week=14][&limit=50&offset=0]
    The public board: display names only. Past seasons are the archive.
    """
    permission_classes = [AllowAny]

    @_rules
    def get(self, request):
        season = _season(request)
        services.require_season_access(request.user, season)
        q = request.query_params
        try:
            week = int(q["week"]) if q.get("week") else None
            limit = max(1, min(100, int(q.get("limit", 50))))
            offset = max(0, int(q.get("offset", 0)))
        except ValueError:
            raise ValidationError({"detail": "week, limit and offset must be numbers."})
        season_type = q.get("season_type", sb.REGULAR).upper() if week is not None else None
        return Response(services.leaderboard(request, season, season_type, week, limit, offset))


# --- leagues (13.4) ------------------------------------------------------------

class LeagueListView(APIView):
    """
    GET  /api/pickem/leagues/            your leagues + public ones (?q= to search public names)
    POST /api/pickem/leagues/ {name, is_public}   start a league (account needed)
    """
    permission_classes = [AllowAny]

    @_rules
    def get(self, request):
        return Response({"mine": leagues.my_list(request.user),
                         "public": leagues.public_list(request.user, request.query_params.get("q", "").strip())})

    @_rules
    def post(self, request):
        if not request.user.is_authenticated:
            raise NotAuthenticated("Sign in to start a league.")
        league = leagues.create_league(request.user, request.data.get("name"), request.data.get("is_public", False))
        return Response(leagues.detail_json(league, request.user), status=status.HTTP_201_CREATED)


class LeagueDetailView(APIView):
    """GET / PATCH {name?, is_public?} / DELETE /api/pickem/leagues/<id>/ (PATCH and DELETE: owner only)."""
    permission_classes = [AllowAny]

    @_rules
    def get(self, request, league_id):
        return Response(leagues.detail_json(leagues.get_visible(request.user, league_id), request.user))

    @_rules
    def patch(self, request, league_id):
        league = leagues.update(request.user, league_id, request.data.get("name"), request.data.get("is_public"))
        return Response(leagues.detail_json(league, request.user))

    @_rules
    def delete(self, request, league_id):
        leagues.get_owned(request.user, league_id).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class LeagueInviteView(APIView):
    """
    GET  /api/pickem/leagues/invite/?code=ABCD2345   preview before joining (Guests too: "sign in to join")
    POST /api/pickem/leagues/invite/ {code}           join by code (private or public)
    """
    permission_classes = [AllowAny]

    @_rules
    def get(self, request):
        league = leagues.by_code(request.query_params.get("code"))
        return Response(leagues.summary_json(league, request.user))

    @_rules
    def post(self, request):
        if not request.user.is_authenticated:
            raise NotAuthenticated("Sign in to join a league.")
        league = leagues.join(request.user, leagues.by_code(request.data.get("code")))
        return Response(leagues.detail_json(league, request.user))


class LeagueActionView(APIView):
    """POST /api/pickem/leagues/<id>/<action>/ — join (public), leave, remove {member}, new-code (owner)."""
    permission_classes = [AllowAny]

    @_rules
    def post(self, request, league_id, action):
        if not request.user.is_authenticated:
            raise NotAuthenticated("Sign in to manage leagues.")
        if action == "join":
            league = leagues.join_public(request.user, league_id)
        elif action == "leave":
            leagues.leave(request.user, league_id)
            return Response(status=status.HTTP_204_NO_CONTENT)
        elif action == "remove":
            if "member" not in request.data:
                raise ValidationError({"detail": "Send member (a member id)."})
            leagues.remove_member(request.user, league_id, request.data["member"])
            league = leagues.get_owned(request.user, league_id)
        elif action == "new-code":
            league = leagues.regenerate_code(request.user, league_id)
        else:
            raise NotFound("Unknown league action.")
        return Response(leagues.detail_json(league, request.user))


class LeagueStandingsView(APIView):
    """GET /api/pickem/leagues/<id>/standings/?season=2026[&season_type=REG&week=14] — public leagues: anyone; private: members."""
    permission_classes = [AllowAny]

    @_rules
    def get(self, request, league_id):
        league = leagues.get_visible(request.user, league_id)
        season = _season(request)
        services.require_season_access(request.user, season)
        q = request.query_params
        try:
            week = int(q["week"]) if q.get("week") else None
        except ValueError:
            raise ValidationError({"detail": "week must be a number."})
        season_type = q.get("season_type", sb.REGULAR).upper() if week is not None else None
        member_ids = league.memberships.values_list("user_id", flat=True)
        board = services.leaderboard(request, season, season_type, week, limit=leagues.MAX_MEMBERS,
                                     user_ids=member_ids)
        return Response({**board, "league": leagues.summary_json(league, request.user)})


class MyRecordView(APIView):
    """GET /api/pickem/me/?season=2026 — your record and points this season."""
    permission_classes = [AllowAny]

    @_rules
    def get(self, request):
        season = _season(request)
        services.require_season_access(request.user, season)
        picks = services.owned_picks(request).filter(game__season=season)
        return Response({"season": season, "signed_in": request.user.is_authenticated,
                         **services.record(picks)})
