from django.urls import include, path
from rest_framework.routers import DefaultRouter

from gm.views import GeneralManagerViewSet, GMLeaderboardView, GMPositionBreakdownView, GMTenureViewSet

router = DefaultRouter()
router.register("tenures", GMTenureViewSet, basename="gmtenure")
router.register("", GeneralManagerViewSet, basename="generalmanager")

urlpatterns = [
    path("leaderboard/", GMLeaderboardView.as_view(), name="gm-leaderboard"),
    path("<str:gm_id>/positions/", GMPositionBreakdownView.as_view(), name="gm-positions"),
    path("", include(router.urls)),
]
