from rest_framework.routers import DefaultRouter

from forum.views import BuildPostViewSet

router = DefaultRouter()
router.register("posts", BuildPostViewSet, basename="buildpost")

urlpatterns = router.urls
