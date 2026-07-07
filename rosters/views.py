"""
rosters/views.py — the Armchair GM API. Every endpoint here is
IsAuthenticated (the User tier's unlocked feature); Guests get 401/403,
matching the product's "logged in via Google or Apple unlocks Armchair
GM" requirement. Ownership is enforced per-build (get_queryset()
scopes to request.user everywhere) so one User can never see or
mutate another User's build.
"""

from __future__ import annotations

from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from content.models import Team
from rosters import depth_chart, services
from rosters.models import UserRosterBuild
from rosters.serializers import UserRosterBuildDetailSerializer, UserRosterBuildSerializer


class UserRosterBuildViewSet(viewsets.ModelViewSet):
    """
    /api/rosters/builds/                — list (mine only) / create
    /api/rosters/builds/<id>/           — retrieve (full detail: roster, cap sheet, picks, moves) / destroy
    /api/rosters/builds/<id>/sign/      — POST
    /api/rosters/builds/<id>/release/   — POST
    /api/rosters/builds/<id>/restructure/ — POST
    /api/rosters/builds/<id>/trade/     — POST
    /api/rosters/builds/<id>/suggest-aav/ — GET
    """

    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "post", "delete"]

    def get_queryset(self):
        return UserRosterBuild.objects.filter(user=self.request.user)

    def get_serializer_class(self):
        if self.action == "retrieve":
            return UserRosterBuildDetailSerializer
        return UserRosterBuildSerializer

    def create(self, request, *args, **kwargs):
        team_id = request.data.get("team")
        team = Team.objects.filter(pk=team_id).first() or Team.objects.filter(abbreviation=team_id).first()
        if not team:
            return Response({"detail": "Unknown team."}, status=400)
        league_year = int(request.data.get("league_year", 2026))
        label = request.data.get("label", f"My {team.name} Build")

        build = services.create_build(request.user, team, league_year, label)
        return Response(UserRosterBuildDetailSerializer(build).data, status=201)

    def _run_move(self, request, fn, **kwargs):
        build = self.get_object()
        try:
            move = fn(build, **kwargs)
        except (ValueError, services.CapError) as e:
            return Response({"detail": str(e)}, status=400)
        return Response({
            "move": {
                "id": move.id, "sequence": move.sequence, "move_type": move.move_type,
                "summary": move.summary, "detail": move.detail,
            },
            "build": UserRosterBuildDetailSerializer(build).data,
        })

    @action(detail=True, methods=["post"])
    def sign(self, request, pk=None):
        d = request.data
        required = {"player_name", "position", "aav", "years"}
        if not required.issubset(d):
            return Response({"detail": f"sign requires: {sorted(required)}"}, status=400)
        return self._run_move(
            request, services.sign_player,
            player_name=d["player_name"], position=d["position"], age=d.get("age"),
            aav=float(d["aav"]), years=int(d["years"]), guaranteed_years=int(d.get("guaranteed_years", 0)),
        )

    @action(detail=True, methods=["post"])
    def release(self, request, pk=None):
        d = request.data
        if "player_name" not in d:
            return Response({"detail": "release requires: player_name"}, status=400)
        return self._run_move(
            request, services.release_player,
            player_name=d["player_name"], post_june_1=bool(d.get("post_june_1", False)),
        )

    @action(detail=True, methods=["post"])
    def restructure(self, request, pk=None):
        d = request.data
        required = {"player_name", "amount"}
        if not required.issubset(d):
            return Response({"detail": f"restructure requires: {sorted(required)}"}, status=400)
        return self._run_move(
            request, services.restructure_player,
            player_name=d["player_name"], amount=float(d["amount"]),
        )

    @action(detail=True, methods=["post"])
    def trade(self, request, pk=None):
        d = request.data
        return self._run_move(
            request, services.trade,
            give_players=d.get("give_players", []),
            give_pick_ids=d.get("give_pick_ids", []),
            receive_players=d.get("receive_players", []),
            receive_pick_rounds=d.get("receive_pick_rounds", []),
        )

    @action(detail=True, methods=["get"])
    def weaknesses(self, request, pk=None):
        """
        GET /api/rosters/builds/<id>/weaknesses/?top_n=5
        The "most glaring weaknesses... with team depth" feature —
        see rosters/depth_chart.py.
        """
        from dataclasses import asdict
        build = self.get_object()
        top_n = int(request.query_params.get("top_n", 5))
        grades = depth_chart.team_weaknesses(build, top_n=top_n)
        return Response({"weaknesses": [asdict(g) for g in grades]})

    @action(detail=True, methods=["get"], url_path="depth-chart")
    def depth_chart_view(self, request, pk=None):
        """GET /api/rosters/builds/<id>/depth-chart/ — every position group, not just the worst N."""
        from dataclasses import asdict
        build = self.get_object()
        grades = depth_chart.build_depth_chart(build)
        return Response({"depth_chart": [asdict(g) for g in grades]})

    @action(detail=True, methods=["get"], url_path="suggest-aav")
    def suggest_aav(self, request, pk=None):
        """
        Realistic AAV suggestion for a free-agent signing, per the plan's
        "suggest realistic market value via Player_IQ" bullet.
        Query params: name, position, age.
        """
        build = self.get_object()
        p = request.query_params
        name, position, age = p.get("name"), p.get("position"), p.get("age")
        if not (name and position and age):
            return Response({"detail": "suggest-aav requires: name, position, age"}, status=400)

        from Market_IQ.systems.market_value import build_benchmarks
        from Player_IQ.systems.value_model import PlayerValueModel, heuristic_value_report
        import pandas as pd
        from content.models import Contract as ContentContract

        df = pd.DataFrame.from_records(ContentContract.objects.all().values(
            "player_name", "team", "position", "age", "years", "years_remaining",
            "total_value", "guaranteed", "aav", "signed_year", "contract_type",
        ))
        benchmarks = build_benchmarks(df)

        try:
            model = PlayerValueModel.load()
            from Player_IQ.data_scraping.scrape_player_stats import load_stats_cache
            report = model.value_report(name, position, float(age), load_stats_cache(), benchmarks)
        except FileNotFoundError:
            report = heuristic_value_report(name, position, float(age), benchmarks)

        return Response({
            "suggested_aav": report["current_aav"],
            "peak_aav": report["peak_aav"],
            "cap_space_available": services.build_cap_sheet(build).cap_space(offseason=True),
            "notes": report["notes"],
        })
