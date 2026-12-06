"""
content app views — the Guest read-only surface over Draft_IQ/Market_IQ/
Player_IQ.

Two kinds of endpoint here:
  - DB-backed ReadOnlyModelViewSets (Team, DraftPick, Contract) — real
    filtering/pagination over the tables Phase 2's import commands
    populate.
  - Thin APIView wrappers around existing pure-Python compute functions
    (JJ chart, class quality, market benchmarks, trade evaluation,
    player value model) — no new logic, just JSON in/out at the
    boundary. All AllowAny: Guest is a no-account read tier.
"""

from __future__ import annotations

import pandas as pd
from rest_framework import viewsets
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from content.models import Contract, DraftPick, Team
from content.serializers import ContractSerializer, DraftPickSerializer, TeamSerializer


def _records(df: pd.DataFrame) -> list[dict]:
    """
    df.to_dict("records") but NaN -> None first — DRF's JSON renderer
    is strict (unlike stdlib json.dumps) and rejects float('nan'),
    which shows up e.g. in class_quality's "NO DATA" rows.
    """
    return df.astype(object).where(pd.notnull(df), None).to_dict("records")


def _contracts_df() -> pd.DataFrame:
    """
    DB-backed replacement for Market_IQ.load_contracts_cache() — same
    columns, sourced from content.Contract instead of the CSV cache, so
    market_value.py's functions work unmodified against either source.
    """
    qs = Contract.objects.all().values(
        "player_name", "team", "position", "age", "years", "years_remaining",
        "total_value", "guaranteed", "aav", "signed_year", "contract_type",
    )
    return pd.DataFrame.from_records(qs)


# ---------------------------------------------------------------------------
# DB-backed browse endpoints
# ---------------------------------------------------------------------------

class TeamViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Team.objects.all()
    serializer_class = TeamSerializer
    permission_classes = [AllowAny]
    pagination_class = None   # only 37 rows, no need to paginate


class DraftPickViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = DraftPickSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        qs = DraftPick.objects.all()
        p = self.request.query_params
        if season := p.get("season"):
            qs = qs.filter(season=season)
        if position := p.get("position"):
            qs = qs.filter(position__iexact=position)
        if team := p.get("team"):
            qs = qs.filter(team__iexact=team)
        if name := p.get("player_name"):
            qs = qs.filter(player_name__icontains=name)
        return qs


class ContractViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ContractSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        qs = Contract.objects.all()
        p = self.request.query_params
        if position := p.get("position"):
            qs = qs.filter(position__iexact=position)
        if team := p.get("team"):
            qs = qs.filter(team__icontains=team)
        if name := p.get("player_name"):
            qs = qs.filter(player_name__icontains=name)
        return qs


# ---------------------------------------------------------------------------
# Draft: JJ chart + class quality (Draft_IQ.systems.draft_value / class_quality)
# ---------------------------------------------------------------------------

class PickValueView(APIView):
    """GET /api/draft/pick-value/<int:pick>/"""
    permission_classes = [AllowAny]

    def get(self, request, pick: int):
        from Draft_IQ.systems.draft_value import get_pick_value
        return Response({"pick": pick, "jj_value": get_pick_value(pick)})


class TradeSummaryView(APIView):
    """
    POST /api/draft/trade-summary/
    Body: {"gives": [1, 64], "receives": [4, 33, 100],
           "label_a": "Team A", "label_b": "Team B"}
    Picks-only JJ chart trade grading (no players/cap — see
    /api/trade/evaluate/ for that).
    """
    permission_classes = [AllowAny]

    def post(self, request):
        from Draft_IQ.systems.draft_value import trade_summary
        data = request.data
        result = trade_summary(
            team_a_gives=data.get("gives", []),
            team_b_gives=data.get("receives", []),
            label_a=data.get("label_a", "Team A"),
            label_b=data.get("label_b", "Team B"),
        )
        return Response(result)


class ClassQualityListView(APIView):
    """GET /api/draft/class-quality/?position=WR&start=1980&end=2024"""
    permission_classes = [AllowAny]

    def get(self, request):
        from Draft_IQ.data_scraping.scrape_draft_history import load_draft_history
        from Draft_IQ.systems.class_quality import class_rankings

        p = request.query_params
        df = load_draft_history()
        ranked = class_rankings(
            df,
            position=p.get("position"),
            start=int(p.get("start", 1980)),
            end=int(p["end"]) if p.get("end") else None,
        )
        return Response(_records(ranked))


class ClassQualityDetailView(APIView):
    """GET /api/draft/class-quality/<int:year>/?position=QB"""
    permission_classes = [AllowAny]

    def get(self, request, year: int):
        from Draft_IQ.data_scraping.scrape_draft_history import load_draft_history
        from Draft_IQ.systems.class_quality import class_detail

        df = load_draft_history()
        detail = class_detail(df, year, position=request.query_params.get("position"))
        return Response(_records(detail))


# ---------------------------------------------------------------------------
# Market: positional benchmarks (Market_IQ.systems.market_value)
# ---------------------------------------------------------------------------

class MarketBenchmarkView(APIView):
    """GET /api/market/benchmark/  — all positions, summary table."""
    permission_classes = [AllowAny]

    def get(self, request):
        from Market_IQ.systems.market_value import build_benchmarks, positional_market_summary

        df = _contracts_df()
        benchmarks = build_benchmarks(df)
        summary = positional_market_summary(df, benchmarks)
        return Response(_records(summary))


class MarketPositionView(APIView):
    """GET /api/market/benchmark/<str:position>/  — top contracts + tier/verdict."""
    permission_classes = [AllowAny]

    def get(self, request, position: str):
        from Market_IQ.systems.market_value import (
            build_benchmarks, annotate_contracts, top_contracts_by_position,
        )

        df = _contracts_df()
        benchmarks = build_benchmarks(df)
        annotated = annotate_contracts(df, benchmarks)
        n = int(request.query_params.get("n", 15))
        top = top_contracts_by_position(annotated, position, n=n)
        return Response({
            "position": position.upper(),
            "benchmark": benchmarks.get(position.upper()),
            "top_contracts": _records(top),
        })


# ---------------------------------------------------------------------------
# Trade evaluation with players + picks (Market_IQ.systems.trade_analyzer)
# ---------------------------------------------------------------------------

class TradeEvaluateView(APIView):
    """
    POST /api/trade/evaluate/
    Body: {
      "side_a": {"label": "Eagles",
                 "players": [{"name": "A.J. Brown", "position": "WR",
                              "age": 27, "aav": 32.0,
                              "years_remaining": 3, "rookie_deal": false}],
                 "picks": [23]},
      "side_b": {"label": "Titans", "players": [], "picks": [10, 45]}
    }
    """
    permission_classes = [AllowAny]

    def post(self, request):
        from Market_IQ.systems.market_value import build_benchmarks
        from Market_IQ.systems.trade_analyzer import evaluate_trade

        df = _contracts_df()
        benchmarks = build_benchmarks(df)

        side_a = request.data.get("side_a", {})
        side_b = request.data.get("side_b", {})
        side_a.setdefault("players", [])
        side_a.setdefault("picks", [])
        side_b.setdefault("players", [])
        side_b.setdefault("picks", [])

        result = evaluate_trade(side_a, side_b, benchmarks)
        return Response(result)


# ---------------------------------------------------------------------------
# Player value (Player_IQ.systems.value_model)
# ---------------------------------------------------------------------------

class PlayerValueReportView(APIView):
    """
    GET /api/players/value-report/?name=Justin+Jefferson&position=WR&age=27
        [&games_pct=0.9][&tier=STARTER_1]
    Uses the trained GBR model if available, falls back to the market-
    benchmark heuristic (same fallback the Player_IQ CLI uses) if not.
    """
    permission_classes = [AllowAny]

    def get(self, request):
        p = request.query_params
        name = p.get("name")
        position = p.get("position")
        age = p.get("age")
        if not name or not position or not age:
            return Response(
                {"detail": "name, position, and age query params are required."},
                status=400,
            )

        from Player_IQ.systems.value_model import PlayerValueModel, heuristic_value_report

        games_pct = float(p.get("games_pct", 0.85))
        df = _contracts_df()
        from Market_IQ.systems.market_value import build_benchmarks
        benchmarks = build_benchmarks(df)

        try:
            model = PlayerValueModel.load()
            from Player_IQ.data_scraping.scrape_player_stats import load_stats_cache
            stats_df = load_stats_cache()
            report = model.value_report(
                name, position, float(age), stats_df, benchmarks,
                games_pct_1yr=games_pct, games_pct_2yr=games_pct, games_pct_3yr=games_pct,
            )
        except FileNotFoundError:
            report = heuristic_value_report(
                name, position, float(age), benchmarks,
                games_pct_1yr=games_pct, games_pct_2yr=games_pct, games_pct_3yr=games_pct,
                assumed_tier=p.get("tier", "STARTER_1"),
            )

        return Response(report)


# ---------------------------------------------------------------------------
# Fantasy: season rankings + next-season projections (Fantasy_IQ.systems.*)
# ---------------------------------------------------------------------------
# Same shape as the Player Value endpoints above: on-request compute over
# the already-loaded, already-trusted all_stats.csv, no curation/QA
# workflow involved, so this stays in `content` (Guest tier) rather than
# getting its own Django app+models the way gm/coach did.

class FantasyScoringFormatsView(APIView):
    """GET /api/fantasy/scoring-formats/ — preset names + their point weights."""
    permission_classes = [AllowAny]

    def get(self, request):
        from Fantasy_IQ.systems.scoring import SCORING_FORMATS
        return Response(SCORING_FORMATS)


class FantasyRankingsView(APIView):
    """
    GET /api/fantasy/rankings/?season=2023&scoring=ppr&position=WR
    (query param is "scoring", not "format" -- "format" is DRF's own
    reserved content-negotiation param, e.g. ?format=json)
    """
    permission_classes = [AllowAny]

    def get(self, request):
        from Fantasy_IQ.systems.rankings import season_rankings
        from Player_IQ.data_scraping.scrape_player_stats import load_stats_cache

        p = request.query_params
        stats_df = load_stats_cache()
        season = int(p["season"]) if p.get("season") else int(stats_df["season"].max())
        ranked = season_rankings(
            stats_df, season, p.get("scoring", "ppr"), position=p.get("position"),
        )
        return Response({"season": season, "rankings": _records(ranked)})


class FantasyProjectionsView(APIView):
    """GET /api/fantasy/projections/?scoring=ppr&position=RB"""
    permission_classes = [AllowAny]

    def get(self, request):
        from Fantasy_IQ.systems.rankings import next_season_projection
        from Player_IQ.data_scraping.scrape_player_stats import load_stats_cache

        p = request.query_params
        stats_df = load_stats_cache()
        proj = next_season_projection(stats_df, p.get("scoring", "ppr"), position=p.get("position"))
        return Response(_records(proj))
