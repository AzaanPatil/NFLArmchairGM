"""
coach app views — the read-only surface over coaching-tree data.

IsAdminUser throughout, same beta-gating reasoning as gm/views.py's
module docstring: this feature's underlying data (hand-curated tree
edges, a small pilot roster) is still being reviewed, so it stays
admin-only until the user chooses to publish it.
"""

from __future__ import annotations

import pandas as pd
from rest_framework import viewsets
from rest_framework.permissions import IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView

from Coach_IQ.systems.tree import all_descendants
from coach.models import Coach, CoachingTreeEdge, CoachingTreeIndex, CoachRecord
from coach.serializers import CoachDetailSerializer, CoachingTreeEdgeSerializer, CoachListSerializer


class CoachViewSet(viewsets.ReadOnlyModelViewSet):
    """GET /api/coach/ (list) and /api/coach/<coach_id>/ (detail) -- lookup by coach_id, not the numeric pk."""
    queryset = Coach.objects.select_related("record", "tree_index").prefetch_related("stints")
    permission_classes = [IsAdminUser]
    lookup_field = "coach_id"

    def get_serializer_class(self):
        return CoachDetailSerializer if self.action == "retrieve" else CoachListSerializer


class CoachingTreeEdgeViewSet(viewsets.ReadOnlyModelViewSet):
    """GET /api/coach/tree-edges/?verified=false — the curation QA queue, mirrors gm.GMTenureViewSet."""
    serializer_class = CoachingTreeEdgeSerializer
    permission_classes = [IsAdminUser]

    def get_queryset(self):
        qs = CoachingTreeEdge.objects.select_related("protege", "mentor").all()
        p = self.request.query_params
        if (verified := p.get("verified")) is not None:
            qs = qs.filter(verified=verified.lower() == "true")
        return qs


class CoachTreeLeaderboardView(APIView):
    """GET /api/coach/tree-leaderboard/?elite_only=true&limit=25 -- sorted best-first by composite_index."""
    permission_classes = [IsAdminUser]

    def get(self, request):
        p = request.query_params
        elite_only = p.get("elite_only", "").lower() == "true"
        limit = int(p.get("limit", 25))

        qs = CoachingTreeIndex.objects.select_related("coach").exclude(percentile__isnull=True)
        if elite_only:
            qs = qs.filter(is_elite=True)
        qs = qs.order_by("-composite_index")[:limit]

        return Response([
            {
                "coach_id": row.coach.coach_id,
                "name": row.coach.name,
                "num_disciples": row.num_disciples,
                "disciples_weighted_win_pct": row.disciples_weighted_win_pct,
                "disciples_championships": row.disciples_championships,
                "composite_index": row.composite_index,
                "percentile": row.percentile,
                "is_elite": row.is_elite,
            }
            for row in qs
        ])


class CoachTreeDetailView(APIView):
    """
    GET /api/coach/<coach_id>/tree/
    Full disciple list for a tree root: each disciple's own record, the
    mentor who connects them, and their generation depth from root —
    this is what actually renders "Shanahan -> McVay -> [McVay's
    disciples]" as a structure, not just one aggregate number.
    """
    permission_classes = [IsAdminUser]

    def get(self, request, coach_id: str):
        try:
            root = Coach.objects.get(coach_id=coach_id)
        except Coach.DoesNotExist:
            return Response({"detail": "Coach not found."}, status=404)

        edges = list(CoachingTreeEdge.objects.select_related("protege", "mentor").all())
        edges_df = pd.DataFrame([
            {"protege_id": e.protege.coach_id, "mentor_id": e.mentor.coach_id} for e in edges
        ])
        if edges_df.empty:
            return Response({"coach_id": coach_id, "name": root.name, "disciples": []})

        # source_notes for whichever edge connects a protege to their
        # immediate mentor -- attribution surfaced per disciple, not
        # just on the separate tree-edges QA-queue endpoint (a protege
        # with edges to more than one mentor across their career, e.g.
        # Leslie Frazier under both Reid and Dungy, keeps one note per
        # mentor relationship).
        source_by_edge = {(e.protege.coach_id, e.mentor.coach_id): e.source_notes for e in edges}

        descendant_ids = all_descendants(coach_id, edges_df)

        # BFS generation depth + immediate-mentor lookup, reusing the
        # same edge list rather than re-deriving traversal logic here.
        children: dict[str, list[str]] = edges_df.groupby("mentor_id")["protege_id"].apply(list).to_dict()
        mentor_of: dict[str, str] = dict(zip(edges_df["protege_id"], edges_df["mentor_id"]))
        generation: dict[str, int] = {coach_id: 0}
        queue = [coach_id]
        while queue:
            current = queue.pop(0)
            for child in children.get(current, []):
                if child not in generation:
                    generation[child] = generation[current] + 1
                    queue.append(child)

        coaches_by_id = {c.coach_id: c for c in Coach.objects.filter(coach_id__in=descendant_ids).select_related("record")}
        disciples = []
        for did in sorted(descendant_ids, key=lambda d: generation.get(d, 999)):
            c = coaches_by_id.get(did)
            if c is None:
                continue
            record = None
            try:
                record = {
                    "wins": c.record.wins, "losses": c.record.losses, "ties": c.record.ties,
                    "win_pct": c.record.win_pct, "championships": c.record.championships,
                }
            except CoachRecord.DoesNotExist:
                pass
            mentor_id = mentor_of.get(did)
            disciples.append({
                "coach_id": c.coach_id,
                "name": c.name,
                "generation": generation.get(did),
                "mentor_id": mentor_id,
                "source_notes": source_by_edge.get((did, mentor_id), ""),
                "record": record,
            })

        return Response({"coach_id": coach_id, "name": root.name, "disciples": disciples})
