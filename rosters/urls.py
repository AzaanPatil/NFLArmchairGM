from rest_framework.routers import DefaultRouter

from rosters.views import UserRosterBuildViewSet

router = DefaultRouter()
router.register("builds", UserRosterBuildViewSet, basename="build")

urlpatterns = router.urls
