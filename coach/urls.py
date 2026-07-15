from django.urls import include, path
from rest_framework.routers import DefaultRouter

from coach.views import CoachingTreeEdgeViewSet, CoachTreeDetailView, CoachTreeLeaderboardView, CoachViewSet

router = DefaultRouter()
router.register("tree-edges", CoachingTreeEdgeViewSet, basename="coachingtreeedge")
router.register("", CoachViewSet, basename="coach")

urlpatterns = [
    path("tree-leaderboard/", CoachTreeLeaderboardView.as_view(), name="coach-tree-leaderboard"),
    path("<str:coach_id>/tree/", CoachTreeDetailView.as_view(), name="coach-tree-detail"),
    path("", include(router.urls)),
]
