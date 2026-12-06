"""
mockdraft API (Phase 12.5) — thin wrappers over mockdraft.services.

Access: anyone can play, Guests included (AllowAny), but each draft year
is gated by its beta switch (MockDraftYear): until an admin makes a year
public, only admins can see its board or draft in it. Data credits:
prospect rankings from ESPN, results/trades from nflverse, contracts
from OverTheCap; every response that serves board data says so.
"""

from __future__ import annotations

from dataclasses import asdict
from functools import wraps

from django.core.exceptions import ObjectDoesNotExist
from rest_framework import status
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView

from mockdraft import services
from mockdraft.models import DraftOrderSlot, MockDraftSession, Prospect, TeamNeed

CREDITS = {
    "prospects": "Prospect rankings: ESPN (espn.com/nfl/draft)",
    "order": "Draft order: ESPN once published; otherwise projected from nflverse results and trades",
    "needs": "Team needs: NFLArmchairGM model over OverTheCap contract data",
}


def _rules(view_method):
    """Translate service-layer rule errors into HTTP responses."""
    @wraps(view_method)
    def wrapper(self, request, *args, **kwargs):
        try:
            return view_method(self, request, *args, **kwargs)
        except services.BetaYearError as e:
            raise PermissionDenied(str(e))
        except services.MockDraftError as e:
            raise ValidationError({"detail": str(e)})
        except ObjectDoesNotExist:
            # Someone else's draft looks the same as a missing one, so ids can't be probed.
            raise NotFound("Mock draft not found.")
    return wrapper


def _year(request) -> int:
    try:
        return int(request.query_params["year"])
    except (KeyError, ValueError):
        raise ValidationError({"detail": "Pass ?year=YYYY."})


# --- years + beta switch -------------------------------------------------------

class YearListView(APIView):
    """GET /api/mockdraft/years/ — draft years you can use (admins also see beta years)."""
    permission_classes = [AllowAny]

    def get(self, request):
        return Response(services.year_summaries(request.user))


class YearVisibilityView(APIView):
    """PATCH /api/mockdraft/years/<year>/ {"is_public": true} — the admin beta switch (audit-logged)."""
    permission_classes = [IsAdminUser]

    def patch(self, request, year):
        if "is_public" not in request.data:
            raise ValidationError({"detail": "Send is_public."})
        row = services.set_year_visibility(request.user, year, bool(request.data["is_public"]))
        return Response({"year": row.year, "is_public": row.is_public})


# --- read-only data ---------------------------------------------------------------

class BoardView(APIView):
    """GET /api/mockdraft/board/?year=2027[&position=QB]"""
    permission_classes = [AllowAny]

    @_rules
    def get(self, request):
        year = _year(request)
        services.require_year_access(request.user, year)
        qs = Prospect.objects.filter(year=year)
        if request.query_params.get("position"):
            qs = qs.filter(position_group=request.query_params["position"].upper())
        rows = list(qs.values("espn_id", "name", "position", "position_group", "college", "height_in",
                              "weight_lb", "overall_rank", "position_rank", "grade", "espn_url"))
        return Response({"year": year, "credit": CREDITS["prospects"], "prospects": rows})


class OrderView(APIView):
    """GET /api/mockdraft/order/?year=2027"""
    permission_classes = [AllowAny]

    @_rules
    def get(self, request):
        year = _year(request)
        services.require_year_access(request.user, year)
        rows = list(DraftOrderSlot.objects.filter(year=year).values(
            "overall", "round", "pick_in_round", "original_team", "current_team",
            "is_traded", "is_conditional", "note", "source"))
        return Response({"year": year, "credit": CREDITS["order"],
                         "source": rows[0]["source"] if rows else None, "slots": rows})


class NeedsView(APIView):
    """GET /api/mockdraft/needs/[?team=CAR] — every team's draft needs, biggest first."""
    permission_classes = [AllowAny]

    def get(self, request):
        qs = TeamNeed.objects.all()
        if request.query_params.get("team"):
            qs = qs.filter(team=request.query_params["team"].upper())
        out: dict[str, list] = {}
        for n in qs:
            out.setdefault(n.team, []).append({
                "position_group": n.position_group, "need_score": n.need_score, "need_rank": n.need_rank,
                "league_rank": n.league_rank, "starters": n.starters, "notes": n.notes,
            })
        return Response({"credit": CREDITS["needs"], "teams": out})


# --- drafts -------------------------------------------------------------------

class DraftListView(APIView):
    """GET /api/mockdraft/drafts/ (yours) and POST {year, teams, rounds, chaos?, seed?} to start one."""
    permission_classes = [AllowAny]

    def get(self, request):
        return Response([{
            "id": str(d.id), "year": d.year, "user_teams": d.user_teams, "rounds": d.rounds,
            "status": d.status, "picks_made": sum(e["type"] == "pick" for e in d.events),
            "updated_at": d.updated_at.isoformat(),
        } for d in services.owned_drafts(request)])

    @_rules
    def post(self, request):
        d = request.data
        try:
            year, rounds = int(d["year"]), int(d.get("rounds", 1))
            chaos = float(d.get("chaos", services.DEFAULT_CHAOS))
            seed = int(d["seed"]) if d.get("seed") is not None else None
            teams = d["teams"] if isinstance(d.get("teams"), list) else [d["teams"]]
        except (KeyError, TypeError, ValueError):
            raise ValidationError({"detail": "Send year, teams (a list of team codes) and optionally rounds, chaos, seed."})
        draft, md = services.create_draft(request, year, teams, rounds, chaos, seed)
        return Response(services.state(draft, md), status=status.HTTP_201_CREATED)


class DraftDetailView(APIView):
    """GET / DELETE /api/mockdraft/drafts/<id>/"""
    permission_classes = [AllowAny]

    @_rules
    def get(self, request, draft_id):
        draft = services.get_owned(request, draft_id)
        return Response(services.state(draft, services.engine(draft)))

    @_rules
    def delete(self, request, draft_id):
        services.owned_drafts(request).get(id=draft_id).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class DraftBoardView(APIView):
    """GET /api/mockdraft/drafts/<id>/board/ — the board frozen into this draft (with who's still available)."""
    permission_classes = [AllowAny]

    @_rules
    def get(self, request, draft_id):
        draft = services.get_owned(request, draft_id)
        taken = {e["espn_id"] for e in draft.events if e["type"] == "pick"}
        board = sorted(draft.inputs["board"], key=lambda p: (p["overall_rank"] is None, p["overall_rank"] or 0))
        return Response({"credit": CREDITS["prospects"],
                         "prospects": [{**p, "available": p["espn_id"] not in taken} for p in board]})


class DraftPickView(APIView):
    """POST /api/mockdraft/drafts/<id>/pick/ {espn_id} — your pick; the AI then picks up to your next turn."""
    permission_classes = [AllowAny]

    @_rules
    def post(self, request, draft_id):
        if "espn_id" not in request.data:
            raise ValidationError({"detail": "Send espn_id."})
        draft, md, _ = services.user_pick(request, draft_id, request.data["espn_id"])
        return Response(services.state(draft, md))


class DraftAdvanceView(APIView):
    """POST /api/mockdraft/drafts/<id>/advance/ {auto_pick?: bool, to_end?: bool}"""
    permission_classes = [AllowAny]

    @_rules
    def post(self, request, draft_id):
        draft, md, _ = services.advance(request, draft_id, bool(request.data.get("auto_pick")),
                                        bool(request.data.get("to_end")))
        return Response(services.state(draft, md))


class DraftTradeView(APIView):
    """POST /api/mockdraft/drafts/<id>/trade/ {user_team, partner, give, receive, give_future, receive_future}"""
    permission_classes = [AllowAny]

    @_rules
    def post(self, request, draft_id):
        d = request.data
        try:
            draft, md, trade = services.propose_trade(
                request, draft_id, d["user_team"], d["partner"], d.get("give", []), d.get("receive", []),
                d.get("give_future", []), d.get("receive_future", []))
        except KeyError:
            raise ValidationError({"detail": "Send user_team and partner."})
        except (TypeError, ValueError):
            raise ValidationError({"detail": "Pick lists must be lists of numbers."})
        return Response({"trade": asdict(trade), "state": services.state(draft, md)})


class DraftGradeView(APIView):
    """GET /api/mockdraft/drafts/<id>/grade/[?team=CAR] — grades for your teams (any team with ?team=)."""
    permission_classes = [AllowAny]

    @_rules
    def get(self, request, draft_id):
        draft = services.get_owned(request, draft_id)
        teams = [request.query_params["team"].upper()] if request.query_params.get("team") else None
        return Response(services.grades(draft, services.engine(draft), teams))


class SharedDraftView(APIView):
    """
    GET /api/mockdraft/shared/<id>/ — a read-only view of a FINISHED draft
    for sharing. The id is a random UUID, so only people given the link
    can find it. Beta years stay hidden from non-admins even by link.
    """
    permission_classes = [AllowAny]

    @_rules
    def get(self, request, draft_id):
        draft = MockDraftSession.objects.get(id=draft_id, status=MockDraftSession.COMPLETE)
        services.require_year_access(request.user, draft.year)
        md = services.engine(draft)
        out = services.state(draft, md)
        out["grades"] = services.grades(draft, md)
        out["credit"] = CREDITS
        return Response(out)
