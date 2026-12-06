from django.urls import include, path
from rest_framework.routers import DefaultRouter

from content.views import (
    ClassQualityDetailView,
    ClassQualityListView,
    ContractViewSet,
    DraftPickViewSet,
    FantasyProjectionsView,
    FantasyRankingsView,
    FantasyScoringFormatsView,
    MarketBenchmarkView,
    MarketPositionView,
    PickValueView,
    PlayerValueReportView,
    TeamViewSet,
    TradeEvaluateView,
    TradeSummaryView,
)

router = DefaultRouter()
router.register("teams", TeamViewSet, basename="team")
router.register("draft/picks", DraftPickViewSet, basename="draftpick")
router.register("contracts", ContractViewSet, basename="contract")

urlpatterns = [
    path("", include(router.urls)),

    path("draft/pick-value/<int:pick>/", PickValueView.as_view(), name="pick-value"),
    path("draft/trade-summary/", TradeSummaryView.as_view(), name="trade-summary"),
    path("draft/class-quality/", ClassQualityListView.as_view(), name="class-quality-list"),
    path("draft/class-quality/<int:year>/", ClassQualityDetailView.as_view(), name="class-quality-detail"),

    path("market/benchmark/", MarketBenchmarkView.as_view(), name="market-benchmark"),
    path("market/benchmark/<str:position>/", MarketPositionView.as_view(), name="market-position"),

    path("trade/evaluate/", TradeEvaluateView.as_view(), name="trade-evaluate"),

    path("players/value-report/", PlayerValueReportView.as_view(), name="player-value-report"),

    path("fantasy/scoring-formats/", FantasyScoringFormatsView.as_view(), name="fantasy-scoring-formats"),
    path("fantasy/rankings/", FantasyRankingsView.as_view(), name="fantasy-rankings"),
    path("fantasy/projections/", FantasyProjectionsView.as_view(), name="fantasy-projections"),
]
