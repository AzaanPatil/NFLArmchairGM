"""
trades app views: "Who Won the Trade?" (Phase 15.3).

Private beta: admins, plus the "Reviewers: trade grades" group so other
people can evaluate the grades without being made admins
(sitecontrol.permissions.beta_access). Nothing here is public yet.

"Did they get their guy?" is shown only from verified OutcomeReviews;
the algorithm's guess is labelled suggested_* (see trades/models.py).

  GET  /api/trades/?team=CAR&season=2023&player=Moore&graded=true
  GET  /api/trades/<trade_id>/
  GET  /api/trades/famous/    the hand-picked famous trades, with media grades
  POST /api/trades/grade/     grade a trade that hasn't happened (at-the-time view only)
"""

from __future__ import annotations

import datetime as dt
from functools import lru_cache

import pandas as pd
from django.db.models import Prefetch
from rest_framework import viewsets
from rest_framework.response import Response
from rest_framework.views import APIView

from Core.franchise import canonical_franchise_id
from sitecontrol.permissions import beta_access
from trades.models import FamousTrade, GradedTrade, GradedTradeSide, MediaGrade, OutcomeReview
from trades.serializers import SOURCES, GradedTradeDetailSerializer, GradedTradeListSerializer

UNGRADED = ("Not graded yet", "Too small to grade")
FEATURE = "trade grades"
TradeGradesAccess = beta_access(FEATURE)


def _context(view, trade_ids) -> dict:
    """Reviews, verified media grades and famous-trade titles for these trades (keyed by trade_id)."""
    ids = list(trade_ids)
    media: dict[int, list] = {}
    for m in MediaGrade.objects.filter(trade_id__in=ids, verified=True).order_by("outlet"):
        media.setdefault(m.trade_id, []).append(m)
    return {**view.get_serializer_context(),
            "reviews": {(r.trade_id, r.team): r for r in OutcomeReview.objects.filter(trade_id__in=ids)},
            "media": media,
            "famous": {f.trade_id: f for f in FamousTrade.objects.filter(trade_id__in=ids, verified=True)}}


class GradedTradeViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [TradeGradesAccess]
    lookup_field = "trade_id"

    def list(self, request, *args, **kwargs):
        page = self.paginate_queryset(self.filter_queryset(self.get_queryset()))
        context = _context(self, (t.trade_id for t in page))
        return self.get_paginated_response(self.get_serializer(page, many=True, context=context).data)

    def retrieve(self, request, *args, **kwargs):
        trade = self.get_object()
        return Response(self.get_serializer(trade, context=_context(self, [trade.trade_id])).data)

    def famous(self, request):
        """The famous-trades list, in its curated order."""
        order = {f.trade_id: f.sort_order for f in FamousTrade.objects.filter(verified=True)}
        trades = sorted(self.get_queryset().filter(trade_id__in=order), key=lambda t: order[t.trade_id])
        context = _context(self, order)
        return Response(GradedTradeListSerializer(trades, many=True, context=context).data)

    def get_serializer_class(self):
        return GradedTradeDetailSerializer if self.action == "retrieve" else GradedTradeListSerializer

    def get_queryset(self):
        qs = GradedTrade.objects.prefetch_related(Prefetch("sides", GradedTradeSide.objects.order_by("-net_then")))
        if self.action == "retrieve":
            return qs.prefetch_related("assets")
        p = self.request.query_params
        if team := p.get("team"):
            franchise = canonical_franchise_id(team.upper())
            codes = [c for c in GradedTradeSide.objects.values_list("team", flat=True).distinct()
                     if canonical_franchise_id(c) == franchise]
            qs = qs.filter(sides__team__in=codes).distinct()
        if season := p.get("season"):
            if season.isdigit():
                qs = qs.filter(season=int(season))
        if player := p.get("player"):
            qs = qs.filter(players__icontains=player)
        if p.get("graded", "").lower() == "true":
            qs = qs.exclude(verdict_then__in=UNGRADED)
        return qs


@lru_cache(maxsize=1)
def _inputs():
    from Market_IQ.systems.trade_grades import load_grade_inputs
    return load_grade_inputs()


def _season_of(day: dt.date) -> int:
    """League year: trades before March belong to the season just ended."""
    return day.year if day.month >= 3 else day.year - 1


class GradeHypotheticalTradeView(APIView):
    """
    POST /api/trades/grade/
    {"date": "2027-03-12",            (optional, default today)
     "assets": [{"from": "CAR", "to": "CHI", "pick_season": 2027, "pick_round": 1, "pick_number": 9},
                {"from": "CHI", "to": "CAR", "player": "D.J. Moore", "pfr_id": "MoorD.00"}]}
    A pick needs pick_season and pick_round (pick_number if it's known);
    a player needs a name (pfr_id helps). Only the at-the-time view: there's no hindsight yet.
    """
    permission_classes = [TradeGradesAccess]

    def post(self, request):
        from Market_IQ.systems.trade_grades import NOW_TOO_SOON, grade_sides, value_assets, verdict

        body = request.data if isinstance(request.data, dict) else {}
        try:
            day = dt.date.fromisoformat(body.get("date") or dt.date.today().isoformat())
        except (TypeError, ValueError):
            return Response({"detail": "date must be YYYY-MM-DD."}, status=400)
        raw = body.get("assets")
        if not isinstance(raw, list) or not raw:
            return Response({"detail": "assets must be a non-empty list."}, status=400)

        rows = []
        for i, a in enumerate(raw):
            if not isinstance(a, dict):
                return Response({"detail": f"asset {i} must be an object."}, status=400)
            gave, got = str(a.get("from", "")).upper(), str(a.get("to", "")).upper()
            if not gave or not got or gave == got:
                return Response({"detail": f"asset {i} needs different 'from' and 'to' teams."}, status=400)
            row = {"trade_id": 0, "season": _season_of(day), "trade_date": day.isoformat(),
                   "gave": gave, "received": got, "pick_season": None, "pick_round": None,
                   "pick_number": None, "conditional": 0.0, "pfr_id": None, "pfr_name": None}
            if a.get("player"):
                row.update(pfr_name=str(a["player"]), pfr_id=a.get("pfr_id") or None)
            else:
                try:
                    row.update(pick_season=float(a["pick_season"]), pick_round=float(a["pick_round"]),
                               pick_number=float(a["pick_number"]) if a.get("pick_number") else None)
                except (KeyError, TypeError, ValueError):
                    return Response({"detail": f"asset {i} needs a player, or pick_season and pick_round."},
                                    status=400)
            rows.append(row)

        assets = value_assets(pd.DataFrame(rows), _inputs(), hindsight=False)
        assets["value_now"], assets["now_basis"] = assets["value_then"], NOW_TOO_SOON
        sides = grade_sides(assets)
        clean = lambda v: None if pd.isna(v) else v  # noqa: E731
        return Response({
            "verdict": verdict(sides, "then"),
            "not_graded_reason": clean(sides["not_graded_reason"].iloc[0]),
            "sides": [{"team": s.team, "got": s.got, "gave": s.gave, "received": s.received_then,
                       "given": s.given_then, "net": s.net_then, "grade": clean(s.grade_then)}
                      for s in sides.sort_values("net_then", ascending=False).itertuples()],
            "assets": [{"from": r.gave, "to": r.received, "label": r.label, "value": clean(r.value_then),
                        "basis": clean(r.then_basis), "unpriced_reason": clean(r.unpriced_reason)}
                       for r in assets.itertuples()],
            "sources": SOURCES,
        })
