"""
gm app views — the read-only surface over GM track-record data.

Unlike content's compute-backed endpoints (which recompute live per
request), everything here reads from the cached gm.* tables
`manage.py compute_gm_indices` populates — see gm/models.py's module
docstring for why (percentiles are a cross-GM batch computation, so
"don't cache" buys nothing but latency).

IsAdminUser throughout, NOT AllowAny (a deliberate deviation from this
project's usual Guest-tier-browsing default): this feature is in beta
— the underlying data (a hand-curated tenure dataset, a maturity-
projected value model) is still being reviewed for accuracy, so it's
kept admin-only until that review is done and the user chooses to
publish it. Revisit to AllowAny once out of beta.
"""

from __future__ import annotations

from rest_framework import viewsets
from rest_framework.permissions import IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView

from gm.models import GeneralManager, GMDraftIndex, GMFreeAgencyIndex, GMPositionHitRate, GMTenure
from gm.serializers import (
    GeneralManagerDetailSerializer,
    GeneralManagerListSerializer,
    GMPositionHitRateSerializer,
    GMTenureSerializer,
)


class GeneralManagerViewSet(viewsets.ReadOnlyModelViewSet):
    """GET /api/gm/ (list) and /api/gm/<gm_id>/ (detail) -- lookup by gm_id, not the numeric pk."""
    queryset = GeneralManager.objects.select_related("draft_index", "fa_index").prefetch_related("tenures")
    permission_classes = [IsAdminUser]
    lookup_field = "gm_id"

    def get_serializer_class(self):
        return GeneralManagerDetailSerializer if self.action == "retrieve" else GeneralManagerListSerializer


class GMTenureViewSet(viewsets.ReadOnlyModelViewSet):
    """
    GET /api/gm/tenures/?verified=false
    Doubles as the curation QA queue: filter to unverified rows to see
    what still needs a second source before GM_IQ/data/raw/gm_tenures.csv
    can mark them confirmed.
    """
    serializer_class = GMTenureSerializer
    permission_classes = [IsAdminUser]

    def get_queryset(self):
        qs = GMTenure.objects.select_related("gm").all()
        p = self.request.query_params
        if (verified := p.get("verified")) is not None:
            qs = qs.filter(verified=verified.lower() == "true")
        if team := p.get("team"):
            qs = qs.filter(team__iexact=team)
        return qs


class GMLeaderboardView(APIView):
    """
    GET /api/gm/leaderboard/?index=draft|fa&specialists_only=true&limit=25
    Sorted best-first by surplus_per_pick (draft) or composite_index (fa).
    Ineligible GMs (percentile=None) are excluded from the leaderboard
    entirely -- they're visible on their own GM detail page with their
    ineligible_reason, but ranking them here would be misleading.
    """
    permission_classes = [IsAdminUser]

    def get(self, request):
        p = request.query_params
        index = p.get("index", "draft").lower()
        specialists_only = p.get("specialists_only", "").lower() == "true"
        limit = int(p.get("limit", 25))

        if index == "fa":
            qs = GMFreeAgencyIndex.objects.select_related("gm").exclude(percentile__isnull=True)
            order_field = "-composite_index"
        elif index == "draft":
            qs = GMDraftIndex.objects.select_related("gm").exclude(percentile__isnull=True)
            order_field = "-surplus_per_pick"
        else:
            return Response({"detail": "index must be 'draft' or 'fa'."}, status=400)

        if specialists_only:
            qs = qs.filter(is_specialist=True)
        qs = qs.order_by(order_field)[:limit]

        rows = []
        for row in qs:
            entry = {"gm_id": row.gm.gm_id, "name": row.gm.name, "percentile": row.percentile,
                      "is_specialist": row.is_specialist}
            if index == "fa":
                entry.update({
                    "composite_index": row.composite_index,
                    "signings_hit_rate": row.signings_hit_rate,
                    "trades_hit_rate": row.trades_hit_rate,
                })
            else:
                entry.update({
                    "surplus_per_pick": row.surplus_per_pick,
                    "hit_rate": row.hit_rate,
                    "total_picks": row.total_picks,
                })
            rows.append(entry)
        return Response(rows)


class GMPositionBreakdownView(APIView):
    """
    GET /api/gm/<gm_id>/positions/?domain=draft|fa
    top5/bottom5 (by avg_surplus) among position groups with enough
    sample size; below-floor groups are listed separately, not omitted.
    """
    permission_classes = [IsAdminUser]

    def get(self, request, gm_id: str):
        domain = request.query_params.get("domain", "draft").upper()
        if domain not in (GMPositionHitRate.DRAFT, GMPositionHitRate.FA):
            return Response({"detail": "domain must be 'draft' or 'fa'."}, status=400)

        rows = list(
            GMPositionHitRate.objects.filter(gm__gm_id=gm_id, domain=domain).order_by("-avg_surplus")
        )
        # Position groups the GM has SOME picks/signings at, but below
        # GM_IQ.systems.positions.POSITION_MIN_N, never get a row here
        # at all (see GMPositionHitRate's docstring) -- there's no way
        # to distinguish "insufficient sample" from "no picks at this
        # position whatsoever" from this table alone, so this endpoint
        # only reports what it actually knows: the sufficient-sample
        # groups, split top5/bottom5.
        serialized = GMPositionHitRateSerializer(rows, many=True).data
        return Response({
            "gm_id": gm_id,
            "domain": domain,
            "top5": serialized[:5],
            "bottom5": list(reversed(serialized[-5:])) if serialized else [],
        })
